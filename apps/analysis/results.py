"""Query only the private artifacts registered by a successful analysis run."""
import json
from pathlib import Path
from typing import Any

import duckdb

from apps.analysis.catalog_inputs import evidence_index, feature_json
from apps.analysis.contracts import AnalysisProblem, RESULT_PAGE_SIZE, hex_digest, integer, invalid, next_page, page_slice
from apps.analysis.contracts import region_code as validate_code
from apps.analysis.evaluation_inputs import load_source
from apps.analysis.inputs import blob_path, pinned_features
from apps.analysis.models import AnalysisRun
from apps.analysis.output import ResultRow
from apps.analysis.provenance import raster_sources

COLUMNS = "region_code, year, start_year, metric, value, unit, evidence_key"
ORDER = " ORDER BY year, region_code, start_year NULLS FIRST, metric"


def artifact_path(run: AnalysisRun, name: str) -> Path:
    if run.job.status != "succeeded":
        raise AnalysisProblem("results_unavailable", "只有已完成的分析运行可以读取结果。", status=409)
    return blob_path(run.artifact_refs.get(name), code="artifact_unavailable", message="运行的已登记产物缺失。")


def _json_artifact(run: AnalysisRun, name: str) -> dict[str, Any]:
    try:
        return json.loads(artifact_path(run, name).read_bytes())
    except (OSError, ValueError) as exc:
        raise AnalysisProblem("artifact_unavailable", "无法读取运行的已登记产物。", status=409) from exc


def _validate_filters(run: AnalysisRun, year: int | None, metric: str | None, region_code: str | None) -> None:
    if year is not None and integer(year, "year", hi=9999) not in run.available_years:
        raise invalid("year", "所选年份不在该运行的结果中。")
    if metric is not None and metric not in {item["key"] for item in run.metrics}:
        raise invalid("metric", "所选指标不在该运行的结果中。")
    if region_code is not None:
        validate_code(region_code)


def _query_rows(path: Path, filters: dict[str, Any], *, skip: int = 0, limit: int | None = None) -> tuple[int, list[ResultRow]]:
    clauses = {"year": "year = ?", "metric": "metric = ?", "region_code": "region_code = ?",
               "metrics": "metric IN (SELECT unnest(?))", "years": "year IN (SELECT unnest(?))",
               "region_codes": "region_code IN (SELECT unnest(?))"}
    terms = [(clauses[key], value) for key, value in filters.items() if value is not None]
    query = " FROM read_parquet(?)" + (" WHERE " + " AND ".join(term for term, _ in terms) if terms else "")
    args = [str(path), *(value for _, value in terms)]
    try:
        with duckdb.connect(config={"threads": 1, "autoinstall_known_extensions": False, "autoload_known_extensions": False}) as connection:
            count = connection.execute("SELECT count(*)" + query, args).fetchone()[0] if limit is not None else None
            if count is not None and skip >= count:
                return count, []
            selected = "SELECT " + COLUMNS + query + ORDER
            if limit is not None:
                selected += " LIMIT ? OFFSET ?"
                args += [limit, skip]
            values = connection.execute(selected, args).fetchall()
    except duckdb.Error as exc:
        raise AnalysisProblem("artifact_unavailable", "无法查询运行的已登记表格。", status=409) from exc
    keys = COLUMNS.split(", ")
    return count if count is not None else len(values), [dict(zip(keys, row, strict=True)) for row in values]


def read_rows(run: AnalysisRun, *, year: int | None = None, metric: str | None = None,
              region_code: str | None = None, page: int = 1) -> dict[str, Any]:
    path = artifact_path(run, "rows")
    _validate_filters(run, year, metric, region_code)
    page = integer(page, "page")
    count, rows = _query_rows(path, {"year": year, "metric": metric, "region_code": region_code},
                              skip=(page - 1) * RESULT_PAGE_SIZE, limit=RESULT_PAGE_SIZE)
    return {"count": count, "next": next_page(page, count, RESULT_PAGE_SIZE), "results": rows}


