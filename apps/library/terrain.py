"""Validated, snapshot-addressable DEM surfaces and bounded browser grids.

Elevation rasters are kept separate from categorical land-cover scenes: they are
visual context for the 3D atlas and are never fed into built-up-area statistics.
"""
from dataclasses import dataclass
import hashlib
import json
import math

import numpy as np
import rasterio
from affine import Affine
from pyproj import CRS
from rasterio.warp import calculate_default_transform, reproject, Resampling, transform_bounds
from rasterio.windows import Window

from apps.library.boundaries import EvidenceRecord

RULE_VERSION = "library-terrain-1"
GRID_CRS = "EPSG:4326"
GRID_DEFAULT_DIMENSION = 257
GRID_MIN_DIMENSION = 65
GRID_MAX_DIMENSION = 513
SCAN_WINDOW = 512


@dataclass(frozen=True)
class TerrainIssue:
    code: str
    message: str


@dataclass(frozen=True)
class TerrainCandidate:
    product: str
    vintage: str | None
    crs: str | None
    width: int
    height: int
    transform: tuple[float, ...]
    bounds_wgs84: tuple[float, float, float, float] | None
    nodata: float | None
    vertical_unit: str
    vertical_datum: str
    min_elevation: float | None
    max_elevation: float | None
    mean_elevation: float | None
    valid_pixels: int
    source_title: str
    source_url: str
    license: str
    status: str
    issues: tuple[TerrainIssue, ...]
    evidence: EvidenceRecord


def validate_terrain(path, declaration) -> TerrainCandidate:
    """Inspect a single-band numeric DEM in bounded windows; zero is valid elevation."""
    issues = []
    product = declaration["product"]
    vertical_unit = declaration["vertical_unit"]
    vertical_datum = declaration["vertical_datum"]
    source_title = declaration["source_title"]
    source_url = declaration.get("source_url", "")
    license_text = declaration["license"]
    vintage = declaration.get("vintage") or None

    width = height = 0
    transform_values = ()
    bounds_wgs84 = None
    crs_label = None
    nodata = None
    minimum = maximum = mean = None
    valid_pixels = 0
    total = 0.0

    with rasterio.open(path) as dataset:
        width, height = dataset.width, dataset.height
        transform_values = tuple(float(value) for value in tuple(dataset.transform)[:6])
        nodata = float(dataset.nodata) if dataset.nodata is not None and math.isfinite(float(dataset.nodata)) else None

        if dataset.count != 1:
            issues.append(TerrainIssue("band_count", "DEM 必须是单波段高程栅格；请先明确选择单波段。"))
        if width < 2 or height < 2:
            issues.append(TerrainIssue("raster_size", "DEM 栅格宽度和高度都必须至少为 2 个像元。"))
        if not all(math.isfinite(value) for value in transform_values) or abs(
            transform_values[0] * transform_values[4] - transform_values[1] * transform_values[3]
        ) < 1e-18:
            issues.append(TerrainIssue("invalid_transform", "GeoTIFF 仿射变换无效或像元面积为零。"))

        try:
            embedded = CRS.from_user_input(dataset.crs) if dataset.crs else None
            declared = CRS.from_user_input(declaration.get("crs")) if declaration.get("crs") else None
            if embedded and declared and embedded != declared:
                issues.append(TerrainIssue("crs_mismatch", "人工声明 CRS 与 GeoTIFF 内嵌 CRS 不一致；请先核对原件。"))
            source_crs = embedded or declared
            if source_crs is None:
                issues.append(TerrainIssue("missing_crs", "DEM 未包含坐标系，且未声明原始 CRS。"))
            else:
                crs_label = source_crs.to_string()
                bounds = transform_bounds(source_crs, GRID_CRS, *dataset.bounds, densify_pts=21)
                if not all(math.isfinite(value) for value in bounds) or not (
                    -180 <= bounds[0] < bounds[2] <= 180 and -90 <= bounds[1] < bounds[3] <= 90
                ):
                    issues.append(TerrainIssue("invalid_bounds", "DEM 转换到 WGS84 后的空间范围无效。"))
                else:
                    bounds_wgs84 = tuple(float(value) for value in bounds)
        except Exception:
            source_crs = None
            issues.append(TerrainIssue("invalid_crs", "无法解析 DEM 的坐标参考系。"))

        if dataset.count >= 1 and width > 0 and height > 0:
            for row in range(0, height, SCAN_WINDOW):
                for col in range(0, width, SCAN_WINDOW):
                    window = Window(col, row, min(SCAN_WINDOW, width - col), min(SCAN_WINDOW, height - row))
                    values = np.ma.masked_invalid(dataset.read(1, window=window, masked=True)).compressed()
                    if values.size == 0:
                        continue
                    values = values.astype(np.float64, copy=False)
                    valid_pixels += int(values.size)
                    total += float(np.sum(values, dtype=np.float64))
                    chunk_min, chunk_max = float(np.min(values)), float(np.max(values))
                    minimum = chunk_min if minimum is None else min(minimum, chunk_min)
                    maximum = chunk_max if maximum is None else max(maximum, chunk_max)

    if valid_pixels == 0:
        issues.append(TerrainIssue("no_valid_pixels", "DEM 没有可用高程像元；请检查 NoData 和掩膜。"))
    else:
        mean = total / valid_pixels

    location = {
        "source_title": source_title, "source_url": source_url, "license": license_text,
        "product": product, "vintage": vintage, "crs": crs_label,
        "bounds_wgs84": list(bounds_wgs84) if bounds_wgs84 else None,
        "width": width, "height": height, "transform": list(transform_values),
        "nodata": nodata, "vertical_unit": vertical_unit, "vertical_datum": vertical_datum,
        "valid_pixels": valid_pixels, "min_elevation": minimum, "max_elevation": maximum,
        "mean_elevation": mean,
    }
    evidence = EvidenceRecord(
        location=location,
        raw_text=(f"{minimum} to {maximum}" if valid_pixels else "No valid elevation pixels"),
        raw_unit=vertical_unit,
        conversion="高程值保留原始垂直单位与基准；未进行垂直基准转换。",
        rule_version=RULE_VERSION,
    )
    return TerrainCandidate(
        product=product, vintage=vintage, crs=crs_label, width=width, height=height,
        transform=transform_values, bounds_wgs84=bounds_wgs84, nodata=nodata,
        vertical_unit=vertical_unit, vertical_datum=vertical_datum,
        min_elevation=minimum, max_elevation=maximum, mean_elevation=mean,
        valid_pixels=valid_pixels, source_title=source_title, source_url=source_url,
        license=license_text, status="pending" if issues else "ok",
        issues=tuple(issues), evidence=evidence,
    )


