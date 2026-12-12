"""A3 任务状态、续跑与单机工作进程的测试。

领用/续租/结束全部用固定时钟直接调用函数（无 sleep）；API 用例走真实
会话 + CSRF 登录（SessionApiClient）；worker 通过 call_command 注入
无网络的测试 handler。
"""
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.api.tests.support import SessionApiClient
from apps.jobs import worker
from apps.jobs.models import Job, JobCheckpoint

PASSWORD = "fixture-only-b5-9c-local"
API_ROOT = "/api/v1"


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class JobWorkerTestBase(TestCase):
    def setUp(self):
        worker.TEST_RECORD.clear()
        get_user_model().objects.create_user(username="alice", password=PASSWORD)
        get_user_model().objects.create_user(username="bob", password=PASSWORD)
        self.owner = get_user_model().objects.get(username="alice")
        self.other = get_user_model().objects.get(username="bob")
        self.alice = SessionApiClient()
        self.alice.login("alice", PASSWORD)
        self.bob = SessionApiClient()
        self.bob.login("bob", PASSWORD)
        self.clock = timezone.now()

    def make_job(self, **overrides):
        fields = {"kind": worker.TEST_KIND, "owner": self.owner}
        fields.update(overrides)
        return Job.objects.create(**fields)


class ClaimLeaseTests(JobWorkerTestBase):
    def test_two_competing_claims_only_one_wins(self):
        job = self.make_job()
        first = worker.claim(job.pk, self.clock)
        second = worker.claim(job.pk, self.clock)
        self.assertIsNotNone(first)
        self.assertIsNone(second)

    def test_expired_lease_can_be_reclaimed_and_old_worker_cannot_publish(self):
        job = self.make_job()
        token = worker.claim(job.pk, self.clock)
        later = self.clock + timedelta(minutes=3)
        next_token = worker.claim(job.pk, later)
        self.assertIsNotNone(next_token)
        self.assertNotEqual(next_token, token)
        # 旧 worker 的 finish 失败，不能覆盖状态与结果
        self.assertFalse(worker.finish(job.pk, token, {"stale": True}, later))
        job.refresh_from_db()
        self.assertEqual(job.status, "running")
        self.assertIsNone(job.result)
        self.assertTrue(worker.finish(job.pk, next_token, {"fresh": True}, later))
        job.refresh_from_db()
        self.assertEqual(job.status, "succeeded")
        self.assertEqual(job.result, {"fresh": True})

    def test_finish_fails_once_lease_expired_without_reclaim(self):
        job = self.make_job()
        token = worker.claim(job.pk, self.clock)
        expired = self.clock + timedelta(minutes=2, seconds=1)
        self.assertFalse(worker.finish(job.pk, token, {"late": True}, expired))
        job.refresh_from_db()
        self.assertEqual(job.status, "running")
        self.assertIsNone(job.result)

    def test_finish_publishes_result_and_clears_lease(self):
        job = self.make_job()
        token = worker.claim(job.pk, self.clock)
        self.assertTrue(worker.finish(job.pk, token, {"ok": 1}, self.clock))
        job.refresh_from_db()
        self.assertEqual(job.status, "succeeded")
        self.assertEqual(job.result, {"ok": 1})
        self.assertIsNone(job.lease_token)
        self.assertIsNone(job.lease_until)

    def test_renew_requires_matching_token_and_valid_lease(self):
        job = self.make_job()
        token = worker.claim(job.pk, self.clock)
        self.assertFalse(worker.renew(job.pk, uuid.uuid4(), self.clock))
        self.assertTrue(worker.renew(job.pk, token, self.clock + timedelta(minutes=1)))
        job.refresh_from_db()
        self.assertEqual(job.lease_until, self.clock + timedelta(minutes=3))
        # 租约过期后即使 token 相符也不能续租
        self.assertFalse(worker.renew(job.pk, token, self.clock + timedelta(minutes=4)))

    def test_fail_with_foreign_token_cannot_write_error(self):
        job = self.make_job()
        token = worker.claim(job.pk, self.clock)
        self.assertFalse(worker.fail(job.pk, uuid.uuid4(), "boom", "不应写入", self.clock))
        job.refresh_from_db()
        self.assertEqual(job.status, "running")
        self.assertIsNone(job.error)
        self.assertTrue(worker.fail(job.pk, token, "boom", "任务失败。", self.clock))
        job.refresh_from_db()
        self.assertEqual(job.status, "failed")
        self.assertEqual(job.error, {"code": "boom", "message": "任务失败。"})

    def test_claim_unknown_job_returns_none(self):
        self.assertIsNone(worker.claim(uuid.uuid4(), self.clock))

    def test_update_progress_requires_valid_lease_token(self):
        job = self.make_job()
        token = worker.claim(job.pk, self.clock)
        job.refresh_from_db()
        self.assertTrue(worker.update_progress(job, stage="w0", completed=1, total=2))
        job.refresh_from_db()
        self.assertEqual((job.stage, job.completed, job.total), ("w0", 1, 2))
        # 过期 worker（token 已换）写进度应失败且不覆盖
        stale = Job.objects.get(pk=job.pk)
        stale.lease_token = uuid.uuid4()
        self.assertFalse(worker.update_progress(stale, stage="hijack", completed=9, total=9))
        job.refresh_from_db()
        self.assertEqual((job.stage, job.completed, job.total), ("w0", 1, 2))

    def test_requeue_refuses_running_and_resets_failed_job(self):
        running = self.make_job(status="running")
        self.assertFalse(worker.requeue(running.pk))
        Job.objects.filter(pk=running.pk).update(
            status="failed", error={"code": "x", "message": "y"}, result={"r": 1},
            stage="s", lease_token=uuid.uuid4(), lease_until=self.clock,
        )
        self.assertTrue(worker.requeue(running.pk))
        running.refresh_from_db()
        self.assertEqual(running.status, "queued")
        self.assertIsNone(running.error)
        self.assertIsNone(running.result)
        self.assertEqual(running.stage, "")
        self.assertIsNone(running.lease_token)
        self.assertIsNone(running.lease_until)

    def test_renew_lease_success_and_failure(self):
        job = self.make_job()
        token = worker.claim(job.pk, self.clock)
        job.refresh_from_db()
        self.assertTrue(worker.renew_lease(job))
        job.refresh_from_db()
        self.assertEqual(job.lease_token, token)
        # 租约已过期：token 相符也不能续
        Job.objects.filter(pk=job.pk).update(lease_until=self.clock - timedelta(minutes=1))
        job.refresh_from_db()
        self.assertFalse(worker.renew_lease(job))
        # 没有 token 也不能续
        Job.objects.filter(pk=job.pk).update(lease_token=None)
        job.refresh_from_db()
        self.assertFalse(worker.renew_lease(job))


