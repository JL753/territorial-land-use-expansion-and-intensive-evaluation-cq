"""目录与导入的 HTTP API：当前指针、目录列表、核对决议、批次与版本管理。

全部视图走 DRF 默认认证（ProjectSessionAuthentication + IsAuthenticated）；
归档与批次是项目共享读，上传续传与批次重试限所有者。目录只读清单引用的
选择/证据/边界版本/栅格场景，绝不读旧 Region.geom。
"""
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Count, F, Q
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.library import schema as library_schema

from apps.api.errors import json_error
from apps.jobs import worker
from apps.library import import_pipeline, review
from apps.library.catalog import panel_key_digest, partition_key_for
from apps.library.import_receipts import conflict_choice
from apps.library.models import (
    BoundaryEdition,
    BoundaryFeature,
    CatalogHead,
    CatalogSnapshot,
    Evidence,
    HeadEvent,
    ImportBatch,
    ImportRequest,
    LibraryConflict,
    PanelChoice,
    PanelPartition,
    PanelFact,
    RasterScene,
    TerrainSurface,
)
from apps.library.panel_units import CANONICAL_NAMES
from apps.library.archive import ArchiveStore
from apps.library.terrain import read_terrain_grid
from apps.library.uploads import library_root
from rasterio.errors import RasterioIOError
from apps.library.publish import StaleCatalog, update_head
from apps.library.serializers import (
    ExpectedRevisionSerializer,
    ImportCreateSerializer,
    ResolveSerializer,
)

PAGE_SIZE = 20


def _parse_int(value, name):
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(name) from None


def _evidence_index(evidence_ids):
    return {row.pk: {
        "id": row.pk, "asset_sha256": row.asset_id, "location": row.location,
        "raw_text": row.raw_text, "raw_unit": row.raw_unit,
        "conversion": row.conversion, "rule_version": row.rule_version,
    } for row in Evidence.objects.filter(pk__in=set(evidence_ids))}


def _evidence_rows(evidence_ids):
    index = _evidence_index(evidence_ids)
    return [index[pk] for pk in evidence_ids if pk in index]


def _page_number(request):
    page = _parse_int(request.query_params.get("page", 1), "page")
    if not 1 <= page <= 1_000_000:
        raise ValueError("page")
    return page


def _page_slice(page):
    return slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)


def _page_response(count, page, results, **context):
    return Response({**context, "count": count, "next": page + 1 if page * PAGE_SIZE < count else None,
                     "results": results})


# —— 当前指针与目录 ——

@extend_schema(responses={200: library_schema.CatalogHeadSerializer, **library_schema.AUTH_ERRORS})
@api_view(["GET"])
def catalog_current(request):
    head = CatalogHead.objects.select_related("snapshot").get(pk=1)
    return Response({"snapshot_id": head.snapshot_id, "revision": head.revision})


def _snapshot_or_404(snapshot_id, default):
    if snapshot_id is None:
        return default
    try:
        return CatalogSnapshot.objects.get(pk=int(snapshot_id))
    except (TypeError, ValueError, CatalogSnapshot.DoesNotExist):
        return None


def _panel_page(snapshot, year, page):
    partition_ids = [pk for pk in snapshot.manifest.get("panel", {}).values() if pk is not None]
    choices = PanelChoice.objects.filter(partition_id__in=partition_ids)
    if year is not None:
        choices = choices.filter(fact__year=year)
    coverage = choices.aggregate(facts=Count("pk"), regions=Count("fact__region_code", distinct=True),
                                 indicators=Count("fact__indicator_key", distinct=True))
    coverage["years"] = list(choices.order_by("fact__year").values_list("fact__year", flat=True).distinct())
    selected = list(choices.select_related("fact__boundary_edition").order_by(
        "fact__region_code", "fact__year", "fact__indicator_key", "fact_id", "pk",
    )[_page_slice(page)])
    evidence = _evidence_index(pk for choice in selected for pk in choice.evidence_ids)
    names = {(edition, code): name for edition, code, name in BoundaryFeature.objects.filter(
        edition_id__in={choice.fact.boundary_edition_id for choice in selected},
        code__in={choice.fact.region_code for choice in selected},
    ).values_list("edition_id", "code", "name")}
    items = []
    for choice in selected:
        fact, edition = choice.fact, choice.fact.boundary_edition
        items.append({
            "fact_id": fact.id, "region_code": fact.region_code,
            "region_name": names.get((edition.id, fact.region_code), ""),
            "boundary_edition_id": edition.id, "boundary_label": edition.label,
            "boundary_vintage": edition.vintage, "year": fact.year,
            "indicator_key": fact.indicator_key,
            "indicator_name": CANONICAL_NAMES.get(fact.indicator_key, fact.indicator_key),
            "value": fact.value_text, "unit": fact.unit, "definition_digest": fact.definition_digest,
            "definition": fact.definition,
            "evidence": [evidence[pk] for pk in choice.evidence_ids if pk in evidence],
        })
    return coverage["facts"], items, coverage


