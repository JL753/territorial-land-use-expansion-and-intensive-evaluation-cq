from datetime import timedelta
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone

from apps.jobs import worker
from apps.jobs.models import Job
from apps.library.models import ImportBatch
from apps.library.tests.test_import_workflow import ImportWorkflowTestBase, boundary_geojson_bytes


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ImportFencingTests(ImportWorkflowTestBase):
    def queue_boundary(self):
        source = self.upload(self.alice, "合成区划.geojson", boundary_geojson_bytes())
        uid = source["upload_id"]
        response = self.import_request(self.alice, [uid], {uid: {"kind": "boundary", "edition_label": "合成区划"}})
        self.assertEqual(response.status_code, 202, response.content)
        return response.json()

    def test_failed_lease_check_does_not_write_parse_state(self):
        request = self.queue_boundary()
        job_id, batch_id = request["job_id"], request["batch_id"]
        replacement_claim = []

        def cancel_old_claim(asset, declaration, parsed, uid):
            now = timezone.now()
            Job.objects.filter(pk=job_id).update(lease_until=now - timedelta(seconds=1))
            replacement_claim.append(worker.claim(job_id, now))
            parsed["old_claim_window"] = True
            return "old-claim-result"

        with patch("apps.library.import_pipeline._parse_boundary_window", side_effect=cancel_old_claim):
            worker.run_job(job_id)
        batch = ImportBatch.objects.get(pk=batch_id)
        self.assertEqual(batch.parsed, {})
        self.assertEqual(batch.status, "running")
        job = Job.objects.get(pk=job_id)
        self.assertFalse(job.checkpoints.exists())
        self.assertEqual(job.lease_token, replacement_claim[0])
        self.assertEqual(self.head().revision, 0)

    def test_succeeded_job_commits_terminal_progress_and_lease_cleanup(self):
        operation = self.queue_boundary()
        self.run_worker()
        job = Job.objects.get(pk=operation["job_id"])
        self.assertEqual((job.status, job.stage, job.completed, job.total), ("succeeded", "publish", 2, 2))
        self.assertIsNone(job.lease_token)
        self.assertIsNone(job.lease_until)
        self.assertTrue(job.checkpoints.filter(window_key="publish").exists())

    def test_common_retry_endpoint_also_requeues_import_batch(self):
        request = self.queue_boundary()
        with patch("apps.library.import_pipeline._publish_prepared", side_effect=ValueError("controlled failure")):
            self.run_worker()
        endpoint = f"/api/v1/jobs/{request['job_id']}/retry"
        response = self.alice.post(endpoint)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(ImportBatch.objects.get(pk=request["batch_id"]).status, "queued")
        self.assertEqual(Job.objects.get(pk=request["job_id"]).status, "queued")

    def test_claim_read_never_adopts_a_replacements_token(self):
        operation = self.queue_boundary()
        job_id = operation["job_id"]
        original_claim = worker.claim

        def superseded_claim(pk, now):
            token = original_claim(pk, now)
            Job.objects.filter(pk=pk).update(lease_until=now - timedelta(seconds=1))
            self.assertNotEqual(original_claim(pk, now), token)
            return token

        with patch("apps.jobs.worker.claim", side_effect=superseded_claim):
            worker.run_job(job_id)
        self.assertEqual(self.head().revision, 0)
        self.assertEqual(Job.objects.get(pk=job_id).status, "running")
