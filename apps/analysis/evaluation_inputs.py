"""Pin comparable registered runs and scoped panel choices for evaluation."""
from typing import Any

from django.contrib.auth.models import AbstractBaseUser

from apps.analysis.catalog_inputs import county_scope, edition_in_snapshot, panel_choices
from apps.analysis.contracts import AnalysisProblem, digest
from apps.analysis.groups import pin_group
from apps.analysis.inputs import blob_path, evidence_assets, pin_boundary, pin_rasters, require_originals
from apps.analysis.models import AnalysisRun
from apps.library.models import BoundaryEdition, CatalogSnapshot


def require_panel_originals(refs: list[dict[str, Any]]) -> None:
    if any(not item["evidence_ids"] for item in refs):
        raise AnalysisProblem("input_unavailable", "所选统计观察缺少可复算的原件证据。", status=409)
    require_originals(evidence_assets(pk for item in refs for pk in item["evidence_ids"]))


def pin_panel(snapshot: CatalogSnapshot, edition: BoundaryEdition, codes: list[str],
              parameters: dict[str, Any]) -> list[dict[str, Any]]:
    choices = panel_choices(snapshot, edition_id=edition.pk, years=parameters["years"], region_codes=codes,
                            indicators=parameters["indicators"]).filter(fact__definition__scope="whole_region")
    requested = parameters["definitions"]
    refs, available = [], set()
    for choice in choices.select_related("fact").order_by("fact_id").iterator():
        fact = choice.fact
        field, definition = fact.indicator_key, fact.definition
        if field == "population_resident":
            verified = definition.get("population_type") == "resident" and fact.unit == "人"
        else:
            basis = definition.get("price_basis")
            verified = fact.unit == "万元" and (basis == "nominal" or (basis == "constant" and definition.get("price_base_year")))
        if verified and requested.get(field, fact.definition_digest) == fact.definition_digest:
            refs.append({"fact_id": fact.pk, "evidence_ids": sorted(set(choice.evidence_ids))})
            available.add(field)
    if missing := sorted(requested.keys() - available):
        raise AnalysisProblem("panel_definition_unavailable", "所选范围不含指定的可比指标定义。", fields={"indicators": missing})
    if not refs:
        raise AnalysisProblem("panel_unavailable", "所选县年不含可比的全县统计观察。")
    require_panel_originals(refs)
    return refs


def _source(owner: AbstractBaseUser, snapshot: CatalogSnapshot, run_id: int, kind: str, field: str) -> AnalysisRun:
    run = AnalysisRun.objects.filter(pk=run_id, owner_id=owner.pk, snapshot=snapshot,
                                    job__status="succeeded", kind=kind).select_related("job").first()
    if run is None:
        raise AnalysisProblem("dependency_incompatible", "须选择本快照下已完成且可访问的匹配运行。", fields={"parameter": field})
    for name in ("rows", "evidence"):
        blob_path(run.artifact_refs.get(name), code="artifact_unavailable", message="依赖运行的已登记产物缺失。")
    return run


def _source_ref(run: AnalysisRun) -> dict[str, Any]:
    return {"run_id": run.pk, "method_version": run.method_version, "dependency_digest": run.dependency_digest,
            "artifacts": {key: run.artifact_refs[key] for key in ("rows", "evidence")}}


def load_source(run: AnalysisRun, source: dict[str, Any]) -> AnalysisRun:
    selected = AnalysisRun.objects.filter(pk=source["run_id"], snapshot_id=run.snapshot_id,
                                          owner_id=run.owner_id, job__status="succeeded").select_related("job").first()
    if selected is None or _source_ref(selected) != source:
        raise AnalysisProblem("dependency_incompatible", "已固定的上游运行产物不完整或已变更。", status=409)
    return selected


def raster_basis(run: AnalysisRun) -> dict[str, Any]:
    first = run.fixed_inputs["scenes"][0]
    return {"product": first["product"], "legend_digest": first["legend_digest"], "built_class": first["built_class"],
            "method_version": run.method_version}


def spatial_fingerprint(run: AnalysisRun, snapshot: CatalogSnapshot, years: list[int]) -> str:
    parameters = run.parameters
    edition = edition_in_snapshot(snapshot, parameters["boundary_edition_id"])
    # Ownership depends on the source run's full selected scope, even where the consumer uses a subset.
    codes = county_scope(edition, parameters["region_codes"])
    scenes = pin_rasters(snapshot, product=parameters["product"], legend_digest=parameters["legend_digest"], years=years)
    if any(scene["built_class"] != raster_basis(run)["built_class"] for scene in scenes):
        raise AnalysisProblem("raster_incompatible", "目标类口径与原运行不同。")
    require_originals({tile["asset_sha256"] for scene in scenes for tile in scene["tiles"]})
    return digest({"boundary": pin_boundary(edition, codes), "region_codes": codes, "scenes": scenes,
                   "method_version": run.method_version})


