"""Analysis run lifecycle shared by HTTP and the research-tool layer."""
from collections.abc import Callable
from typing import Any
from uuid import UUID

from django.contrib.auth.models import AbstractBaseUser
from django.db import IntegrityError, transaction

from apps.analysis.catalog_inputs import active_snapshot, snapshot_by_id
from apps.analysis.contracts import AnalysisProblem, digest, integer, invalid, object_fields
from apps.analysis.evaluation_inputs import evaluation_impact, pin_association, pin_intensive
from apps.analysis.inputs import expansion_digest, pin_expansion
from apps.analysis.methods import CURRENT_METHODS, TITLES, require_method
from apps.analysis.models import AnalysisRun
from apps.analysis.parameters import validate_parameters
from apps.jobs.models import Job
from apps.library.models import CatalogSnapshot
from config.trace import current_trace_id


def get_run(owner: AbstractBaseUser, run_id: int) -> AnalysisRun:
    run = AnalysisRun.objects.select_related("job").filter(pk=integer(run_id, "run_id")).first()
    if run is None:
        raise AnalysisProblem("run_not_found", "分析运行不存在。", status=404)
    if run.owner_id != owner.pk:
        raise AnalysisProblem("forbidden", "无权访问该分析运行。", status=403)
    return run


def _request_id(value: str | UUID) -> UUID:
    if isinstance(value, UUID):
        return value
    try:
        return UUID(value)
    except (ValueError, TypeError, AttributeError):
        raise invalid("request_id", "request_id 必须为 UUID。") from None


def _replay(owner: AbstractBaseUser, request_id: UUID, request_digest: str) -> AnalysisRun | None:
    run = AnalysisRun.objects.filter(owner_id=owner.pk, request_id=request_id).first()
    if run is not None and run.request_digest != request_digest:
        raise AnalysisProblem("run_request_conflict", "该 request_id 已用于不同的分析请求。", status=409)
    return run


def _with_request(owner: AbstractBaseUser, request_id: str | UUID, body: dict[str, Any],
                  create: Callable[[UUID, str], AnalysisRun]) -> AnalysisRun:
    key = _request_id(request_id)
    try:
        fingerprint = digest(body)
    except (ValueError, TypeError, UnicodeError):
        raise invalid("request", "请求必须是可序列化的有限 JSON。") from None
    replay = _replay(owner, key, fingerprint)
    if replay is not None:
        return replay
    try:
        return create(key, fingerprint)
    except IntegrityError:
        # The unique request key is the final guard if two callers race. Job creation rolls back too.
        replay = _replay(owner, key, fingerprint)
        if replay is None:
            raise
        return replay


@transaction.atomic
def _enqueue(*, owner: AbstractBaseUser, snapshot: CatalogSnapshot, kind: str, method_version: str,
             parameters: dict[str, Any], fixed_inputs: dict[str, Any], dependency_digest: str,
             request_id: UUID, request_digest: str) -> AnalysisRun:
    years = parameters.get("years") or [parameters["year"]]
    span = str(years[0]) if len(years) == 1 else f"{years[0]}—{years[-1]}"
    title = "建成类别单期面积" if parameters.get("stock_only") else TITLES[kind]
    job = Job.objects.create(owner=owner, kind=f"analysis.{kind}", trace_id=current_trace_id())
    run = AnalysisRun.objects.create(
        owner=owner, snapshot=snapshot, kind=kind, title=f"{title} · {span} · {len(fixed_inputs['region_codes'])} 县",
        method_version=method_version, parameters=parameters, fixed_inputs=fixed_inputs,
        dependency_digest=dependency_digest, request_id=request_id, request_digest=request_digest, job=job,
    )
    job.payload = {"run_id": run.pk}
    job.save(update_fields=["payload"])
    return run


def _pin(owner: AbstractBaseUser, snapshot: CatalogSnapshot, kind: str,
         parameters: dict[str, Any]) -> tuple[dict[str, Any], str]:
    if kind == "expansion":
        fixed = pin_expansion(snapshot, parameters)
        return fixed, expansion_digest(fixed)
    return {"intensive": pin_intensive, "association": pin_association}[kind](owner, snapshot, parameters)


def create_run(owner: AbstractBaseUser, *, kind: str, snapshot_id: int,
               parameters: dict[str, Any], request_id: str | UUID) -> AnalysisRun:
    def create(key: UUID, request_digest: str) -> AnalysisRun:
        valid = validate_parameters(kind, parameters)
        snapshot = snapshot_by_id(integer(snapshot_id, "snapshot_id"))
        version = CURRENT_METHODS[kind]
        require_method(kind, version)
        fixed, dependency = _pin(owner, snapshot, kind, valid)
        return _enqueue(owner=owner, snapshot=snapshot, kind=kind, method_version=version, parameters=valid,
                        fixed_inputs=fixed, dependency_digest=dependency, request_id=key, request_digest=request_digest)

    return _with_request(owner, request_id, {"operation": "create", "kind": kind,
                                            "snapshot_id": snapshot_id, "parameters": parameters}, create)


