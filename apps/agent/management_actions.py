"""Explicit, version-aware adapters to the existing catalog mutation services."""
import json

from django.db.models import F
from django.views.decorators.debug import sensitive_variables
from rest_framework import serializers

from apps.jobs.models import Job
from apps.library import import_pipeline, review
from apps.library.import_receipts import conflict_choice
from apps.library.models import CatalogHead, CatalogSnapshot, HeadEvent, LibraryConflict
from apps.library.publish import StaleCatalog, guard_head, update_head
from apps.library.serializers import DeclarationSerializer

from .apps import APPROVED_IMPORT_KIND
from .contracts import AgentProblem, canonical_json
from .serializers import MAX_PK, StrictSerializer


class _Snapshot(StrictSerializer):
    snapshot_id = serializers.IntegerField(min_value=1, max_value=MAX_PK)


class _Conflict(StrictSerializer):
    conflict_id = serializers.IntegerField(min_value=1, max_value=MAX_PK)
    candidate_id = serializers.IntegerField(min_value=1, max_value=MAX_PK)
    decision = serializers.ChoiceField(choices=("accept", "exclude"))


class _Declaration(StrictSerializer, DeclarationSerializer):
    def to_internal_value(self, data):
        if isinstance(data, dict) and set(data) & {"mappings", "source_checked", "boundary_upload_id", "headers_hint"}:
            raise serializers.ValidationError("暂存导入只接受单文件口径，不接受映射或其他上传引用。")
        return super().to_internal_value(data)


class _Import(StrictSerializer):
    upload_id = serializers.UUIDField()
    declaration = _Declaration()


def _validated(schema, data):
    form = schema(data=data)
    if not form.is_valid():
        raise AgentProblem("invalid_tool_arguments", "更改参数无效或含不允许的字段。")
    return json.loads(canonical_json(form.validated_data))


def _import_inputs(actor, parameters):
    uid = parameters["upload_id"]
    try:
        upload_ids, declarations, mappings = import_pipeline.validate_import_body(
            request_id=uid, upload_ids=[uid], declarations={uid: parameters["declaration"]},
            mappings={}, reapply=False, expected_revision=None,
        )
        sessions = import_pipeline.validate_import_state(user=actor, upload_ids=upload_ids, declarations=declarations)
    except import_pipeline.ImportProblem as exc:
        raise AgentProblem(exc.code, "暂存上传或导入口径未通过验证。", status=exc.status) from None
    return upload_ids, declarations, mappings, sessions


def _conflict(head, parameters):
    conflict = LibraryConflict.objects.filter(pk=parameters["conflict_id"], status="pending").first()
    if conflict is None or not any(row["fact_id"] == parameters["candidate_id"] for row in conflict.candidates):
        raise AgentProblem("conflict_unavailable", "核对项或候选不可用。", status=409)
    choice = conflict_choice(head.snapshot, conflict)
    if (conflict.boundary_edition_id not in head.snapshot.manifest.get("boundaries", [])
            or (choice.fact_id if choice else None) != conflict.current_fact_id):
        raise AgentProblem("catalog_changed", "当前区划或选值已不是核对依据。", status=409)
    return conflict


def freeze_proposal(action, data, *, head, actor):
    if action == "activate_snapshot":
        params = _validated(_Snapshot, data)
        target = params["snapshot_id"]
        if not CatalogSnapshot.objects.filter(pk=target).exists():
            raise AgentProblem("unknown_snapshot", "目标资料快照不存在。")
        return params, f"将共享工作区从快照 #{head.snapshot_id} 切换到 #{target}；不删除历史成果。"
    if action == "rollback_snapshot":
        _validated(StrictSerializer, data)
        target = HeadEvent.objects.filter(revision__lte=head.revision, before_snapshot__isnull=False).exclude(
            before_snapshot_id=F("after_snapshot_id"),
        ).order_by("-revision").values_list("before_snapshot_id", flat=True).first()
        if target is None:
            raise AgentProblem("rollback_unavailable", "没有可回滚的活动转换。")
        return {"snapshot_id": target}, f"将共享工作区回滚到快照 #{target}；不删除后续快照和成果。"
    if action == "resolve_conflict":
        params = _validated(_Conflict, data)
        conflict = _conflict(head, params)
        verb = "采用" if params["decision"] == "accept" else "排除"
        return params, (f"{verb}核对项 #{conflict.pk} 的候选 #{params['candidate_id']}（{conflict.region_code}，"
                        f"{conflict.year} 年，{conflict.indicator_key}）；保留来源和决议。")
    if action == "import_staged":
        params = _validated(_Import, data)
        _, _, _, sessions = _import_inputs(actor, params)
        params["asset_sha256"] = sessions[params["upload_id"]].asset_id
        return params, (f"在修订 {head.revision} 提交已归档原件 {params['asset_sha256'][:12]}…；"
                        "排队不等于发布，资料库仍需校验，竞值另行核对。")
    raise AgentProblem("management_not_allowed", "该管理动作未获许可。")


