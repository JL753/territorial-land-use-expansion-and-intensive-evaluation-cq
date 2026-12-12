import json
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import DatabaseError
from django.test import Client, TestCase
from django.utils import timezone

from apps.jobs import worker
from apps.library.models import CatalogHead

HEALTH = "/api/v1/health"
AGENT = "/api/v1/agent"
TRACE_ID = "0123456789abcdef0123456789abcdef"
PARENT_ID = "f" * 16


def traceparent(trace_id=TRACE_ID):
    return f"00-{trace_id}-{PARENT_ID}-01"


class WorkbenchHealthTests(TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.storage = Path(root) / "test-archive"
        self.enterContext(self.settings(LAND_LIBRARY_ROOT=self.storage, LAND_LOCAL_MODEL="test-model:only",
                                        LAND_LOCAL_MODEL_URL="http://127.0.0.1:11434"))
        self.client.force_login(get_user_model().objects.create_user("health-fixture"))

    def test_anonymous_cannot_trigger_model_probe_or_see_metadata(self):
        with patch("apps.agent.gateway.local_available") as probe:
            response = Client().get(HEALTH)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(set(response.json()), {"code", "message", "fields"})
        probe.assert_not_called()

    def test_empty_catalog_and_missing_directory_are_not_reported_as_data(self):
        head = CatalogHead.objects.get(pk=1)
        with patch("apps.agent.gateway._request_json", return_value={"models": []}) as probe, \
             patch("apps.agent.gateway.cloud_config") as cloud:
            response = self.client.get(HEALTH, headers={"Traceparent": traceparent()})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        body = response.json()
        self.assertEqual(body, {
            "trace_id": TRACE_ID, "ready": False, "database_available": True, "library_storage": "missing",
            "catalog": {"snapshot_id": head.snapshot_id, "revision": head.revision, "empty": True},
            "worker": {"state": "unseen", "last_seen_at": None}, "local_model_available": False,
        })
        self.assertFalse(self.storage.exists())
        self.assertEqual(probe.call_args.args[0].full_url, "http://127.0.0.1:11434/api/tags")
        self.assertEqual(probe.call_args.kwargs["timeout"], 1)
        cloud.assert_not_called()

    def test_observes_real_worker_iteration_even_when_the_queue_is_idle_then_expires(self):
        self.storage.mkdir()
        with patch("apps.agent.gateway._request_json", return_value={"models": [{"name": "test-model:only"}]}):
            self.assertFalse(worker.process_one())
            response = self.client.get(HEALTH)
            self.assertEqual(response.status_code, 200)
            recent = response.json()
            with patch("django.utils.timezone.now", return_value=timezone.now() + timedelta(minutes=3)):
                stale = self.client.get(HEALTH).json()
        self.assertTrue(recent["ready"])
        self.assertTrue(recent["local_model_available"])
        self.assertEqual(recent["library_storage"], "available")
        self.assertEqual(recent["worker"]["state"], "recent")
        self.assertTrue(recent["worker"]["last_seen_at"])
        self.assertEqual(stale["worker"], {"state": "stale", "last_seen_at": recent["worker"]["last_seen_at"]})
        self.assertFalse(stale["ready"])

    def test_auth_database_failure_returns_an_error_without_host_paths(self):
        with patch("apps.api.authentication.ProjectSessionAuthentication.authenticate",
                   side_effect=DatabaseError(f"private database path: {self.storage}")):
            response = self.client.get(HEALTH)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["code"], "health_unavailable")
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertNotContains(response, "private database path", status_code=503)


class WorkbenchTraceTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user("trace-fixture"))

    def test_invalid_or_oversized_header_creates_a_new_bounded_trace(self):
        for incoming in ("00-" + "f" * 1024, traceparent("0" * 32), f"00-{TRACE_ID}-{'0' * 16}-01", "ff" + traceparent()[2:]):
            with self.subTest(incoming=incoming[:55]):
                response = self.client.get("/api/v1/library/current", headers={"Traceparent": incoming})
                self.assertEqual(response.status_code, 200)
                value = response.headers.get("Traceparent", "")
                self.assertRegex(value, r"^00-[a-f0-9]{32}-[a-f0-9]{16}-00$")
                self.assertNotIn(TRACE_ID, value)
                self.assertNotEqual(value.split("-")[1], "0" * 32)

    def test_trace_links_request_job_and_audit_without_replaying_or_logging_text(self):
        thread = self.client.post(f"{AGENT}/threads", {}, content_type="application/json").json()["id"]
        url = f"{AGENT}/threads/{thread}/messages"
        user_text = "合成夹具，不写入链路日志"
        message = {"request_id": str(uuid4()), "snapshot_id": CatalogHead.objects.get(pk=1).snapshot_id,
                   "text": user_text, "provider": "ollama"}
        with self.assertLogs("config.trace", "INFO") as request_log:
            response = self.client.post(url, message, content_type="application/json", headers={"Traceparent": traceparent()})
        self.assertEqual(response.status_code, 202)
        child = response.headers.get("Traceparent", "")
        self.assertRegex(child, rf"^00-{TRACE_ID}-[a-f0-9]{{16}}-01$")
        self.assertNotEqual(child, traceparent())
        job_id = response.json()["job_id"]
        job_path = f"/api/v1/jobs/{job_id}"
        replay = self.client.post(url, message, content_type="application/json")
        self.assertEqual(replay.json()["job_id"], job_id)
        self.assertNotIn(TRACE_ID, replay["Traceparent"])
        self.assertEqual(self.client.get(job_path).json()["trace_id"], TRACE_ID)

        model_frames = [{"type": "tool", "tool": "list_versions", "arguments": {}}, {"type": "answer", "text": "请核对资料版本。"}]
        with patch("apps.agent.gateway.complete_local", side_effect=map(json.dumps, model_frames)), \
             self.assertLogs("config.trace", "INFO") as worker_log:
            self.assertTrue(worker.process_one())
        self.assertEqual(self.client.get(job_path).json()["status"], "succeeded")
        audit = self.client.get(f"{AGENT}/audit").json()["results"]
        self.assertTrue(any(row["action"] == "list_versions" and row["trace_id"] == TRACE_ID for row in audit))
        self.assertTrue(all(row["trace_id"] == TRACE_ID for row in audit))
        self.assertIn(TRACE_ID, request_log.output[0])
        self.assertTrue(any(TRACE_ID in line and job_id in line and "succeeded" in line for line in worker_log.output))
        self.assertNotIn(user_text, "\n".join(request_log.output + worker_log.output))
