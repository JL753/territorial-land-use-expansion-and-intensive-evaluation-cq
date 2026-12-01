"""Publication must still be authorized when a queued assistant import finishes parsing."""
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.utils import timezone

from apps.agent.models import Approval
from apps.agent.tests.support import AGENT, AgentTestCase
from apps.agent.tests.test_tools import ANSWER, command
from apps.jobs.models import Job
from apps.jobs.worker import run_job
from apps.library import import_pipeline
from apps.library.archive import ArchiveStore
from apps.library.models import Asset, CatalogHead, CatalogSnapshot, ImportBatch, UploadSession
from apps.library.publish import update_head
from apps.library.tests.test_import_workflow import boundary_geojson_bytes


class ApprovedImportPublicationTests(AgentTestCase):
    def propose_boundary(self):
        # Use readable synthetic bytes, not just an Asset row: an unrelated parse
        # failure could otherwise look like a correctly withheld publication.
        store = ArchiveStore(Path(settings.LAND_LIBRARY_ROOT))
        blob = store.put(BytesIO(boundary_geojson_bytes()))
        upload = UploadSession.objects.create(
            owner=self.actor, filename="合成边界.geojson", byte_size=blob.byte_size, part_size=blob.byte_size,
            status="complete", asset=Asset.objects.create(sha256=blob.sha256, byte_size=blob.byte_size),
        )
        thread = self.thread()
        body, _, _ = self.reply(thread, [command("propose_management", action="import_staged", parameters={
            "upload_id": str(upload.pk), "declaration": {"kind": "boundary", "edition_label": "合成区划"},
        }), ANSWER])
        events = self.events(thread, body["request_id"])
        proposal = next(payload["approval"] for _, kind, payload in events if kind == "action" and "approval" in payload)
        return Approval.objects.get(pk=proposal["id"])

    def authorize(self, approval):
        response = self.alice.post(f"{AGENT}/approvals/{approval.pk}/decision", {"decision": "approve"}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["result"]["job_id"]

    @staticmethod
    def catalog_state():
        return (CatalogHead.objects.values_list("snapshot_id", "revision").get(pk=1),
                list(CatalogSnapshot.objects.order_by("pk").values_list("pk", flat=True)))

    def assert_withheld(self, job_id, code, before):
        job = Job.objects.get(pk=job_id)
        batch = ImportBatch.objects.get(job=job)
        self.assertEqual((job.status, batch.status), ("failed", "failed"))
        self.assertEqual((job.error or {}).get("code"), code)
        self.assertFalse(job.checkpoints.filter(window_key="publish").exists())
        self.assertIsNone(batch.result_snapshot_id)
        self.assertEqual(self.catalog_state(), before)

    def test_expiry_after_preparation_with_a_valid_lease_prevents_publication(self):
        approval = self.propose_boundary()
        now = timezone.now()
        deadline = now + timedelta(seconds=15)
        Approval.objects.filter(pk=approval.pk).update(expires_at=deadline)
        prepare = import_pipeline._prepare_import
        before = self.catalog_state()

        def finish_preparation(*args, **kwargs):
            nonlocal now
            result = prepare(*args, **kwargs)
            now = deadline + timedelta(seconds=1)  # Past approval, still before worker lease expiry.
            return result

        with patch("django.utils.timezone.now", side_effect=lambda: now):
            job_id = self.authorize(approval)
            with patch.object(import_pipeline, "_prepare_import", side_effect=finish_preparation) as stage:
                self.assertTrue(run_job(job_id))
            self.assertTrue(stage.called)
        self.assert_withheld(job_id, "approval_expired", before)

    def test_new_revision_requires_a_new_approval_even_if_snapshot_id_is_unchanged(self):
        approval = self.propose_boundary()
        job_id = self.authorize(approval)
        update_head(expected_revision=approval.base_revision, target_id=self.snapshot.pk)
        before = self.catalog_state()
        self.assertTrue(run_job(job_id))
        self.assert_withheld(job_id, "catalog_changed", before)

    def test_logout_revokes_publication_and_normal_retry_cannot_bypass_approval(self):
        approval = self.propose_boundary()
        job_id = self.authorize(approval)
        self.assertEqual(self.alice.post("/api/v1/auth/logout").status_code, 204)
        before = self.catalog_state()
        self.assertTrue(run_job(job_id))
        self.assert_withheld(job_id, "approval_session_mismatch", before)
        replacement_session = self.login()
        batch = ImportBatch.objects.get(job_id=job_id)
        for endpoint in (f"/api/v1/jobs/{job_id}/retry", f"/api/v1/library/imports/{batch.pk}/retry"):
            response = replacement_session.post(endpoint)
            self.assertEqual(response.status_code, 409, response.content)

    def test_valid_approval_publishes_exactly_once(self):
        approval = self.propose_boundary()
        job_id = self.authorize(approval)
        self.assertTrue(run_job(job_id))
        self.assertFalse(run_job(job_id))
        job = Job.objects.get(pk=job_id)
        self.assertEqual(job.status, "succeeded", job.error)
        self.assertEqual(CatalogHead.objects.get(pk=1).revision, approval.base_revision + 1)
        self.assertEqual(job.checkpoints.filter(window_key="publish").count(), 1)
