"""Fixed equal-area grid and windowed nearest-neighbour reads of pinned GeoTIFFs."""
from collections.abc import Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from hashlib import sha256
from math import ceil, floor, isfinite, ulp
from numbers import Integral, Real
from pathlib import Path
from types import MappingProxyType
from typing import ClassVar

import numpy as np
import rasterio
from pyproj import CRS
from pyproj.exceptions import CRSError
from rasterio.crs import CRS as RasterCRS
from rasterio.enums import MaskFlags, Resampling
from rasterio.transform import Affine, array_bounds, from_origin
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window
from shapely import STRtree
from shapely.geometry import Polygon, box

CELL_METRES = 30
PIXEL_AREA_KM2 = 0.0009
WINDOW_SIZE = 512
# GDAL dimensions are signed int32. Leave room for the external halo.
_MAX_GRID_CELLS = (1 << 31) - 3
# The warp uses float64 for a distinct missing-value sentinel; classes must round-trip exactly.
_MAX_EXACT_INTEGER = (1 << 53) - 1


@dataclass(frozen=True)
class GridSpec:
    transform: Affine
    width: int
    height: int
    crs: ClassVar[str] = "EPSG:6933"
    pixel_area_km2: ClassVar[float] = PIXEL_AREA_KM2
    resampling: ClassVar[str] = "nearest"

    def __post_init__(self):
        if any(isinstance(n, bool) or not isinstance(n, Integral) or not 1 <= n <= _MAX_GRID_CELLS
               for n in (self.width, self.height)):
            raise ValueError("invalid equal-area grid dimensions")
        a, b, c, d, e, f = self.transform[:6]
        if (a, b, d, e) != (CELL_METRES, 0, 0, -CELL_METRES) or any(
            not isfinite(offset) or offset % CELL_METRES for offset in (c, f)
        ):
            raise ValueError("grid must align to the fixed 30 m origin")
        if any(abs(edge) > _MAX_EXACT_INTEGER - CELL_METRES for edge in self.bounds):
            raise ValueError("equal-area grid coordinates cannot be represented exactly")

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        return array_bounds(self.height, self.width, self.transform)

    @property
    def fingerprint(self) -> str:
        identity = (f"{self.crs}:{CELL_METRES}:{self.resampling}:"
                    f"{int(self.transform.c)}:{int(self.transform.f)}:{self.width}:{self.height}")
        return sha256(identity.encode("ascii")).hexdigest()


def aligned_grid(bounds: tuple[float, float, float, float]) -> GridSpec:
    """Snap projected (west, south, east, north) outward to the (0, 0) lattice."""
    try:
        west, south, east, north = (float(value) for value in bounds)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("invalid equal-area extent") from exc
    if (not all(isfinite(v) and abs(v) <= _MAX_EXACT_INTEGER for v in (west, south, east, north))
            or west >= east or south >= north):
        raise ValueError("invalid equal-area extent")
    col0, col1 = floor(west / CELL_METRES), ceil(east / CELL_METRES)
    row0, row1 = floor(south / CELL_METRES), ceil(north / CELL_METRES)
    return GridSpec(from_origin(col0 * CELL_METRES, row1 * CELL_METRES, CELL_METRES, CELL_METRES),
                    col1 - col0, row1 - row0)


def _window_parts(window: Window) -> tuple[int, int, int, int]:
    parts = window.flatten()
    if not all(isinstance(n, Real) and not isinstance(n, bool)
               and abs(n) <= (1 << 31) - 1 and n == int(n) for n in parts):
        raise ValueError("window must have integer offsets and dimensions")
    col, row, width, height = (int(value) for value in parts)
    return col, row, width, height


def _window_in_grid(grid: GridSpec, window: Window, *, allow_halo: bool = False) -> tuple[int, int, int, int]:
    col, row, width, height = _window_parts(window)
    pad = int(allow_halo)
    limit = WINDOW_SIZE + 2 * pad
    if (not 1 <= width <= limit or not 1 <= height <= limit or min(col, row) < -pad
            or col + width > grid.width + pad or row + height > grid.height + pad):
        raise ValueError("window exceeds grid or maximum window dimensions")
    return col, row, width, height


@dataclass(frozen=True)
class GridWindow:
    index: int
    core: Window

    def __post_init__(self):
        col, row, width, height = _window_parts(self.core)
        if (isinstance(self.index, bool) or not isinstance(self.index, Integral) or self.index < 0
                or min(col, row) < 0 or not 1 <= min(width, height) <= max(width, height) <= WINDOW_SIZE):
            raise ValueError("invalid core window")
        object.__setattr__(self, "index", int(self.index))
        object.__setattr__(self, "core", Window(col, row, width, height))

    @property
    def halo(self) -> Window:
        col, row, width, height = self.core.flatten()
        return Window(col - 1, row - 1, width + 2, height + 2)


