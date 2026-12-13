"""栅格预览、校验与场景分幅归组。

预览只做有界抽稀采样（明确标注不等于全幅）；校验的全幅扫描一律使用
rasterio window 分块读取，nodata 取原件 mask/元数据（绝不默认 0），类别 0
保持有效。同一产品/定义/年份且 CRS、网格、分辨率、缺测与边界可比且不重叠的
分幅可并入同一 RasterScene；重叠冲突进待核对；多期年份各自成场景，绝不替换
既有年份系列。
"""
import hashlib
import json
import math
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

import numpy as np
import rasterio
from django.db import transaction
from rasterio.windows import Window
from shapely.geometry import Polygon, shape as shapely_shape

from apps.ingest.validators import validate_year
from apps.library.archive import ArchiveStore
from apps.library.boundaries import EvidenceRecord, _crs_from_declared, _crs_label
from apps.library.models import RasterScene, RasterTile
from apps.library.uploads import library_root

SCAN_WINDOW = 512
PREVIEW_SAMPLE_LIMIT = 256
MAX_CLASSES = 30
GRID_REL_TOLERANCE = 1e-6
GRID_ABS_TOLERANCE = 1e-9
OVERLAP_AREA_ABS = 1e-9


@dataclass(frozen=True)
class RasterIssue:
    code: str
    message: str


@dataclass(frozen=True)
class RasterCandidate:
    product: str
    legend_digest: str
    year: int
    band: int
    classes: dict
    built_class: Optional[int]
    crs: Optional[str]
    nodata: Optional[float]
    transform: Optional[tuple]
    footprint: Optional[str]
    resolution: Optional[tuple]
    width: Optional[int]
    height: Optional[int]
    observed_classes: tuple
    valid_pixels: int
    status: str  # "ok" | "pending"
    issues: tuple[RasterIssue, ...]
    evidence: EvidenceRecord


@dataclass(frozen=True)
class SceneDecision:
    action: str  # "join" | "new_scene" | "pending"
    scene_id: Optional[int] = None
    part_index: Optional[int] = None
    reason: str = ""


@dataclass(frozen=True)
class RegisterResult:
    action: str  # "existing" | "new_scene" | "joined" | "pending"
    scene: Optional[RasterScene] = None
    tile: Optional[RasterTile] = None
    reason: str = ""


def _normalize_classes(classes) -> dict:
    if not isinstance(classes, Mapping):
        raise ValueError("classes 必须是类别定义映射")
    normalized = {}
    for code, label in classes.items():
        if isinstance(code, bool) or not isinstance(code, (int, str)):
            raise ValueError(f"类别代码必须是整数，收到: {code!r}")
        try:
            value = int(code)
        except (ValueError, TypeError):
            raise ValueError(f"类别代码必须是整数，收到: {code!r}") from None
        if isinstance(code, str) and str(value) != code.strip():
            raise ValueError(f"类别代码必须是整数，收到: {code!r}")
        if value < 0:
            raise ValueError(f"类别代码必须非负，收到: {code!r}")
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"类别 {code} 缺少定义标签")
        if value in normalized:
            raise ValueError(f"类别代码重复: {value}")
        normalized[value] = label.strip()
    if not normalized:
        raise ValueError("classes 不能为空")
    return normalized


