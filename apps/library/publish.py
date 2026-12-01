"""发布事务：把 prepare 好的目录内容挂到 head CAS 之后。

不可变内容在进入事务前已计算并校验；事务内第一次写 head 是 update_head，
随后 HeadEvent 与冲突记录一起提交；StaleCatalog 时整体回滚，不发布任何内容。

孤儿事实不变式：PanelFact 行在 prepare 阶段按 (key_digest, value_text) 幂等登记，
它们是无引用即惰性的内容——过期发布回滚后可能留下尚未被任何快照引用的行，
重算发布会复用同一行；只有被快照清单引用的内容才算「已发布」。
"""
import json
from dataclasses import dataclass

from django.db import transaction
from django.db.models import F

from apps.library.catalog import HEAD_ACTIONS, PreparedCatalog
from apps.library.models import (
    CatalogHead,
    CatalogSnapshot,
    HeadEvent,
    LibraryConflict,
    PanelChoice,
    PanelPartition,
)


class StaleCatalog(Exception):
    pass


def guard_head(expected_revision: int) -> None:
    """Fence an audit-only mutation without changing the selected snapshot or its revision."""
    if CatalogHead.objects.filter(pk=1, revision=expected_revision).update(revision=F("revision")) != 1:
        raise StaleCatalog("catalog has changed")


def update_head(*, expected_revision: int, target_id: int) -> int:
    count = CatalogHead.objects.filter(pk=1, revision=expected_revision).update(
        snapshot_id=target_id,
        revision=F("revision") + 1,
    )
    if count != 1:
        raise StaleCatalog("catalog has changed")
    return expected_revision + 1


@dataclass(frozen=True)
class PublishResult:
    revision: int
    snapshot_id: int | None
    conflicts: int


def _validate_prepared(prepared: PreparedCatalog) -> None:
    """结构性校验手工构造的 PreparedCatalog。

    清单中值为 None 的面板键必须与待建分片键一一对应（无重复），
    否则 resolve/activate/rollback 的强制路径可能静默丢掉既有证据历史。
    """
    partition_keys = [partition.partition_key for partition in prepared.partitions]
    if len(partition_keys) != len(set(partition_keys)):
        raise ValueError("duplicate partition_key in prepared partitions")
    pending = {
        key for key, value in prepared.manifest.get("panel", {}).items() if value is None
    }
    if pending != set(partition_keys):
        raise ValueError(
            "manifest None-valued panel keys must match prepared partition keys exactly",
        )


def _record_conflicts(conflicts) -> int:
    for conflict in conflicts:
        LibraryConflict.objects.create(
            region_code=conflict.region_code,
            boundary_edition_id=conflict.boundary_edition_id,
            year=conflict.year,
            indicator_key=conflict.indicator_key,
            definition_digest=conflict.definition_digest,
            unit=conflict.unit,
            current_fact_id=conflict.current_fact_id,
            candidates=[{"fact_id": fact_id, "evidence_ids": list(evidence_ids)}
                        for fact_id, evidence_ids in conflict.candidates],
        )
    return len(conflicts)


@transaction.atomic
def publish_catalog(prepared: PreparedCatalog, *, expected_revision: int, actor=None) -> PublishResult:
    """在一个原子块内发布（或仅审计）。

    没有实际内容变化时只登记冲突（审计），不写 head、不建快照；
    有变化时先建不可变分片/快照，再以 update_head 作为事务内第一次 head 写。
    """
    if prepared.action not in HEAD_ACTIONS:
        raise ValueError(f"unknown catalog action: {prepared.action!r}")
    _validate_prepared(prepared)
    if not CatalogHead.objects.filter(pk=1, revision=expected_revision).exists():
        raise StaleCatalog("catalog has changed")
    if not prepared.changed:
        return PublishResult(
            revision=expected_revision, snapshot_id=None,
            conflicts=_record_conflicts(prepared.conflicts),
        )
    partition_rows = {}
    for partition in prepared.partitions:
        row = PanelPartition.objects.create(
            partition_key=partition.partition_key,
            boundary_edition_id=partition.boundary_edition_id,
            province_code=partition.province_code,
            year=partition.year,
        )
        for choice in partition.choices:
            PanelChoice.objects.create(
                partition=row, key_digest=choice.key_digest,
                fact_id=choice.fact_id, evidence_ids=list(choice.evidence_ids),
            )
        partition_rows[partition.partition_key] = row
    manifest = json.loads(json.dumps(prepared.manifest))
    for partition_key, row in partition_rows.items():
        manifest["panel"][partition_key] = row.id
    snapshot = CatalogSnapshot.objects.create(
        parent_id=prepared.parent_id, actor=actor, manifest=manifest,
    )
    revision = update_head(expected_revision=expected_revision, target_id=snapshot.id)
    HeadEvent.objects.create(
        before_snapshot_id=prepared.parent_id,
        after_snapshot=snapshot,
        revision=revision,
        action=prepared.action,
        reason=prepared.reason,
        actor=actor,
    )
    return PublishResult(
        revision=revision, snapshot_id=snapshot.id,
        conflicts=_record_conflicts(prepared.conflicts),
    )
