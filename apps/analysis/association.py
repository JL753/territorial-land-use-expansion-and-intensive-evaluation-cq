"""Match fixed expansion and intensive runs; v2 adds reproducible spatial diagnostics."""
import json
from dataclasses import asdict

from apps.analysis.evaluation_inputs import load_source, require_panel_originals
from apps.analysis.inputs import pinned_features
from apps.analysis.models import AnalysisRun
from apps.analysis.output import ComputedRun
from apps.analysis.provenance import register_evidence
from apps.analysis.results import read_dependency_rows
from apps.analysis.spatial_autocorrelation import compute_spatial_autocorrelation
from apps.analysis.statistics import equal_county_means, median_quadrants, spearman
from apps.analysis.window_store import heartbeat, set_progress
from apps.jobs.models import Job


def _compute_association(job: Job, run: AnalysisRun, *, include_spatial: bool) -> ComputedRun:
    fixed = run.fixed_inputs
    start, year = fixed["start_year"], run.parameters["year"]
    codes, group = fixed["region_codes"], fixed["group"]
    expansion = load_source(run, fixed["expansion"])
    intensive = load_source(run, fixed["intensive"])
    require_panel_originals(intensive.fixed_inputs["panel"])
    total = 3 if include_spatial else 2
    heartbeat(job)
    set_progress(job, "compute", 0, total)
    changes = read_dependency_rows(expansion, metrics=["annual_intensity_pct", "common_coverage"], years=[year], codes=codes)
    scores = read_dependency_rows(intensive, metrics=["topsis_score"], years=[year], codes=codes)
    by_change = {(row["region_code"], row["metric"]): row for row in changes if row["start_year"] == start}
    by_score = {row["region_code"]: row for row in scores if row["start_year"] is None}
    heartbeat(job)
    set_progress(job, "compute", 1, total)
    output = ComputedRun([year], charts={"scatter": [], "groups": [], "quadrants": [],
                                         "quadrant_thresholds": None, "spatial_autocorrelation": None}, quality={
        "period": {"start_year": start, "year": year}, "group_set": group, "exclusions": [],
        "notes": ["配对使用完整共同覆盖的年均扩张强度和期末集约利用得分。",
                  "Spearman 采用平均并列秩；样本不足三县或输入为常数时没有系数。仅描述性，不证明因果。"],
    })
    x, y, evidence_by_code = {}, {}, {}
    for code in codes:
        change = by_change.get((code, "annual_intensity_pct"))
        coverage = by_change.get((code, "common_coverage"))
        score = by_score.get(code)
        if change is None or change["value"] is None:
            reason = "expansion_missing"
        elif coverage is None or coverage["value"] != 1.0:
            reason = "area_partial"
        elif score is None or score["value"] is None:
            reason = "score_missing"
        else:
            reason = None
        if reason is not None:
            output.quality["exclusions"].append({"region_code": code, "year": year, "reason": reason})
            continue
        x[code], y[code] = change["value"], score["value"]
        evidence_key = register_evidence(
            output, run, region_code=code, year=year, start_year=start,
            links=[{"run_id": expansion.pk, "evidence_key": change["evidence_key"], "role": "expansion"},
                   {"run_id": intensive.pk, "evidence_key": score["evidence_key"], "role": "intensive"}],
            details={"expansion_intensity_pct": x[code], "intensive_score": y[code],
                     "common_coverage": coverage["value"]},
        )
        evidence_by_code[code] = evidence_key
        output.add_rows({"association_intensity_pct": (x[code], change["unit"]),
                         "association_topsis_score": (y[code], score["unit"])},
                        region_code=code, year=year, start_year=start, evidence_key=evidence_key)
        output.charts["scatter"].append({
            "region_code": code, "year": year, "start_year": start, "x": x[code], "y": y[code],
            "x_unit": change["unit"], "y_unit": score["unit"], "evidence_key": evidence_key,
        })

    quadrant_result = median_quadrants(x, y)
    output.charts["quadrants"] = [{**item, "year": year, "start_year": start} for item in quadrant_result["points"]]
    if quadrant_result["x_threshold"] is not None:
        output.charts["quadrant_thresholds"] = {"x": quadrant_result["x_threshold"],
                                                "y": quadrant_result["y_threshold"], "method": "median"}
    correlation = spearman((x[code], y[code]) for code in x)
    output.charts["association"] = {**asdict(correlation), "start_year": start, "year": year,
                                    "interpretation": "descriptive_not_causal"}
    output.quality["matched_counties"] = correlation.n
    if group is not None:
        mean_x, mean_y = equal_county_means(x, group["groups"]), equal_county_means(y, group["groups"])
        output.charts["groups"] = [
            {"group": name, "year": year, "start_year": start, "x": asdict(mean_x[name]), "y": asdict(mean_y[name]),
             "association": asdict(spearman((x.get(code), y.get(code)) for code in members))}
            for name, members in group["groups"].items()
        ]

    if include_spatial:
        set_progress(job, "compute", 2, total)
        try:
            geometries = {
                feature.code: json.loads(feature.geometry_wgs84)
                for feature in pinned_features(expansion).iterator()
            }
        except (TypeError, ValueError):
            geometries = {}
        # Same immutable inputs and year => same seed, including an explicit rerun.
        seed = (int(run.dependency_digest[:8], 16) + year) % (2**32 - 1)
        spatial = compute_spatial_autocorrelation(
            {"expansion_intensity_pct": x, "intensive_score": y}, geometries, seed=seed,
        )
        output.charts["spatial_autocorrelation"] = spatial
        if spatial["available"]:
            output.quality["notes"].append(
                "空间自相关采用固定区县边界的 Queen 邻接、行标准化权重；Global Moran's I 使用 999 次置换，"
                "局部 LISA 使用条件置换并进行 Benjamini-Hochberg FDR 校正。邻接仅在本次有效匹配样本内建立；"
                "孤岛区县单独报告。该诊断描述空间集聚，不证明因果。"
            )
            local_by_variable = {}
            for variable_name in ("expansion_intensity_pct", "intensive_score"):
                variable = spatial[variable_name]
                local_by_variable[variable_name] = {item["region_code"]: item for item in variable["local"]}
                for item in variable["local"]:
                    evidence_key = evidence_by_code.get(item["region_code"])
                    if evidence_key:
                        output.evidence[evidence_key]["details"].setdefault("spatial_autocorrelation", {})[variable_name] = {
                            key: item[key] for key in ("local_i", "p_value", "q_value", "neighbors", "quadrant", "cluster")
                        }
                for code in variable["islands"]:
                    evidence_key = evidence_by_code.get(code)
                    if evidence_key:
                        output.evidence[evidence_key]["details"].setdefault("spatial_autocorrelation", {})[variable_name] = {
                            "local_i": None, "p_value": None, "q_value": None, "neighbors": 0,
                            "quadrant": "ISLAND", "cluster": "ISLAND",
                        }

            # Publish numeric LISA diagnostics as ordinary run metrics so the same map,
            # result table, CSV and GeoJSON workflows can inspect the spatial outputs.
            for code, evidence_key in evidence_by_code.items():
                expansion_local = local_by_variable["expansion_intensity_pct"].get(code)
                intensive_local = local_by_variable["intensive_score"].get(code)
                output.add_rows({
                    "local_moran_i_expansion": (expansion_local["local_i"] if expansion_local else None, "I"),
                    "lisa_q_expansion": (expansion_local["q_value"] if expansion_local else None, "q"),
                    "local_moran_i_intensive": (intensive_local["local_i"] if intensive_local else None, "I"),
                    "lisa_q_intensive": (intensive_local["q_value"] if intensive_local else None, "q"),
                }, region_code=code, year=year, start_year=start, evidence_key=evidence_key)
        else:
            output.quality["notes"].append(
                "未生成空间自相关结果：固定区县边界几何无效或不可用。请核验边界拓扑后重新运行；未以其他权重矩阵替代。"
            )

    heartbeat(job)
    set_progress(job, "compute", total, total)
    return output


def compute_association(job: Job, run: AnalysisRun) -> ComputedRun:
    """Historical matched-spearman-v1: retain the original descriptive-only output."""
    return _compute_association(job, run, include_spatial=False)


def compute_association_spatial_v2(job: Job, run: AnalysisRun) -> ComputedRun:
    """Current association method: Spearman/quadrants plus queen-contiguity Moran/LISA."""
    return _compute_association(job, run, include_spatial=True)
