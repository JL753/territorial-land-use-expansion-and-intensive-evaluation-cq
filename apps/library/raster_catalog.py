"""Reconcile verified raster tiles against only the selected snapshot; never append to an old scene."""
import hashlib
import json
from dataclasses import dataclass
from types import SimpleNamespace

from django.db import transaction
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform

from apps.library.models import RasterScene, RasterTile
from apps.library.rasters import _footprints_overlap, scene_decision

IDENTITY_FIELDS = ("product", "year", "legend_digest", "band", "built_class", "crs", "nodata")


@dataclass(frozen=True)
class RasterMerge:
    scene_ids: list[int]
    admitted_scene_ids: list[int]
    admitted_tiles: list[dict]
    pending: list[dict]


def candidate_tile(candidate, *, asset_id, evidence_id):
    return {
        "metadata": {**{key: getattr(candidate, key) for key in IDENTITY_FIELDS},
                     "classes": {str(key): value for key, value in candidate.classes.items()}},
        "tile": {"asset_id": asset_id, "evidence_id": evidence_id,
                 "transform": list(candidate.transform), "footprint": candidate.footprint},
    }


def _identity(value):
    return tuple(getattr(value, field) for field in IDENTITY_FIELDS)


def _tile_ref(scene, tile):
    return (tile.asset_id, *_identity(scene), tile.evidence_id)


def refs_present(scene_ids, refs):
    required = {tuple(item["ref"]) for item in refs}
    assets = {item[0] for item in required}
    rows = RasterTile.objects.filter(scene_id__in=scene_ids, asset_id__in=assets).select_related("scene")
    return required <= {_tile_ref(row.scene, row) for row in rows}


def _tiles(scene):
    return scene.tiles.all()


def _scene_covers(candidate, scene, tile):
    if scene.crs == candidate.crs:
        return _footprints_overlap(candidate, tile)
    first = shape(json.loads(candidate.footprint))
    second = shape(json.loads(tile.footprint))
    convert = Transformer.from_crs(scene.crs, candidate.crs, always_xy=True)
    shifted = transform(convert.transform, second)
    if shifted.is_empty or not shifted.is_valid:
        raise ValueError("栅格足迹不能按共同坐标系比较")
    return first.intersection(shifted).area > 1e-9


@transaction.atomic
def _stage_version(metadata, rows):
    rows = sorted(rows, key=lambda row: row["asset_id"])
    encoded = json.dumps([metadata, rows], ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    digest = hashlib.sha256(encoded.encode()).hexdigest()
    scene, created = RasterScene.objects.get_or_create(
        composition_digest=digest, defaults={**metadata, "evidence_id": rows[0]["evidence_id"]},
    )
    if created:
        RasterTile.objects.bulk_create(
            RasterTile(scene=scene, part_index=index, **row) for index, row in enumerate(rows)
        )
    return scene


def _merge_tile(scenes, metadata, row):
    tile = SimpleNamespace(**row)
    candidate = SimpleNamespace(**metadata, transform=tile.transform, footprint=tile.footprint, status="ok")
    matching = []
    for scene in scenes.values():
        if scene.product != candidate.product or scene.year != candidate.year:
            continue
        if _identity(scene) == _identity(candidate):
            duplicate = next((value for value in _tiles(scene) if value.asset_id == tile.asset_id), None)
            if duplicate is not None:
                return _tile_ref(scene, duplicate), ""
            matching.append(scene)
        elif any(_scene_covers(candidate, scene, value) for value in _tiles(scene)):
            return None, "同一产品年份存在重叠分幅，但分类、坐标系或缺测口径不同。"
    decision = scene_decision(candidate, scenes=matching)
    if decision.action == "pending":
        return None, decision.reason
    previous = scenes.get(decision.scene_id)
    retained = [
        {"asset_id": value.asset_id, "evidence_id": value.evidence_id,
         "transform": value.transform, "footprint": value.footprint}
        for value in _tiles(previous)
    ] if previous is not None else []
    version = _stage_version(metadata, [*retained, row])
    if previous is not None:
        del scenes[previous.pk]
    scenes[version.pk] = version
    return _tile_ref(version, tile), ""


def merge_raster_tiles(parent, candidates):
    scene_ids = parent.manifest.get("rasters", [])
    scenes = {scene.pk: scene for scene in RasterScene.objects.filter(pk__in=scene_ids).order_by("pk").prefetch_related("tiles")}
    admitted, pending = set(), []
    for uid, staged in sorted(candidates.items()):
        try:
            ref, reason = _merge_tile(scenes, staged["metadata"], staged["tile"])
        except (ValueError, OverflowError):
            ref, reason = None, "分幅口径或覆盖不能核验。"
        if ref is None:
            pending.append({"kind": "raster", "upload_id": uid, "code": "raster_pending", "reason": reason})
        else:
            admitted.add(ref)
    admitted_scenes = sorted(scene.pk for scene in scenes.values()
                             if any(_tile_ref(scene, tile) in admitted for tile in _tiles(scene)))
    # An enrolled tile can be copied into another scene composition without changing its identity.
    admitted_tiles = [{"ref": list(ref)} for ref in sorted(admitted, key=repr)]
    return RasterMerge(sorted(scenes), admitted_scenes, admitted_tiles, pending)