def _scope(edition: BoundaryEdition, codes: list[str], group_set_id: int | str | None) -> dict[str, Any]:
    return {"boundary": pin_boundary(edition, codes), "region_codes": codes, "group": pin_group(group_set_id, edition, codes)}


def pin_intensive(owner: AbstractBaseUser, snapshot: CatalogSnapshot,
                  parameters: dict[str, Any]) -> tuple[dict[str, Any], str]:
    edition = edition_in_snapshot(snapshot, parameters["boundary_edition_id"])
    codes = county_scope(edition, parameters["region_codes"])
    area = _source(owner, snapshot, parameters["area_run_id"], "expansion", "area_run_id")
    if (area.fixed_inputs["boundary"]["id"] != edition.pk or set(codes) - set(area.fixed_inputs["region_codes"])
            or set(parameters["years"]) - set(area.available_years)):
        raise AnalysisProblem("dependency_incompatible", "面积来源未涵盖所有请求县年，或使用其他区划。", fields={"parameter": "area_run_id"})
    scope = _scope(edition, codes, parameters["group_set_id"])
    panel = pin_panel(snapshot, edition, codes, parameters)
    dependency = spatial_fingerprint(area, snapshot, parameters["years"])
    return {**scope, "area": _source_ref(area), "area_basis": raster_basis(area), "panel": panel}, digest({
        **scope, "area": dependency, "panel": panel,
    })


def pin_association(owner: AbstractBaseUser, snapshot: CatalogSnapshot,
                     parameters: dict[str, Any]) -> tuple[dict[str, Any], str]:
    expansion = _source(owner, snapshot, parameters["expansion_run_id"], "expansion", "expansion_run_id")
    intensive = _source(owner, snapshot, parameters["intensive_run_id"], "intensive", "intensive_run_id")
    edition = edition_in_snapshot(snapshot, intensive.fixed_inputs["boundary"]["id"])
    codes = county_scope(edition, parameters.get("region_codes", intensive.fixed_inputs["region_codes"]))
    end = parameters["year"]
    years = expansion.available_years
    if (expansion.fixed_inputs["boundary"]["id"] != edition.pk or expansion.available_years[0] == end
            or end not in years or end not in intensive.available_years
            or set(codes) - set(expansion.fixed_inputs["region_codes"]) or set(codes) - set(intensive.fixed_inputs["region_codes"])
            or raster_basis(expansion) != intensive.fixed_inputs["area_basis"]):
        raise AnalysisProblem("dependency_incompatible", "扩张与集约运行的区划、范围、面积口径或年期不兼容。")
    start = years[years.index(end) - 1]
    scope = _scope(edition, codes, parameters["group_set_id"])
    require_panel_originals(intensive.fixed_inputs["panel"])
    dependency = spatial_fingerprint(expansion, snapshot, [start, end])
    return {**scope, "expansion": _source_ref(expansion), "intensive": _source_ref(intensive), "start_year": start,
            "area_basis": raster_basis(expansion)}, digest({**scope, "expansion": dependency,
                                                            "intensive": intensive.dependency_digest})


def evaluation_impact(run: AnalysisRun, snapshot: CatalogSnapshot) -> str:
    fixed = run.fixed_inputs
    parameters = run.parameters
    edition = edition_in_snapshot(snapshot, fixed["boundary"]["id"])
    codes = county_scope(edition, parameters.get("region_codes", fixed["region_codes"]))
    scope = _scope(edition, codes, parameters["group_set_id"])
    if run.kind == "intensive":
        area = load_source(run, fixed["area"])
        panel = pin_panel(snapshot, edition, codes, parameters)
        selected_definitions = run.quality.get("definition_digests", {})
        if selected_definitions:
            # A disappeared definition is not made comparable by a differently defined replacement observation.
            pin_panel(snapshot, edition, codes, {**parameters, "definitions": selected_definitions})
        return digest({**scope, "area": spatial_fingerprint(area, snapshot, parameters["years"]), "panel": panel})
    expansion = load_source(run, fixed["expansion"])
    intensive = load_source(run, fixed["intensive"])
    return digest({**scope, "expansion": spatial_fingerprint(expansion, snapshot, [fixed["start_year"], parameters["year"]]),
                   "intensive": evaluation_impact(intensive, snapshot)})