def terrain_digest(asset_sha256: str, declaration: dict, candidate: TerrainCandidate) -> str:
    payload = {
        "asset_sha256": asset_sha256, "product": candidate.product, "vintage": candidate.vintage,
        "crs": candidate.crs, "transform": candidate.transform, "bounds_wgs84": candidate.bounds_wgs84,
        "vertical_unit": candidate.vertical_unit, "vertical_datum": candidate.vertical_datum,
        "source_title": candidate.source_title, "source_url": candidate.source_url,
        "license": candidate.license, "rule_version": RULE_VERSION,
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def read_terrain_grid(surface, store, max_dimension=GRID_DEFAULT_DIMENSION) -> dict:
    """Return a bounded WGS84 height grid for Cesium; never return the source raster."""
    if not GRID_MIN_DIMENSION <= max_dimension <= GRID_MAX_DIMENSION:
        raise ValueError("max_dimension 超出允许范围。")
    path = store.path_for(surface.asset_id)
    with rasterio.open(path) as dataset:
        source_crs = dataset.crs or CRS.from_user_input(surface.crs)
        base_transform, base_width, base_height = calculate_default_transform(
            source_crs, GRID_CRS, dataset.width, dataset.height, *dataset.bounds,
        )
        scale = max(base_width / max_dimension, base_height / max_dimension, 1.0)
        width = max(2, int(math.ceil(base_width / scale)))
        height = max(2, int(math.ceil(base_height / scale)))
        target_transform = base_transform * Affine.scale(base_width / width, base_height / height)
        destination = np.full((height, width), np.nan, dtype=np.float32)
        reproject(
            source=rasterio.band(dataset, 1), destination=destination,
            src_transform=dataset.transform, src_crs=source_crs, src_nodata=dataset.nodata,
            dst_transform=target_transform, dst_crs=GRID_CRS, dst_nodata=np.nan,
            resampling=Resampling.bilinear, num_threads=2,
        )
    if not bool(np.isfinite(destination).any()):
        raise ValueError("DEM 重投影后没有可显示的有效高程像元。")
    heights = [float(value) if math.isfinite(float(value)) else None for value in destination.reshape(-1)]
    return {
        "surface_id": surface.pk, "product": surface.product, "snapshot_id": None,
        "width": width, "height": height,
        "transform": [float(value) for value in tuple(target_transform)[:6]],
        "bounds_wgs84": list(surface.bounds_wgs84), "heights": heights,
        "vertical_unit": surface.vertical_unit, "vertical_datum": surface.vertical_datum,
        "min_elevation": surface.min_elevation, "max_elevation": surface.max_elevation,
    }
