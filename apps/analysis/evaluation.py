"""Use the pinned stock estimates and panel choices in the pooled TOPSIS kernels."""
from dataclasses import asdict
from typing import Any

import numpy as np

from apps.analysis.contracts import AnalysisProblem
from apps.analysis.datasets import AreaInput, DENSITY_LABELS, DENSITY_UNITS, PanelInput, density_dataset
from apps.analysis.evaluation_inputs import load_source, require_panel_originals
from apps.analysis.models import AnalysisRun
from apps.analysis.output import ComputedRun, ResultRow
from apps.analysis.provenance import register_evidence
from apps.analysis.results import read_dependency_rows
from apps.analysis.statistics import equal_county_means, indicator_correlations
from apps.analysis.topsis import rank_by_year, sensitivity, topsis
from apps.analysis.window_store import heartbeat, set_progress
from apps.jobs.models import Job
from apps.library.models import PanelFact


def _stock_inputs(rows: list[ResultRow]) -> tuple[dict[tuple[str, int], AreaInput], dict[tuple[str, int], str]]:
    areas, coverage, sources = {}, {}, {}
    for row in rows:
        key = (row["region_code"], row["year"])
        if row["start_year"] is not None:
            raise AnalysisProblem("dependency_incompatible", "单期面积来源不能是期间共同覆盖面积。")
        if row["metric"] == "target_area_km2":
            areas[key] = row["value"]
            sources[key] = row["evidence_key"]
        else:
            coverage[key] = row["value"]
    return {key: AreaInput(value, coverage.get(key) == 1.0) for key, value in areas.items()}, sources


def _panel_material(run: AnalysisRun) -> tuple[list[PanelInput], dict[str, PanelFact]]:
    refs = run.fixed_inputs["panel"]
    require_panel_originals(refs)
    facts = PanelFact.objects.in_bulk([item["fact_id"] for item in refs])
    if len(refs) != len(facts):
        raise AnalysisProblem("panel_unavailable", "固定的统计观察不完整，未计算集约利用得分。")
    observations, definitions = [], {}
    for item in refs:
        fact = facts[item["fact_id"]]
        definitions[fact.definition_digest] = fact
        observations.append(PanelInput(fact.region_code, fact.year, fact.indicator_key, fact.definition_digest,
                                       fact.value_text, tuple(item["evidence_ids"])))
    return observations, definitions


