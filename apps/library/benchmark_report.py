"""D3 基准报告层：分阶段指标汇总、历史复算一致性检查与资源计时。

只组装已采集的事实；未采集项显式 null 并注明。不写库（benchmark.json 由臂写入）。
"""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import importlib.metadata
import os
import platform
import sys
from pathlib import Path

from django import get_version
from django.conf import settings

from apps.library import import_pipeline
from apps.library.benchmark import compute_phase_metrics, report_section, section_digest
from apps.library.benchmark_fixtures import PanelTruth, fixture_input_digest
from apps.library.benchmark_state import (
    _edition_id,
    _fact_counts,
    _facts_view,
    _match_item,
    _pending_index,
    _restrict,
    _state,
)
from apps.library.models import CatalogHead

DEFAULT_TOLERANCE = {"policy": "exact",
                     "note": "规范值按字符串精确比较；计数精确比较；编号与时间戳不参与科学数值比较"}


def _with_flagged_total(metrics, flagged_total):
    """阶段冲突指标按本阶段真冲突组计漏报/误报；flagged_total 为该阶段末的累计提示组数。"""
    metrics = dict(metrics)
    conflicts = dict(metrics["conflicts"])
    conflicts["flagged_total"] = flagged_total
    metrics["conflicts"] = conflicts
    return metrics


def _history_checks(baseline_record, baseline_batches):
    """历史复算一致性：追加后以原快照重放基准段，并限定当前快照重放基准段。

    值层面必须完全相同（旧成果不被悄悄改掉）；来源层面允许只追加不删减
    （等值新来源是本设计的预期行为，不属于历史失真）。
    """
    snapshot = baseline_record["snapshot"]
    recorded = baseline_record["section"]
    from_old = _facts_view(snapshot)
    current = CatalogHead.objects.select_related("snapshot").get(pk=1).snapshot
    current_facts = _facts_view(current)
    identities = {(row[0], row[1], row[2], row[3]) for row in from_old}
    current_restricted = _restrict(current_facts, identities)
    rebuilt = report_section(arm=recorded["arm"], phase="baseline", metrics={},
                             facts=from_old, revision=baseline_record["revision"])
    values_unchanged = ([row[:5] for row in current_restricted]
                        == [row[:5] for row in from_old])
    sources_extended_only = all(
        set(old_row[5]) <= set(new_row[5])
        for old_row, new_row in zip(from_old, current_restricted)
    ) and len(current_restricted) == len(from_old)
    return {
        "baseline_section_digest": section_digest(recorded),
        "reproduced_from_old_snapshot": section_digest(rebuilt) == section_digest(recorded),
        "reproduced_from_current_restricted": values_unchanged and sources_extended_only,
        "max_abs_error": _max_abs_error(from_old, current_restricted),
        "tolerance": DEFAULT_TOLERANCE,
        "old_snapshot_composition_unchanged": _composition_unchanged(
            snapshot.manifest, current.manifest),
        "baseline_batch_count": len(baseline_batches),
    }


def _max_abs_error(left, right):
    if len(left) != len(right):
        return float("inf")
    maximum = Decimal("0")
    for (_, _, _, _, value_a, _), (_, _, _, _, value_b, _) in zip(left, right):
        try:
            maximum = max(maximum, abs(Decimal(value_a) - Decimal(value_b)))
        except InvalidOperation:
            if value_a != value_b:
                return float("inf")
    return float(maximum)


def _composition_unchanged(old_manifest, current_manifest):
    return (
        set(old_manifest.get("boundaries", [])) <= set(current_manifest.get("boundaries", []))
        and set(old_manifest.get("rasters", [])) <= set(current_manifest.get("rasters", []))
        and set(old_manifest.get("panel", {})) <= set(current_manifest.get("panel", {}))
    )


def _dir_bytes(path):
    return sum(file.stat().st_size for file in Path(path).rglob("*") if file.is_file())


def _resources(library_root, db_path, fixtures_dir, elapsed):
    try:
        import resource
        peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        peak_note = ("本臂进程峰值工作集（ru_maxrss；Unix 上为 KB 或字节，视平台而定）；"
                     "只测量本进程，未含其他进程")
    except ImportError:  # Windows 无 resource 模块：如实记未采集
        peak_rss = None
        peak_note = "未采集：本平台（Windows）无 resource 模块，峰值内存未采样"
    return {
        "platform": platform.platform(), "machine": platform.machine(),
        "cpu_count": os.cpu_count(), "python": sys.version.split()[0],
        "django": get_version(),
        "libraries": {name: importlib.metadata.version(name)
                      for name in ("rasterio", "numpy", "openpyxl", "shapely", "pyproj")},
        "elapsed_seconds": elapsed,
        "peak_rss": peak_rss,
        "peak_rss_note": peak_note,
        "cold_start": True, "workers": 1,
        "parse_window": "每个上传一个解析窗口；栅格整幅扫描（无分块）",
        "window_size": None,
        "db_bytes": db_path.stat().st_size,
        "library_blob_bytes": _dir_bytes(library_root / "blobs"),
        "library_upload_bytes": _dir_bytes(library_root / "uploads"),
        "fixture_bytes": _dir_bytes(fixtures_dir),
        "counties": 4, "years": [2015, 2020, 2021, 2022],
        "raster": {"width": 17, "height": 5, "cell_m": 30, "crs": "EPSG:6933"},
        "human_time_seconds": {
            "first_config": None, "subsequent_append": None,
            "note": "未采集：自动化脚本运行无人工操作员；脚本耗时不计入人工时间",
        },
        "machine_wait_seconds": {"value": None, "note": "未采集：进程内 worker 同步处理，无排队等待"},
    }


