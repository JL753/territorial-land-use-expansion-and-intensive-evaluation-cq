import json
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.api.tests.support import SessionApiClient
from apps.jobs.worker import run_job
from apps.library.models import CatalogHead

AGENT = "/api/v1/agent"
PASSWORD = "fixture-only-agent-password"


class AgentTestCase(TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(self.settings(
            LAND_LIBRARY_ROOT=directory, LAND_AGENT_CLOUD_ENABLED=False,
            LAND_AGENT_SSE_SECONDS=0.05, LAND_AGENT_SSE_HEARTBEAT=0.01,
        ))
        self.actor = get_user_model().objects.create_user("agent_owner", password=PASSWORD)
        self.alice = self.login()
        self.anon = APIClient(enforce_csrf_checks=True)
        self.snapshot = CatalogHead.objects.get(pk=1).snapshot

    def login(self, name="agent_owner"):
        client = SessionApiClient(enforce_csrf_checks=True)
        client.login(name, PASSWORD)
        return client

    def owner_other(self):
        get_user_model().objects.create_user("agent_other", password=PASSWORD)
        return self.login("agent_other")

    def thread(self, client=None):
        response = (client or self.alice).post(f"{AGENT}/threads", {"title": "Fixture"}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        return f"{AGENT}/threads/{response.json()['id']}"

    def message(self, thread, **overrides):
        data = {"request_id": str(uuid4()), "snapshot_id": self.snapshot.pk,
                "text": "合成数据研究问题", "provider": "ollama", **overrides}
        response = self.alice.post(f"{thread}/messages", data, format="json")
        return data, response

    def reply(self, thread, outputs, **submission):
        data, response = self.message(thread, **submission)
        self.assertEqual(response.status_code, 202, response.content)
        with patch("apps.agent.gateway.chat_local", side_effect=[json.dumps(output) for output in outputs]) as model:
            self.assertTrue(run_job(response.json()["job_id"]))
        return data, response.json(), model

    def events(self, thread, request_id, client=None, **headers):
        response = (client or self.alice).get(f"{thread}/stream", {"request_id": request_id}, **headers)
        self.assertEqual(response.status_code, 200, response.content if not response.streaming else None)
        self.assertTrue(response.streaming)
        self.assertEqual(response["Content-Type"].partition(";")[0], "text/event-stream")
        self.assertEqual(response["Cache-Control"], "no-store")
        wire = b"".join(response.streaming_content).decode()
        return [parse_event(frame) for frame in wire.split("\n\n") if frame.startswith("id: ")]


def parse_event(frame):
    sequence, kind, data = frame.splitlines()
    return int(sequence[4:]), kind[7:], json.loads(data[6:])
