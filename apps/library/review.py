"""人工核对决议内核：accept 走发布事务登记理由/账号/证据，exclude 不改选值只审计。

口径不兼容（候选与当前选值定义/单位不同）必须先修订再采用；过期 revision
由 publish_catalog 的 CAS 抛出 StaleCatalog，整体回滚不发布。
"""
from django.db import transaction
from django.utils import timezone

from apps.library.catalog import (
    PreparedCatalog,
    PreparedChoice,
    PreparedPartition,
)
from apps.library.import_receipts import conflict_address, conflict_choice
from apps.library.models import CatalogHead, LibraryConflict, PanelChoice, PanelFact
from apps.library.publish import guard_head, publish_catalog


class ReviewProblem(Exception):
    """核对决议的校验/冲突失败，映射为 {code,message,fields} 包络响应。"""

    def __init__(self, code, message, status, fields=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.fields = fields or {}


def _candidate_entry(conflict, candidate_id):
    entry = next(
        (c for c in (conflict.candidates or []) if c.get("fact_id") == candidate_id), None,
    )
    if entry is None:
        raise ReviewProblem(
            "invalid_candidate", "candidate_id 不在该核对项的候选中。", 400,
            fields={"candidate_id": candidate_id},
        )
    return entry


def _record_resolution(conflict, actor, head, *, decision, entry, reason):
    now = timezone.now()
    conflict.resolution = [*conflict.resolution, {
        "decision": decision, "candidate_id": entry["fact_id"], "candidate": entry, "reason": reason,
        "snapshot_id": head.snapshot_id, "revision": head.revision, "at": now.isoformat(),
        "by": actor.get_username() if actor else None,
    }]
    if decision == "accept" or not conflict.candidates:
        conflict.status = "resolved"
        conflict.resolved_at = now
    conflict.resolved_by = actor
    conflict.save(update_fields=["status", "candidates", "resolution", "resolved_at", "resolved_by"])


def _resolve_prepared(conflict, candidate_fact, evidence_ids, parent, reason):
    """强制选值快照：改写该分片内目标键为候选事实，其余选值原样保留。"""
    partition_key, key_digest = conflict_address(conflict)
    panel = dict(parent.manifest.get("panel", {}))
    partition_id = panel.get(partition_key)
    existing = {}
    if partition_id is not None:
        existing = {
            choice.key_digest: choice for choice in PanelChoice.objects.filter(partition_id=partition_id)
        }
    existing[key_digest] = PreparedChoice(
        key_digest=key_digest, fact_id=candidate_fact.id, evidence_ids=tuple(evidence_ids),
    )
    panel[partition_key] = None
    return PreparedCatalog(
        parent_id=parent.id,
        partitions=(PreparedPartition(
            partition_key=partition_key, boundary_edition_id=conflict.boundary_edition_id,
            province_code=conflict.region_code[:2], year=conflict.year,
            choices=tuple(sorted(existing.values(), key=lambda item: item.key_digest)),
        ),),
        manifest={
            "format": parent.manifest.get("format", 1), "panel": panel,
            "boundaries": list(parent.manifest.get("boundaries", [])),
            "rasters": list(parent.manifest.get("rasters", [])),
            "accepted_inputs": dict(parent.manifest.get("accepted_inputs", {})),
        },
        conflicts=(), action="resolve", reason=reason, changed=True,
    )


@transaction.atomic
def apply_resolution(*, conflict, decision, candidate_id, expected_revision, reason, actor):
    """Fence head and reload the comparison before either a selection or an audit-only exclusion."""
    guard_head(expected_revision)
    conflict = LibraryConflict.objects.get(pk=conflict.pk)
    if conflict.status != "pending":
        raise ReviewProblem("conflict_resolved", "该核对项已核对。", 409, {"conflict_id": conflict.pk})
    head = CatalogHead.objects.select_related("snapshot").get(pk=1)
    current = conflict_choice(head.snapshot, conflict)
    if (conflict.boundary_edition_id not in head.snapshot.manifest.get("boundaries", [])
            or (current.fact_id if current is not None else None) != conflict.current_fact_id):
        raise ReviewProblem("conflict_basis_changed", "当前区划或选值已不是核对时的比较依据。", 409,
                            {"conflict_id": conflict.pk, "current_revision": head.revision})
    entry = _candidate_entry(conflict, candidate_id)
    if decision == "exclude":
        conflict.candidates = [c for c in conflict.candidates if c["fact_id"] != candidate_id]
        _record_resolution(conflict, actor, head, decision="exclude", entry=entry, reason=reason)
        return {"conflict_id": conflict.pk, "status": conflict.status,
                "remaining_candidates": [c["fact_id"] for c in conflict.candidates]}
    candidate = PanelFact.objects.filter(pk=candidate_id).first()
    if candidate is None or not entry.get("evidence_ids"):
        raise ReviewProblem("invalid_candidate", "候选事实或原件证据不可用。", 400, {"candidate_id": candidate_id})
    if candidate.key_digest != conflict_address(conflict)[1] or candidate.unit != conflict.unit:
        raise ReviewProblem("incompatible_definition", "候选口径不兼容，需先修订口径。", 409,
                            {"conflict_id": conflict.pk, "candidate_id": candidate_id})
    reason = reason or f"核对采用候选 #{candidate_id}"
    prepared = _resolve_prepared(conflict, candidate, entry["evidence_ids"], head.snapshot, reason)
    result = publish_catalog(prepared, expected_revision=expected_revision, actor=actor)
    _record_resolution(conflict, actor, head, decision="accept", entry=entry, reason=reason)
    return {"conflict_id": conflict.pk, "status": "resolved",
            "revision": result.revision, "snapshot_id": result.snapshot_id}
