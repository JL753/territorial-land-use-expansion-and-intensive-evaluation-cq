"""Register the allowed analysis jobs and publish results under the active lease."""
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.analysis.artifacts import stage_artifacts
from apps.analysis.contracts import AnalysisProblem
from apps.analysis.methods import resolve_method
from apps.analysis.models import AnalysisRun
from apps.analysis.output import ComputedRun
from apps.analysis.window_store import heartbeat, set_progress
from apps.jobs import worker
from apps.jobs.handlers import registry
from apps.jobs.models import Job


@transaction.atomic
def _publish(job: Job, run: AnalysisRun, output: ComputedRun, refs: dict[str, str], metrics: list[dict[str, Any]]) -> None:
    # Marking the job succeeded and registering its artifacts is one SQLite commit.
    if not worker.finish(job.pk, job.lease_token, {"run_id": run.pk}, timezone.now()):
        raise worker.JobFailure("job_lease_lost", "租约已过期，未发布分析结果。")
    AnalysisRun.objects.filter(pk=run.pk).update(available_years=output.years, quality=output.quality,
                                                 metrics=metrics, artifact_refs=refs)


@registry.register("analysis.expansion")
@registry.register("analysis.intensive")
@registry.register("analysis.association")
def run_analysis(job: Job, payload: dict[str, Any]) -> None:
    run = AnalysisRun.objects.filter(pk=payload.get("run_id"), job_id=job.pk, owner_id=job.owner_id).first()
    if run is None or job.kind != f"analysis.{run.kind}":
        raise worker.JobFailure("run_missing", "分析运行不存在或与任务不匹配。")
    heartbeat(job)
    set_progress(job, "check_inputs", 0, None)
    try:
        compute = resolve_method(run.kind, run.method_version)
        output = compute(job, run)
        heartbeat(job)
        progress = Job.objects.values("completed", "total").get(pk=job.pk)
        set_progress(job, "publish", progress["completed"], progress["total"])
        refs, metrics = stage_artifacts(run, output)
        heartbeat(job)
        _publish(job, run, output, refs, metrics)
    except AnalysisProblem as exc:
        raise worker.JobFailure(exc.code, str(exc)) from exc