def _boundary_page(snapshot, page):
    editions = BoundaryEdition.objects.filter(pk__in=snapshot.manifest.get("boundaries", []))
    count = editions.count()
    selected = editions.annotate(
        feature_count=Count("features"),
        county_count=Count("features", filter=Q(features__level="county")),
    ).order_by("pk")[_page_slice(page)]
    results = []
    for edition in selected:
        # Catalog shows the dataset source and a bounded sample of located evidence.
        evidence_ids = [edition.source_evidence_id] if edition.source_evidence_id is not None else []
        evidence_ids.extend(edition.features.exclude(evidence=None).order_by("code").values_list("evidence_id", flat=True)[:5])
        results.append({
            "edition_id": edition.id, "label": edition.label, "vintage": edition.vintage,
            "digest": edition.digest, "feature_count": edition.feature_count,
            "county_count": edition.county_count, "evidence": _evidence_rows(evidence_ids),
        })
    return count, results, {"editions": count}


def _raster_page(snapshot, year, page):
    scenes = RasterScene.objects.filter(pk__in=snapshot.manifest.get("rasters", []))
    if year is not None:
        scenes = scenes.filter(year=year)
    count = scenes.count()
    years = list(scenes.order_by("year").values_list("year", flat=True).distinct())
    selected = scenes.annotate(tile_count=Count("tiles")).order_by("product", "year", "pk")[_page_slice(page)]
    results = []
    for scene in selected:
        evidence_ids = [scene.evidence_id] if scene.evidence_id is not None else []
        evidence_ids.extend(scene.tiles.exclude(evidence=None).values_list("evidence_id", flat=True)[:20])
        results.append({
            "scene_id": scene.id, "product": scene.product, "year": scene.year,
            "classes": {int(code): label for code, label in (scene.classes or {}).items()},
            "built_class": scene.built_class, "crs": scene.crs, "nodata": scene.nodata,
            "tile_count": scene.tile_count, "evidence": _evidence_rows(evidence_ids),
        })
    return count, results, {"scenes": count, "years": years}


@extend_schema(parameters=[library_schema.KIND_PARAMETER, library_schema.YEAR_PARAMETER,
                           library_schema.PAGE_PARAMETER, library_schema.SNAPSHOT_PARAMETER],
               responses={200: library_schema.catalog_page, **library_schema.AUTH_ERRORS,
                          400: library_schema.ErrorEnvelopeSerializer, 404: library_schema.ErrorEnvelopeSerializer})
