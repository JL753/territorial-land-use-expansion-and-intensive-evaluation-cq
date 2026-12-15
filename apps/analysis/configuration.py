"""Allowed analysis templates, saved plans, and sourced county groups."""
from collections import defaultdict
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import JSONParser
from rest_framework.request import Request
from rest_framework.response import Response

from apps.analysis.catalog_inputs import county_scope, editions, panel_choices, query_edition, query_snapshot
from apps.analysis.configuration_serializers import (
    AnalysisGroupSet, Availability, GroupSetCreate, GroupSetPage, TemplateList,
)
from apps.analysis.contracts import AnalysisProblem, handle_problem, next_page, page_slice, query_int, text
from apps.analysis.datasets import DENSITY_INDICATORS
from apps.analysis.evaluation_inputs import raster_basis
from apps.analysis.groups import BUILTINS, builtin_group, group_item, validate_group
from apps.analysis.methods import CURRENT_METHODS, METHODS
from apps.analysis.models import AnalysisRun, AnalysisScheme, GroupSet
from apps.analysis.parameter_serializers import CREATE_SCHEME, SchemeCreate
from apps.analysis.parameters import templates, validate_parameters
from apps.analysis.run_serializers import SCHEME_BY_KIND, SCHEME_READ, SchemePage
from apps.analysis.serializers import (
    AnalysisError, BOUNDARY, CSRF_HEADER, PAGE, QUERY_ERRORS, SNAPSHOT, WRITE_ERRORS, parse_envelope,
)
from apps.library.models import CatalogSnapshot, RasterScene


@extend_schema(operation_id="analysis_template_list", responses={200: TemplateList, **QUERY_ERRORS})
@api_view(["GET"])
@handle_problem
def template_list(request: Request) -> Response:
    return Response(TemplateList({"results": templates()}).data)


def _raster_inventory(snapshot: CatalogSnapshot) -> list[dict[str, Any]]:
    slots = defaultdict(list)
    scenes = RasterScene.objects.filter(pk__in=snapshot.manifest.get("rasters", [])).annotate(tile_count=Count("tiles"))
    for scene in scenes:
        slots[scene.product, scene.legend_digest, scene.year].append(scene)
    products: dict[tuple[str, str, int], dict[str, Any]] = {}
    for (product, legend_digest, year), candidates in sorted(slots.items()):
        if len(candidates) != 1:
            continue
        scene = candidates[0]
        if not scene.crs or not scene.tile_count or scene.built_class is None:
            continue
        key = (product, legend_digest, scene.built_class)
        item = products.setdefault(key, {"product": product, "legend_digest": legend_digest,
                                         "built_class": scene.built_class, "classes": scene.classes, "years": []})
        item["years"].append(year)
    return list(products.values())


def _dependency_option(run: AnalysisRun) -> dict[str, Any]:
    return {"run_id": run.pk, "kind": run.kind, "title": run.title, "years": run.available_years,
            "boundary_edition_id": run.fixed_inputs["boundary"]["id"], "region_codes": run.fixed_inputs["region_codes"],
            "area_basis": raster_basis(run) if run.kind == "expansion" else run.fixed_inputs["area_basis"]}


def _association_available(expansions, evaluations) -> bool:
    for expansion in expansions:
        counties = set(expansion["region_codes"])
        end_years = set(expansion["years"][1:])
        for intensive in evaluations:
            if (expansion["boundary_edition_id"] == intensive["boundary_edition_id"]
                    and expansion["area_basis"] == intensive["area_basis"]
                    and end_years.intersection(intensive["years"]) and counties.intersection(intensive["region_codes"])):
                return True
    return False


@extend_schema(operation_id="analysis_availability", parameters=[SNAPSHOT],
               description="Real inventory and missing prerequisites for the three templates in the selected snapshot. "
                           "Dependency options are limited to the session user's completed runs.",
               responses={200: Availability, **QUERY_ERRORS})
