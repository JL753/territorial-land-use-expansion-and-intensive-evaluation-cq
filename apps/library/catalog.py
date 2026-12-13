"""确定性目录归并内核：由父快照与输入观测计算下一快照的内容。

只做计算与不可变事实行的登记（PanelFact 按 (key_digest, value_text) 幂等去重），
不写 head、不建快照、不改旧 Choice；发布事务在 publish.py。
"""
import hashlib
import json
from dataclasses import dataclass
from typing import Iterable, Sequence

from apps.library.facts import MergeDecision, canonical_number, merge_values
from apps.library.models import CatalogSnapshot, PanelChoice, PanelFact

MANIFEST_FORMAT = 1
HEAD_ACTIONS = frozenset({"publish", "resolve", "activate", "rollback"})


@dataclass(frozen=True)
class Observation:
    """一条待并入的面板观测：身份 + 规范前的值 + 证据行 ID。"""

    region_code: str
    boundary_edition_id: int
    year: int
    indicator_key: str
    definition_digest: str
    unit: str
    value_text: str | None
    evidence_ids: tuple[int, ...] = ()
    definition: dict | None = None

    def key_digest(self) -> str:
        return panel_key_digest(
            region_code=self.region_code,
            boundary_edition_id=self.boundary_edition_id,
            year=self.year,
            indicator_key=self.indicator_key,
            definition_digest=self.definition_digest,
        )


@dataclass(frozen=True)
class PreparedChoice:
    key_digest: str
    fact_id: int
    evidence_ids: tuple[int, ...]


@dataclass(frozen=True)
class PreparedPartition:
    partition_key: str
    boundary_edition_id: int
    province_code: str
    year: int
    choices: tuple[PreparedChoice, ...]


@dataclass(frozen=True)
class PreparedConflict:
    region_code: str
    boundary_edition_id: int
    year: int
    indicator_key: str
    definition_digest: str
    unit: str
    current_fact_id: int | None
    candidates: tuple[tuple[int, tuple[int, ...]], ...]  # (fact_id, evidence_ids)


@dataclass(frozen=True)
class PreparedCatalog:
    parent_id: int | None
    partitions: tuple[PreparedPartition, ...]
    manifest: dict
    conflicts: tuple[PreparedConflict, ...]
    action: str
    reason: str
    changed: bool


