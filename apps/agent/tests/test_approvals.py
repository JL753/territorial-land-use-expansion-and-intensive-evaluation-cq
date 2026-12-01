from datetime import timedelta

from django.utils import timezone

from apps.agent.tests.support import AGENT, AgentTestCase
from apps.agent.tests.test_tools import ANSWER, command
from apps.library.models import CatalogHead, CatalogSnapshot, HeadEvent
from apps.library.publish import update_head


class ApprovalTests(AgentTestCase):
    def proposal(self):
        target = CatalogSnapshot.objects.create(parent=self.snapshot, actor=self.actor, manifest=self.snapshot.manifest)
        thread = self.thread()
        data, _, _ = self.reply(thread, [command("propose_management", action="activate_snapshot",
                                                  parameters={"snapshot_id": target.pk}), ANSWER])
        action = next(payload for _, kind, payload in self.events(thread, data["request_id"])
                      if kind == "action" and "approval" in payload)
        return thread, data["request_id"], target, action["approval"]["id"]

    def decide(self, approval_id, decision="approve", client=None):
        return (client or self.alice).post(f"{AGENT}/approvals/{approval_id}/decision",
                                           {"decision": decision}, format="json")

    def test_proposal_never_mutates_head_and_one_decision_changes_it_once(self):
        _, _, target, approval_id = self.proposal()
        head = CatalogHead.objects.get(pk=1)
        self.assertEqual(head.snapshot_id, self.snapshot.pk)
        accepted = self.decide(approval_id)
        self.assertEqual(accepted.status_code, 200, accepted.content)
        self.assertEqual(accepted.json()["result"]["snapshot_id"], target.pk)
        replay = self.decide(approval_id)
        self.assertEqual(replay.status_code, 409)
        self.assertEqual(replay.json()["code"], "approval_used")
        head.refresh_from_db()
        self.assertEqual(head.revision, 1)
        self.assertEqual(HeadEvent.objects.filter(action="activate", actor=self.actor).count(), 1)
        states = {item["state"] for item in self.alice.get(f"{AGENT}/audit").json()["results"]}
        self.assertTrue({"proposed", "accepted", "approval_used"} <= states)

    def test_second_session_cannot_approve_or_receive_button_id(self):
        thread, rid, _, approval_id = self.proposal()
        second = self.login()
        events = self.events(thread, rid, client=second)
        self.assertNotIn(str(approval_id), str(events))
        response = self.decide(approval_id, client=second)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "approval_session_mismatch")
        self.assertEqual(self.decide(approval_id, client=self.owner_other()).status_code, 404)
        self.assertEqual(self.decide(approval_id).status_code, 200)

    def test_reject_is_terminal(self):
        _, _, _, approval_id = self.proposal()
        self.assertEqual(self.decide(approval_id, "reject").json()["status"], "rejected")
        self.assertEqual(self.decide(approval_id).json()["code"], "approval_used")
        self.assertEqual(CatalogHead.objects.get(pk=1).snapshot_id, self.snapshot.pk)

    def test_rollback_proposal_fixes_the_prior_target(self):
        _, _, target, approval_id = self.proposal()
        self.assertEqual(self.decide(approval_id).status_code, 200)
        thread = self.thread()
        data, _, _ = self.reply(thread, [command("propose_management", action="rollback_snapshot", parameters={}), ANSWER],
                                 snapshot_id=target.pk)
        proposal = next(payload["approval"] for _, _, payload in self.events(thread, data["request_id"]) if "approval" in payload)
        self.assertEqual(proposal["parameters"]["snapshot_id"], self.snapshot.pk)
        self.assertEqual(CatalogHead.objects.get(pk=1).snapshot_id, target.pk)
        result = self.decide(proposal["id"]).json()
        self.assertEqual(result["result"]["snapshot_id"], self.snapshot.pk)
        self.assertEqual(HeadEvent.objects.filter(action="rollback").count(), 1)

    def test_staged_import_uses_existing_owner_scoped_durable_pipeline_on_decision(self):
        from hashlib import sha256

        from apps.jobs.models import Job
        from apps.library.models import Asset, ImportBatch, UploadSession

        upload = UploadSession.objects.create(
            owner=self.actor, filename="synthetic.geojson", byte_size=20, part_size=20, status="complete",
            asset=Asset.objects.create(sha256=sha256(b"synthetic boundary").hexdigest(), byte_size=20),
        )
        thread = self.thread()
        data, _, _ = self.reply(thread, [command("propose_management", action="import_staged", parameters={
            "upload_id": str(upload.pk), "declaration": {"kind": "boundary", "edition_label": "合成"},
        }), ANSWER])
        proposal = next(payload["approval"] for _, _, payload in self.events(thread, data["request_id"]) if "approval" in payload)
        self.assertFalse(ImportBatch.objects.exists())
        result = self.decide(proposal["id"])
        self.assertEqual(result.status_code, 200, result.content)
        job = Job.objects.get(pk=result.json()["result"]["job_id"])
        self.assertEqual((job.owner_id, job.kind), (self.actor.pk, "agent.import_staged"))
        self.assertEqual(ImportBatch.objects.get(job=job).upload_ids, [str(upload.pk)])

    def test_expired_and_changed_catalog_are_not_applied(self):
        from apps.agent.models import Approval

        _, _, _, approval_id = self.proposal()
        Approval.objects.filter(pk=approval_id).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.decide(approval_id).json()["code"], "approval_expired")
        _, _, _, approval_id = self.proposal()
        update_head(expected_revision=0, target_id=self.snapshot.pk)
        self.assertEqual(self.decide(approval_id).json()["code"], "catalog_changed")
        self.assertEqual(CatalogHead.objects.get(pk=1).snapshot_id, self.snapshot.pk)