def _window_layout(grid: GridSpec, block_size: int) -> tuple[int, int]:
    if isinstance(block_size, bool) or not isinstance(block_size, Integral) or not 1 <= block_size <= WINDOW_SIZE:
        raise ValueError(f"block_size must be an integer in [1, {WINDOW_SIZE}]")
    return (grid.width + block_size - 1) // block_size, (grid.height + block_size - 1) // block_size


def window_count(grid: GridSpec, block_size: int = WINDOW_SIZE) -> int:
    cols, rows = _window_layout(grid, block_size)
    return int(cols * rows)


def window_at(grid: GridSpec, index: int, block_size: int = WINDOW_SIZE) -> GridWindow:
    cols, rows = _window_layout(grid, block_size)
    if isinstance(index, bool) or not isinstance(index, Integral) or not 0 <= index < cols * rows:
        raise ValueError("window index is outside the partition")
    row, col = divmod(index, cols)
    x, y = col * block_size, row * block_size
    return GridWindow(index, Window(x, y, min(block_size, grid.width - x), min(block_size, grid.height - y)))


def iter_windows(grid: GridSpec, block_size: int = WINDOW_SIZE) -> Iterator[GridWindow]:
    """Yield disjoint row-major core windows. A halo can read beyond the grid, but not beyond source coverage."""
    for index in range(window_count(grid, block_size)):
        yield window_at(grid, index, block_size)


def _class_code(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral) or not 0 <= value <= _MAX_EXACT_INTEGER:
        raise ValueError("class code must be a nonnegative, exactly representable integer")
    return int(value)


def _normalize_legend(legend: Mapping[int | str, str]) -> dict[int, str]:
    if not isinstance(legend, Mapping) or not legend:
        raise ValueError("a nonempty class legend is required")
    normalized = {}
    for key, label in legend.items():
        code = _class_code(int(key) if isinstance(key, str) and key.isascii() and key.isdecimal() else key)
        if code in normalized or not isinstance(label, str) or not label.strip():
            raise ValueError("class legend has a duplicate code or an empty definition")
        normalized[code] = label.strip()
    return normalized


def _parse_crs(value: str) -> CRS:
    try:
        crs = CRS.from_user_input(value)
    except (CRSError, TypeError, ValueError) as exc:
        raise ValueError("explicit, valid source CRS required") from exc
    if not crs.is_geographic and not crs.is_projected:
        raise ValueError("source CRS must be geographic or projected")
    return crs


@dataclass(frozen=True)
class RasterSceneInput:
    """Pinned scene inputs. Supply archived local paths, the catalog CRS and legend, not a catalog lookup."""

    tile_paths: Sequence[Path | str]
    crs: str
    legend: Mapping[int | str, str]
    built_class: int
    band: int = 1

    def __post_init__(self):
        paths = tuple(Path(path) for path in self.tile_paths)
        if not paths or any(not path.is_absolute() for path in paths) or len(set(paths)) != len(paths):
            raise ValueError("scene requires distinct absolute local tile paths")
        if not isinstance(self.crs, str) or not self.crs.strip():
            raise ValueError("explicit, valid source CRS required")
        legend = _normalize_legend(self.legend)
        built_class = _class_code(self.built_class)
        if built_class not in legend:
            raise ValueError("target class is not in the scene legend")
        if isinstance(self.band, bool) or not isinstance(self.band, Integral) or self.band < 1:
            raise ValueError("scene band must be a positive integer")
        object.__setattr__(self, "tile_paths", paths)
        object.__setattr__(self, "legend", MappingProxyType(legend))
        object.__setattr__(self, "built_class", built_class)
        object.__setattr__(self, "band", int(self.band))


def _tile_footprint(source, scene: RasterSceneInput, crs: CRS) -> Polygon:
    if source.crs and not crs.equals(CRS.from_wkt(source.crs.to_wkt()), ignore_axis_order=True):
        raise ValueError("pinned CRS differs from the tile's embedded CRS")
    if scene.band > source.count:
        raise ValueError("scene band is absent in a tile")
    dtype = np.dtype(source.dtypes[scene.band - 1])
    if dtype.kind not in "iu" or max(scene.legend) > np.iinfo(dtype).max:
        raise ValueError("categorical tile band must be integer and support the legend codes")
    transform = source.transform
    if not (all(isfinite(v) for v in transform) and isfinite(transform.determinant) and transform.determinant):
        raise ValueError("invalid tile affine transform")
    footprint = Polygon([transform * p for p in ((0, 0), (source.width, 0),
                                                 (source.width, source.height), (0, source.height))])
    if not footprint.is_valid or not isfinite(footprint.area) or footprint.area <= 0:
        raise ValueError("invalid tile footprint")
    return footprint


