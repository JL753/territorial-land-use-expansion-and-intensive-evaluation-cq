from django.db import IntegrityError, transaction

from apps.jobs.models import Job
from apps.library.models import CatalogHead, CatalogSnapshot
from config.trace import current_trace_id

from .contracts import AgentProblem, digest
from .gateway import cloud_config
from .models import AgentRequest, AgentThread
from .sessions import session_fingerprint


def get_thread(owner, thread_id):
    thread = AgentThread.objects.filter(owner=owner, pk=thread_id).first()
    if thread is None:
        raise AgentProblem("unknown_thread", "对话不存在。", status=404)
    return thread


def checked_run(owner, snapshot_id, run_id):
    from apps.analysis.contracts import AnalysisProblem
    from apps.analysis.runs import get_run

    try:
        run = get_run(owner, run_id)
    except AnalysisProblem as exc:
        raise AgentProblem("unknown_run", "分析运行不存在。", status=404) from exc
    if run.owner_id != owner.pk:
        raise AgentProblem("unknown_run", "分析运行不存在。", status=404)
    if run.snapshot_id != snapshot_id:
        raise AgentProblem("run_scope_mismatch", "分析运行不属于所选快照。")
    return run


def _check_replay(existing, request_digest):
    if existing.request_digest != request_digest:
        raise AgentProblem("request_conflict", "同一 request_id 已用不同内容提交。", status=409)
    return existing


def queue_reply(thread, session_key, validated):
    if not session_key:
        raise AgentProblem("session_required", "请使用有效的登录会话。", status=401)
    request_id = validated["request_id"]
    request_digest = digest(validated)
    candidates = thread.requests.filter(request_id=request_id)
    existing = candidates.first()
    if existing is not None:
        return _check_replay(existing, request_digest)
    target = ""
    if validated["provider"] == "cloud":
        config = cloud_config()
        if config is None:
            raise AgentProblem("cloud_unavailable", "未启用或未完整配置云端模型。", status=503)
        target = digest([config.endpoint, config.model])
    snapshot_id, run_id = validated["snapshot_id"], validated["run_id"]
    if not CatalogSnapshot.objects.filter(pk=snapshot_id).exists():
        raise AgentProblem("unknown_snapshot", "资料快照不存在。", status=404)
    if run_id is not None:
        checked_run(thread.owner, snapshot_id, run_id)
    revision = CatalogHead.objects.values_list("revision", flat=True).get(pk=1)
    try:
        with transaction.atomic():
            # Write first: SQLite serializes writers and the unique request constraint
            # rolls back the entire losing transaction (including its job/message).
            job = Job.objects.create(owner_id=thread.owner_id, kind="agent.reply", trace_id=current_trace_id(),
                                     payload={"thread_id": str(thread.pk), "request_id": str(request_id)})
            entry = candidates.create(
                thread=thread, request_id=request_id, request_digest=request_digest,
                job=job, snapshot_id=snapshot_id, run_id=run_id, provider=validated["provider"],
                share_scope=validated["share_scope"], provider_target=target,
                session_digest=session_fingerprint(session_key),
                base_revision=revision,
            )
            entry.messages.create(role="user", text=validated["text"])
    except IntegrityError:
        existing = candidates.first()
        if existing is None:
            raise
        return _check_replay(existing, request_digest)
    return entry