def _evaluate(job: Job, run: AnalysisRun) -> ComputedRun:
    params, fixed = run.parameters, run.fixed_inputs
    years, codes = params["years"], fixed["region_codes"]
    area_run = load_source(run, fixed["area"])
    rows = read_dependency_rows(area_run, metrics=["target_area_km2", "single_coverage"], years=years, codes=codes)
    areas, sources = _stock_inputs(rows)
    panel, definitions = _panel_material(run)
    heartbeat(job)
    set_progress(job, "compute", 0, 3)
    dataset = density_dataset(region_codes=codes, years=years, panels=panel, areas=areas,
                              indicators=params["indicators"], definitions=params["definitions"])
    if len(dataset.keys) < 2:
        raise AnalysisProblem("insufficient_sample", "共同可比县年少于两个；请检查完整覆盖、正面积及缺失统计观察。")
    matrix = np.asarray(dataset.values, dtype=np.float64)
    main = topsis(matrix, mode=params["weight_mode"])
    equal = topsis(matrix, mode="equal")
    ranks = rank_by_year(dataset.keys, main.values)
    equal_ranks = rank_by_year(dataset.keys, equal.values)
    heartbeat(job)
    set_progress(job, "compute", 1, 3)
    variations = sensitivity(matrix, dataset.keys)
    kept_indices = list(main.kept)
    kept = [dataset.indicators[i] for i in kept_indices]
    correlations = indicator_correlations(dataset.keys, kept, matrix[:, kept_indices].tolist(), DENSITY_LABELS)
    normalization = {indicator: {"min": low, "max": high, "unit": DENSITY_UNITS[indicator]}
                     for indicator, low, high in zip(kept, main.minima, main.maxima, strict=True)}
    weights = dict(zip(kept, main.weights, strict=True))
    group = fixed["group"]
    output = ComputedRun(years, charts={"groups": [], "sensitivity": {"combinations": variations.combinations, "rank_ranges": []},
                                       "indicator_correlations": correlations, "correlation_threshold": 0.8}, quality={
        "cohort": {"counties": sorted({code for code, _ in dataset.keys}), "county_years": len(dataset.keys), "years": years},
        "definition_digests": dataset.definitions,
        "definitions": {key: {**definitions[value].definition, "original_unit": definitions[value].unit}
                        for key, value in dataset.definitions.items()},
        "area_source": {"run_id": area_run.pk, **fixed["area_basis"], "area_basis": "complete_single_period_only"},
        "exclusions": [asdict(item) for item in dataset.exclusions], "dropped_indicators": list(dataset.dropped),
        "constant_indicators": [field for field in dataset.indicators if field not in kept], "normalization": normalization,
        "weights": weights, "weight_mode": params["weight_mode"], "group_set": group,
        "notes": ["只用完整覆盖的单期正面积；跨年采用同一批合格县，并在合并的样本上归一化、估权和确定理想点。",
                  "同一年内按得分排行，等分同名次；等权和敏感性扫描共用同一批样本、指标及归一化。",
                  "金额归一为万元不代表价格已 harmonize；当年价仍是名义值，不解释为实际增长。"],
    })
    panel_by_key = {(row.region_code, row.year, row.indicator): row for row in panel
                    if dataset.definitions.get(row.indicator) == row.definition_digest}
    scores_by_year: dict[int, dict[str, float]] = {year: {} for year in years}
    for i, (code, year) in enumerate(dataset.keys):
        key = (code, year)
        contributions = [panel_by_key[code, year, field] for field in dataset.indicators]
        low, high = variations.rank_ranges[i]
        evidence_key = register_evidence(output, run, region_code=code, year=year,
                                         evidence_ids=[pk for row in contributions for pk in row.evidence_ids],
                                         links=[{"run_id": area_run.pk, "evidence_key": sources[key], "role": "single_period_area"}],
                                         details={"area_km2": areas[key].area_km2,
                                                  "indicators": {row.indicator: {"definition_digest": row.definition_digest,
                                                                                 "standardized_value": row.value_text} for row in contributions},
                                                  "rank_range": [low, high]})
        fields = {f"{field}_density": (value, DENSITY_UNITS[field]) for field, value in zip(dataset.indicators, dataset.values[i], strict=True)}
        fields.update({"topsis_score": (main.values[i], "ratio"), "topsis_rank": (ranks[i], "名次"),
                       "equal_score": (equal.values[i], "ratio"), "equal_rank": (equal_ranks[i], "名次")})
        output.add_rows(fields, region_code=code, year=year, evidence_key=evidence_key)
        output.charts["sensitivity"]["rank_ranges"].append({"region_code": code, "year": year, "min_rank": low,
                                                            "max_rank": high, "evidence_key": evidence_key})
        scores_by_year[year][code] = main.values[i]
    if group is not None:
        for year, scores in scores_by_year.items():
            output.charts["groups"].extend({"group": name, "year": year, **asdict(stats), "unit": "ratio"}
                                          for name, stats in equal_county_means(scores, group["groups"]).items())
    heartbeat(job)
    set_progress(job, "compute", 3, 3)
    return output


def compute_intensive(job: Job, run: AnalysisRun) -> ComputedRun:
    try:
        return _evaluate(job, run)
    except ValueError as exc:
        raise AnalysisProblem("evaluation_unavailable", f"无法计算可比的集约得分：{exc}") from exc
