"""Write typed immutable run artifacts; only the published run exposes their refs."""
import csv
from collections import defaultdict
from io import BytesIO, StringIO
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from apps.analysis.catalog_inputs import feature_json
from apps.analysis.contracts import canonical_json
from apps.analysis.inputs import archive_store, pinned_features
from apps.analysis.models import AnalysisRun
from apps.analysis.output import ComputedRun, ResultRow
from apps.analysis.report import render_report

ROW_SCHEMA = pa.schema([
    pa.field("region_code", pa.string(), nullable=False), pa.field("year", pa.int32(), nullable=False),
    pa.field("start_year", pa.int32()), pa.field("metric", pa.string(), nullable=False), pa.field("value", pa.float64()),
    pa.field("unit", pa.string(), nullable=False), pa.field("evidence_key", pa.string(), nullable=False),
])
LABELS = {
    "target_area_km2": "建设用地单期面积", "county_area_km2": "等积行政区面积", "single_coverage": "单期有效覆盖率",
    "common_coverage": "两期共同有效覆盖率", "start_area_km2": "期初建设用地面积", "end_area_km2": "期末建设用地面积",
    "gain_area_km2": "新增建设用地面积", "loss_area_km2": "减少建设用地面积", "net_area_km2": "建设用地净增面积",
    "annual_intensity_pct": "年均扩张强度", "cagr_pct": "年均增长率", "displacement_m": "建设用地重心位移",
    "bearing_deg": "建设用地重心方位", "adjacent_pixels": "邻接新增像元", "non_adjacent_pixels": "非邻接新增像元",
    "unknown_adjacency_pixels": "邻接未知新增像元", "topsis_score": "集约利用得分", "topsis_rank": "集约利用名次",
    "equal_score": "等权集约利用得分", "equal_rank": "等权集约利用名次", "population_resident_density": "单位建设用地常住人口",
    "gdp_density": "单位建设用地 GDP", "secondary_density": "单位建设用地第二产业增加值",
    "association_intensity_pct": "关联样本年均扩张强度", "association_topsis_score": "关联样本集约利用得分",
    "local_moran_i_expansion": "扩张强度局部 Moran's I", "lisa_q_expansion": "扩张强度 LISA FDR q 值",
    "local_moran_i_intensive": "集约利用局部 Moran's I", "lisa_q_intensive": "集约利用 LISA FDR q 值",
}


def _row_key(row: ResultRow) -> tuple[int, str, int, str]:
    return row["year"], row["region_code"], row["start_year"] or 0, row["metric"]


def metric_metadata(rows: list[ResultRow]) -> list[dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for row in rows:
        key, value = row["metric"], row["value"]
        entry = index.setdefault(key, {"key": key, "label": LABELS.get(key, key), "unit": row["unit"],
                                       "years": set(), "min": None, "max": None, "valid": 0, "count": 0})
        entry["years"].add(row["year"])
        entry["count"] += 1
        if value is not None:
            entry["valid"] += 1
            entry["min"] = value if entry["min"] is None else min(entry["min"], value)
            entry["max"] = value if entry["max"] is None else max(entry["max"], value)
    return [{**item, "years": sorted(item["years"])} for item in index.values()]


def _csv_cell(value: object) -> object:
    if isinstance(value, str) and (value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))):
        return "'" + value
    return value


def _csv_bytes(run: AnalysisRun, rows: list[ResultRow]) -> bytes:
    buffer = StringIO(newline="")
    metadata = {"run_id": run.pk, "snapshot_id": run.snapshot_id, "method_version": run.method_version,
                "boundary_edition_id": run.fixed_inputs["boundary"]["id"]}
    writer = csv.DictWriter(buffer, fieldnames=[*ROW_SCHEMA.names, *metadata])
    writer.writeheader()
    for row in rows:
        writer.writerow({key: _csv_cell(value) for key, value in {**row, **metadata}.items()})
    return buffer.getvalue().encode("utf-8-sig")


def _geojson_bytes(run: AnalysisRun, rows: list[ResultRow]) -> bytes:
    by_county = defaultdict(list)
    for row in rows:
        by_county[row["region_code"]].append({key: value for key, value in row.items() if key != "region_code"})
    features = []
    for feature in pinned_features(run).iterator():
        item = feature_json(feature)
        item["properties"]["results"] = by_county[feature.code]
        features.append(item)
    return canonical_json({"type": "FeatureCollection", "run_id": run.pk, "snapshot_id": run.snapshot_id,
                           "method_version": run.method_version, "boundary_edition_id": run.fixed_inputs["boundary"]["id"],
                           "features": features})


def stage_artifacts(run: AnalysisRun, output: ComputedRun) -> tuple[dict[str, str], list[dict[str, Any]]]:
    store = archive_store()
    rows = sorted(output.rows, key=_row_key)
    metrics = metric_metadata(output.rows)
    parquet = BytesIO()
    pq.write_table(pa.Table.from_pylist(rows, schema=ROW_SCHEMA), parquet)
    parquet.seek(0)
    writers = {
        "rows": lambda: parquet, "csv": lambda: BytesIO(_csv_bytes(run, rows)),
        "geojson": lambda: BytesIO(_geojson_bytes(run, rows)),
        "charts": lambda: BytesIO(canonical_json(output.charts)), "evidence": lambda: BytesIO(canonical_json(output.evidence)),
        "report": lambda: BytesIO(render_report(run, output, metrics).encode("utf-8")),
    }
    return {key: store.put(write()).sha256 for key, write in writers.items()}, metrics