@api_view(["GET"])
def catalog_listing(request):
    kind = request.query_params.get("kind")
    if kind not in ("panel", "boundary", "raster", "terrain"):
        return json_error("invalid_query", "kind 必须是 panel/boundary/raster/terrain。", status=400,
                          fields={"kind": kind})
    year = None
    if request.query_params.get("year"):
        try:
            year = _parse_int(request.query_params.get("year"), "year")
        except ValueError:
            return json_error("invalid_query", "year 必须是整数。", status=400)
    try:
        page = _page_number(request)
    except ValueError:
        return json_error("invalid_query", "page 必须是范围内的正整数。", status=400)
    head = CatalogHead.objects.select_related("snapshot").get(pk=1)
    snapshot = _snapshot_or_404(request.query_params.get("snapshot_id"), head.snapshot)
    if snapshot is None:
        return json_error("unknown_snapshot", "快照不存在。", status=404)
    if kind == "panel":
        count, results, coverage = _panel_page(snapshot, year, page)
    elif kind == "boundary":
        count, results, coverage = _boundary_page(snapshot, page)
    elif kind == "raster":
        count, results, coverage = _raster_page(snapshot, year, page)
    else:
        count, results, coverage = _terrain_page(snapshot, page)
    return _page_response(count, page, results, snapshot_id=snapshot.id, coverage=coverage)


def _terrain_page(snapshot, page):
    surfaces = TerrainSurface.objects.filter(pk__in=snapshot.manifest.get("terrain", []))
    count = surfaces.count()
    selected = surfaces.select_related("asset").order_by("product", "vintage", "pk")[_page_slice(page)]
    results = []
    for surface in selected:
        evidence_ids = [surface.evidence_id] if surface.evidence_id is not None else []
        results.append({
            "surface_id": surface.id, "product": surface.product, "vintage": surface.vintage,
            "crs": surface.crs, "width": surface.width, "height": surface.height,
            "bounds_wgs84": surface.bounds_wgs84, "vertical_unit": surface.vertical_unit,
            "vertical_datum": surface.vertical_datum, "min_elevation": surface.min_elevation,
            "max_elevation": surface.max_elevation, "mean_elevation": surface.mean_elevation,
            "valid_pixels": surface.valid_pixels, "source_title": surface.source_title,
            "source_url": surface.source_url, "license": surface.license,
            "asset_sha256": surface.asset_id, "evidence": _evidence_rows(evidence_ids),
        })
    return count, results, {"surfaces": count}


@extend_schema(parameters=[library_schema.SNAPSHOT_PARAMETER, library_schema.TERRAIN_DIMENSION_PARAMETER],
               responses={200: library_schema.TerrainGridSerializer, **library_schema.AUTH_ERRORS,
                          400: library_schema.ErrorEnvelopeSerializer, 404: library_schema.ErrorEnvelopeSerializer})
@api_view(["GET"])
def terrain_grid(request, surface_id):
    try:
        max_dimension = _parse_int(request.query_params.get("max_dimension", 257), "max_dimension")
        if not 65 <= max_dimension <= 513:
            raise ValueError("max_dimension")
    except (TypeError, ValueError):
        return json_error("invalid_query", "max_dimension 必须是 65–513 的整数。", status=400)
    head = CatalogHead.objects.select_related("snapshot").get(pk=1)
    snapshot = _snapshot_or_404(request.query_params.get("snapshot_id"), head.snapshot)
    if snapshot is None:
        return json_error("unknown_snapshot", "快照不存在。", status=404)
    if surface_id not in set(snapshot.manifest.get("terrain", [])):
        return json_error("unknown_terrain", "该 DEM 不属于所选资料快照。", status=404)
    surface = TerrainSurface.objects.filter(pk=surface_id).first()
    if surface is None:
        return json_error("unknown_terrain", "DEM 记录不存在。", status=404)
    try:
        result = read_terrain_grid(surface, ArchiveStore(library_root()), max_dimension=max_dimension)
    except (OSError, ValueError, RasterioIOError):
        return json_error("terrain_unavailable", "DEM 原件无法读取或无法生成预览网格。", status=422)
    result["snapshot_id"] = snapshot.id
    return Response(result, headers={"Cache-Control": "private, max-age=300"})


# —— 核对 ——