class CheckpointTests(JobWorkerTestBase):
    def test_checkpoint_deduplicates_by_window_key(self):
        job = self.make_job()
        worker.record_checkpoint(job, "w0", digest="d0")
        worker.record_checkpoint(job, "w0", digest="d0")
        worker.record_checkpoint(job, "w1", digest="d1")
        self.assertEqual(JobCheckpoint.objects.filter(job=job).count(), 2)
        self.assertEqual(worker.checkpoint_keys(job), {"w0", "w1"})

    def test_checkpoint_first_write_wins_when_digests_differ(self):
        job = self.make_job()
        first = worker.record_checkpoint(job, "w0", digest="d1")
        second = worker.record_checkpoint(job, "w0", digest="d2")
        rows = JobCheckpoint.objects.filter(job=job, window_key="w0")
        self.assertEqual(rows.count(), 1)
        winner = rows.get()
        self.assertEqual((first.pk, second.pk), (winner.pk, winner.pk))
        self.assertEqual(winner.digest, "d1")


class WorkerLoopTests(JobWorkerTestBase):
    def test_once_command_processes_at_most_one_job(self):
        first = self.make_job(payload={"windows": ["w0"]})
        second = self.make_job(payload={"windows": ["w0"]})
        call_command("run_job_worker", once=True)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual({first.status, second.status}, {"succeeded", "queued"})

    def test_unknown_kind_fails_with_unknown_kind_error(self):
        job = self.make_job(kind="jobs.does_not_exist")
        call_command("run_job_worker", once=True)
        job.refresh_from_db()
        self.assertEqual(job.status, "failed")
        self.assertEqual(job.error["code"], "unknown_kind")

    def test_unexpected_exception_writes_sanitized_error(self):
        def boom(job, payload):
            raise RuntimeError(f"崩溃点：{settings.LAND_LIBRARY_ROOT}")

        worker.registry.register("jobs.test_boom", boom)
        self.addCleanup(worker.registry.unregister, "jobs.test_boom")
        job = self.make_job(kind="jobs.test_boom")
        call_command("run_job_worker", once=True)
        job.refresh_from_db()
        self.assertEqual(job.status, "failed")
        self.assertEqual(set(job.error.keys()), {"code", "message"})
        self.assertEqual(job.error["code"], "job_failed")
        self.assertNotIn(str(settings.LAND_LIBRARY_ROOT), job.error["message"])

    def test_retry_keeps_job_id_and_resumes_skipping_done_windows(self):
        job = self.make_job(payload={"windows": ["w0", "w1"], "fail_after": "w0"})
        call_command("run_job_worker", once=True)
        job.refresh_from_db()
        self.assertEqual(job.status, "failed")
        self.assertEqual(job.error["code"], "test_failed")
        self.assertEqual(worker.TEST_RECORD, ["w0"])
        self.assertEqual(JobCheckpoint.objects.filter(job=job).count(), 1)

        response = self.alice.post(f"{API_ROOT}/jobs/{job.pk}/retry")
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), {"job_id": str(job.pk)})
        job.refresh_from_db()
        self.assertEqual(job.status, "queued")
        self.assertIsNone(job.error)
        self.assertIsNone(job.result)
        self.assertEqual(job.stage, "")

        call_command("run_job_worker", once=True)
        job.refresh_from_db()
        self.assertEqual(job.status, "succeeded")
        self.assertEqual(job.result, {"windows": ["w0", "w1"]})
        self.assertEqual(worker.TEST_RECORD, ["w0", "w1"])  # 每个窗口恰好处理一次
        self.assertEqual(JobCheckpoint.objects.filter(job=job).count(), 2)

    def test_process_one_returns_false_when_no_jobs(self):
        self.assertFalse(worker.process_one())

    def test_idle_seconds_below_one_is_rejected(self):
        with self.assertRaises(CommandError):
            call_command("run_job_worker", once=True, idle_seconds=0.5)

    def test_resident_loop_survives_transient_error_and_exits_cleanly(self):
        with patch.object(worker, "process_one", side_effect=[RuntimeError("瞬态故障"), False]):
            with patch(
                "apps.jobs.management.commands.run_job_worker.time.sleep",
                side_effect=[None, KeyboardInterrupt],
            ) as sleep:
                call_command("run_job_worker")
        self.assertEqual(sleep.call_count, 2)


