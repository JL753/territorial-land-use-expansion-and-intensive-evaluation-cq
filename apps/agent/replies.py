"""Produce durable events under the worker's lease; GET never runs a reply."""
import logging
from contextlib import contextmanager
from time import monotonic

from django.db import transaction
from django.utils import timezone

from apps.jobs.models import Job
from apps.jobs.worker import JobFailure

from . import gateway, tools
from .cloud_summary import approved_summary
from .contracts import AgentProblem, canonical_json, digest, record_audit
from .events import new_event
from .models import AgentRequest
from .prompts import conversation, decode_output
from .tool_scope import Scope

logger = logging.getLogger(__name__)
MAX_SECONDS = 55
MAX_TOOLS = 5
MAX_REPAIRS = 3


@contextmanager
def _leased(job):
    with transaction.atomic():
        changed = Job.objects.filter(pk=job.pk, status="running", lease_token=job.lease_token,
                                     lease_until__gt=timezone.now()).update(stage="reply")
        if not changed:
            raise JobFailure("job_lease_lost", "回复任务租约已失效。")
        yield


def _elapsed(start):
    return int((monotonic() - start) * 1000)


def _timeout(deadline):
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise AgentProblem("reply_timed_out", "AI 回复达到时间上限。")
    return remaining


def _result(entry, name, result, elapsed):
    source = {"snapshot_id": entry.snapshot_id, "run_id": result.run_id or entry.run_id, **result.sources}
    payload = {"tool": name, "snapshot_id": source["snapshot_id"], "run_id": source["run_id"],
               "data": result.data, "sources": source, "elapsed_ms": elapsed}
    if result.selection:
        payload["selection"] = result.selection
    if result.approval:
        new_event(entry, "action", {"tool": name, "state": "pending_approval", "approval": result.approval})
    new_event(entry, "result", payload)
    record_audit(entry, "tool", name, "succeeded", elapsed_ms=elapsed, sources=source)
    return {key: value for key, value in payload.items() if key != "selection"}


def _tool_step(job, scope, action, attempted_mutations):
    entry, name = scope.entry, action["tool"]
    tag = name if name in tools.TOOLS else "unregistered"
    start = monotonic()
    try:
        if name in tools.MUTATING_TOOLS and name in attempted_mutations:
            raise AgentProblem("tool_already_attempted", "同一请求不会重复尝试更改。")
        if name in tools.TOOLS:
            with _leased(job):
                new_event(entry, "action", {"tool": name, "state": "running"})
        if name in tools.MUTATING_TOOLS:
            attempted_mutations.add(name)
            with _leased(job):
                result = tools.call_tool(scope, name, action["arguments"])
                return _result(entry, tag, result, _elapsed(start)), False
        result = tools.call_tool(scope, name, action["arguments"])
        with _leased(job):
            return _result(entry, tag, result, _elapsed(start)), False
    except AgentProblem as exc:
        payload = {"tool": tag, "code": exc.code, "message": exc.message}
        with _leased(job):
            new_event(entry, "error", payload)
            record_audit(entry, "tool", tag, exc.code, elapsed_ms=_elapsed(start), summary=exc.message)
        return payload, True


def _local_reply(job, scope, deadline):
    messages = conversation(scope)
    used = repairs = 0
    attempted_mutations = set()
    while True:
        raw = gateway.complete_local(messages, timeout=_timeout(deadline))
        _timeout(deadline)
        try:
            action = decode_output(raw)
        except AgentProblem:
            if repairs >= MAX_REPAIRS:
                raise
            repairs += 1
            messages.append({"role": "user", "content": "输出格式无效。请按照约定输出一个 JSON 对象。"})
            continue
        if action["type"] == "answer":
            return action["text"]
        if used >= MAX_TOOLS:
            raise AgentProblem("tool_limit", "已达到工具调用上限。")
        used += 1
        feedback, rejected = _tool_step(job, scope, action, attempted_mutations)
        if rejected:
            if repairs >= MAX_REPAIRS:
                raise AgentProblem(feedback["code"], feedback["message"])
            repairs += 1
        messages.extend([
            {"role": "assistant", "content": canonical_json(action)},
            {"role": "user", "content": canonical_json({"backend_tool_result": feedback})},
        ])


def _cloud_reply(scope, deadline):
    config = gateway.cloud_config()
    entry = scope.entry
    if (entry.share_scope != gateway.CLOUD_SCOPE or config is None
            or digest([config.endpoint, config.model]) != entry.provider_target):
        raise AgentProblem("cloud_unavailable", "云端授权或配置已失效，不发送摘要。")
    raw = gateway.chat_cloud(config, approved_summary(scope), timeout=min(25, _timeout(deadline)))
    _timeout(deadline)
    return decode_output(raw, allow_tools=False)["text"]


def _begin(job, entry):
    with _leased(job):
        terminal = entry.events.filter(kind="done").first()
        if terminal is not None:
            return terminal
        if not AgentRequest.objects.filter(pk=entry.pk, started_at__isnull=True).update(started_at=timezone.now()):
            # At most one provider attempt across lease reclamation. The partial
            # history remains replayable; a new user request is required to retry.
            raise AgentProblem("reply_interrupted", "回复处理中断，请使用新的请求重新发送。")
    return None


def _failure(job, entry, problem, elapsed):
    with _leased(job):
        payload = {"code": problem.code, "message": problem.message}
        new_event(entry, "error", payload)
        new_event(entry, "done", {"status": "failed", **payload})
        record_audit(entry, "gateway", entry.provider, problem.code, elapsed_ms=elapsed,
                     model=gateway.provider_name(entry.provider), summary=problem.message)
    raise JobFailure(problem.code, problem.message)


def run_reply(job):
    entry = AgentRequest.objects.select_related("thread__owner", "snapshot").filter(job=job).first()
    if entry is None or entry.thread.owner_id != job.owner_id:
        raise JobFailure("reply_not_found", "回复请求不存在。")
    start = monotonic()
    receipt = {"request_id": str(entry.request_id), "thread_id": str(entry.thread_id)}
    try:
        terminal = _begin(job, entry)
        if terminal is not None:
            if terminal.payload["status"] == "succeeded":
                return receipt
            raise JobFailure(terminal.payload["code"], terminal.payload["message"])
        if not entry.thread.owner.is_active:
            raise AgentProblem("account_inactive", "账号已停用。")
        scope = Scope(entry, entry.messages.get(role="user").text)
        if entry.provider == "ollama":
            answer = _local_reply(job, scope, start + MAX_SECONDS)
        elif entry.provider == "cloud":
            answer = _cloud_reply(scope, start + MAX_SECONDS)
        else:
            raise AgentProblem("provider_not_allowed", "不支持该模型服务。")
        with _leased(job):
            for i in range(0, len(answer), 550):
                new_event(entry, "delta", {"text": answer[i:i + 550]})
            entry.messages.create(role="assistant", text=answer)
            new_event(entry, "done", {"status": "succeeded"})
            record_audit(entry, "gateway", entry.provider, "succeeded", elapsed_ms=_elapsed(start),
                         model=gateway.provider_name(entry.provider))
        return receipt
    except AgentProblem as problem:
        _failure(job, entry, problem, _elapsed(start))
    except JobFailure:
        raise
    except Exception as exc:
        logger.warning("Reply job %s failed with %s", job.pk, type(exc).__name__)
        _failure(job, entry, AgentProblem("reply_failed", "回复任务失败，未暴露模型或主机细节。"), _elapsed(start))
