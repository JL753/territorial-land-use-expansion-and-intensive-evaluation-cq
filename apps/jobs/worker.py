"""任务生命周期、检查点与单机工作循环。

kind → handler 注册表在 handlers.py，把「怎么做」与 worker 核心分开。
claim/renew/finish/fail 全部用带条件的单条 UPDATE 做 CAS——SQLite 忽略
select_for_update，不要用它。
"""
import hashlib
import logging
from datetime import timedelta
from time import monotonic
from uuid import UUID, uuid4

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.jobs.handlers import registry
from apps.jobs.heartbeat import pulse
from apps.jobs.models import Job, JobCheckpoint
from config.trace import bind_trace, log_worker

logger = logging.getLogger(__name__)

LEASE_MINUTES = 2


class JobFailure(Exception):
    """受控失败：{code, message} 写入任务的 error 字段，不写入主机路径。"""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def claim(job_id: UUID, now) -> UUID | None:
    token = uuid4()
    available = Q(status="queued") | Q(status="running", lease_until__lte=now)
    updated = Job.objects.filter(available, pk=job_id).update(
        status="running", lease_token=token, lease_until=now + timedelta(minutes=LEASE_MINUTES),
    )
    return token if updated == 1 else None


def renew(job_id: UUID, token: UUID, now) -> bool:
    """续租；token 不符、状态不对或租约已过期都返回 False。"""
    updated = Job.objects.filter(
        pk=job_id, status="running", lease_token=token, lease_until__gt=now,
    ).update(lease_until=now + timedelta(minutes=LEASE_MINUTES))
    return updated == 1


def finish(job_id: UUID, token: UUID, result, now) -> bool:
    """发布最终结果；过期或外来 token 永远不能发布。"""
    updated = Job.objects.filter(
        pk=job_id, status="running", lease_token=token, lease_until__gt=now,
    ).update(status="succeeded", result=result, lease_token=None, lease_until=None)
    return updated == 1


def fail(job_id: UUID, token: UUID, code, message, now) -> bool:
    """记录失败（error 为 {code,message}）；条件与 finish 相同，过期不写。"""
    updated = Job.objects.filter(
        pk=job_id, status="running", lease_token=token, lease_until__gt=now,
    ).update(
        status="failed", error={"code": code, "message": message},
        lease_token=None, lease_until=None,
    )
    return updated == 1


def requeue(job_id: UUID) -> bool:
    """把失败任务重新排队，保留检查点以便续跑时跳过已完成窗口。"""
    updated = Job.objects.filter(pk=job_id, status="failed").update(
        status="queued", error=None, result=None, stage="",
        lease_token=None, lease_until=None,
    )
    return updated == 1


def retryable(job) -> bool:
    return registry.is_retryable(job.kind) and (job.error or {}).get("code") not in {
        "catalog_changed", "no_readable_uploads",
    }


def retry(job) -> bool:
    if not retryable(job):
        return False
    if job.kind == "library.import":
        from apps.library.import_pipeline import retry_import_job

        return retry_import_job(job)
    return requeue(job.pk)


def record_checkpoint(job, window_key, *, digest="", artifact_ref=""):
    """按窗口登记检查点；重复登记保留第一条，绝不重复累加。

    首次写入生效（first-write-wins），因此 window_key 必须是 payload 的
    纯函数——见 apps.jobs.handlers 模块文档里的 handler 契约。内部事务
    只在 create 这一步，避免 IntegrityError 污染外层事务（Django TestCase
    的整个测试运行在一个 atomic 块里）。
    """
    try:
        with transaction.atomic():
            return JobCheckpoint.objects.create(
                job=job, window_key=window_key, digest=digest, artifact_ref=artifact_ref,
            )
    except IntegrityError:
        return JobCheckpoint.objects.get(job=job, window_key=window_key)


def checkpoint_keys(job) -> set:
    return set(job.checkpoints.values_list("window_key", flat=True))


def update_progress(job, *, stage, completed, total) -> bool:
    """租约仍有效时更新进度；过期 worker 不能覆盖新 worker 的进度。"""
    updated = Job.objects.filter(
        pk=job.pk, status="running", lease_token=job.lease_token,
        lease_until__gt=timezone.now(),
    ).update(stage=stage, completed=completed, total=total)
    return updated == 1


