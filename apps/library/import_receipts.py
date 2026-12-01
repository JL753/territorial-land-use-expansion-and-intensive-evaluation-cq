"""Admission accounting and conflict receipts tied to the selected comparison basis."""
from collections import defaultdict
from dataclasses import dataclass

from django.utils import timezone

from apps.library.catalog import panel_key_digest, partition_key_for
from apps.library.facts import canonical_number
from apps.library.models import LibraryConflict, PanelChoice, PanelFact


@dataclass(frozen=True)
class PanelReceipt:
    refs: list[dict]
    additions: int
    source_merges: int
    duplicates: int


def observation_partition(item):
    return partition_key_for(boundary_edition_id=item.boundary_edition_id,
                             province_code=item.region_code[:2], year=item.year)


def conflict_address(conflict):
    return observation_partition(conflict), panel_key_digest(
        region_code=conflict.region_code, boundary_edition_id=conflict.boundary_edition_id,
        year=conflict.year, indicator_key=conflict.indicator_key, definition_digest=conflict.definition_digest,
    )


def conflict_choice(snapshot, conflict):
    partition, key = conflict_address(conflict)
    partition_id = snapshot.manifest.get("panel", {}).get(partition)
    if partition_id is None:
        return None
    return PanelChoice.objects.filter(partition_id=partition_id, key_digest=key).select_related("fact").first()


def blocked_choice_keys(observations):
    if not observations:
        return set()
    query = LibraryConflict.objects.filter(status="pending", current_fact_id=None,
                                           boundary_edition_id__in={row.boundary_edition_id for row in observations},
                                           year__in={row.year for row in observations})
    observed = {row.key_digest() for row in observations}
    return {key for conflict in query.iterator() if (key := conflict_address(conflict)[1]) in observed}


def panel_receipt(parent, observations, prepared):
    incoming = defaultdict(set)
    for row in observations:
        address = (observation_partition(row), row.key_digest(), canonical_number(row.value_text))
        incoming[address].update(row.evidence_ids)
    addresses = {(partition, key) for partition, key, _ in incoming}
    panel = parent.manifest.get("panel", {})
    by_id = {panel[key]: key for key, _ in addresses if key in panel}
    old = {(by_id[c.partition_id], c.key_digest): c for c in PanelChoice.objects.filter(
        partition_id__in=by_id, key_digest__in={key for _, key in addresses},
    )}
    selected = dict(old)
    for partition in prepared.partitions:
        selected.update({(partition.partition_key, c.key_digest): c for c in partition.choices
                         if (partition.partition_key, c.key_digest) in addresses})
    facts = PanelFact.objects.in_bulk({choice.fact_id for choice in selected.values()})
    refs, additions, sources, duplicates = [], 0, 0, 0
    for (partition, key), choice in sorted(selected.items()):
        evidence = incoming.get((partition, key, facts[choice.fact_id].value_text))
        if evidence is None or not evidence <= set(choice.evidence_ids):
            continue
        refs.append({"partition_key": partition, "key_digest": key, "fact_id": choice.fact_id, "evidence_ids": sorted(evidence)})
        prior = old.get((partition, key))
        additions += prior is None
        sources += prior is not None and bool(evidence - set(prior.evidence_ids))
        duplicates += prior is not None and evidence <= set(prior.evidence_ids)
    return PanelReceipt(refs, additions, sources, duplicates)


def _merge_sources(entries):
    grouped = defaultdict(set)
    for entry in entries:
        grouped[entry["fact_id"]].update(entry["evidence_ids"])
    return [{"fact_id": pk, "evidence_ids": sorted(ids)} for pk, ids in sorted(grouped.items())]


def record_conflict_receipts(conflicts):
    """Caller holds the publication transaction; retain all alternatives and original evidence."""
    receipts = []
    for conflict in conflicts:
        identity = {key: getattr(conflict, key) for key in
                    ("region_code", "boundary_edition_id", "year", "indicator_key", "definition_digest", "unit")}
        entries = [{"fact_id": fact_id, "evidence_ids": list(ids)} for fact_id, ids in conflict.candidates]
        rows = list(LibraryConflict.objects.filter(status="pending", **identity).order_by("pk"))
        previous = next((row for row in rows if row.current_fact_id == conflict.current_fact_id), None)
        if previous is not None:
            previous.candidates = _merge_sources([*previous.candidates, *entries])
            previous.save(update_fields=["candidates"])
        else:
            previous = LibraryConflict.objects.create(**identity, current_fact_id=conflict.current_fact_id, candidates=entries)
        for old in rows:
            if old.pk != previous.pk:
                old.status = "resolved"
                old.resolved_at = timezone.now()
                old.resolution = [*old.resolution, {"decision": "superseded", "at": timezone.now().isoformat(),
                                                    "reason": "比较依据变化", "replacement_id": previous.pk}]
                old.save(update_fields=["status", "resolved_at", "resolution"])
        part, key = conflict_address(conflict)
        receipts.append({"conflict_id": previous.pk, "partition_key": part, "key_digest": key,
                         "current_fact_id": conflict.current_fact_id, "candidate_refs": entries})
    return receipts


def conflict_receipt_applies(receipt):
    conflict = LibraryConflict.objects.filter(pk=receipt.get("conflict_id")).first()
    if conflict is None or conflict.current_fact_id != receipt.get("current_fact_id"):
        return False
    if any(item.get("decision") == "superseded" for item in conflict.resolution):
        return False
    retained = [*conflict.candidates, *(item["candidate"] for item in conflict.resolution if "candidate" in item)]
    saved = {entry["fact_id"]: set(entry["evidence_ids"]) for entry in _merge_sources(retained)}
    return all(set(entry["evidence_ids"]) <= saved.get(entry["fact_id"], set()) for entry in receipt["candidate_refs"])
