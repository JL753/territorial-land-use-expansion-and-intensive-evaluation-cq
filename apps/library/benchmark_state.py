"""D3 基准状态层：目录/批次解析结果的只读视图、真值匹配与组级错误计数。

全部为数据库读取与纯函数，不写库、不联网；阶段快照由 until_batch 截止参数实现。
"""
from collections import defaultdict
import hashlib
from pathlib import Path

from apps.library.archive import ArchiveStore
from apps.library.benchmark import ItemOutcome
from apps.library.benchmark_fixtures import FACT_GROUPS, FileTruth
from apps.library.models import (
    BoundaryEdition,
    CatalogHead,
    Evidence,
    ImportBatch,
    LibraryConflict,
    PanelChoice,
    PanelFact,
)

BOUNDARY_LABEL = "基准合成县界"


def _edition_id(vintage):
    return BoundaryEdition.objects.filter(label=BOUNDARY_LABEL, vintage=vintage).values_list(
        "pk", flat=True).first()


def _state(until_batch=None):
    """目录与批次解析结果的只读视图（可截止到某批次，作阶段快照），供真值对照。"""
    head = CatalogHead.objects.select_related("snapshot").get(pk=1)
    evidence_index = {}
    for row in Evidence.objects.select_related("asset").values("pk", "asset__sha256", "location"):
        location = row["location"] or {}
        evidence_index[(row["asset__sha256"], location.get("sheet"),
                        location.get("row"), location.get("column"))] = row["pk"]
    observations = {}
    batches = ImportBatch.objects.filter(status="succeeded")
    if until_batch is not None:
        batches = batches.filter(pk__lte=until_batch)
    for batch in batches:
        parsed = batch.parsed or {}
        for info in (parsed.get("panels") or {}).values():
            for obs in info.get("observations") or []:
                for evidence_id in obs["evidence_ids"]:
                    observations[evidence_id] = obs
    selections = defaultdict(list)
    for partition_id in (head.snapshot.manifest.get("panel") or {}).values():
        for choice in PanelChoice.objects.filter(partition_id=partition_id).select_related("fact"):
            selections[(choice.fact.boundary_edition_id, choice.fact.region_code,
                        choice.fact.year, choice.fact.indicator_key)].append(
                {"value": choice.fact.value_text, "evidence_ids": choice.evidence_ids})
    conflict_values = defaultdict(set)
    for row in LibraryConflict.objects.filter(status="pending"):
        for candidate in row.candidates:
            fact = PanelFact.objects.filter(pk=candidate["fact_id"]).first()
            if fact is not None:
                conflict_values[(row.boundary_edition_id, row.region_code,
                                 row.year, row.indicator_key)].add(fact.value_text)
    return head, evidence_index, observations, selections, conflict_values


def _pending_index(batches):
    by_column, by_row = defaultdict(list), defaultdict(list)
    for batch in batches:
        uid_to_key = {uid: key for key, uid in batch["upload_ids"].items()}
        for entry in (batch["issue_refs"].get("pending") or []):
            key = uid_to_key.get(str(entry.get("upload_id")))
            item = {"key": key, "code": entry.get("code"), "sheet": entry.get("sheet"),
                    "row": entry.get("row"), "column": entry.get("column")}
            if item["column"] is not None:
                by_column[(item["sheet"], item["column"])].append(item)
            if item["row"] is not None:
                by_row[(item["sheet"], item["row"])].append(item)
    return by_column, by_row


def _identity_of(item, edition_ids):
    return (edition_ids[item.vintage], item.region_code, item.year, item.indicator)


def _match_item(item, state, manifest, edition_ids, pending_by_column, pending_by_row):
    """对照一条真值输入：识别维度答案、最终处置与选值。"""
    _, evidence_index, observations, selections, conflict_values = state
    sha = manifest["files"][item.file]["sha256"]
    evidence_id = evidence_index.get((sha, item.sheet, item.row, item.column))
    obs = observations.get(evidence_id) if evidence_id else None
    identity = _identity_of(item, edition_ids)
    selected = selections.get(identity, [])
    pending_entries = [*pending_by_column.get((item.sheet, item.column), ()),
                       *pending_by_row.get((item.sheet, item.row), ())]
    codes = tuple(sorted({entry["code"] for entry in pending_entries
                          if entry["key"] == item.file}))
    if obs is not None:
        field, unit, region = obs["indicator_key"], obs["unit"], obs["region_code"]
        own = [entry for entry in selected
               if evidence_id in entry["evidence_ids"] and entry["value"] == item.canonical_value]
        if item.disposition == "conflict":
            flagged = item.canonical_value in conflict_values.get(identity, set())
            chosen = any(entry["value"] == item.canonical_value for entry in selected)
            if flagged and not chosen:
                return ItemOutcome(item.item_id, field, unit, region, "conflict_pending",
                                   evidence_id=evidence_id)
            if chosen:
                return ItemOutcome(item.item_id, field, unit, region, "selected",
                                   item.canonical_value, evidence_id=evidence_id)  # 静默选定→违规
            return ItemOutcome(item.item_id, field, unit, region, "absent",
                               evidence_id=evidence_id)
        if own:
            sources = len(own[0]["evidence_ids"])
            disposition = "merged" if item.disposition == "merge" and sources >= 2 else "selected"
            return ItemOutcome(item.item_id, field, unit, region, disposition,
                               item.canonical_value, evidence_id=evidence_id)
        if any(entry["value"] == item.canonical_value for entry in selected):
            return ItemOutcome(item.item_id, field, unit, region, "selected",
                               item.canonical_value, codes=codes, evidence_id=evidence_id)
        return ItemOutcome(item.item_id, field, unit, region, "absent", codes=codes,
                           evidence_id=evidence_id)
    if codes:
        return ItemOutcome(item.item_id, None, None, None, "pending", codes=codes)
    if item.disposition == "skip":
        return ItemOutcome(item.item_id, None, None, None, "skipped")
    return ItemOutcome(item.item_id, None, None, None, "absent")