def panel_key_digest(*, region_code, boundary_edition_id, year, indicator_key, definition_digest) -> str:
    """事实身份摘要：规范排序 JSON，不含来源与数值。"""
    if not isinstance(year, int):
        raise ValueError(f"year must be an int, got {year!r}")
    identity = {
        "region_code": region_code,
        "boundary_edition_id": boundary_edition_id,
        "year": year,
        "indicator_key": indicator_key,
        "definition_digest": definition_digest,
    }
    payload = json.dumps(identity, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def partition_key_for(*, boundary_edition_id, province_code, year) -> str:
    return f"{boundary_edition_id}:{province_code}:{year}"


def ensure_fact(*, region_code, boundary_edition_id, year, indicator_key, definition_digest,
                unit, value_text, definition=None) -> PanelFact:
    """登记（或复用）不可变事实行；value_text 必须是规范值。"""
    key_digest = panel_key_digest(
        region_code=region_code, boundary_edition_id=boundary_edition_id, year=year,
        indicator_key=indicator_key, definition_digest=definition_digest,
    )
    return PanelFact.objects.get_or_create(
        key_digest=key_digest,
        value_text=value_text,
        defaults=dict(
            region_code=region_code, boundary_edition_id=boundary_edition_id, year=year,
            indicator_key=indicator_key, definition_digest=definition_digest, unit=unit, definition=definition or {},
        ),
    )[0]


def prepare_catalog(*, parent, observations: Iterable[Observation] = (),
                    boundaries: Sequence[int] | None = None,
                    rasters: Sequence[int] | None = None,
                    terrains: Sequence[int] | None = None,
                    accepted_inputs: dict | None = None,
                    action: str = "publish", reason: str = "",
                    blocked_keys: frozenset[str] = frozenset()) -> PreparedCatalog:
    """由父清单与观测计算下一快照：copy-on-write 分片、冲突与清单。"""
    if action not in HEAD_ACTIONS:
        raise ValueError(f"unknown catalog action: {action!r}")
    base_boundaries = sorted(set(parent.manifest.get("boundaries", [])))
    base_rasters = sorted(set(parent.manifest.get("rasters", [])))
    base_terrains = sorted(set(parent.manifest.get("terrain", [])))
    base_inputs = dict(parent.manifest.get("accepted_inputs", {}))
    new_boundaries = base_boundaries if boundaries is None else sorted(set(boundaries))
    new_rasters = base_rasters if rasters is None else sorted(set(rasters))
    new_terrains = base_terrains if terrains is None else sorted(set(terrains))
    new_inputs = base_inputs if accepted_inputs is None else dict(accepted_inputs)
    changed = (new_boundaries != base_boundaries or new_rasters != base_rasters
               or new_terrains != base_terrains or new_inputs != base_inputs)

    grouped = _group_observations(observations)
    prepared_partitions = []
    conflicts = []
    panel = dict(parent.manifest.get("panel", {}))
    for partition_key in sorted(grouped):
        key_groups = grouped[partition_key]
        existing = _existing_choices(panel.get(partition_key))
        rewritten, partition_conflicts, touched = _merge_key_groups(key_groups, existing, blocked_keys)
        conflicts.extend(partition_conflicts)
        if not touched:
            continue
        first_observation = next(iter(next(iter(key_groups.values()))))
        full = {
            choice.key_digest: PreparedChoice(
                key_digest=choice.key_digest, fact_id=choice.fact_id,
                evidence_ids=tuple(choice.evidence_ids),
            )
            for choice in existing.values()
        }
        full.update(rewritten)
        prepared_partitions.append(PreparedPartition(
            partition_key=partition_key,
            boundary_edition_id=first_observation.boundary_edition_id,
            province_code=first_observation.region_code[:2],
            year=first_observation.year,
            choices=tuple(sorted(full.values(), key=lambda item: item.key_digest)),
        ))
        panel[partition_key] = None  # 新分片行的 ID 由发布事务填充
        changed = True

    manifest = {"format": MANIFEST_FORMAT, "panel": panel, "boundaries": new_boundaries,
                "rasters": new_rasters, "accepted_inputs": new_inputs}
    if new_terrains or "terrain" in parent.manifest:
        manifest["terrain"] = new_terrains

    return PreparedCatalog(
        parent_id=parent.id,
        partitions=tuple(prepared_partitions),
        manifest=manifest,
        conflicts=tuple(conflicts),
        action=action,
        reason=reason,
        changed=changed,
    )


def _group_observations(observations):
    """按分片键与事实键分组；缺测观测不参与归并。"""
    grouped: dict[str, dict[str, list[Observation]]] = {}
    for observation in observations:
        if observation.value_text is None:
            continue
        if not isinstance(observation.region_code, str) or len(observation.region_code) != 6:
            raise ValueError(
                f"region_code must be a 6-character string, got {observation.region_code!r}",
            )
        partition_key = partition_key_for(
            boundary_edition_id=observation.boundary_edition_id,
            province_code=observation.region_code[:2],
            year=observation.year,
        )
        grouped.setdefault(partition_key, {}).setdefault(observation.key_digest(), []).append(observation)
    return grouped


def _existing_choices(partition_id):
    if partition_id is None:
        return {}
    choices = PanelChoice.objects.filter(partition_id=partition_id).select_related("fact")
    return {choice.key_digest: choice for choice in choices}


def _merge_key_groups(key_groups, existing, blocked_keys):
    """对同一分片内的每个事实键做确定性归并，返回改写项、冲突与是否有变化。"""
    rewritten: dict[str, PreparedChoice] = {}
    conflicts = []
    touched = False
    for key_digest in sorted(key_groups):
        observations = key_groups[key_digest]
        identity = observations[0]
        units = {observation.unit for observation in observations}
        if len(units) > 1:
            raise ValueError(
                f"unit mismatch for fact key {key_digest}: {sorted(units)}",
            )
        incoming: dict[str, set[int]] = {}
        for observation in observations:
            incoming.setdefault(canonical_number(observation.value_text), set()).update(
                observation.evidence_ids,
            )
        incoming_facts = {
            value: (ensure_fact(
                region_code=identity.region_code,
                boundary_edition_id=identity.boundary_edition_id,
                year=identity.year,
                indicator_key=identity.indicator_key,
                definition_digest=identity.definition_digest,
                unit=identity.unit, definition=identity.definition,
                value_text=value,
            ), tuple(sorted(evidence)))
            for value, evidence in sorted(incoming.items())
        }
        choice = existing.get(key_digest)
        current_value = choice.fact.value_text if choice is not None else None
        decision = merge_values(current_value, incoming_facts.keys())
        if decision.action == "append" and key_digest in blocked_keys:
            decision = MergeDecision("conflict", None)
        if decision.action == "same":
            merged = _union_evidence(choice, incoming_facts[decision.selected][1])
            if merged != tuple(sorted(choice.evidence_ids)):
                rewritten[key_digest] = PreparedChoice(
                    key_digest=key_digest, fact_id=choice.fact_id, evidence_ids=merged,
                )
                touched = True
        elif decision.action == "append":
            fact, evidence = incoming_facts[decision.selected]
            rewritten[key_digest] = PreparedChoice(
                key_digest=key_digest, fact_id=fact.id, evidence_ids=evidence,
            )
            touched = True
        elif decision.action == "conflict":
            if decision.selected is not None and choice is not None \
                    and decision.selected in incoming_facts:
                merged = _union_evidence(choice, incoming_facts[decision.selected][1])
                if merged != tuple(sorted(choice.evidence_ids)):
                    rewritten[key_digest] = PreparedChoice(
                        key_digest=key_digest, fact_id=choice.fact_id, evidence_ids=merged,
                    )
                    touched = True
            candidates = tuple(
                (fact.id, evidence)
                for value, (fact, evidence) in incoming_facts.items()
                if decision.selected is None or value != decision.selected
            )
            if candidates:
                conflicts.append(PreparedConflict(
                    region_code=identity.region_code,
                    boundary_edition_id=identity.boundary_edition_id,
                    year=identity.year,
                    indicator_key=identity.indicator_key,
                    definition_digest=identity.definition_digest,
                    unit=identity.unit,
                    current_fact_id=choice.fact_id if choice is not None else None,
                    candidates=candidates,
                ))
        # "missing"：缺测不覆盖任何现有值，也不产生任何变化
    return rewritten, conflicts, touched


def _union_evidence(choice, incoming_evidence):
    return tuple(sorted(set(choice.evidence_ids) | set(incoming_evidence)))
