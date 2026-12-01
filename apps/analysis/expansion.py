"""Composable single-window expansion tally and polygon-normalized change metrics."""
from collections import defaultdict
from dataclasses import dataclass
from math import atan2, degrees, expm1, hypot, log
from numbers import Integral

import numpy as np

from apps.analysis.coverage import (Coverage, PeriodCounts, _check_county_area, _grouped_histogram, _integer_array,
                                    assess_coverage, count_period)
from apps.analysis.grid import CELL_METRES, GridSpec, GridWindow, _class_code
from apps.analysis.transitions import AdjacencyCounts, PairCounts, _adjacency_masks, _pair_from_matrix


@dataclass(frozen=True)
class WindowScope:
    run_id: str
    start_year: int
    end_year: int
    grid_fingerprint: str
    built_class: int

    def __post_init__(self):
        if not isinstance(self.run_id, str) or not self.run_id.strip():
            raise ValueError("window scope needs a pinned run ID")
        if (any(isinstance(year, bool) or not isinstance(year, Integral) for year in (self.start_year, self.end_year))
                or not 0 < self.start_year < self.end_year):
            raise ValueError("window scope needs an increasing interval")
        if (not isinstance(self.grid_fingerprint, str) or len(self.grid_fingerprint) != 64
                or any(char not in "0123456789abcdef" for char in self.grid_fingerprint)):
            raise ValueError("window scope needs a grid fingerprint")
        object.__setattr__(self, "start_year", int(self.start_year))
        object.__setattr__(self, "end_year", int(self.end_year))
        object.__setattr__(self, "built_class", _class_code(self.built_class))


@dataclass(frozen=True)
class CountyTally:
    early: PeriodCounts
    late: PeriodCounts
    pair: PairCounts
    adjacency: AdjacencyCounts
    # Sums of global integer (column, row) indices of common-valid target pixel centres.
    # The fixed half-cell offset is added per pixel when converting to projected coordinates.
    start_index_sum: tuple[int, int]
    end_index_sum: tuple[int, int]

    @classmethod
    def empty(cls) -> "CountyTally":
        """Explicit no-owned-pixels tally for a county absent from all core windows."""
        return cls(PeriodCounts(0, 0, 0, {}), PeriodCounts(0, 0, 0, {}), PairCounts(0, 0, 0, 0, 0, {}),
                   AdjacencyCounts(), (0, 0), (0, 0))


@dataclass(frozen=True)
class WindowAggregate:
    scope: WindowScope
    window: GridWindow
    counties: dict[int, CountyTally]


def _center_sums(owners: np.ndarray, mask: np.ndarray, col_off: int, row_off: int) -> dict[int, tuple[int, int]]:
    rows, cols = np.nonzero(mask)
    ids, group = np.unique(owners[rows, cols], return_inverse=True)
    x, y = np.zeros(ids.size, dtype=np.int64), np.zeros(ids.size, dtype=np.int64)
    np.add.at(x, group, cols + col_off)
    np.add.at(y, group, rows + row_off)
    return {int(owner): (int(sx), int(sy)) for owner, sx, sy in zip(ids, x, y, strict=True)}


def aggregate_window(scope: WindowScope, window: GridWindow, owners: np.ndarray,
                     early_halo: np.ndarray, late_core: np.ndarray) -> WindowAggregate:
    """Return exact, additive counts for the core. The early halo is never county-masked."""
    owners = _integer_array(owners, "owners", minimum=0)
    early_halo = _integer_array(early_halo, "early halo classes", minimum=-1)
    late = _integer_array(late_core, "late core classes", minimum=-1)
    col, row, width, height = window.core.flatten()
    if owners.shape != (height, width) or late.shape != owners.shape:
        raise ValueError("owners and late classes must match the core window")
    if early_halo.shape != (height + 2, width + 2):
        raise ValueError("early classes must include a one-cell halo")
    if not owners.any():
        return WindowAggregate(scope, window, {})

    early = early_halo[1:-1, 1:-1]
    target = scope.built_class
    before, after = count_period(owners, early, target), count_period(owners, late, target)
    common = (owners > 0) & (early >= 0) & (late >= 0)
    old_built, new_built = common & (early == target), common & (late == target)
    matrices = defaultdict(dict)
    for (owner, src, dst), count in _grouped_histogram(owners[common], early[common], late[common]):
        matrices[owner][src, dst] = count
    gain = new_built & ~old_built
    states = [{keys[0]: count for keys, count in _grouped_histogram(owners[mask])}
              for mask in _adjacency_masks(early_halo, gain, target)]
    start_sums = _center_sums(owners, old_built, col, row)
    end_sums = _center_sums(owners, new_built, col, row)
    return WindowAggregate(scope, window, {
        owner: CountyTally(before[owner], after[owner], _pair_from_matrix(matrices[owner], target),
                           AdjacencyCounts(*(state.get(owner, 0) for state in states)),
                           start_sums.get(owner, (0, 0)), end_sums.get(owner, (0, 0)))
        for owner in before
    })