@api_view(["GET"])
@handle_problem
def availability(request: Request) -> Response:
    snapshot = query_snapshot(request.query_params)
    boundaries = [{"id": row.pk, "boundary_edition_id": row.pk, "label": row.label, "vintage": row.vintage,
                   "county_count": row.counties} for row in editions(snapshot).annotate(counties=Count("features", filter=Q(features__level="county")))]
    products = _raster_inventory(snapshot)
    panel_years = sorted(set(panel_choices(snapshot).values_list("fact__year", flat=True)))
    panel_indicators = sorted(set(panel_choices(snapshot, indicators=DENSITY_INDICATORS)
                                  .filter(fact__definition__scope="whole_region")
                                  .values_list("fact__indicator_key", flat=True)))
    expansion_reasons = []
    if not any(row["county_count"] for row in boundaries):
        expansion_reasons.append("缺少可用县级边界。")
    if not any(len(item["years"]) >= 2 for item in products):
        expansion_reasons.append("同一产品、分类体系及目标类至少需要两个可唯一选择的年份。")
    options = [_dependency_option(row) for row in AnalysisRun.objects.filter(
        owner=request.user, snapshot=snapshot, job__status="succeeded", kind__in=("expansion", "intensive"),
    )]
    expanded = [item for item in options if item["kind"] == "expansion"]
    evaluated = [item for item in options if item["kind"] == "intensive"]
    intensive_reasons = []
    if not panel_years:
        intensive_reasons.append("缺少统计面板观察。")
    if not expanded:
        intensive_reasons.append("缺少本快照已完成的单期面积来源。")
    elif panel_years and not any(panel_choices(
        snapshot, edition_id=row["boundary_edition_id"], years=row["years"], region_codes=row["region_codes"],
        indicators=DENSITY_INDICATORS,
    ).filter(fact__definition__scope="whole_region").exists() for row in expanded):
        intensive_reasons.append("本快照没有与已完成面积来源匹配的全县统计观察。")
    association_reasons = []
    if not _association_available(expanded, evaluated):
        association_reasons.append("须有同快照、范围和年期兼容的已完成扩张与集约运行。")
    flags = []
    for kind, reasons in (("expansion", expansion_reasons), ("intensive", intensive_reasons), ("association", association_reasons)):
        if (kind, CURRENT_METHODS[kind]) not in METHODS:
            reasons.append("当前方法不可执行。")
        flags.append({"kind": kind, "available": not reasons, "reasons": reasons})
    return Response(Availability({"snapshot_id": snapshot.pk, "boundary_editions": boundaries, "raster_products": products,
                                  "panel_years": panel_years, "panel_indicators": panel_indicators, "runs": options, "templates": flags}).data)


def _save_version(model, owner, name: str, **fields):
    for _ in range(3):
        latest = model.objects.filter(owner=owner, name=name).order_by("-version").values_list("version", flat=True).first() or 0
        try:
            with transaction.atomic():
                return model.objects.create(owner=owner, name=name, version=latest + 1, **fields)
        except IntegrityError:
            if not model.objects.filter(owner=owner, name=name, version=latest + 1).exists():
                raise
    raise AnalysisProblem("version_conflict", "方案或分组集同时被修改，请重试。", status=409)


def _scheme_item(row: AnalysisScheme) -> dict[str, Any]:
    return {"id": row.pk, "name": row.name, "version": row.version, "kind": row.kind, "parameters": row.parameters}


@extend_schema(methods=["GET"], operation_id="analysis_scheme_list", parameters=[PAGE], responses={200: SchemePage, **QUERY_ERRORS})
@extend_schema(methods=["POST"], operation_id="analysis_scheme_create", parameters=[CSRF_HEADER], request=CREATE_SCHEME,
               description="Each save appends an immutable version with validated allowed parameters.",
               responses={201: SCHEME_READ, 400: AnalysisError, **WRITE_ERRORS})
@api_view(["GET", "POST"])
@parser_classes([JSONParser])
@handle_problem
def schemes(request: Request) -> Response:
    if request.method == "POST":
        body = parse_envelope(SchemeCreate, request.data)
        parameters = validate_parameters(body["kind"], body["parameters"])
        row = _save_version(AnalysisScheme, request.user, text(body["name"], "name"), kind=body["kind"], parameters=parameters)
        return Response(SCHEME_BY_KIND[row.kind](_scheme_item(row)).data, status=201)
    page = query_int(request.query_params, "page", default=1)
    items = AnalysisScheme.objects.filter(owner=request.user)
    count = items.count()
    return Response(SchemePage({"count": count, "next": next_page(page, count),
                                "results": [_scheme_item(row) for row in items[page_slice(page)]]}).data)


@extend_schema(methods=["GET"], operation_id="analysis_group_set_list", parameters=[SNAPSHOT, BOUNDARY, PAGE],
               description="Built-in province and four-region groupings are synthesized from the edition; "
                           "registered group sets must cite a source. Overlapping memberships are not merged.",
               responses={200: GroupSetPage, **QUERY_ERRORS})
@extend_schema(methods=["POST"], operation_id="analysis_group_set_create", parameters=[CSRF_HEADER], request=GroupSetCreate,
               responses={201: AnalysisGroupSet, 400: AnalysisError, 404: AnalysisError, 409: AnalysisError,
                          403: WRITE_ERRORS[403]})
@api_view(["GET", "POST"])
@parser_classes([JSONParser])
@handle_problem
def group_sets(request: Request) -> Response:
    if request.method == "POST":
        row = _save_version(GroupSet, request.user, **validate_group(request.data))
        return Response(group_item(row), status=201)
    snapshot = query_snapshot(request.query_params)
    edition = query_edition(request.query_params, snapshot)
    page = query_int(request.query_params, "page", default=1)
    builtins, custom = [], []
    if edition is not None:
        codes = sorted(edition.features.filter(level="county").values_list("code", flat=True))
        builtins = [builtin_group(group_id, edition, codes) for group_id in BUILTINS] if codes else []
        custom = [group_item(row) for row in GroupSet.objects.filter(boundary_edition=edition)]
    results = [*builtins, *custom]
    return Response(GroupSetPage({"count": len(results), "next": next_page(page, len(results)),
                                  "results": results[page_slice(page)]}).data)