def _switch(approval, head, target):
    action = "activate" if approval.action == "activate_snapshot" else "rollback"
    if action == "activate" and target == head.snapshot_id:
        return {"snapshot_id": target, "revision": head.revision}
    revision = update_head(expected_revision=approval.base_revision, target_id=target)
    HeadEvent.objects.create(before_snapshot_id=head.snapshot_id, after_snapshot_id=target,
                             revision=revision, action=action, actor_id=approval.actor_id,
                             reason=f"AI 工作台人工批准：{action} #{target}")
    return {"snapshot_id": target, "revision": revision}


@sensitive_variables("session_key")
def _queue_import(approval, session_key):
    actor = approval.actor
    upload_ids, declarations, mappings, sessions = _import_inputs(actor, approval.parameters)
    if sessions[upload_ids[0]].asset_id != approval.parameters.get("asset_sha256"):
        raise AgentProblem("approval_changed", "归档原件与审批依据不一致，请重新提议。", status=409)
    key = str(approval.pk)
    fingerprint = import_pipeline.compute_request_digest(
        request_id=key, upload_ids=upload_ids, declarations=declarations,
        mappings=mappings, reapply=False, expected_revision=approval.base_revision,
    )
    input_digest = import_pipeline.compute_input_digest(sessions=sessions, upload_ids=upload_ids,
                                                        declarations=declarations, mappings=mappings)
    try:
        result = import_pipeline.queue_import(
            owner=actor, request_id=key, request_digest=fingerprint, input_digest=input_digest,
            upload_ids=upload_ids, declarations=declarations, mappings=mappings,
            rule_version=import_pipeline.RULE_VERSION, expected_revision=approval.base_revision,
            job_kind=APPROVED_IMPORT_KIND,
        )
    except (import_pipeline.ImportProblem, import_pipeline.ImportRequestConflict, import_pipeline.ReapplyRequired):
        raise AgentProblem("import_not_queued", "未能提交已暂存导入，请在资料页核对当前状态。", status=409) from None
    job = Job.objects.get(pk=result["job_id"])
    if job.status == "succeeded":
        # The already verified effect on this lineage needs no publishing permit.
        return {**result, "reused": True}
    if job.kind != APPROVED_IMPORT_KIND or job.owner_id != approval.actor_id or job.status != "queued":
        raise AgentProblem("import_not_queued", "未获得与审批绑定的专用导入任务。", status=409)
    approval.import_job = job
    approval.import_session_id = session_key
    approval.save(update_fields=["import_job", "import_session"])
    return result


@sensitive_variables("session_key")
def apply_proposal(approval, *, session_key):
    guard_head(approval.base_revision)
    head = CatalogHead.objects.select_related("snapshot").get(pk=1)
    parameters = approval.parameters
    action = approval.action
    if action in {"activate_snapshot", "rollback_snapshot"}:
        return _switch(approval, head, parameters["snapshot_id"])
    if action == "resolve_conflict":
        conflict = _conflict(head, parameters)
        try:
            return review.apply_resolution(
                conflict=conflict, candidate_id=parameters["candidate_id"], decision=parameters["decision"],
                expected_revision=approval.base_revision, actor=approval.actor, reason="AI 工作台人工批准",
            )
        except review.ReviewProblem as exc:
            raise AgentProblem(exc.code, "资料库拒绝此决议，请核对候选及证据。", status=exc.status) from None
    if action == "import_staged":
        return _queue_import(approval, session_key)
    raise AgentProblem("management_not_allowed", "该管理动作未获许可。", status=409)