def _conflict_current(conflict, head_snapshot):
    if conflict.current_fact is None:
        return None
    partition_key = partition_key_for(
        boundary_edition_id=conflict.boundary_edition_id,
        province_code=conflict.region_code[:2], year=conflict.year,
    )
    partition_id = head_snapshot.manifest.get("panel", {}).get(partition_key)
    evidence_ids = []
    if partition_id is not None:
        choice = PanelChoice.objects.filter(
            partition_id=partition_id, key_digest=panel_key_digest(
                region_code=conflict.region_code,
                boundary_edition_id=conflict.boundary_edition_id,
                year=conflict.year, indicator_key=conflict.indicator_key,
                definition_digest=conflict.definition_digest,
            ),
        ).first()
        if choice is not None and choice.fact_id == conflict.current_fact_id:
            evidence_ids = list(choice.evidence_ids or [])
    return {
        "fact_id": conflict.current_fact.id,
        "value_text": conflict.current_fact.value_text,
        "evidence_ids": evidence_ids,
        "evidence": _evidence_rows(evidence_ids),
    }


@extend_schema(parameters=[library_schema.PAGE_PARAMETER],
               responses={200: library_schema.ConflictPageSerializer, **library_schema.AUTH_ERRORS,
                          400: library_schema.ErrorEnvelopeSerializer})
@api_view(["GET"])
def conflict_list(request):
    try:
        page = _page_number(request)
    except ValueError:
        return json_error("invalid_query", "page 必须是范围内的正整数。", status=400)
    head = CatalogHead.objects.select_related("snapshot").get(pk=1)
    conflicts = (
        LibraryConflict.objects.filter(status="pending")
        .select_related("current_fact", "boundary_edition").order_by("created_at")
    )
    count = conflicts.count()
    conflicts = list(conflicts[(page - 1) * PAGE_SIZE : page * PAGE_SIZE])
    facts_by_id = PanelFact.objects.in_bulk({c["fact_id"] for conflict in conflicts for c in conflict.candidates})
    items = []
    for conflict in conflicts:
        live = conflict_choice(head.snapshot, conflict)
        applicable = (conflict.boundary_edition_id in head.snapshot.manifest.get("boundaries", [])
                      and (live.fact_id if live is not None else None) == conflict.current_fact_id)
        items.append({
            "conflict_id": conflict.pk,
            "region_code": conflict.region_code,
            "boundary_edition_id": conflict.boundary_edition_id,
            "boundary_label": conflict.boundary_edition.label,
            "year": conflict.year,
            "indicator_key": conflict.indicator_key,
            "definition_digest": conflict.definition_digest,
            "unit": conflict.unit,
            "status": conflict.status,
            "applicable": applicable,
            "current": _conflict_current(conflict, head.snapshot),
            "candidates": [
                {
                    "fact_id": entry.get("fact_id"),
                    "value_text": (
                        facts_by_id[entry.get("fact_id")].value_text
                        if entry.get("fact_id") in facts_by_id else None
                    ),
                    "evidence_ids": list(entry.get("evidence_ids") or []),
                    "evidence": _evidence_rows(entry.get("evidence_ids") or []),
                }
                for entry in (conflict.candidates or [])
            ],
        })
    return _page_response(count, page, items, snapshot_id=head.snapshot_id, revision=head.revision)


@extend_schema(request=ResolveSerializer, parameters=[library_schema.CSRF_PARAMETER],
               responses={200: library_schema.ResolutionSerializer, **library_schema.WRITE_ERRORS,
                          404: library_schema.ErrorEnvelopeSerializer, 409: library_schema.ErrorEnvelopeSerializer})
@api_view(["POST"])
def resolve_conflict(request, conflict_id):
    conflict = LibraryConflict.objects.select_related("current_fact").filter(pk=conflict_id).first()
    if conflict is None:
        return json_error("unknown_conflict", "核对项不存在。", status=404)
    serializer = ResolveSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    try:
        result = review.apply_resolution(
            conflict=conflict, decision=data["decision"],
            candidate_id=data["candidate_id"], expected_revision=data["expected_revision"],
            reason=data["reason"], actor=request.user,
        )
    except review.ReviewProblem as exc:
        return json_error(exc.code, exc.message, status=exc.status, fields=exc.fields)
    except StaleCatalog:
        head = CatalogHead.objects.select_related("snapshot").get(pk=1)
        return json_error("stale_catalog", "目录已变化。", status=409,
                          fields={"current_revision": head.revision})
    return Response(result)


# —— 导入请求与批次 ——