def renew_lease(job, *, now=None) -> bool:
    """用任务当前持有的 token 续租；handler 在每个可续租单元之间调用。"""
    if job.lease_token is None:
        return False
    now = now or timezone.now()
    renewed = renew(job.pk, job.lease_token, now)
    if renewed:
        transaction.on_commit(lambda: pulse(now))
    return renewed


def sanitize_error_message(message) -> str:
    """把异常文本里的主机路径替换掉，失败原因绝不写入本机路径。"""
    text = str(message)
    for value in (settings.LAND_LIBRARY_ROOT, settings.LAND_DB_PATH, settings.BASE_DIR):
        text = text.replace(str(value), "<host-path>")
    return text


TEST_KIND = "jobs.test"
# 测试专用记录：登记测试 handler 每次实际处理的窗口，用于断言重试不重复处理。
TEST_RECORD: list = []


@registry.register("library.import")
def library_import_handler(job, payload):
    """导入批次 handler：解析候选 → 归并 → CAS 发布。

    实现位于 apps.library.import_pipeline（延迟导入避免循环）；窗口 key 是
    payload 的纯函数，检查点在副作用完成后登记，窗口之间续租。
    """
    from apps.library import import_pipeline

    return import_pipeline.run_import(job, payload)


@registry.register(TEST_KIND)
def test_handler(job, payload):
    """【仅测试用】不触网的 handler：逐窗口处理、写检查点、可注入失败。"""
    windows = list(payload.get("windows", ["w0", "w1"]))
    fail_after = payload.get("fail_after")
    done = checkpoint_keys(job)
    for window in windows:
        if window in done:
            continue  # 续跑：已登记的窗口直接跳过
        TEST_RECORD.append(window)
        record_checkpoint(job, window, digest=hashlib.sha256(window.encode()).hexdigest())
        update_progress(job, stage=window, completed=len(checkpoint_keys(job)), total=len(windows))
        if not renew_lease(job):
            raise JobFailure("job_lease_lost", "租约已失效，停止处理。")
        if fail_after == window:
            raise JobFailure("test_failed", f"窗口 {window} 处理后按测试注入失败。")
    return {"windows": sorted(checkpoint_keys(job))}


def run_job(job_id: UUID, *, now_fn=None) -> bool:
    """认领并执行一个任务；认领失败返回 False，否则 True。"""
    now_fn = now_fn or timezone.now
    token = claim(job_id, now_fn())
    if token is None:
        return False
    job = Job.objects.filter(pk=job_id, status="running", lease_token=token, lease_until__gt=now_fn()).first()
    if job is None:
        return True  # A replaced claim must never adopt the replacement's token.
    with bind_trace(job.trace_id):
        start = monotonic()
        outcome = "interrupted"
        try:
            outcome = _execute_claim(job, token, now_fn)
        finally:
            log_worker(job_id, outcome, start)
    return True


def _execute_claim(job, token, now_fn):
    handler = registry.get(job.kind)
    if handler is None:
        changed = fail(job.pk, token, "unknown_kind", f"未注册的任务类型：{job.kind}", now_fn())
    else:
        try:
            result = handler(job, job.payload)
        except JobFailure as exc:
            changed = fail(job.pk, token, exc.code, sanitize_error_message(exc.message), now_fn())
        except Exception as exc:  # 兜底：未预期异常同样按 {code,message} 落库
            logger.exception("job %s 处理异常", job.pk)
            changed = fail(job.pk, token, "job_failed", sanitize_error_message(f"{type(exc).__name__}: {exc}"), now_fn())
        else:
            if result is None:
                return "handler_managed"  # The handler already finalized under its own fencing checks.
            return "succeeded" if finish(job.pk, token, result, now_fn()) else "lease_lost"
    return "failed" if changed else "lease_lost"


def process_one(*, now_fn=None) -> bool:
    """认领并处理当前最早可用的一条任务；没有可用任务返回 False。"""
    now_fn = now_fn or timezone.now
    now = now_fn()
    pulse(now)
    available = Q(status="queued") | Q(status="running", lease_until__lte=now)
    job_id = (
        Job.objects.filter(available).order_by("created_at")
        .values_list("pk", flat=True).first()
    )
    if job_id is None:
        return False
    return run_job(job_id, now_fn=now_fn)
