"""Read the selected snapshot's WGS84 geography, observations and dictionary."""
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.analysis.catalog_inputs import (
    edition_in_snapshot, evidence_index, feature_json, indicator_entries, panel_choices, query_edition, query_snapshot,
)
from apps.analysis.contracts import AnalysisProblem, handle_problem, next_page, page_slice, query_int, region_code
from apps.analysis.groups import provinces_for
from apps.library.models import BoundaryFeature
from apps.library.panel_units import CANONICAL_NAMES


@api_view(["GET"])
@handle_problem
def regions(request):
    query = request.query_params
    snapshot = query_snapshot(query)
    edition = query_edition(query, snapshot)
    level = query.get("level", "county")
    if level not in ("province", "city", "county"):
        raise AnalysisProblem("invalid_query", "level 必须为 province、city 或 county。")
    parent = query.get("parent")
    if parent is not None:
        region_code(parent, "parent")
    page = query_int(query, "page", default=1)
    response = {"type": "FeatureCollection", "features": [], "count": 0, "next": None,
                "snapshot_id": snapshot.pk, "boundary_edition_id": edition.pk if edition else None}
    if edition is None:
        return Response({**response, "reason": "所选快照没有边界几何。", "province_options": []})
    items = edition.features.filter(level=level).order_by("code")
    if parent is not None:
        if parent.endswith("0000") and level in ("city", "county"):
            items = items.filter(code__startswith=parent[:2])
        else:
            items = items.filter(parent_code=parent)
    count = items.count()
    return Response({**response, "count": count, "next": next_page(page, count),
                     "features": [feature_json(item) for item in items[page_slice(page)]],
                     "reason": "所选边界在此范围没有该层级的几何。" if not count else None,
                     "province_options": provinces_for(edition) if not count or level == "province" else []})


def _choice_query(query, snapshot):
    boundary_id = query_int(query, "boundary_edition_id")
    if boundary_id is not None:
        edition_in_snapshot(snapshot, boundary_id)
    year = query_int(query, "year", hi=9999)
    indicator = query.get("indicator")
    code = query.get("region_code")
    return panel_choices(snapshot, edition_id=boundary_id, years=[year] if year else None,
                         region_codes=[region_code(code)] if code is not None else None,
                         indicators=[indicator] if indicator is not None else None)


@api_view(["GET"])
@handle_problem
def observations(request):
    query = request.query_params
    snapshot = query_snapshot(query)
    page = query_int(query, "page", default=1)
    items = _choice_query(query, snapshot).select_related("fact").order_by("fact__region_code", "fact__year", "fact__indicator_key", "fact_id")
    count = items.count()
    selected = list(items[page_slice(page)])
    evidence = evidence_index({pk for item in selected for pk in item.evidence_ids}, snapshot.pk)
    names = {(edition, code): name for edition, code, name in BoundaryFeature.objects.filter(
        edition_id__in={item.fact.boundary_edition_id for item in selected}, code__in={item.fact.region_code for item in selected},
    ).values_list("edition_id", "code", "name")}
    results = []
    for item in selected:
        fact = item.fact
        results.append({"fact_id": fact.pk, "boundary_edition_id": fact.boundary_edition_id, "year": fact.year,
                        "region_code": fact.region_code, "region_name": names.get((fact.boundary_edition_id, fact.region_code), ""),
                        "indicator_key": fact.indicator_key, "indicator_name": CANONICAL_NAMES.get(fact.indicator_key, fact.indicator_key),
                        "value": fact.value_text, "unit": fact.unit, "definition_digest": fact.definition_digest,
                        "definition": fact.definition, "evidence": [evidence[key] for key in item.evidence_ids if key in evidence]})
    return Response({"snapshot_id": snapshot.pk, "count": count, "next": next_page(page, count), "results": results})


@api_view(["GET"])
@handle_problem
def indicators(request):
    query = request.query_params
    snapshot = query_snapshot(query)
    page = query_int(query, "page", default=1)
    items = indicator_entries(_choice_query(query, snapshot))
    return Response({"snapshot_id": snapshot.pk, "count": len(items), "next": next_page(page, len(items)),
                     "results": items[page_slice(page)]})
