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
from .roles.answer_guard import CheckedAnswer, checked_answer, qualitative_text
from .roles.dispatcher import dispatch, envelope
from .roles.router import ROLES, role_for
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


def _result(entry, role, name, result, elapsed):
    wrapped = envelope(entry, role, name, result, elapsed)
    payload = wrapped.payload()
    if result.approval:
        new_event(entry, "action", {"tool": name, "role": role, "state": "pending_approval", "approval": result.approval})
    new_event(entry, "result", {**payload, **({"selection": result.selection} if result.selection else {})})
    record_audit(entry, "tool", name, "succeeded", elapsed_ms=elapsed, sources=wrapped.sources)
    return payload


def _tool_step(job, scope, action, attempted_mutations):
    entry, name = scope.entry, action["tool"]
    tag = name if name in tools.TOOLS else "unregistered"
    requested = action.get("role")
    role = requested if requested in ROLES else None
    start = monotonic()
    try:
        role = role_for(name, requested)
        if name in tools.MUTATING_TOOLS and name in attempted_mutations:
            raise AgentProblem("tool_already_attempted", "同一请求不会重复尝试更改。")
        with _leased(job):
            new_event(entry, "action", {"tool": name, "role": role, "state": "running"})
        if name in tools.MUTATING_TOOLS:
            attempted_mutations.add(name)
            with _leased(job):
                result = dispatch(scope, name, action["arguments"], role)
                return _result(entry, role, tag, result, _elapsed(start)), False
        result = dispatch(scope, name, action["arguments"], role)
        with _leased(job):
            return _result(entry, role, tag, result, _elapsed(start)), False
    except AgentProblem as exc:
        role_data = {"role": role} if role else {}
        payload = {"tool": tag, "code": exc.code, "message": exc.message, **role_data}
        with _leased(job):
            new_event(entry, "error", payload)
            record_audit(entry, "tool", tag, exc.code, elapsed_ms=_elapsed(start), summary=exc.message, sources=role_data)
        return payload, True


def _local_reply(job, scope, deadline):
    messages = conversation(scope)
    used = repairs = 0
    attempted_mutations = set()
    tool_results = []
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
            start = monotonic()
            checked = checked_answer(scope, action, tool_results)
            _timeout(deadline)
            return checked, _elapsed(start)
        if used >= MAX_TOOLS:
            raise AgentProblem("tool_limit", "已达到工具调用上限。")
        used += 1
        feedback, rejected = _tool_step(job, scope, action, attempted_mutations)
        if rejected:
            if repairs >= MAX_REPAIRS:
                raise AgentProblem(feedback["code"], feedback["message"])
            repairs += 1
        else:
            tool_results.append(feedback)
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
    return CheckedAnswer(qualitative_text(decode_output(raw, allow_tools=False)["text"]))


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
        proof_ms = 0
        if entry.provider == "ollama":
            answer, proof_ms = _local_reply(job, scope, start + MAX_SECONDS)
        elif entry.provider == "cloud":
            answer = _cloud_reply(scope, start + MAX_SECONDS)
        else:
            raise AgentProblem("provider_not_allowed", "不支持该模型服务。")
        with _leased(job):
            if answer.proof is not None:
                _result(entry, "evidence", "verify_evidence", answer.proof, proof_ms)
            for i in range(0, len(answer.text), 550):
                new_event(entry, "delta", {"text": answer.text[i:i + 550]})
            entry.messages.create(role="assistant", text=answer.text)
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