def read_map(run: AnalysisRun, *, year: int | None, metric: str | None,
             parent: str | None = None, page: int = 1) -> dict[str, Any]:
    """Join only this page of pinned county boundaries to the same registered rows."""
    path = artifact_path(run, "rows")
    if year is None or metric is None:
        raise invalid("year" if year is None else "metric", "地图须指定该运行的结果年份及指标。")
    _validate_filters(run, year, metric, None)
    metadata = next(item for item in run.metrics if item["key"] == metric)
    if year not in metadata["years"]:
        raise invalid("year", "所选指标在该年份没有结果。")
    page = integer(page, "page")
    items = pinned_features(run)
    if parent is not None:
        validate_code(parent, "parent")
        items = items.filter(code__startswith=parent[:2]) if parent.endswith("0000") else items.filter(parent_code=parent)
    count = items.count()
    selected = list(items[page_slice(page)])
    features = []
    if selected:
        _, rows = _query_rows(path, {"year": year, "metric": metric, "region_codes": [item.code for item in selected]})
        by_code = {row["region_code"]: row for row in rows}
        missing = {"start_year": run.fixed_inputs.get("start_year"), "value": None,
                   "unit": metadata["unit"], "evidence_key": None}
        for boundary in selected:
            feature = feature_json(boundary)
            row = by_code.get(boundary.code, missing)
            feature["properties"].update(year=year, metric=metric, **{key: row[key] for key in missing})
            features.append(feature)
    return {"type": "FeatureCollection", "features": features, "count": count, "next": next_page(page, count),
            "run_id": run.pk, "snapshot_id": run.snapshot_id, "boundary_edition_id": run.fixed_inputs["boundary"]["id"],
            "year": year, "metric": metric}


def read_dependency_rows(run: AnalysisRun, *, metrics: list[str], years: list[int], codes: list[str]) -> list[ResultRow]:
    _, rows = _query_rows(artifact_path(run, "rows"), {"metrics": metrics, "years": years, "region_codes": codes})
    return rows


def _adjacency_from_series(series: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, int | None, int], dict[str, Any]] = {}
    keys = {"adjacent_pixels", "non_adjacent_pixels", "unknown_adjacency_pixels", "displacement_m", "bearing_deg"}
    for row in series:
        if row["metric"] not in keys:
            continue
        key = (row["region_code"], row["start_year"], row["year"])
        item = grouped.setdefault(key, {
            "region_code": row["region_code"], "start_year": row["start_year"], "year": row["year"],
            "adjacent_pixels": None, "non_adjacent_pixels": None, "unknown_adjacency_pixels": None,
            "displacement_m": None, "bearing_deg": None, "evidence_key": row["evidence_key"],
        })
        item[row["metric"]] = row["value"]
    output = []
    for item in grouped.values():
        adjacent, non_adjacent, unknown = (item["adjacent_pixels"], item["non_adjacent_pixels"],
                                            item["unknown_adjacency_pixels"])
        known = adjacent + non_adjacent if adjacent is not None and non_adjacent is not None else None
        total = known + unknown if known is not None and unknown is not None else None
        output.append({
            **item, "known_gain_pixels": known,
            "adjacent_share_known": adjacent / known if adjacent is not None and known else None,
            "unknown_share_total": unknown / total if unknown is not None and total else None,
        })
    return sorted(output, key=lambda row: (row["year"], row["region_code"]))