@extend_schema(request=ImportCreateSerializer, parameters=[library_schema.CSRF_PARAMETER],
               responses={202: library_schema.BatchTicketSerializer, **library_schema.WRITE_ERRORS,
                          404: library_schema.ErrorEnvelopeSerializer, 409: library_schema.ErrorEnvelopeSerializer})
@api_view(["POST"])
def create_import(request):
    serializer = ImportCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    try:
        upload_ids, declarations, mappings = import_pipeline.validate_import_body(
            request_id=data["request_id"], upload_ids=data["upload_ids"],
            declarations=data.get("declarations"), mappings=data.get("mappings"),
            reapply=data.get("reapply", False), expected_revision=data.get("expected_revision"),
        )
    except import_pipeline.ImportProblem as exc:
        return json_error(exc.code, exc.message, status=exc.status, fields=exc.fields)
    reapply = bool(data.get("reapply", False))
    expected_revision = data.get("expected_revision")
    request_digest = import_pipeline.compute_request_digest(
        request_id=data["request_id"], upload_ids=upload_ids, declarations=declarations,
        mappings=mappings, reapply=reapply, expected_revision=expected_revision,
    )
    existing = (
        ImportRequest.objects.filter(owner=request.user, request_id=data["request_id"])
        .select_related("batch").first()
    )
    if existing is not None:
        if existing.request_digest != request_digest:
            return json_error(
                "import_request_conflict", "同一 request_id 已用不同内容提交。", status=409,
                fields={"request_id": str(data["request_id"]), "batch_id": existing.batch_id},
            )
        return Response({
            "batch_id": existing.batch_id,
            "job_id": str(existing.batch.job_id) if existing.batch.job_id else None,
        }, status=202)
    try:
        sessions = import_pipeline.validate_import_state(
            user=request.user, upload_ids=upload_ids, declarations=declarations,
        )
    except import_pipeline.ImportProblem as exc:
        return json_error(exc.code, exc.message, status=exc.status, fields=exc.fields)
    input_digest = import_pipeline.compute_input_digest(
        sessions=sessions, upload_ids=upload_ids, declarations=declarations, mappings=mappings,
    )
    for attempt in range(import_pipeline.RETRY_ATTEMPTS):
        try:
            result = import_pipeline.queue_import(
                owner=request.user, request_id=str(data["request_id"]),
                request_digest=request_digest, input_digest=input_digest,
                upload_ids=upload_ids, declarations=declarations, mappings=mappings,
                rule_version=import_pipeline.RULE_VERSION,
                reapply=reapply, expected_revision=expected_revision,
            )
            return Response(result, status=202)
        except IntegrityError:
            import_pipeline.retry_pause(attempt)
        except OperationalError as exc:
            if not import_pipeline.is_busy(exc):
                raise
            import_pipeline.retry_pause(attempt)
        except import_pipeline.ImportProblem as exc:
            return json_error(exc.code, exc.message, status=exc.status, fields=exc.fields)
        except import_pipeline.ImportRequestConflict as exc:
            return json_error("import_request_conflict", str(exc), status=409)
        except StaleCatalog as exc:
            head = CatalogHead.objects.select_related("snapshot").get(pk=1)
            return json_error("stale_catalog", str(exc), status=409,
                              fields={"current_revision": head.revision})
        except import_pipeline.ReapplyRequired as exc:
            return json_error("reapply_required", str(exc), status=409, fields=exc.fields)
    return json_error("import_transient", "并发提交冲突，请稍后重试。", status=409)


def _batch_data(batch, viewer):
    owned = batch.owner_id == viewer.pk
    job = batch.job
    return {
        "batch_id": batch.pk, "status": batch.status, "summary": batch.counts,
        "issues": batch.issue_refs, "result_snapshot_id": batch.result_snapshot_id,
        "job_id": str(job.pk) if job and job.owner_id == viewer.pk else None,
        "upload_ids": batch.upload_ids if owned else [],
        "created_at": batch.created_at.isoformat(), "can_reopen": owned,
        "can_retry": bool(owned and job and job.owner_id == viewer.pk and batch.status == job.status == "failed"
                          and worker.retryable(job)),
    }