@dataclass(frozen=True)
class ExpansionMetrics:
    county_area_km2: float
    coverage: Coverage
    start_area_km2: float | None = None
    end_area_km2: float | None = None
    gain_area_km2: float | None = None
    loss_area_km2: float | None = None
    net_area_km2: float | None = None
    annual_intensity_pct: float | None = None
    cagr_pct: float | None = None
    adjacency: AdjacencyCounts | None = None
    start_centroid_xy_m: tuple[float, float] | None = None
    end_centroid_xy_m: tuple[float, float] | None = None
    displacement_m: float | None = None
    bearing_deg: float | None = None
    transition_areas_km2: dict[tuple[int, int], float] | None = None


def _centroid(grid: GridSpec, index_sum: tuple[int, int], count: int) -> tuple[float, float] | None:
    if count == 0:
        return None
    return grid.transform * (index_sum[0] / count + 0.5, index_sum[1] / count + 0.5)


def _displacement(counts: CountyTally) -> tuple[float | None, float | None]:
    start, end = counts.pair.start, counts.pair.end
    if not start or not end:
        return None, None
    # Subtract the exact fractions before multiplying by cell size. The origin and half-cell offsets cancel.
    dc, dr = ((b * start - a * end) / (start * end)
              for a, b in zip(counts.start_index_sum, counts.end_index_sum, strict=True))
    east, north = CELL_METRES * dc, -CELL_METRES * dr
    distance = hypot(east, north)
    bearing = degrees(atan2(east, north)) % 360 if distance else None
    return distance, 0.0 if bearing == 360 else bearing


def expansion_metrics(tally: CountyTally, grid: GridSpec, county_area_km2: float, years: int,
                      *, minimum_coverage: float = 1.0) -> ExpansionMetrics:
    """Summarize common coverage only. Intensity is percent of true county area per year."""
    _check_county_area(county_area_km2)
    if isinstance(years, bool) or not isinstance(years, Integral) or years <= 0:
        raise ValueError("elapsed years must be a positive integer")
    pair = tally.pair
    quality = assess_coverage(tally.early.owned, pair.valid, minimum_coverage)
    if quality.exclusion is not None:
        return ExpansionMetrics(county_area_km2, quality)
    pixel_area = grid.pixel_area_km2
    net_area = pair.net * pixel_area
    distance, bearing = _displacement(tally)
    cagr = None
    if pair.start:
        cagr = 100 * expm1(log(pair.end / pair.start) / years) if pair.end else -100.0
    return ExpansionMetrics(
        county_area_km2=county_area_km2, coverage=quality, start_area_km2=pair.start * pixel_area,
        end_area_km2=pair.end * pixel_area, gain_area_km2=pair.gain * pixel_area, loss_area_km2=pair.loss * pixel_area,
        net_area_km2=net_area, annual_intensity_pct=100 * net_area / (county_area_km2 * years), cagr_pct=cagr,
        adjacency=tally.adjacency, start_centroid_xy_m=_centroid(grid, tally.start_index_sum, pair.start),
        end_centroid_xy_m=_centroid(grid, tally.end_index_sum, pair.end), displacement_m=distance, bearing_deg=bearing,
        transition_areas_km2={move: count * pixel_area for move, count in pair.transitions.items()},
    )