def _fact_counts(state, items, outcomes, edition_ids, phase_evidence_delta,
                 unfounded_scope_items=None):
    """组级错误计数：错误覆盖/错误合并/重复计数/无依据发布/静默选定，逐一还原到组。

    unfounded（无依据发布）按全部阶段的真值身份作全局检查：阶段末目录中被选中的
    事实必须能对应某条 publish/merge/conflict 真值输入，或属于已知的待核对组。
    """
    _, _, _, selections, _ = state
    by_id = {outcome.item_id: outcome for outcome in outcomes}
    selected_entry = {}
    for identity, entries in selections.items():
        for entry in entries:
            selected_entry[identity] = entry
    evidence_owners = defaultdict(set)
    for identity, entries in selections.items():
        for entry in entries:
            for evidence_id in entry["evidence_ids"]:
                evidence_owners[evidence_id].add(identity)
    groups = {(item.fact_group, _identity_of(item, edition_ids)) for item in items}
    wrong_overrides = wrong_merges = duplicates = unfounded = silent = 0
    for group, identity in groups:
        expected = FACT_GROUPS.get(group, {}).get("selected")
        entry = selected_entry.get(identity)
        if expected is None:
            unfounded += entry is not None
            continue
        if entry is None:
            continue
        if entry["value"] != expected:
            wrong_overrides += 1
        expected_sources = sum(1 for item in items if item.fact_group == group
                               and item.disposition in ("publish", "merge", "conflict"))
        duplicates += max(0, len(entry["evidence_ids"]) - expected_sources)
    scope = unfounded_scope_items if unfounded_scope_items is not None else items
    expected_identities = {_identity_of(item, edition_ids) for item in scope
                           if item.disposition in ("publish", "merge", "conflict")}
    known = {_identity_of(item, edition_ids) for item in scope}
    for identity in selections:
        if identity not in expected_identities and identity not in known:
            unfounded += 1
    merge_decisions = 0
    for item in items:
        if item.disposition != "merge":
            continue
        outcome = by_id.get(item.item_id)
        if outcome is not None and outcome.disposition == "merged":
            merge_decisions += 1
            continue
        owners = evidence_owners.get(outcome.evidence_id, set()) if outcome is not None else set()
        if owners - {_identity_of(item, edition_ids)}:
            merge_decisions += 1
            wrong_merges += 1
        if item.disposition == "conflict" and outcome is not None \
                and outcome.disposition == "selected":
            silent += 1
    return {
        "wrong_overrides": wrong_overrides, "wrong_merges": wrong_merges,
        "duplicates": duplicates, "unfounded": unfounded,
        "silent_selections": silent, "merge_decisions": merge_decisions,
        "added_facts": 0, "new_evidence": phase_evidence_delta,
        "selected_total": sum(len(entries) for entries in selections.values()),
    }


def _facts_view(snapshot):
    rows = []
    for partition_id in (snapshot.manifest.get("panel") or {}).values():
        for choice in PanelChoice.objects.filter(partition_id=partition_id).select_related(
            "fact", "fact__boundary_edition",
        ):
            rows.append((choice.fact.boundary_edition.vintage, choice.fact.region_code,
                         choice.fact.year, choice.fact.indicator_key,
                         choice.fact.value_text, tuple(sorted(choice.evidence_ids))))
    return sorted(rows)


def _restrict(facts, identities):
    return [row for row in facts if (row[0], row[1], row[2], row[3]) in identities]


def _locatable_count(items, manifest, library_root, state, phase):
    """证据可定位率分子：原件可取回（字节与摘要一致）且能定位到真值表指定位置。"""
    _, evidence_index, _, _, _ = state
    store = ArchiveStore(library_root)
    blob_ok = {}

    def blob_valid(sha):
        if sha not in blob_ok:
            path = store.path_for(sha)
            blob_ok[sha] = path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha
        return blob_ok[sha]

    found = 0
    for item in items:
        if item.disposition not in ("publish", "merge", "conflict"):
            continue
        sha = manifest["files"][item.file]["sha256"]
        evidence_id = evidence_index.get((sha, item.sheet, item.row, item.column))
        if evidence_id is not None and blob_valid(sha):
            found += 1
    for raw in manifest["truth"]["files"]:
        item = FileTruth(**raw)
        if item.phase != phase or not item.retain:
            continue
        if blob_valid(manifest["files"][item.key]["sha256"]):
            found += 1
    return found
