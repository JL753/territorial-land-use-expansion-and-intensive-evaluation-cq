"""Lease-fenced storage of immutable window totals for restartable reduction."""
from collections.abc import Callable, Iterator
from hashlib import sha256
from io import BytesIO

from django.db import transaction

from apps.analysis.checkpoints import deserialize_window, serialize_window, window_checkpoint_key
from apps.analysis.expansion import WindowAggregate, WindowScope
from apps.analysis.grid import GridSpec, GridWindow, iter_windows
from apps.analysis.inputs import archive_store, blob_path
from apps.jobs import worker
from apps.jobs.models import Job, JobCheckpoint


def heartbeat(job: Job) -> None:
    if not worker.renew_lease(job):
        raise worker.JobFailure("job_lease_lost", "租约已过期，停止分析。")


def set_progress(job: Job, stage: str, completed: int, total: int | None) -> None:
    if not worker.update_progress(job, stage=stage, completed=completed, total=total):
        raise worker.JobFailure("job_lease_lost", "租约已过期，停止分析。")


def _restore(checkpoint: JobCheckpoint) -> WindowAggregate:
    explanation = "已登记的窗口产物缺失或校验失败，未发布结果。"
    path = blob_path(checkpoint.artifact_ref, code="checkpoint_unavailable", message=explanation)
    data = path.read_bytes()
    if checkpoint.digest != checkpoint.artifact_ref or sha256(data).hexdigest() != checkpoint.digest:
        raise worker.JobFailure("checkpoint_unavailable", explanation)
    try:
        return deserialize_window(data)
    except ValueError as exc:
        raise worker.JobFailure("checkpoint_unavailable", explanation) from exc


def run_windows(job: Job, scope: WindowScope, grid: GridSpec, *, block_size: int, offset: int, total: int,
                compute: Callable[[GridWindow], WindowAggregate]) -> Iterator[WindowAggregate]:
    for window in iter_windows(grid, block_size):
        heartbeat(job)
        key = window_checkpoint_key(scope, window)
        checkpoint = job.checkpoints.filter(window_key=key).first()
        completed = offset + window.index + 1
        if checkpoint is not None:
            aggregate = _restore(checkpoint)
            if aggregate.scope != scope or aggregate.window != window:
                raise worker.JobFailure("checkpoint_unavailable", "窗口检查点与当前固定输入不匹配。")
            set_progress(job, "compute", completed, total)
            yield aggregate
            continue
        aggregate = compute(window)
        stored = archive_store().put(BytesIO(serialize_window(aggregate)))
        with transaction.atomic():
            # A write CAS acquires SQLite's write lock before either check or insert.
            set_progress(job, "compute", completed, total)
            checkpoint = worker.record_checkpoint(job, key, digest=stored.sha256, artifact_ref=stored.sha256)
            if checkpoint.digest != stored.sha256 or checkpoint.artifact_ref != stored.sha256:
                raise worker.JobFailure("checkpoint_unavailable", "同一窗口出现了不相同的结果。")
        yield aggregate
