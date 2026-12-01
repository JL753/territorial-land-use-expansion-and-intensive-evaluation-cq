from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.debug import sensitive_variables

from apps.library.models import CatalogHead
from apps.library.publish import StaleCatalog

from .contracts import AgentProblem, digest, record_audit
from .management_actions import apply_proposal, freeze_proposal
from .models import Approval
from .sessions import active_session, session_fingerprint

APPROVAL_TTL = timedelta(minutes=5)


def _parameters_hash(action, parameters, revision):
    return digest({"action": action, "parameters": parameters, "base_revision": revision})


def propose(entry, *, action, parameters):
    if Approval.objects.filter(request=entry).exists():
        raise AgentProblem("approval_already_proposed", "该请求已有确认动作；不会重用或替换旧批准。")
    head = CatalogHead.objects.select_related("snapshot").get(pk=1)
    if head.revision != entry.base_revision:
        raise AgentProblem("catalog_changed", "目录已变化，请刷新后重新提交。", status=409)
    params, summary = freeze_proposal(action, parameters, head=head, actor=entry.thread.owner)
    approval = Approval.objects.create(
        request=entry, actor_id=entry.thread.owner_id, session_digest=entry.session_digest,
        action=action, parameters=params, parameters_hash=_parameters_hash(action, params, head.revision),
        base_revision=head.revision, expires_at=timezone.now() + APPROVAL_TTL,
    )
    record_audit(entry, "management", action, "proposed", summary=summary, sources={"base_revision": head.revision})
    return {"id": str(approval.pk), "action": action, "parameters": params, "base_revision": head.revision,
            "expires_at": approval.expires_at.isoformat(), "summary": summary}


@sensitive_variables("session_key")
def _apply(approval, session_key):
    fingerprint = _parameters_hash(approval.action, approval.parameters, approval.base_revision)
    if not constant_time_compare(fingerprint, approval.parameters_hash):
        raise AgentProblem("approval_changed", "审批内容与提议不一致。", status=409)
    # If catalog validation or mutation fails, roll back every business write but
    # keep the one-use rejection and audit entry in the outer transaction.
    try:
        with transaction.atomic():
            return apply_proposal(approval, session_key=session_key)
    except StaleCatalog:
        raise AgentProblem("catalog_changed", "目录已变化，未执行此决定。", status=409) from None
    except IntegrityError:
        raise AgentProblem("approval_conflict", "操作与当前记录冲突，未执行此决定。", status=409) from None


def _consume(approval, session_key, decision):
    # First operation in the transaction is a fenced write, not a SQLite
    # read-to-write upgrade. A losing decision cannot execute an action.
    accepted = "accepted" if decision == "approve" else "rejected"
    with transaction.atomic():
        changed = Approval.objects.filter(pk=approval.pk, actor_id=approval.actor_id,
                                          session_digest=approval.session_digest, status="pending",
                                          expires_at__gt=timezone.now()).update(status=accepted)
        approval.refresh_from_db()
        now = timezone.now()
        result = None
        problem = None
        if not changed and approval.status != "pending":
            problem = AgentProblem("approval_used", "此确认已使用。", status=409)
        elif approval.expires_at <= now:
            approval.status = "expired"
            problem = AgentProblem("approval_expired", "确认已过期。", status=410)
        elif not changed:
            problem = AgentProblem("approval_changed", "确认已变化。", status=409)
        elif not active_session(session_key, approval.actor_id):
            approval.status = "failed"
            problem = AgentProblem("approval_session_mismatch", "确认需要发起提议的有效登录会话。", status=403)
        elif decision == "approve":
            try:
                result = _apply(approval, session_key)
            except AgentProblem as exc:
                approval.status = "stale" if exc.code == "catalog_changed" else "failed"
                problem = exc
        if changed or approval.status == "expired":
            approval.decided_at = now
            approval.save(update_fields=["status", "decided_at"])
        sources = {"base_revision": approval.base_revision}
        if result:
            sources["effect"] = result
        record_audit(approval.request, "management", approval.action, problem.code if problem else accepted,
                     summary=problem.message if problem else "用户确认" if decision == "approve" else "用户拒绝",
                     sources=sources)
    if problem:
        raise problem
    return {"status": accepted, "result": result}


def decide(approval_id, actor, session_key, decision):
    approval = Approval.objects.select_related("request__thread").filter(
        pk=approval_id, actor=actor, request__thread__owner=actor,
    ).first()
    if approval is None:
        raise AgentProblem("unknown_approval", "确认不存在。", status=404)
    if not constant_time_compare(session_fingerprint(session_key), approval.session_digest):
        record_audit(approval.request, "management", approval.action, "approval_session_mismatch")
        raise AgentProblem("approval_session_mismatch", "确认需要发起提议的登录会话。", status=403)
    return _consume(approval, session_key, decision)