@extend_schema(parameters=[library_schema.PAGE_PARAMETER],
               responses={200: library_schema.BatchPageSerializer, **library_schema.AUTH_ERRORS,
                          400: library_schema.ErrorEnvelopeSerializer})
@api_view(["GET"])
def import_history(request):
    try:
        page = _page_number(request)
    except ValueError:
        return json_error("invalid_query", "page 必须是范围内的正整数。", status=400)
    batches = ImportBatch.objects.select_related("job").order_by("-created_at", "-pk")
    count = batches.count()
    return _page_response(count, page, [_batch_data(batch, request.user) for batch in batches[_page_slice(page)]])


@extend_schema(responses={200: library_schema.BatchDataSerializer, **library_schema.AUTH_ERRORS,
                          404: library_schema.ErrorEnvelopeSerializer})
@api_view(["GET"])
def import_detail(request, batch_id):
    batch = ImportBatch.objects.select_related("job").filter(pk=batch_id).first()
    if batch is None:
        return json_error("unknown_batch", "导入批次不存在。", status=404)
    return Response(_batch_data(batch, request.user))


@extend_schema(request=None, parameters=[library_schema.CSRF_PARAMETER],
               responses={202: library_schema.BatchTicketSerializer, **library_schema.AUTH_ERRORS,
                          404: library_schema.ErrorEnvelopeSerializer, 409: library_schema.ErrorEnvelopeSerializer})
@api_view(["POST"])
def retry_import(request, batch_id):
    batch = ImportBatch.objects.select_related("job").filter(pk=batch_id).first()
    if batch is None:
        return json_error("unknown_batch", "导入批次不存在。", status=404)
    job = batch.job
    if job is None:
        return json_error("import_not_retryable", "批次没有可重试的任务。", status=409,
                          fields={"batch_id": batch.pk, "status": batch.status})
    if batch.owner_id != request.user.pk or job.owner_id != request.user.pk:
        return json_error("forbidden", "无权重试该批次。", status=403)
    if batch.status != "failed" or job.status != "failed" or not worker.retryable(job):
        return json_error("import_not_retryable", "当前批次不能按原输入重试；改口径请用原件发新请求。",
                          status=409, fields={"batch_id": batch.pk, "status": batch.status})
    if not worker.retry(job):
        return json_error("job_retry_conflict", "任务状态已变化或有相同的输入正在处理。", status=409,
                          fields={"job_id": str(job.pk)})
    return Response({"batch_id": batch.pk, "job_id": str(job.pk)}, status=202)


# —— 版本 ——

@extend_schema(parameters=[library_schema.PAGE_PARAMETER],
               responses={200: library_schema.VersionPageSerializer, **library_schema.AUTH_ERRORS,
                          400: library_schema.ErrorEnvelopeSerializer})
@api_view(["GET"])
def version_list(request):
    try:
        page = _page_number(request)
    except ValueError:
        return json_error("invalid_query", "page 必须是范围内的正整数。", status=400)
    head = CatalogHead.objects.get(pk=1)
    snapshots = CatalogSnapshot.objects.select_related("actor").order_by("created_at", "pk")
    count = snapshots.count()
    selected = list(snapshots[_page_slice(page)])
    creation, latest = {}, {}
    for event in HeadEvent.objects.filter(after_snapshot_id__in=[item.pk for item in selected],
                                           revision__lte=head.revision).order_by("revision", "pk"):
        if event.action in {"publish", "resolve"}:
            creation.setdefault(event.after_snapshot_id, event)
        latest[event.after_snapshot_id] = event.revision
    items = []
    for snapshot in selected:
        event = creation.get(snapshot.pk)
        items.append({
            "snapshot_id": snapshot.id,
            "revision": event.revision if event else 0,
            "created_at": snapshot.created_at.isoformat(),
            "actor": snapshot.actor.get_username() if snapshot.actor_id else None,
            "action": event.action if event else None,
            "summary": event.reason if event else "",
            "last_activated_revision": latest.get(snapshot.pk, 0),
        })
    return _page_response(count, page, items, snapshot_id=head.snapshot_id, revision=head.revision,
                          rollback_target_id=_rollback_target_id(head))


