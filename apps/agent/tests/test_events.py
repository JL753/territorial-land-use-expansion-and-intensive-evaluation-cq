from uuid import uuid4

from django.conf import settings

from apps.agent.tests.support import AGENT, AgentTestCase
from apps.jobs.models import Job
from apps.jobs.worker import run_job


class ThreadTests(AgentTestCase):
    def test_anonymous_and_csrf(self):
        for route in ("status", "threads", "audit"):
            self.assertEqual(self.anon.get(f"{AGENT}/{route}").status_code, 401)
        self.assertEqual(self.alice.post(
            f"{AGENT}/threads", {"title": "X"}, format="json", HTTP_X_CSRFTOKEN="",
        ).status_code, 403)

    def test_owner_scope_applies_to_thread_messages_stream_export_and_audit(self):
        thread = self.thread()
        other = self.owner_other()
        data, _, _ = self.reply(thread, [{"type": "answer", "text": "Fixture answer"}])
        self.assertEqual(other.get(f"{AGENT}/threads").json()["results"], [])
        self.assertEqual(other.get(f"{AGENT}/audit").json()["results"], [])
        self.assertNotEqual(self.alice.get(f"{AGENT}/audit").json()["results"], [])
        for suffix in ("messages", "export", f"stream?request_id={data['request_id']}"):
            with self.subTest(suffix=suffix):
                self.assertEqual(other.get(f"{thread}/{suffix}").status_code, 404)
                self.assertEqual(self.anon.get(f"{thread}/{suffix}").status_code, 401)
        self.assertEqual(other.post(f"{thread}/messages", data, format="json").status_code, 404)
        export = self.alice.get(f"{thread}/export")
        self.assertEqual(export.status_code, 200)
        self.assertIn("attachment", export["Content-Disposition"])
        self.assertEqual([message["role"] for message in export.json()["messages"]], ["user", "assistant"])

    def test_replay_reuses_job_and_conflicting_body_returns_409(self):
        thread = self.thread()
        body, first = self.message(thread)
        self.assertEqual(first.status_code, 202, first.content)
        second = self.alice.post(f"{thread}/messages", body, format="json")
        self.assertEqual(second.status_code, 202)
        self.assertEqual(first.json(), second.json())
        changed = self.alice.post(f"{thread}/messages", {**body, "text": "changed"}, format="json")
        self.assertEqual(changed.status_code, 409)
        self.assertEqual(Job.objects.filter(kind="agent.reply").count(), 1)
        self.assertEqual(len(self.alice.get(f"{thread}/messages").json()["results"]), 1)

    def test_get_stream_replays_persisted_events_without_rerunning(self):
        thread = self.thread()
        body, ticket, model = self.reply(thread, [{"type": "answer", "text": "真实回复"}])
        rid = body["request_id"]
        # EventSource does not negotiate JSON, including on automatic reconnect.
        browser = {"HTTP_ACCEPT": "text/event-stream"}
        all_events = self.events(thread, rid, **browser)
        self.assertEqual([event[1] for event in all_events], ["delta", "done"])
        self.assertTrue(all(event[2]["request_id"] == rid for event in all_events))
        self.assertEqual(self.events(thread, rid, HTTP_LAST_EVENT_ID=str(all_events[0][0]), **browser), all_events[1:])
        terminal = self.alice.get(f"{thread}/stream", {"request_id": rid},
                                  HTTP_LAST_EVENT_ID=str(all_events[-1][0]), **browser)
        self.assertEqual(terminal.status_code, 204)
        self.assertEqual(Job.objects.filter(kind="agent.reply").count(), 1)
        self.assertFalse(run_job(ticket["job_id"]))
        model.assert_called_once()

    def test_invalid_or_cross_thread_stream_cursors_are_rejected(self):
        thread = self.thread()
        other_thread = self.thread()
        body, _, _ = self.reply(thread, [{"type": "answer", "text": "X"}])
        rid = body["request_id"]
        self.assertEqual(self.alice.get(f"{thread}/stream", {"request_id": "invalid"}).status_code, 400)
        self.assertEqual(self.alice.get(f"{thread}/stream", {"request_id": rid},
                                         HTTP_LAST_EVENT_ID="999999999").status_code, 400)
        self.assertEqual(self.alice.get(f"{other_thread}/stream", {"request_id": rid}).status_code, 404)
        self.assertEqual(self.alice.get(f"{thread}/stream", {"request_id": str(uuid4())}).status_code, 404)

    def test_interrupted_job_does_not_send_or_execute_a_second_time(self):
        from datetime import timedelta
        from unittest.mock import patch

        from django.utils import timezone

        from apps.agent.models import AgentRequest
        from apps.jobs.worker import claim

        thread = self.thread()
        body, response = self.message(thread)
        job_id = response.json()["job_id"]
        expired = timezone.now() - timedelta(minutes=5)
        self.assertIsNotNone(claim(job_id, expired))
        AgentRequest.objects.filter(job_id=job_id).update(started_at=expired)
        with patch("apps.agent.gateway.chat_local") as model:
            self.assertTrue(run_job(job_id))
        model.assert_not_called()
        self.assertEqual(self.events(thread, body["request_id"])[0][2]["code"], "reply_interrupted")

    def test_stream_stops_after_logout_while_replaying(self):
        thread = self.thread()
        body, _, _ = self.reply(thread, [{"type": "answer", "text": "Fixture"}])
        response = self.alice.get(f"{thread}/stream", {"request_id": body["request_id"]})
        stream = iter(response.streaming_content)
        key = self.alice.cookies[settings.SESSION_COOKIE_NAME].value
        self.assertIn(b"event: delta", next(stream))
        self.assertEqual(self.alice.post("/api/v1/auth/logout").status_code, 204)
        self.assertEqual(list(stream), [])
        self.alice.cookies[settings.SESSION_COOKIE_NAME] = key
        self.assertEqual(self.alice.get(f"{thread}/stream", {"request_id": body["request_id"]}).status_code, 401)