def _disjoint_tile_index(footprints: list[Polygon]) -> STRtree:
    tree = STRtree(footprints)
    for index, footprint in enumerate(footprints):
        for other in tree.query(footprint, predicate="intersects"):
            if other <= index:
                continue
            peer = footprints[other]
            # Permit only floating-point noise on touching rotated seams, not a real area of overlap.
            tolerance = 16 * max(ulp(v) for v in (*footprint.bounds, *peer.bounds)) * max(footprint.length, peer.length)
            if footprint.intersection(peer).area > tolerance:
                raise ValueError("overlapping tile footprints are not an admissible scene")
    return tree


@dataclass(frozen=True)
class _WarpedTile:
    raster: WarpedVRT
    nodata: float | None


class AlignedSceneReader:
    """Read bounded windows from a single prepared scene; created by open_aligned_scene."""

    def __init__(self, scene: RasterSceneInput, grid: GridSpec, tiles: tuple[_WarpedTile, ...],
                 index: STRtree | None):
        self._scene = scene
        self._grid = grid
        self._tiles = tiles
        self._index = index
        self._codes = np.array(sorted(scene.legend), dtype=np.int64)

    def read(self, window: Window) -> np.ndarray:
        """Signed integer classes. -1 means unavailable; a valid 0 is unchanged."""
        col, row, width, height = _window_in_grid(self._grid, window, allow_halo=True)
        shape = (height, width)
        result = np.full(shape, -1, dtype=np.int64)
        padded = Window(col + 1, row + 1, width, height)
        if self._index is None:
            candidates = range(len(self._tiles))
        else:
            transform = self._grid.transform * Affine.translation(col, row)
            candidates = self._index.query(box(*array_bounds(height, width, transform)))
        for index in candidates:
            tile = self._tiles[index]
            pixels = tile.raster.read(self._scene.band, window=padded)
            valid = ~np.isnan(pixels)
            if tile.nodata is not None:
                valid &= pixels != tile.nodata
            values = pixels[valid]
            known = np.isin(values, self._codes)
            if not known.all():
                raise ValueError(f"unknown class in aligned tile window: {values[~known][0]:g}")
            incoming = values.astype(np.int64)
            prior = result[valid]
            if np.any((prior >= 0) & (prior != incoming)):
                raise ValueError("overlapping tiles disagree on aligned class values")
            result[valid] = incoming
        return result


@contextmanager
def open_aligned_scene(scene: RasterSceneInput, grid: GridSpec) -> Iterator[AlignedSceneReader]:
    """Open an immutable scene once per run/worker. GDAL's virtual rasters are read lazily by window."""
    crs = _parse_crs(scene.crs)
    raster_crs = RasterCRS.from_wkt(crs.to_wkt())
    with ExitStack() as stack:
        sources = [stack.enter_context(rasterio.open(path, driver="GTiff")) for path in scene.tile_paths]
        tree = _disjoint_tile_index([_tile_footprint(source, scene, crs) for source in sources])
        tiles = []
        for source in sources:
            # With an explicit mask GDAL's band-mask semantics prefer it to nodata metadata.
            # Disable the warp's source nodata substitution, then apply nodata only when it is the band mask.
            flags = source.mask_flag_enums[scene.band - 1]
            nodata = source.nodatavals[scene.band - 1] if MaskFlags.nodata in flags else None
            warped = stack.enter_context(WarpedVRT(
                source, src_crs=raster_crs, crs=grid.crs, src_nodata=None, nodata=float("nan"), dtype="float64",
                transform=grid.transform * Affine.translation(-1, -1), width=grid.width + 2, height=grid.height + 2,
                resampling=Resampling.nearest, warp_mem_limit=16, tolerance=1e-9,
            ))
            tiles.append(_WarpedTile(warped, nodata))
        # Only prune when both footprints and the query are in the very same coordinate space.
        index = tree if crs.equals(CRS.from_user_input(grid.crs), ignore_axis_order=True) else None
        yield AlignedSceneReader(scene, grid, tuple(tiles), index)


def read_aligned(scene: RasterSceneInput, grid: GridSpec, window: Window) -> np.ndarray:
    """Convenience for a single read; reuse open_aligned_scene for many windows."""
    with open_aligned_scene(scene, grid) as reader:
        return reader.read(window)