def _rollback_target_id(head):
    return (HeadEvent.objects.filter(revision__lte=head.revision, after_snapshot_id=head.snapshot_id,
                                     before_snapshot__isnull=False)
            .exclude(before_snapshot_id=F("after_snapshot_id")).order_by("-revision", "-pk")
            .values_list("before_snapshot_id", flat=True).first())


def _choice_detail(choice):
    fact = choice.fact
    return {
        "key_digest": choice.key_digest, "fact_id": fact.id,
        "region_code": fact.region_code, "boundary_edition_id": fact.boundary_edition_id,
        "year": fact.year, "indicator_key": fact.indicator_key,
        "value": fact.value_text, "unit": fact.unit,
        "evidence_ids": list(choice.evidence_ids or []),
    }


@extend_schema(parameters=[library_schema.OTHER_PARAMETER],
               responses={200: library_schema.VersionDiffSerializer, **library_schema.AUTH_ERRORS,
                          400: library_schema.ErrorEnvelopeSerializer, 404: library_schema.ErrorEnvelopeSerializer})
@api_view(["GET"])
def version_diff(request, snapshot_id):
    other_id = request.query_params.get("other")
    try:
        other_id = int(other_id)
    except (TypeError, ValueError):
        return json_error("invalid_query", "other 必须是快照 ID。", status=400, fields={"other": other_id})
    target = CatalogSnapshot.objects.filter(pk=snapshot_id).first()
    other = CatalogSnapshot.objects.filter(pk=other_id).first()
    if target is None:
        return json_error("unknown_snapshot", "目标快照不存在。", status=404)
    if other is None:
        return json_error("unknown_snapshot", "对比快照不存在。", status=404)
    target_panel = target.manifest.get("panel", {})
    other_panel = other.manifest.get("panel", {})
    partition_ids = {
        value for value in list(target_panel.values()) + list(other_panel.values())
        if value is not None
    }
    partitions = {
        partition.pk: partition
        for partition in PanelPartition.objects.filter(pk__in=partition_ids)
    }
    changed_keys = [key for key in sorted(set(target_panel) | set(other_panel))
                    if target_panel.get(key) != other_panel.get(key)]
    changed_ids = {panel[key] for key in changed_keys for panel in (target_panel, other_panel) if panel.get(key)}
    by_partition = {}
    for choice in PanelChoice.objects.filter(partition_id__in=changed_ids).select_related("fact"):
        by_partition.setdefault(choice.partition_id, {})[choice.key_digest] = choice
    # 方向：从 other 到目标快照。不把增加独立证据误报成数值修订。
    added, revised, removed, sources_changed = [], [], [], []
    for key in changed_keys:
        target_choices = by_partition.get(target_panel.get(key), {})
        other_choices = by_partition.get(other_panel.get(key), {})
        for key_digest in sorted(set(target_choices) | set(other_choices)):
            before = other_choices.get(key_digest)
            after = target_choices.get(key_digest)
            if after is None:
                removed.append(_choice_detail(before))
            elif before is None:
                added.append(_choice_detail(after))
            elif before.fact_id != after.fact_id:
                revised.append({**_choice_detail(after), "previous": _choice_detail(before)})
            elif set(before.evidence_ids) != set(after.evidence_ids):
                sources_changed.append({**_choice_detail(after), "previous": _choice_detail(before)})
    def period_set(manifest):
        result = set()
        for partition_id in manifest.get("panel", {}).values():
            if partition_id is None:
                continue
            partition = partitions.get(partition_id)
            if partition is not None:
                result.add((partition.boundary_edition_id, partition.year))
        return result

    target_periods, other_periods = period_set(target.manifest), period_set(other.manifest)
    return Response({
        "base_snapshot_id": target.id,
        "other_snapshot_id": other.id,
        "panel": {"added": added, "revised": revised, "removed": removed, "sources_changed": sources_changed},
        "boundaries": {
            "added": sorted(set(target.manifest.get("boundaries", [])) - set(other.manifest.get("boundaries", []))),
            "removed": sorted(set(other.manifest.get("boundaries", [])) - set(target.manifest.get("boundaries", []))),
        },
        "rasters": {
            "added": sorted(set(target.manifest.get("rasters", [])) - set(other.manifest.get("rasters", []))),
            "removed": sorted(set(other.manifest.get("rasters", [])) - set(target.manifest.get("rasters", []))),
        },
        "terrain": {
            "added": sorted(set(target.manifest.get("terrain", [])) - set(other.manifest.get("terrain", []))),
            "removed": sorted(set(other.manifest.get("terrain", [])) - set(target.manifest.get("terrain", []))),
        },
        "periods": {
            "added": sorted([list(item) for item in target_periods - other_periods]),
            "removed": sorted([list(item) for item in other_periods - target_periods]),
        },
    })