_REPLACEMENT_KEYS = {"expansion": (), "intensive": ("area_run_id",), "association": ("expansion_run_id", "intensive_run_id")}


def _rerun_parameters(run: AnalysisRun, snapshot: CatalogSnapshot, replacements: dict[str, int] | None) -> dict[str, Any]:
    different_snapshot = run.snapshot_id != snapshot.pk
    allow = _REPLACEMENT_KEYS[run.kind] if different_snapshot else ()
    body = object_fields({} if replacements is None else replacements, "replacement_runs", optional=allow)
    if missing := [key for key in allow if key not in body]:
        raise AnalysisProblem("dependencies_required", "在新快照上重算须重新选择兼容的上游运行。", fields={"missing": missing})
    params = {**run.parameters, **body}
    if different_snapshot and run.kind == "intensive" and run.quality.get("definition_digests"):
        params["definitions"] = {**params["definitions"], **run.quality["definition_digests"]}
    return validate_parameters(run.kind, params)


def _check_comparability(run: AnalysisRun, fixed: dict[str, Any]) -> None:
    old = run.fixed_inputs
    if run.kind == "expansion":
        if fixed["scenes"][0]["built_class"] != old["scenes"][0]["built_class"]:
            raise AnalysisProblem("raster_incompatible", "目标类口径与原运行不同。")
    elif old["area_basis"] != fixed["area_basis"] or old.get("start_year") != fixed.get("start_year"):
        raise AnalysisProblem("dependency_incompatible", "上游运行的面积口径或变化期间与原运行不兼容。")


def rerun(owner: AbstractBaseUser, run_id: int, *, snapshot_id: int, request_id: str | UUID,
          replacement_runs: dict[str, int] | None = None) -> AnalysisRun:
    def create(key: UUID, request_digest: str) -> AnalysisRun:
        previous = get_run(owner, run_id)
        snapshot = snapshot_by_id(integer(snapshot_id, "snapshot_id"))
        require_method(previous.kind, previous.method_version)
        valid = _rerun_parameters(previous, snapshot, replacement_runs)
        fixed, dependency = _pin(owner, snapshot, previous.kind, valid)
        _check_comparability(previous, fixed)
        if snapshot.pk == previous.snapshot_id and dependency != previous.dependency_digest:
            raise AnalysisProblem("input_unavailable", "原快照的固定依赖不完整或已变更，不能按原口径复算。", status=409)
        return _enqueue(owner=owner, snapshot=snapshot, kind=previous.kind, method_version=previous.method_version,
                        parameters=valid, fixed_inputs=fixed, dependency_digest=dependency,
                        request_id=key, request_digest=request_digest)

    return _with_request(owner, request_id, {"operation": "rerun", "run_id": run_id,
                                            "snapshot_id": snapshot_id, "replacement_runs": replacement_runs}, create)


def freshness(run: AnalysisRun) -> dict[str, str] | None:
    if run.job.status != "succeeded":
        return None
    head = active_snapshot()
    try:
        require_method(run.kind, run.method_version)
        if head is None:
            raise AnalysisProblem("unknown_snapshot", "尚无活动快照。")
        if run.kind == "expansion":
            fixed = pin_expansion(head, run.parameters)
            _check_comparability(run, fixed)
            new_digest = expansion_digest(fixed)
        else:
            new_digest = evaluation_impact(run, head)
    except AnalysisProblem as exc:
        return {"status": "incomparable", "reason": str(exc)}
    if new_digest == run.dependency_digest:
        return {"status": "same", "reason": "此运行实际使用的输入一致。"}
    return {"status": "recompute", "reason": "相关资料、范围或证据已变化，可创建新的运行。"}


def describe_run(run: AnalysisRun, *, include_freshness: bool = True) -> dict[str, Any]:
    job = run.job
    succeeded = job.status == "succeeded"
    return {"run_id": run.pk, "job_id": str(job.pk), "snapshot_id": run.snapshot_id, "kind": run.kind,
            "title": run.title, "method_version": run.method_version, "parameters": run.parameters,
            "dependency_digest": run.dependency_digest, "region_codes": run.fixed_inputs["region_codes"],
            "boundary_edition_id": run.fixed_inputs["boundary"]["id"], "status": job.status, "stage": job.stage,
            "completed": job.completed, "total": job.total, "error": job.error, "created_at": run.created_at,
            "available_years": run.available_years if succeeded else [], "metrics": run.metrics if succeeded else [],
            "quality": run.quality if succeeded else {}, "artifacts": run.artifact_refs if succeeded else {},
            "freshness": freshness(run) if include_freshness else None}
