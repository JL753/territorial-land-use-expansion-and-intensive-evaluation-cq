import io
import json
from unittest.mock import patch

from apps.agent.tests.support import AGENT, AgentTestCase
from apps.api.local_model import LocalModelError
from apps.jobs.models import Job
from apps.jobs.worker import run_job

CLOUD = {
    "LAND_AGENT_CLOUD_ENABLED": True,
    "LAND_AGENT_CLOUD_BASE_URL": "https://model.example.invalid/v1",
    "LAND_AGENT_CLOUD_ALLOWED_HOST": "model.example.invalid",
    "LAND_AGENT_CLOUD_MODEL": "fixture-compatible",
    "LAND_AGENT_CLOUD_API_KEY": "synthetic-credential-not-for-a-real-server",
}


class GatewayTests(AgentTestCase):
    def test_local_failure_does_not_fall_back_or_disclose_error(self):
        thread = self.thread()
        data, response = self.message(thread)
        self.assertEqual(response.status_code, 202, response.content)
        with self.settings(**CLOUD), patch("apps.agent.gateway.chat_cloud") as cloud, patch(
            "apps.agent.gateway.chat_local", side_effect=LocalModelError("private/path/to/model"),
        ):
            self.assertTrue(run_job(response.json()["job_id"]))
        cloud.assert_not_called()
        events = self.events(thread, data["request_id"])
        self.assertEqual([event[1] for event in events], ["error", "done"])
        self.assertEqual(events[0][2]["code"], "local_model_unavailable")
        self.assertNotIn("private/path", str(events))
        self.assertEqual(Job.objects.get(pk=response.json()["job_id"]).status, "failed")

    def test_cloud_requires_explicit_scope_and_enabled_configuration(self):
        thread = self.thread()
        with patch("apps.agent.gateway.chat_cloud") as cloud:
            _, response = self.message(thread, provider="cloud", share_scope="approved-summary")
            self.assertEqual(response.status_code, 503)
            with self.settings(**CLOUD):
                _, response = self.message(thread, provider="cloud")
                self.assertEqual(response.status_code, 400)
        cloud.assert_not_called()
        self.assertEqual(Job.objects.filter(kind="agent.reply").count(), 0)

    def test_cloud_transport_sends_only_fixed_scope_summary_to_configured_https_host(self):
        thread = self.thread()
        _, _, _ = self.reply(thread, [{"type": "answer", "text": "private older answer"}], text="secret history")
        with self.settings(**CLOUD), patch("urllib.request.OpenerDirector.open") as wire:
            envelope = {"choices": [{"message": {"content": '{"type":"answer","text":"合成摘要"}'}}]}
            wire.return_value = io.BytesIO(json.dumps(envelope).encode())
            data, response = self.message(thread, provider="cloud", share_scope="approved-summary",
                                          text="总结 C:\\private\\secret.csv, owner's raw question")
            self.assertEqual(response.status_code, 202, response.content)
            self.assertTrue(run_job(response.json()["job_id"]))
        wire.assert_called_once()
        request = wire.call_args.args[0]
        self.assertEqual(request.full_url, "https://model.example.invalid/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer " + CLOUD["LAND_AGENT_CLOUD_API_KEY"])
        serialized = request.data.decode()
        self.assertIn("snapshot_id", serialized)
        for private in ("secret", "older answer", "owner's raw question", self.actor.get_username(), CLOUD["LAND_AGENT_CLOUD_API_KEY"]):
            self.assertNotIn(private, serialized)
        self.assertEqual(self.events(thread, data["request_id"])[-1][1], "done")

    def test_unapproved_cloud_configuration_does_not_resolve_or_call_any_host(self):
        configs = ["http://model.example.invalid/v1", "https://other.example.invalid/v1",
                   "https://user@model.example.invalid/v1", "https://model.example.invalid/v1?token=bad"]
        thread = self.thread()
        for base in configs:
            with self.subTest(base=base), self.settings(**{**CLOUD, "LAND_AGENT_CLOUD_BASE_URL": base}), patch(
                "urllib.request.OpenerDirector.open",
            ) as wire:
                _, response = self.message(thread, provider="cloud", share_scope="approved-summary")
                self.assertEqual(response.status_code, 503)
                wire.assert_not_called()

    def test_local_status_requires_configured_model_and_never_uses_proxy(self):
        with self.settings(LAND_LOCAL_MODEL="fixture:7b"), patch("urllib.request.OpenerDirector.open") as wire:
            wire.return_value = io.BytesIO(b'{"models":[{"name":"other:7b"}]}')
            self.assertFalse(self.alice.get(f"{AGENT}/status").json()["local_available"])
            wire.return_value = io.BytesIO(b'{"models":[{"name":"fixture:7b"}]}')
            self.assertTrue(self.alice.get(f"{AGENT}/status").json()["local_available"])
        self.assertTrue(all(call.args[0].full_url == "http://127.0.0.1:11434/api/tags" for call in wire.call_args_list))