@extend_schema(request=ExpectedRevisionSerializer, parameters=[library_schema.CSRF_PARAMETER],
               responses={200: library_schema.SnapshotResultSerializer, **library_schema.WRITE_ERRORS,
                          404: library_schema.ErrorEnvelopeSerializer, 409: library_schema.ErrorEnvelopeSerializer})
@api_view(["POST"])
def activate_version(request, snapshot_id):
    snapshot = CatalogSnapshot.objects.filter(pk=snapshot_id).first()
    if snapshot is None:
        return json_error("unknown_snapshot", "快照不存在。", status=404)
    serializer = ExpectedRevisionSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    expected_revision = serializer.validated_data["expected_revision"]
    try:
        with transaction.atomic():
            head = CatalogHead.objects.select_related("snapshot").get(pk=1)
            if head.revision != expected_revision:
                raise StaleCatalog("catalog has changed")
            if head.snapshot_id == snapshot.id:
                return Response({"snapshot_id": snapshot.id, "revision": head.revision})
            revision = update_head(expected_revision=expected_revision, target_id=snapshot.id)
            HeadEvent.objects.create(
                before_snapshot=head.snapshot, after_snapshot=snapshot, revision=revision,
                action="activate", reason=f"激活快照 #{snapshot.id}", actor=request.user,
            )
    except StaleCatalog:
        head = CatalogHead.objects.select_related("snapshot").get(pk=1)
        return json_error("stale_catalog", "目录已变化。", status=409,
                          fields={"current_revision": head.revision})
    return Response({"snapshot_id": snapshot.id, "revision": revision})


@extend_schema(request=ExpectedRevisionSerializer, parameters=[library_schema.CSRF_PARAMETER],
               responses={200: library_schema.SnapshotResultSerializer, **library_schema.WRITE_ERRORS,
                          409: library_schema.ErrorEnvelopeSerializer})
@api_view(["POST"])
def rollback_version(request):
    serializer = ExpectedRevisionSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    expected_revision = serializer.validated_data["expected_revision"]
    try:
        with transaction.atomic():
            head = CatalogHead.objects.select_related("snapshot").get(pk=1)
            if head.revision != expected_revision:
                raise StaleCatalog("catalog has changed")
            target_id = _rollback_target_id(head)
            if target_id is None:
                return json_error("rollback_unavailable", "没有可回滚的活动转换。", status=409)
            target = CatalogSnapshot.objects.filter(pk=target_id).first()
            if target is None:
                return json_error("rollback_unavailable", "回滚目标快照缺失。", status=409)
            revision = update_head(expected_revision=expected_revision, target_id=target.id)
            HeadEvent.objects.create(
                before_snapshot=head.snapshot, after_snapshot=target, revision=revision,
                action="rollback", reason=f"回滚至快照 #{target.id}", actor=request.user,
            )
    except StaleCatalog:
        head = CatalogHead.objects.select_related("snapshot").get(pk=1)
        return json_error("stale_catalog", "目录已变化。", status=409,
                          fields={"current_revision": head.revision})
    return Response({
        "target_snapshot_id": target.id, "snapshot_id": target.id, "revision": revision,
    })
