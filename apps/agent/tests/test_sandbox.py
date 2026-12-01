from unittest.mock import patch
from uuid import uuid4

from apps.agent.tests.support import AGENT, AgentTestCase
from apps.jobs.models import Job


class DisabledResearchTests(AgentTestCase):
    def test_inert_even_when_settings_claim_a_runner(self):
        thread = self.thread()
        route = f"{thread}/research"
        body = {"request_id": str(uuid4()), "snapshot_id": self.snapshot.pk,
                "language": "python", "code": "print(1)", "input": {"kind": "panel"}}
        with self.settings(LAND_SANDBOX_SOCKET="/claimed/socket", LAND_SANDBOX_IMAGE_ID="claimed:latest"), patch(
            "urllib.request.OpenerDirector.open", side_effect=OSError("unavailable fixture"),
        ), patch("subprocess.Popen") as subprocess:
            status = self.alice.get(f"{AGENT}/status").json()
            self.assertFalse(status["sandbox_available"])
            self.assertTrue(status["reason"])
            for _ in range(2):
                response = self.alice.post(route, body, format="json")
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json()["code"], "sandbox_unavailable")
            subprocess.assert_not_called()
        self.assertFalse(Job.objects.exists())

    def test_research_is_still_owner_scoped(self):
        route = f"{self.thread()}/research"
        self.assertEqual(self.anon.post(route, {}, format="json").status_code, 401)
        self.assertEqual(self.owner_other().post(route, {}, format="json").status_code, 404)
