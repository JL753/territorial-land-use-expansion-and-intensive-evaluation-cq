"""Project checked integer tallies to stocks, interval rows and transition data."""
from dataclasses import asdict
from typing import Any

from apps.analysis.coverage import PeriodCounts, period_metrics
from apps.analysis.expansion import CountyTally, expansion_metrics
from apps.analysis.grid import GridSpec
from apps.analysis.models import AnalysisRun
from apps.analysis.output import ComputedRun
from apps.analysis.provenance import register_evidence

COMMON_METRICS = {
    "start_area_km2": "km²", "end_area_km2": "km²", "gain_area_km2": "km²", "loss_area_km2": "km²",
    "net_area_km2": "km²", "annual_intensity_pct": "%/年", "cagr_pct": "%/年",
    "displacement_m": "m", "bearing_deg": "°",
}
ADJACENCY_METRICS = ("adjacent_pixels", "non_adjacent_pixels", "unknown_adjacency_pixels")


def _track_quality(output: ComputedRun, code: str, year: int, start_year: int | None, coverage: dict[str, Any]) -> None:
    summary = output.quality["coverage"]
    summary[coverage["status"]] += 1
    if coverage["status"] != "complete":
        output.quality["exclusions" if coverage["exclusion"] else "partial_coverage"].append({
            "region_code": code, "year": year, "start_year": start_year, **coverage,
        })


def add_period(output: ComputedRun, run: AnalysisRun, *, code: str, boundary_ids: tuple[int | None, ...],
               county_area: float, counts: PeriodCounts, scene: dict[str, Any]) -> None:
    result = period_metrics(counts, county_area, minimum_coverage=run.parameters["minimum_coverage"])
    year = scene["year"]
    coverage = asdict(result.coverage)
    _track_quality(output, code, year, None, coverage)
    key = register_evidence(output, run, region_code=code, year=year, evidence_ids=boundary_ids,
                            raster_years=[year], details={
                                "coverage": coverage, "area_basis": "single_period_valid_pixels",
                                "built_class": scene["built_class"], "counts": asdict(counts),
                                "class_areas_km2": result.class_areas_km2,
                            })
    output.add_rows({"target_area_km2": (result.target_area_km2, "km²"),
                     "county_area_km2": (result.county_area_km2, "km²"),
                     "single_coverage": (result.coverage.fraction, "ratio")},
                    region_code=code, year=year, evidence_key=key)


def add_interval(output: ComputedRun, run: AnalysisRun, *, code: str, boundary_ids: tuple[int | None, ...],
                 county_area: float, tally: CountyTally, grid: GridSpec, early: dict[str, Any], late: dict[str, Any]) -> None:
    start, end = early["year"], late["year"]
    result = expansion_metrics(tally, grid, county_area, end - start,
                               minimum_coverage=run.parameters["minimum_coverage"])
    coverage = asdict(result.coverage)
    _track_quality(output, code, end, start, coverage)
    key = register_evidence(output, run, region_code=code, year=end, start_year=start, evidence_ids=boundary_ids,
                            raster_years=[start, end], details={
                                "coverage": coverage, "area_basis": "common_valid_pixels", "built_class": early["built_class"],
                                "county_area_km2": county_area, "centroids_xy_m": [result.start_centroid_xy_m, result.end_centroid_xy_m],
                                "method_notes": "重心位移与方位以等积网格及网格北为准。期初目标类为 0 时不计算 CAGR。",
                                "window_summary": {"start": tally.pair.start, "end": tally.pair.end, "gain": tally.pair.gain,
                                                   "loss": tally.pair.loss, "adjacency": tally.adjacency},
                            })
    rows = {name: (getattr(result, name), unit) for name, unit in COMMON_METRICS.items()}
    rows["common_coverage"] = (result.coverage.fraction, "ratio")
    rows.update({name: (amount, "像元") for name, amount in zip(
        ADJACENCY_METRICS, result.adjacency if result.adjacency is not None else (None, None, None), strict=True,
    )})
    output.add_rows(rows, region_code=code, year=end, start_year=start, evidence_key=key)
    adjacency_values = tuple(result.adjacency) if result.adjacency is not None else (None, None, None)
    adjacent, non_adjacent, unknown = adjacency_values
    known_gain = adjacent + non_adjacent if adjacent is not None and non_adjacent is not None else None
    total_gain = known_gain + unknown if known_gain is not None and unknown is not None else None
    output.charts.setdefault("adjacency", []).append({
        "region_code": code, "start_year": start, "year": end,
        "adjacent_pixels": adjacent, "non_adjacent_pixels": non_adjacent, "unknown_adjacency_pixels": unknown,
        "known_gain_pixels": known_gain,
        "adjacent_share_known": adjacent / known_gain if known_gain else None,
        "unknown_share_total": unknown / total_gain if total_gain else None,
        "displacement_m": result.displacement_m, "bearing_deg": result.bearing_deg, "evidence_key": key,
    })
    for (src, dst), area in (result.transition_areas_km2 or {}).items():
        output.charts["transitions"].append({"region_code": code, "start_year": start, "year": end,
                                             "from_class": src, "to_class": dst, "from_label": early["classes"][str(src)],
                                             "to_label": late["classes"][str(dst)], "count": tally.pair.transitions[src, dst],
                                             "area_km2": area, "unit": "km²", "coverage_status": result.coverage.status,
                                             "evidence_key": key})