def read_charts(run: AnalysisRun, *, region_code: str | None = None) -> dict[str, Any]:
    data = _json_artifact(run, "charts")
    _validate_filters(run, None, None, region_code)
    metrics = {"expansion": ["target_area_km2", "net_area_km2", "annual_intensity_pct", "displacement_m",
                             "bearing_deg", "adjacent_pixels", "non_adjacent_pixels", "unknown_adjacency_pixels"],
               "intensive": ["topsis_score", "equal_score", "topsis_rank", "equal_rank"],
               "association": ["association_intensity_pct", "association_topsis_score", "local_moran_i_expansion",
                               "lisa_q_expansion", "local_moran_i_intensive", "lisa_q_intensive"]}[run.kind]
    _, series = _query_rows(artifact_path(run, "rows"), {"metrics": metrics, "region_code": region_code})
    payload = {"run_id": run.pk, "snapshot_id": run.snapshot_id, "series": series,
               "ranking": sorted((row for row in series if row["metric"] == "topsis_rank"),
                                 key=lambda row: (row["year"], row["value"], row["region_code"])),
               "transitions": [], "adjacency": [], "scatter": [], "sensitivity": None, "association": None, "groups": [],
               "indicator_correlations": [], "correlation_threshold": 0.8, "quadrants": [], "quadrant_thresholds": None,
               "spatial_autocorrelation": None, **data}
    if run.kind == "expansion" and not payload["adjacency"]:
        payload["adjacency"] = _adjacency_from_series(series)
    if region_code is not None:
        for key in ("transitions", "scatter", "adjacency"):
            payload[key] = [row for row in payload[key] if row["region_code"] == region_code]
        if payload["sensitivity"] is not None:
            payload["sensitivity"]["rank_ranges"] = [row for row in payload["sensitivity"]["rank_ranges"] if row["region_code"] == region_code]
        spatial = payload.get("spatial_autocorrelation")
        if spatial is not None:
            for variable_name in ("expansion_intensity_pct", "intensive_score"):
                variable = spatial.get(variable_name)
                if variable is not None:
                    variable["local"] = [row for row in variable["local"] if row["region_code"] == region_code]
                    variable["islands"] = [code for code in variable["islands"] if code == region_code]
    return payload


# Traversal follows the immutable dependency DAG, never a client-supplied or unrelated run ID.
_LINEAGE = {"expansion": {}, "intensive": {"single_period_area": ("area", "expansion")},
            "association": {"expansion": ("expansion", "expansion"), "intensive": ("intensive", "intensive")}}


def _evidence_item(run: AnalysisRun, key: str, *, linked: bool = False) -> dict[str, Any]:
    item = _json_artifact(run, "evidence").get(key)
    if item is None:
        if linked:
            raise AnalysisProblem("artifact_unavailable", "已登记的上游证据缺失。", status=409)
        raise AnalysisProblem("evidence_not_found", "该运行没有此证据。", status=404)
    return item


def _evidence_sources(run: AnalysisRun, item: dict[str, Any]):
    rows = evidence_index(item["evidence_ids"], run.snapshot_id)
    if set(rows) != set(item["evidence_ids"]):
        raise AnalysisProblem("artifact_unavailable", "无法定位运行的已登记原件证据。", status=409)
    yield from rows.values()
    scenes = [scene for scene in run.fixed_inputs.get("scenes", []) if scene["year"] in item["raster_years"]]
    yield from ({**source, "source_snapshot": run.snapshot_id} for source in raster_sources(scenes))
    for link in item["links"]:
        role = _LINEAGE[run.kind].get(link["role"])
        ref = run.fixed_inputs.get(role[0]) if role else None
        if not ref or ref["run_id"] != link["run_id"]:
            raise AnalysisProblem("artifact_unavailable", "证据与运行已固定的上游依赖不符。", status=409)
        source = load_source(run, ref)
        if source.kind != role[1]:
            raise AnalysisProblem("artifact_unavailable", "证据与运行已固定的上游依赖不符。", status=409)
        yield from _evidence_sources(source, _evidence_item(source, link["evidence_key"], linked=True))


def _source_key(source: dict[str, Any]) -> tuple:
    if "id" in source:
        return "catalog", source["id"]
    return "raster", source["location"]["scene_id"], source["asset_sha256"]


def read_evidence(run: AnalysisRun, evidence_key: str) -> dict[str, Any]:
    key = hex_digest(evidence_key, "evidence_key")
    item = _evidence_item(run, key)
    details = item["details"].copy()
    if run.kind == "expansion":
        details["grid"] = run.quality["grid"]
    elif run.kind == "intensive":
        details.update({field: run.quality[field] for field in ("weights", "normalization", "cohort", "weight_mode")})
    elif run.kind == "association":
        details["interpretation"] = "descriptive_not_causal"
    inputs = {_source_key(source): source for source in _evidence_sources(run, item)}
    return {"run_id": run.pk, "snapshot_id": run.snapshot_id, "method_version": run.method_version,
            "evidence_key": key, "details": details, "links": item["links"], "inputs": list(inputs.values())}


def read_report(run: AnalysisRun) -> str:
    try:
        return artifact_path(run, "report").read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise AnalysisProblem("artifact_unavailable", "无法读取运行的已登记报告。", status=409) from exc
