"""County pixel ownership and single-period coverage over bounded windows."""
import json
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from math import isfinite, prod
from numbers import Real
from types import MappingProxyType
from typing import Literal

import numpy as np
from pyproj import Transformer
from pyproj.exceptions import ProjError
from rasterio.windows import Window
from shapely import STRtree, get_coordinates, intersects_xy, prepare, relate_pattern, segmentize, transform
from shapely.errors import GEOSException
from shapely.geometry import box, shape
from shapely.geometry.base import BaseGeometry

from apps.analysis.grid import CELL_METRES, PIXEL_AREA_KM2, GridSpec, _class_code, _window_in_grid

GeometryInput = str | Mapping | BaseGeometry
# Segmentize geographic chords before measuring their curved projection (about 111 m at the equator).
_AREA_SEGMENT_DEGREES = 0.001


def _wgs84_county(value: GeometryInput) -> BaseGeometry:
    try:
        geom = value if isinstance(value, BaseGeometry) else shape(json.loads(value) if isinstance(value, str) else value)
        coordinates = get_coordinates(geom)
        if (geom.geom_type not in {"Polygon", "MultiPolygon"} or geom.is_empty or not geom.is_valid
                or not np.isfinite(coordinates).all() or np.any(np.abs(coordinates[:, 0]) > 180)
                or np.any(np.abs(coordinates[:, 1]) > 86)):
            raise ValueError("invalid WGS84 polygon geometry or outside EPSG:6933 area of use")
        return geom
    except (TypeError, ValueError, KeyError, GEOSException) as exc:
        raise ValueError(f"invalid county geometry: {exc}") from exc


def _projected_extent_and_area(geom: BaseGeometry, projector: Transformer) -> tuple[tuple, float]:
    try:
        projected = transform(segmentize(geom, _AREA_SEGMENT_DEGREES),
                              lambda x, y: projector.transform(x, y, errcheck=True), interleaved=False)
        area = projected.area / 1e6
        if not isfinite(area) or area <= 0:
            raise ValueError("invalid county polygon area after projection")
        return projected.bounds, area
    except (GEOSException, ProjError) as exc:
        raise ValueError(f"cannot project county geometry: {exc}") from exc


def _select_axis(axis: np.ndarray, lower: float, upper: float) -> slice:
    return slice(axis.searchsorted(lower), axis.searchsorted(upper, side="right"))