class JobApiTests(JobWorkerTestBase):
    def test_progress_object_shape_and_null_total(self):
        job = self.make_job(stage="解析中", completed=3, total=None)
        response = self.alice.get(f"{API_ROOT}/jobs/{job.pk}")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(
            set(body.keys()),
            {"job_id", "trace_id", "kind", "status", "stage", "completed", "total", "error", "result"},
        )
        self.assertEqual(body["job_id"], str(job.pk))
        self.assertEqual(body["trace_id"], "")
        self.assertEqual(body["kind"], worker.TEST_KIND)
        self.assertEqual(body["status"], "queued")
        self.assertEqual(body["stage"], "解析中")
        self.assertEqual(body["completed"], 3)
        self.assertIsNone(body["total"])
        self.assertIsNone(body["error"])
        self.assertIsNone(body["result"])
        self.assertNotIn("lease_token", body)

    def test_anonymous_get_and_retry_are_401(self):
        job = self.make_job()
        anonymous = APIClient()
        self.assertEqual(anonymous.get(f"{API_ROOT}/jobs/{job.pk}").status_code, 401)
        self.assertEqual(anonymous.post(f"{API_ROOT}/jobs/{job.pk}/retry").status_code, 401)

    def test_wrong_owner_is_403_and_unknown_job_is_404(self):
        job = self.make_job()
        denied = self.bob.get(f"{API_ROOT}/jobs/{job.pk}")
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(set(denied.json().keys()), {"code", "message", "fields"})
        self.assertEqual(denied.json()["code"], "forbidden")
        missing = self.alice.get(f"{API_ROOT}/jobs/{uuid.uuid4()}")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()["code"], "job_not_found")
        retry_denied = self.bob.post(f"{API_ROOT}/jobs/{job.pk}/retry")
        self.assertEqual(retry_denied.status_code, 403)

    def test_retry_succeeded_job_is_409_with_envelope(self):
        job = self.make_job(status="succeeded")
        response = self.alice.post(f"{API_ROOT}/jobs/{job.pk}/retry")
        self.assertEqual(response.status_code, 409)
        body = response.json()
        self.assertEqual(set(body.keys()), {"code", "message", "fields"})
        self.assertEqual(body["code"], "job_not_retryable")
        self.assertEqual(body["fields"], {"job_id": str(job.pk), "status": "succeeded"})

    def test_retry_non_retryable_kind_is_409(self):
        def noop(job, payload):
            return {"ok": True}

        worker.registry.register("jobs.test_no_retry", noop, retryable=False)
        self.addCleanup(worker.registry.unregister, "jobs.test_no_retry")
        job = self.make_job(kind="jobs.test_no_retry", status="failed")
        response = self.alice.post(f"{API_ROOT}/jobs/{job.pk}/retry")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "job_kind_not_retryable")

    def test_retry_conflict_when_requeue_loses_race(self):
        job = self.make_job(status="failed")
        with patch.object(worker, "requeue", return_value=False):
            response = self.alice.post(f"{API_ROOT}/jobs/{job.pk}/retry")
        self.assertEqual(response.status_code, 409)
        body = response.json()
        self.assertEqual(set(body.keys()), {"code", "message", "fields"})
        self.assertEqual(body["code"], "job_retry_conflict")
