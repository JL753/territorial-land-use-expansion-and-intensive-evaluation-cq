"""Only closed-term intent and projected, bounded aggregates may leave the host."""
import math

METRICS = {
    "target_area_km2": "km²", "net_area_km2": "km²", "annual_intensity_pct": "%",
    "topsis_score": "score", "association_intensity_pct": "%", "association_topsis_score": "score",
    "local_moran_i_expansion": "I", "lisa_q_expansion": "q",
    "local_moran_i_intensive": "I", "lisa_q_intensive": "q",
    "displacement_m": "m", "bearing_deg": "°",
    "adjacent_pixels": "pixels", "non_adjacent_pixels": "pixels", "unknown_adjacency_pixels": "pixels",
}


def _intent(text):
    text = text.casefold()
    if any(term in text for term in ("方法", "口径", "method")):
        return "methods"
    if any(term in text for term in ("缺测", "覆盖", "coverage", "missing")):
        return "coverage"
    if any(term in text for term in ("对比", "比较", "compare", "trend", "趋势")):
        return "comparison"
    return "summary"


def _number(value):
    return value if type(value) in (int, float) and -1e15 <= value <= 1e15 and math.isfinite(value) else None


def _years(values):
    return [year for year in values[:20] if type(year) is int and 1900 <= year <= 2100]


def _metrics(items):
    result = []
    for item in items[:30]:
        key = item.get("key")
        if key in METRICS:
            result.append({"metric": key, "unit": METRICS[key], "years": _years(item.get("years", [])),
                           **{field: _number(item.get(field)) for field in ("min", "max", "count", "valid")}})
    return result


def approved_summary(context):
    entry, run = context.entry, context.run
    manifest = entry.snapshot.manifest
    summary = {
        "intent": _intent(context.text), "snapshot_id": entry.snapshot_id,
        "coverage_counts": {key: len(manifest.get(key, [])) for key in ("panel", "rasters", "boundaries")},
    }
    if run is not None:
        finished = run.job.status == "succeeded"
        summary["run"] = {
            "run_id": run.pk, "kind": run.kind if run.kind in ("expansion", "intensive", "association") else "other",
            "results_available": finished, "county_count": len(run.fixed_inputs.get("region_codes", [])),
            "years": _years(run.available_years) if finished else [], "metrics": _metrics(run.metrics) if finished else [],
        }
    return summary
