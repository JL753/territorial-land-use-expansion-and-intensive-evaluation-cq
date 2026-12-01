"""Publication gate for a one-use approval, separate from ordinary uploads."""
import json

from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.debug import sensitive_variables

from apps.jobs.worker import JobFailure
from apps.library import import_pipeline as library
from apps.library.models import ImportRequest

from .approvals import _parameters_hash
from .contracts import AgentProblem, record_audit
from .management_actions import _import_inputs
from .models import Approval
from .sessions import active_session, session_fingerprint


def _changed():
    return JobFailure("approval_changed", "实际导入与审批依据不一致，未发布；请重新提议并核对原件。")


@sensitive_variables()
def _guard_publication(job, batch, head):
    # Called after a fenced write acquired SQLite's write transaction. Logout,
    # head movement and a competing decision cannot pass this check concurrently.
    approval = Approval.objects.select_related("request__thread").filter(import_job_id=job.pk).first()
    if approval is None or approval.status != "accepted" or approval.action != "import_staged":
        raise JobFailure("approval_unavailable", "没有有效的专用导入批准，未发布。")
    entry = approval.request
    if not (job.owner_id == batch.owner_id == approval.actor_id == entry.thread.owner_id):
        raise _changed()
    if approval.expires_at <= timezone.now():
        raise JobFailure("approval_expired", "导入完成前批准已过期，未发布；请重新提议。")
    if not (approval.base_revision == entry.base_revision == batch.base_revision == head.revision):
        raise JobFailure("catalog_changed", "目录修订已变化，未发布；请按当前快照重新确认。")
    if (not constant_time_compare(approval.session_digest, entry.session_digest)
            or not constant_time_compare(approval.session_digest, session_fingerprint(approval.import_session_id))
            or not active_session(approval.import_session_id, approval.actor_id)):
        raise JobFailure("approval_session_mismatch", "原批准的登录会话已失效，未发布。")
    if not constant_time_compare(approval.parameters_hash,
                                 _parameters_hash(approval.action, approval.parameters, head.revision)):
        raise _changed()
    _guard_inputs(approval, batch)


def _guard_inputs(approval, batch):
    try:
        ids, declarations, mappings, sessions = _import_inputs(approval.actor, approval.parameters)
    except (AgentProblem, KeyError) as exc:
        raise _changed() from exc
    digest = library.compute_request_digest(
        request_id=approval.pk, upload_ids=ids, declarations=declarations, mappings=mappings,
        reapply=False, expected_revision=approval.base_revision,
    )
    if (sessions[ids[0]].asset_id != approval.parameters.get("asset_sha256")
            or batch.rule_version != library.RULE_VERSION or batch.upload_ids != ids
            or batch.declarations != json.loads(library.canonical_json(declarations)) or batch.mappings != mappings
            or batch.input_digest != library.compute_input_digest(sessions=sessions, upload_ids=ids,
                                                                  declarations=declarations, mappings=mappings)
            or not ImportRequest.objects.filter(owner_id=approval.actor_id, request_id=approval.pk, batch=batch,
                                                request_digest=digest).exists()):
        raise _changed()


def run_approved_import(job, payload):
    """Use the ordinary parser/checkpoints, but never its unqualified publish path."""
    try:
        return library.run_import(job, payload, publication_guard=_guard_publication)
    except JobFailure as exc:
        approval = Approval.objects.select_related("request__thread").filter(import_job_id=job.pk, actor=job.owner).first()
        if approval and exc.code != "job_lease_lost":
            record_audit(approval.request, "management", "import_staged", exc.code, summary=exc.message,
                         sources={"base_revision": approval.base_revision})
        raise