def legend_digest(product: str, classes: Mapping) -> str:
    """类别定义身份摘要：规范排序 JSON，不含来源与数值。"""
    items = sorted((code, label) for code, label in _normalize_classes(classes).items())
    payload = json.dumps({"product": str(product), "classes": items},
                         sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _blob_path(asset, store=None):
    store = store or ArchiveStore(library_root())
    path = store.path_for(asset.sha256)
    if not path.is_file():
        raise ValueError("栅格原件不在资料库中")
    return path


@contextmanager
def open_geotiff(path):
    """Open only a local TIFF original; do not let GDAL resolve companion files or other drivers."""
    with path.open("rb") as source:
        if source.read(4) not in (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"):
            raise ValueError("归档原件不是 TIFF/BigTIFF 分类栅格。")
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
        with rasterio.open(path, driver="GTiff") as dataset:
            yield dataset


def preview_raster_path(path) -> dict:
    """Return bounded GeoTIFF preflight metadata; never mistake a sample for a full scan."""
    with open_geotiff(path) as dataset:
        if dataset.count < 1:
            raise ValueError("栅格没有波段")
        height, width = dataset.height, dataset.width
        rows, cols = min(height, PREVIEW_SAMPLE_LIMIT), min(width, PREVIEW_SAMPLE_LIMIT)
        sample = dataset.read(1, out_shape=(rows, cols), masked=True)
        values = np.asarray(sample.compressed())
        if values.size:
            values = values[np.isfinite(values)]
        dtype = dataset.dtypes[0]
        integer_band = np.issubdtype(np.dtype(dtype), np.integer)
        unique = np.unique(values) if values.size else np.array([])
        unique_count = int(unique.size)
        looks_continuous = (not integer_band) or unique_count > MAX_CLASSES
        sample_min = float(np.min(values)) if values.size else None
        sample_max = float(np.max(values)) if values.size else None
        sample_unique = ([int(value) for value in unique[:MAX_CLASSES + 1]]
                         if integer_band else [])
        return {
            "type": "raster",
            "sampling": "decimated",
            "sampling_note": "抽稀采样仅供预览，不代表全幅类别分布或完整质量校验",
            "sample_shape": [rows, cols],
            "full_shape": [height, width],
            "dtype": dtype,
            "band_count": dataset.count,
            "integer_band": bool(integer_band),
            "sample_unique_values": sample_unique,
            "sampled_unique_count": unique_count,
            "sample_valid_count": int(values.size),
            "sample_min": sample_min,
            "sample_max": sample_max,
            "classification_hint": ("no_valid_sample" if not values.size else
                                    "continuous_or_many_values" if looks_continuous else "categorical_candidate"),
            "resolution": [abs(float(dataset.transform.a)), abs(float(dataset.transform.e))],
            "nodata": float(dataset.nodata) if dataset.nodata is not None else None,
            "crs": _crs_label(dataset.crs) if dataset.crs is not None else None,
            "bounds": dict(zip(("left", "bottom", "right", "top"), map(float, dataset.bounds))),
        }


def preview_raster(asset, *, store=None) -> dict:
    """抽稀采样预览：只读取有界小样，明确标注不等于全幅扫描。"""
    return preview_raster_path(_blob_path(asset, store))


def _pending_raster(*, product, digest, year, classes, built_class, issues, evidence):
    return RasterCandidate(
        product=product, legend_digest=digest, year=year, band=1, classes=classes,
        built_class=built_class, crs=None, nodata=None, transform=None, footprint=None,
        resolution=None, width=None, height=None, observed_classes=(), valid_pixels=0,
        status="pending", issues=issues, evidence=evidence,
    )


def _scan_evidence(product, year, valid_pixels):
    return EvidenceRecord(
        location={"band": 1, "window": SCAN_WINDOW, "valid_pixels": valid_pixels},
        raw_text=f"{product} {year}"[:255],
        conversion="逐窗口扫描（rasterio window 读取；nodata 取原件 mask/元数据）",
        rule_version="apps.library.rasters",
    )


def _resolve_raster_crs(dataset, declared_crs):
    """返回 (CRS | None, 标签 | None, 问题)。原件元数据可核验，无法核对的绝不自动采用。"""
    declared = _crs_from_declared(declared_crs)
    if declared is None and declared_crs is not None:
        return None, None, (RasterIssue("unknown_crs", f"无法解析声明的 CRS: {declared_crs!r}"),)
    embedded = dataset.crs
    if declared is None:
        if embedded is None:
            return None, None, (RasterIssue("missing_crs", "栅格无内嵌 CRS 且未声明，需人工声明"),)
        return embedded, _crs_label(embedded), ()
    if embedded is not None and not declared.equals(embedded):
        return None, None, (RasterIssue(
            "crs_conflict", f"声明 CRS {_crs_label(declared)} 与栅格内嵌 {_crs_label(embedded)} 不一致",
        ),)
    return declared, _crs_label(declared), ()


def _scan(dataset, band, normalized, heartbeat=None):
    """逐窗口读取分类值：合法 0 保留，nodata 由 mask 判定，绝不默认 0。"""
    observed = set()
    unknown = set()
    valid_pixels = 0
    height, width = dataset.height, dataset.width
    for row in range(0, height, SCAN_WINDOW):
        for col in range(0, width, SCAN_WINDOW):
            if heartbeat is not None:
                heartbeat()
            window = Window(col, row, min(SCAN_WINDOW, width - col), min(SCAN_WINDOW, height - row))
            block = dataset.read(band, window=window, masked=True)
            values = block.compressed()
            valid_pixels += int(values.size)
            for value in np.unique(values):
                code = int(value)
                observed.add(code)
                if code not in normalized:
                    unknown.add(code)
    return observed, unknown, valid_pixels


def _footprint_geojson(dataset) -> str:
    """像元区真实足迹（仿射四角）；北向上栅格与 bounds 一致，旋转栅格为平行四边形。"""
    transform = dataset.transform
    width, height = dataset.width, dataset.height
    corners = [
        transform * (0, 0),
        transform * (width, 0),
        transform * (width, height),
        transform * (0, height),
    ]
    return json.dumps(Polygon(corners).__geo_interface__, ensure_ascii=False)


def validate_raster(asset, *, declared_crs, year, product, classes, built_class,
                    store=None, heartbeat=None) -> RasterCandidate:
    """窗口扫描分类值与有效覆盖，产出候选（不落库）。"""
    year = validate_year(year)
    product = str(product or "").strip()
    if not product:
        raise ValueError("product 不能为空")
    if len(product) > 64:
        raise ValueError(f"product 不能超过 64 字符（与 RasterScene.product 一致），收到 {len(product)} 字符")
    normalized = _normalize_classes(classes)
    if len(normalized) > MAX_CLASSES:
        raise ValueError(f"类别定义超过 {MAX_CLASSES} 个")
    if built_class is not None:
        if (
            isinstance(built_class, bool)
            or not isinstance(built_class, (int, str))
            or (isinstance(built_class, str) and not built_class.strip().isdigit())
        ):
            raise ValueError("built_class 必须是整数")
        built_class = int(built_class)
        if built_class not in normalized:
            raise ValueError("built_class 必须在 classes 中")
    digest = legend_digest(product, normalized)
    issues = []
    with open_geotiff(_blob_path(asset, store)) as dataset:
        band = 1
        if dataset.count < 1:
            raise ValueError("栅格没有波段")
        nodata = dataset.nodata
        if nodata is not None and math.isnan(float(nodata)):
            issues.append(RasterIssue("invalid_nodata", "nodata 为 NaN，无法参与场景归并与序列化"))
            return _pending_raster(
                product=product, digest=digest, year=year, classes=normalized,
                built_class=built_class, issues=tuple(issues), evidence=_scan_evidence(product, year, 0),
            )
        dtype = np.dtype(dataset.dtypes[band - 1])
        if not np.issubdtype(dtype, np.integer):
            issues.append(RasterIssue("float_classes", f"波段 dtype={dtype} 不是整数，分类栅格必须为整数类别"))
            return _pending_raster(
                product=product, digest=digest, year=year, classes=normalized,
                built_class=built_class, issues=tuple(issues), evidence=_scan_evidence(product, year, 0),
            )
        for code in normalized:
            if code > np.iinfo(dtype).max:
                raise ValueError(f"类别代码 {code} 超出波段 dtype {dtype} 的范围（最大 {np.iinfo(dtype).max}）")
        crs, crs_text, crs_issues = _resolve_raster_crs(dataset, declared_crs)
        issues.extend(crs_issues)
        if crs is None:
            return _pending_raster(
                product=product, digest=digest, year=year, classes=normalized,
                built_class=built_class, issues=tuple(issues), evidence=_scan_evidence(product, year, 0),
            )
        observed, unknown, valid_pixels = _scan(dataset, band, normalized, heartbeat)
        if valid_pixels == 0:
            issues.append(RasterIssue("no_valid_pixels", "没有有效像元（全部为缺测）"))
        if unknown:
            issues.append(RasterIssue("unknown_class", f"出现类别定义之外的像元值: {sorted(unknown)}"))
        if len(observed) > MAX_CLASSES:
            issues.append(RasterIssue("too_many_classes", f"全幅有效类别数 {len(observed)} 超过 {MAX_CLASSES}"))
        transform = tuple(dataset.transform)[:6]
        resolution = (abs(transform[0]), abs(transform[4]))
        return RasterCandidate(
            product=product, legend_digest=digest, year=year, band=band, classes=normalized,
            built_class=built_class, crs=crs_text, nodata=dataset.nodata, transform=transform,
            footprint=_footprint_geojson(dataset), resolution=resolution,
            width=dataset.width, height=dataset.height,
            observed_classes=tuple(sorted(observed)), valid_pixels=valid_pixels,
            status="pending" if issues else "ok", issues=tuple(issues),
            evidence=_scan_evidence(product, year, valid_pixels),
        )


def _grid_compatible(candidate, tile) -> bool:
    """分辨率可比、旋转项一致、网格原点对齐（偏移为整像素组合）。

    仿射 x = a*col + b*row + c, y = d*col + e*row + f；旋转网格上原点偏移
    (dx, dy) 必须等于整数个 (a, d) 与 (b, e) 基向量的组合。
    """
    transform = tile.transform
    if not isinstance(transform, list) or len(transform) != 6:
        return False
    ta, tb, tc, td, te, tf = (float(value) for value in transform)
    ca, cb, cc, cd, ce, cf = candidate.transform
    for left, right in ((ta, ca), (te, ce)):
        if not math.isclose(left, right, rel_tol=GRID_REL_TOLERANCE, abs_tol=GRID_ABS_TOLERANCE):
            return False
    for left, right in ((tb, cb), (td, cd)):
        if not math.isclose(left, right, rel_tol=0.0, abs_tol=GRID_ABS_TOLERANCE):
            return False
    det = ta * te - tb * td
    if abs(det) < GRID_ABS_TOLERANCE:
        return False
    dx, dy = cc - tc, cf - tf
    columns = (dx * te - tb * dy) / det
    rows = (ta * dy - td * dx) / det
    for steps in (columns, rows):
        if abs(steps - round(steps)) > GRID_REL_TOLERANCE:
            return False
    return True


def _footprints_overlap(candidate, tile) -> bool:
    first = shapely_shape(json.loads(candidate.footprint))
    second = shapely_shape(json.loads(tile.footprint))
    intersection = first.intersection(second)
    if intersection.is_empty:
        return False
    threshold = max(OVERLAP_AREA_ABS, OVERLAP_AREA_ABS * min(first.area, second.area))
    return intersection.area > threshold


def _next_part_index(tiles) -> int:
    return 0 if not tiles else max(tile.part_index for tile in tiles) + 1


def scene_decision(candidate: RasterCandidate, *, scenes: Optional[Sequence[RasterScene]] = None) -> SceneDecision:
    """决定候选与既有场景的关系：并入、新建或待核对（重叠冲突）。"""
    if candidate.status != "ok" or candidate.crs is None or candidate.transform is None:
        return SceneDecision("pending", reason="候选未通过校验或缺少 CRS/变换")
    if scenes is None:
        scenes = list(RasterScene.objects.filter(
            product=candidate.product, legend_digest=candidate.legend_digest,
            year=candidate.year, band=candidate.band, built_class=candidate.built_class,
            crs=candidate.crs, nodata=candidate.nodata,
        ).order_by("pk").prefetch_related("tiles"))
    conflicts = []
    join_scene = None
    for scene in scenes:
        tiles = list(scene.tiles.all())
        if all(_grid_compatible(candidate, tile) for tile in tiles):
            if any(_footprints_overlap(candidate, tile) for tile in tiles):
                conflicts.append(scene.pk)
                continue
            if join_scene is None:
                join_scene = (scene, tiles)
            continue
        if any(_footprints_overlap(candidate, tile) for tile in tiles):
            return SceneDecision(
                "pending", reason=f"与场景 {scene.pk} 既有分幅网格不同且覆盖重叠，需人工核对",
            )
    if conflicts:
        return SceneDecision("pending", reason=f"与场景 {conflicts[0]} 的既有分幅覆盖重叠，需人工核对")
    if join_scene is not None:
        scene, tiles = join_scene
        return SceneDecision("join", scene_id=scene.pk, part_index=_next_part_index(tiles))
    return SceneDecision("new_scene")


def _scene_matches(scene, candidate) -> bool:
    return (
        scene.product == candidate.product
        and scene.legend_digest == candidate.legend_digest
        and scene.year == candidate.year
        and scene.band == candidate.band
        and scene.built_class == candidate.built_class
        and scene.crs == candidate.crs
        and scene.nodata == candidate.nodata
    )


@transaction.atomic
def register_raster(candidate, *, asset, evidence_id=None) -> RegisterResult:
    """按候选登记场景/分幅：新年份追加，同年兼容分幅并入，重叠冲突待核对。"""
    if candidate.status != "ok":
        return RegisterResult("pending", reason="候选未通过校验，需人工核对")
    existing = RasterTile.objects.filter(asset=asset).select_related("scene").first()
    if existing is not None:
        if _scene_matches(existing.scene, candidate):
            return RegisterResult("existing", scene=existing.scene, tile=existing)
        return RegisterResult("pending", reason="同一原件已按不同口径登记")
    decision = scene_decision(candidate)
    if decision.action == "pending":
        return RegisterResult("pending", reason=decision.reason)
    if decision.action == "join":
        tile = RasterTile.objects.create(
            scene_id=decision.scene_id, asset=asset, part_index=decision.part_index,
            transform=list(candidate.transform), footprint=candidate.footprint,
            evidence_id=evidence_id,
        )
        return RegisterResult("joined", scene=tile.scene, tile=tile)
    scene = RasterScene.objects.create(
        product=candidate.product, legend_digest=candidate.legend_digest,
        year=candidate.year, band=candidate.band, classes=candidate.classes,
        built_class=candidate.built_class, crs=candidate.crs, nodata=candidate.nodata,
        evidence_id=evidence_id,
    )
    tile = RasterTile.objects.create(
        scene=scene, asset=asset, part_index=0, transform=list(candidate.transform),
        footprint=candidate.footprint, evidence_id=evidence_id,
    )
    return RegisterResult("new_scene", scene=scene, tile=tile)
