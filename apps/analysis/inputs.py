"""Resolve only the archival inputs selected by an explicit catalog snapshot."""
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db.models import QuerySet

from apps.analysis.catalog_inputs import county_scope, edition_in_snapshot
from apps.analysis.contracts import AnalysisProblem, digest
from apps.analysis.models import AnalysisRun
from apps.library.archive import ArchiveStore, DIGEST_RE
from apps.library.models import Asset, BoundaryEdition, BoundaryFeature, CatalogSnapshot, Evidence, RasterScene


def archive_store() -> ArchiveStore:
    return ArchiveStore(Path(settings.LAND_LIBRARY_ROOT))


def blob_path(sha256: str, *, code: str, message: str) -> Path:
    if not isinstance(sha256, str) or not DIGEST_RE.fullmatch(sha256):
        raise AnalysisProblem(code, message, status=409)
    path = archive_store().path_for(sha256)
    if path.is_symlink() or not path.is_file():
        raise AnalysisProblem(code, message, status=409)
    return path


def require_originals(asset_ids: set[str]) -> None:
    present = set(Asset.objects.filter(pk__in=asset_ids).values_list("pk", flat=True))
    if present != asset_ids:
        raise AnalysisProblem("input_unavailable", "所选资料的归档原件不完整。", status=409)
    for asset_id in sorted(asset_ids):
        blob_path(asset_id, code="input_unavailable", message="所选资料的归档原件不完整。")


def evidence_assets(evidence_ids: Iterable[int | None]) -> set[str]:
    keys = {key for key in evidence_ids if key is not None}
    assets = Evidence.objects.only("asset").in_bulk(keys)
    if keys != assets.keys():
        raise AnalysisProblem("input_unavailable", "所选资料的归档证据不完整。", status=409)
    return {row.asset_id for row in assets.values()}


def pin_boundary(edition: BoundaryEdition, codes: list[str]) -> dict[str, Any]:
    features = list(edition.features.filter(level="county", code__in=codes).values_list("pk", "evidence_id"))
    assets = evidence_assets([edition.source_evidence_id, *(item[1] for item in features)])
    if not assets:
        raise AnalysisProblem("input_unavailable", "所选边界无可复算的原件证据。", status=409)
    require_originals(assets)
    return {"id": edition.pk, "digest": edition.digest, "evidence_id": edition.source_evidence_id,
            "features": [list(item) for item in features], "asset_sha256s": sorted(assets)}


def pin_rasters(snapshot: CatalogSnapshot, *, product: str, legend_digest: str, years: list[int]) -> list[dict[str, Any]]:
    scenes = RasterScene.objects.filter(pk__in=snapshot.manifest.get("rasters", []), product=product,
                                        legend_digest=legend_digest, year__in=years).prefetch_related("tiles")
    selected = defaultdict(list)
    for scene in scenes:
        selected[scene.year].append(scene)
    if missing := [year for year in years if not selected[year]]:
        raise AnalysisProblem("raster_unavailable", "快照不含所选产品和分类体系的全部年份。", fields={"years": missing})
    if ambiguous := [year for year in years if len(selected[year]) != 1]:
        raise AnalysisProblem("raster_ambiguous", "同年有不兼容的栅格场景，无法选择唯一输入。", fields={"years": ambiguous})

    inputs = []
    for year in years:
        scene = selected[year][0]
        tiles = [{"asset_sha256": tile.asset_id, "evidence_id": tile.evidence_id, "footprint": tile.footprint,
                  "transform": tile.transform} for tile in sorted(scene.tiles.all(), key=lambda row: row.asset_id)]
        if not tiles or not scene.crs or str(scene.built_class) not in {str(key) for key in scene.classes}:
            raise AnalysisProblem("raster_unavailable", "分类栅格缺少分幅、CRS 或建设用地类别。", fields={"years": [year]})
        inputs.append({"id": scene.pk, "composition_digest": scene.composition_digest,
                       "product": scene.product, "legend_digest": scene.legend_digest, "year": year,
                       "crs": scene.crs, "band": scene.band, "built_class": scene.built_class,
                       "nodata": scene.nodata, "classes": scene.classes, "tiles": tiles})
    if len({item["built_class"] for item in inputs}) != 1:
        raise AnalysisProblem("raster_incompatible", "各期建设用地类别定义不一致。")
    return inputs


def pin_expansion(snapshot: CatalogSnapshot, parameters: dict[str, Any]) -> dict[str, Any]:
    edition = edition_in_snapshot(snapshot, parameters["boundary_edition_id"])
    codes = county_scope(edition, parameters["region_codes"])
    scenes = pin_rasters(snapshot, product=parameters["product"], legend_digest=parameters["legend_digest"],
                         years=parameters["years"])
    require_originals({tile["asset_sha256"] for scene in scenes for tile in scene["tiles"]})
    return {"boundary": pin_boundary(edition, codes), "region_codes": codes, "scenes": scenes}


def expansion_digest(fixed_inputs: dict[str, Any]) -> str:
    return digest(fixed_inputs)


def pinned_features(run: AnalysisRun) -> QuerySet[BoundaryFeature]:
    boundary = run.fixed_inputs["boundary"]
    return BoundaryFeature.objects.filter(edition_id=boundary["id"], level="county",
                                          pk__in=[item[0] for item in boundary["features"]]).order_by("code")