def build_benchmark_json(*, arm, ai, commit, manifest, fixtures_dir, phase_records, history,
                         library_root, db_path, elapsed, model_calls):
    """把阶段记录组装为指标、历史与资源三部分的臂报告（benchmark.json）。"""
    edition_ids = {vintage: _edition_id(vintage) for vintage in manifest["editions"]}
    provider_label = "mock_provider" if ai == "mock" else None
    phase_metrics = {}
    all_items, all_outcomes = [], []
    scope_items = [PanelTruth(**raw) for raw in manifest["truth"]["panel"]]
    evidence_before = 0
    for phase, record in phase_records.items():
        batches = record["batches"]
        state = record["state"]
        items = [PanelTruth(**raw) for raw in manifest["truth"]["panel"]
                 if raw["phase"] == phase]
        by_column, by_row = _pending_index(batches)
        outcomes = [_match_item(item, state, manifest, edition_ids, by_column, by_row)
                    for item in items]
        flagged = {item.fact_group
                   for item, outcome in zip(items, outcomes)
                   if item.disposition == "conflict"
                   and outcome.disposition == "conflict_pending"}
        counts = _fact_counts(state, items, outcomes, edition_ids,
                              record["evidence_count"] - evidence_before,
                              unfounded_scope_items=scope_items)
        evidence_before = record["evidence_count"]
        for batch in batches:
            if not batch["reused"]:  # 复用的既有批次不重复计入本阶段新增
                counts["added_facts"] += int((batch["counts"] or {}).get("facts", 0))
        expected_sources = len([item for item in items
                                if item.disposition in ("publish", "merge", "conflict")])
        expected_sources += sum(1 for raw in manifest["truth"]["files"]
                                if raw["phase"] == phase and raw["retain"])
        from apps.library.benchmark_state import _locatable_count
        locatable = _locatable_count(items, manifest, library_root, state, phase)
        phase_metrics[phase] = {
            "metrics": _with_flagged_total(
                compute_phase_metrics(
                    phase=phase, items=tuple(items), outcomes=tuple(outcomes),
                    fact_counts=counts, flagged_groups=flagged,
                    expected_sources=expected_sources, locatable=locatable,
                ),
                record["conflict_rows"],
            ),
            "batches": [{"keys": batch["keys"], "batch_id": batch["batch_id"],
                         "reused": batch["reused"], "status": batch["status"],
                         "counts": batch["counts"]} for batch in batches],
            "revision": record["revision"],
        }
        all_items.extend(items)
        all_outcomes.extend(outcomes)
    final_state = _state()
    totals = compute_phase_metrics(
        phase="total", items=tuple(all_items), outcomes=tuple(all_outcomes),
        fact_counts=_fact_counts(final_state, all_items, all_outcomes, edition_ids, 0,
                                 unfounded_scope_items=scope_items),
        flagged_groups={item.fact_group for item, outcome in zip(all_items, all_outcomes)
                        if item.disposition == "conflict"
                        and outcome.disposition == "conflict_pending"},
        expected_sources=0, locatable=0,
    )
    disclaimers = (["mock_provider 是确定性脚本 provider，未调用真实模型，"
                    "不构成真实模型组结果。"]
                   if ai == "mock"
                   else ["本臂未启用 AI 映射（LAND_AI_MAPPING=0）。"])
    return {
        "arm": arm, "ai": ai, "provider": provider_label,
        "model_label": provider_label,
        "model_calls": model_calls,
        "model_note": ("调用次数为 provider 被询问的次数；通过证据校验的候选进入目录，"
                       "被拒候选见各批 issues。") if ai == "mock" else None,
        "disclaimers": disclaimers,
        "method": {
            "rule_version": import_pipeline.RULE_VERSION,
            "dictionary_version": import_pipeline.RULE_VERSION,
            "commit": commit, "ai_mapping": settings.LAND_AI_MAPPING,
            "input_digest": fixture_input_digest(fixtures_dir),
        },
        "storage": {"db_path": str(db_path), "library_root": str(library_root)},
        "phases": phase_metrics, "totals": totals,
        "history": history,
        "resources": _resources(library_root, db_path, fixtures_dir, elapsed),
        "written_at": datetime.now(timezone.utc).isoformat(),
    }