class CountyIndex:
    """Index the selected WGS84 county geometries from one pinned boundary edition.

    Input values may be GeoJSON geometry text/dicts or Shapely polygons. Output
    labels are positive integers ordered by county code; 0 is outside. A pixel
    centre exactly on shared boundaries belongs to the lowest covering code.
    """

    def __init__(self, counties: Mapping[str, GeometryInput]):
        if not counties or any(not isinstance(code, str) or len(code) != 6 or not code.isascii()
                               or not code.isdecimal() for code in counties):
            raise ValueError("county geometries require six-digit county codes")
        codes = sorted(counties)
        self._project = Transformer.from_crs("EPSG:4326", GridSpec.crs, always_xy=True)
        self._unproject = Transformer.from_crs(GridSpec.crs, "EPSG:4326", always_xy=True, force_over=True)
        self._polygons = tuple(_wgs84_county(counties[code]) for code in codes)
        # Check topology before projection. Independent vertex projections of a shared
        # geographic chord can otherwise manufacture slivers where it bends in 6933.
        geographic_index = STRtree(self._polygons)
        for i, polygon in enumerate(self._polygons):
            for j in geographic_index.query(polygon, predicate="intersects"):
                if j > i and relate_pattern(polygon, self._polygons[j], "T********"):
                    raise ValueError(f"county interiors overlap: {codes[i]}, {codes[j]}")
            prepare(polygon)
        areas = [_projected_extent_and_area(polygon, self._project) for polygon in self._polygons]
        self._tree = STRtree([box(*bounds) for bounds, _ in areas])
        self._county_codes = MappingProxyType(dict(enumerate(codes, start=1)))
        self._county_areas_km2 = MappingProxyType({i: area for i, (_, area) in enumerate(areas, start=1)})
        bounds = np.array([bounds for bounds, _ in areas])
        self._bounds = tuple(map(float, (*bounds[:, :2].min(axis=0), *bounds[:, 2:].max(axis=0))))

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        return self._bounds

    @property
    def county_codes(self) -> Mapping[int, str]:
        return self._county_codes

    @property
    def county_areas_km2(self) -> Mapping[int, float]:
        return self._county_areas_km2

    def _unproject_centers(self, x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        # EPSG:6933 is cylindrical: X depends only on longitude, Y only on latitude.
        lon, _ = self._unproject.transform(x.tolist(), [0.0] * x.size, errcheck=True)
        _, lat = self._unproject.transform([0.0] * y.size, y.tolist(), errcheck=True)
        lat = np.asarray(lat)
        # Refine PROJ's authalic inverse near exact boundaries; its series has sub-mm to mm error in Y.
        lat_step = 1e-5
        sampled = np.concatenate((lat, lat + lat_step))
        _, projected_y = self._project.transform(np.zeros_like(sampled), sampled, errcheck=True)
        actual, offset = np.split(projected_y, 2)
        return np.asarray(lon), lat + lat_step * (y - actual) / (offset - actual)

    def ownership(self, grid: GridSpec, window: Window) -> np.ndarray:
        col, row, width, height = _window_in_grid(grid, window)
        x = grid.transform.c + (np.arange(col, col + width) + 0.5) * CELL_METRES
        neg_y = -grid.transform.f + (np.arange(row, row + height) + 0.5) * CELL_METRES
        owners = np.zeros((height, width), dtype=np.int32)
        candidates = self._tree.query(box(x[0], -neg_y[-1], x[-1], -neg_y[0]))
        if not candidates.size:
            return owners
        west, south, east, north = self._bounds
        cols = _select_axis(x, west, east)
        rows = _select_axis(neg_y, -north, -south)
        active = owners[rows, cols]
        # Inverse-center predicates retain the original geometry and boundary ownership
        # instead of testing against a vertex-only approximation of the projected edges.
        lon, lat = self._unproject_centers(x[cols], -neg_y[rows])
        neg_lat = -lat
        for i in sorted(candidates):
            polygon = self._polygons[i]
            west, south, east, north = polygon.bounds
            xs = _select_axis(lon, west, east)
            ys = _select_axis(neg_lat, -north, -south)
            view = active[ys, xs]
            if view.size:
                covered = intersects_xy(polygon, lon[xs][None, :], lat[ys][:, None])
                view[covered & (view == 0)] = int(i) + 1
        return owners


def _integer_array(values: np.ndarray, name: str, *, minimum: int) -> np.ndarray:
    array = np.asarray(values)
    if (array.dtype.kind not in "iu" or (array.size and (
            int(array.min()) < minimum or int(array.max()) > np.iinfo(np.int64).max))):
        raise ValueError(f"{name} must contain integers >= {minimum} representable as int64")
    return array.astype(np.int64, copy=False)


@dataclass(frozen=True)
class PeriodCounts:
    owned: int
    valid: int
    built: int
    classes: dict[int, int]


def _grouped_histogram(*keys: np.ndarray) -> Iterator[tuple[tuple[int, ...], int]]:
    """Sparse vectorized group-by; neither owner IDs nor class codes size an array."""
    if not keys[0].size:
        return iter(())
    # Dense counting only for small nonnegative dictionaries. Preserve sparse fallback.
    sizes = tuple(int(col.max()) + 1 for col in keys)
    if all(0 < n <= 65536 for n in sizes) and prod(sizes) <= 65536 and all(col.min() >= 0 for col in keys):
        packed = np.ravel_multi_index(keys, sizes)
        hist = np.bincount(packed)
        return ((tuple(map(int, np.unravel_index(i, sizes))), int(hist[i])) for i in np.flatnonzero(hist))
    unique, counts = np.unique(np.column_stack(keys), axis=0, return_counts=True)
    return ((tuple(map(int, row)), int(count)) for row, count in zip(unique, counts, strict=True))


def count_period(owners: np.ndarray, classes: np.ndarray, built_class: int) -> dict[int, PeriodCounts]:
    """Positive owner IDs define the denominator, even where the class is missing (-1)."""
    owners = _integer_array(owners, "owners", minimum=0)
    classes = _integer_array(classes, "classes", minimum=-1)
    if owners.shape != classes.shape:
        raise ValueError("owners and classes must be on the same core grid")
    built_class = _class_code(built_class)
    positive = owners > 0
    valid = positive & (classes >= 0)
    totals = {keys[0]: count for keys, count in _grouped_histogram(owners[positive])}
    by_owner = {owner: {} for owner in totals}
    for (owner, category), count in _grouped_histogram(owners[valid], classes[valid]):
        by_owner[owner][category] = count
    return {owner: PeriodCounts(total, sum(hist.values()), hist.get(built_class, 0), hist)
            for owner, total in totals.items() for hist in (by_owner[owner],)}


def merge_period_counts(windows: Iterable[PeriodCounts]) -> PeriodCounts:
    """Sum one county's single-period tallies from disjoint core windows."""
    classes = Counter()
    owned = valid = built = 0
    for counts in windows:
        owned += counts.owned
        valid += counts.valid
        built += counts.built
        classes.update(counts.classes)
    return PeriodCounts(owned, valid, built, dict(sorted(classes.items())))


@dataclass(frozen=True)
class Coverage:
    owned: int
    valid: int
    fraction: float | None
    minimum_coverage: float
    status: Literal["complete", "partial", "excluded"]
    exclusion: Literal["no_owned_pixels", "no_valid_pixels", "below_minimum_coverage"] | None


def assess_coverage(owned: int, valid: int, minimum_coverage: float = 1.0) -> Coverage:
    if (isinstance(minimum_coverage, bool) or not isinstance(minimum_coverage, Real)
            or not 0 < minimum_coverage <= 1):
        raise ValueError("minimum_coverage must be in (0, 1]")
    if not 0 <= valid <= owned:
        raise ValueError("invalid coverage counts")
    threshold = float(minimum_coverage)
    if owned == 0:
        return Coverage(owned, valid, None, threshold, "excluded", "no_owned_pixels")
    fraction = valid / owned
    if valid == 0:
        return Coverage(owned, valid, fraction, threshold, "excluded", "no_valid_pixels")
    if fraction < threshold:
        return Coverage(owned, valid, fraction, threshold, "excluded", "below_minimum_coverage")
    return Coverage(owned, valid, fraction, threshold, "complete" if valid == owned else "partial", None)


def _check_county_area(county_area_km2: float) -> None:
    if not isfinite(county_area_km2) or county_area_km2 <= 0:
        raise ValueError("county polygon area must be positive and finite")


@dataclass(frozen=True)
class PeriodMetrics:
    county_area_km2: float
    coverage: Coverage
    target_area_km2: float | None
    class_areas_km2: dict[int, float] | None


def period_metrics(counts: PeriodCounts, county_area_km2: float, *, minimum_coverage: float = 1.0) -> PeriodMetrics:
    """Publish areas only on accepted coverage; an observed absence of target class is zero."""
    _check_county_area(county_area_km2)
    quality = assess_coverage(counts.owned, counts.valid, minimum_coverage)
    if quality.exclusion is not None:
        return PeriodMetrics(county_area_km2, quality, None, None)
    return PeriodMetrics(county_area_km2, quality, counts.built * PIXEL_AREA_KM2,
                         {code: count * PIXEL_AREA_KM2 for code, count in counts.classes.items()})
