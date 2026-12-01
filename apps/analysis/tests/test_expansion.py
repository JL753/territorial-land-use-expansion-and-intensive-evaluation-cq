from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from django.test import TestCase
from rasterio.transform import from_origin
from shapely.geometry import box

from apps.analysis.coverage import CountyIndex, period_metrics
from apps.analysis.expansion import CountyTally, WindowScope, aggregate_window, expansion_metrics
from apps.analysis.grid import RasterSceneInput, aligned_grid, iter_windows, open_aligned_scene
from apps.analysis.tests.fixtures import hand_counted_pair, write_raster, wgs84_geojson
from apps.analysis.transitions import adjacency, pair_counts


class PairCountTests(TestCase):
    def test_net_and_matrix_conserve_on_common_pixels(self):
        early, late = hand_counted_pair()
        counts = pair_counts(early, late, 8)
        self.assertEqual((counts.valid, counts.start, counts.end, counts.gain, counts.loss, counts.net), (9, 3, 4, 2, 1, 1))
        self.assertEqual(counts.transitions, {(8, 8): 2, (8, 1): 1, (1, 8): 2, (1, 1): 4})
        self.assertEqual(counts.start_classes, {1: 6, 8: 3})
        self.assertEqual(counts.end_classes, {1: 5, 8: 4})

    def test_periods_incomparable_without_shared_valid_samples(self):
        counts = pair_counts(np.array([8, -1]), np.array([-1, 8]), 8)
        self.assertEqual(counts.valid, 0)
        self.assertEqual(counts.transitions, {})

    def test_transition_does_not_require_small_contiguous_legend_codes(self):
        counts = pair_counts(np.array([0, 9000000000, -1]), np.array([9000000000, 0, 0]), 9000000000)
        self.assertEqual(counts.transitions, {(0, 9000000000): 1, (9000000000, 0): 1})
        self.assertEqual((counts.gain, counts.loss, counts.net), (1, 1, 0))


class ExpansionMetricsTests(TestCase):
    def calculate(self, early, late, *, owned=None, area=None, **kwargs):
        rows, cols = early.shape
        grid = aligned_grid((-30, -30, (cols - 1) * 30, (rows - 1) * 30))
        window = next(iter_windows(grid))
        scope = WindowScope("synthetic-run", 2015, 2020, grid.fingerprint, 8)
        owners = np.ones_like(early) if owned is None else owned
        aggregate = aggregate_window(scope, window, owners, np.pad(early, 1, constant_values=-1), late)
        counts = aggregate.counties.get(1, CountyTally.empty())
        return counts, expansion_metrics(counts, grid, area or 0.0009 * rows * cols, 5, **kwargs)

    def test_hand_computed_net_and_intensity(self):
        counts, metrics = self.calculate(*hand_counted_pair())
        self.assertEqual((counts.early.built, counts.late.built), (3, 4))
        self.assertEqual(metrics.net_area_km2, 0.0009)
        self.assertEqual(metrics.gain_area_km2, 0.0018)
        self.assertEqual(metrics.loss_area_km2, 0.0009)
        self.assertAlmostEqual(metrics.annual_intensity_pct, 100 / 45)
        self.assertAlmostEqual(metrics.cagr_pct, ((4 / 3) ** (1 / 5) - 1) * 100)
        self.assertEqual(sum(metrics.adjacency), counts.pair.gain)
        self.assertAlmostEqual(sum(metrics.transition_areas_km2.values()), 9 * 0.0009)

    def test_intensity_uses_polygon_area_even_on_partial_coverage(self):
        early = np.array([[8, -1], [0, 1]])
        late = np.array([[-1, 8], [0, 8]])
        counts, partial = self.calculate(early, late, area=0.01, minimum_coverage=0.5)
        self.assertEqual((counts.early.valid, counts.late.valid, counts.pair.valid), (3, 3, 2))
        self.assertEqual((counts.early.built, counts.late.built), (1, 2))
        self.assertEqual(counts.pair.transitions, {(0, 0): 1, (1, 8): 1})
        self.assertEqual(partial.coverage.status, "partial")
        self.assertEqual(partial.coverage.fraction, 0.5)
        self.assertEqual(partial.start_area_km2, 0.0)
        self.assertEqual(partial.end_area_km2, 0.0009)
        self.assertAlmostEqual(partial.annual_intensity_pct, 1.8)
        self.assertIsNone(partial.cagr_pct)
        self.assertIsNone(partial.start_centroid_xy_m)
        self.assertIsNone(partial.displacement_m)
        _, excluded = self.calculate(early, late)
        self.assertEqual(excluded.coverage.exclusion, "below_minimum_coverage")
        self.assertIsNone(excluded.net_area_km2)
        self.assertIsNone(excluded.transition_areas_km2)
        self.assertIsNone(period_metrics(counts.early, 0.01).target_area_km2)

    def test_no_common_pixels_or_no_owned_pixels_never_publish_a_zero_change(self):
        early, late = np.array([[8, -1]]), np.array([[-1, 8]])
        _, missing = self.calculate(early, late, minimum_coverage=0.01)
        self.assertEqual(missing.coverage.exclusion, "no_valid_pixels")
        self.assertEqual(missing.coverage.fraction, 0.0)
        self.assertIsNone(missing.net_area_km2)
        _, unowned = self.calculate(early, late, owned=np.zeros_like(early))
        self.assertEqual(unowned.coverage.exclusion, "no_owned_pixels")
        self.assertIsNone(unowned.coverage.fraction)

    def test_centroid_bearing_uses_grid_north_and_east(self):
        early = np.ones((3, 3), dtype=int)
        early[1, 1] = 8
        for location, centroid, bearing in (((0, 1), (15.0, 45.0), 0.0), ((1, 2), (45.0, 15.0), 90.0)):
            late = np.ones_like(early)
            late[location] = 8
            with self.subTest(location=location):
                _, metrics = self.calculate(early, late)
                self.assertEqual(metrics.start_centroid_xy_m, (15.0, 15.0))
                self.assertEqual(metrics.end_centroid_xy_m, centroid)
                self.assertEqual(metrics.displacement_m, 30.0)
                self.assertEqual(metrics.bearing_deg, bearing)

    def test_complete_loss_has_no_end_centroid_and_cagr_minus_one_hundred_percent(self):
        _, metrics = self.calculate(np.array([[8]]), np.array([[1]]))
        self.assertEqual(metrics.net_area_km2, -0.0009)
        self.assertEqual(metrics.cagr_pct, -100.0)
        self.assertIsNone(metrics.end_centroid_xy_m)
        self.assertIsNone(metrics.bearing_deg)

    def test_stationary_centroid_has_no_bearing(self):
        _, metrics = self.calculate(np.array([[8, 1]]), np.array([[8, 1]]))
        self.assertEqual(metrics.displacement_m, 0.0)
        self.assertIsNone(metrics.bearing_deg)


class AdjacencyTests(TestCase):
    def test_known_built_neighbour_takes_priority_over_missing(self):
        halo = np.array([[1, -1, 1], [8, 1, 1], [1, 1, 1]])
        self.assertEqual(adjacency(halo, np.array([[True]]), 8), (1, 0, 0))

    def test_no_valid_built_neighbour_and_missing_is_unknown(self):
        halo = np.array([[8, -1, 1], [1, 1, 1], [1, 1, 1]])
        self.assertEqual(adjacency(halo, np.array([[True]]), 8), (0, 0, 1))

    def test_only_orthogonal_neighbours_count(self):
        halo = np.array([[8, 1, 1], [1, 1, 1], [1, 1, 1]])
        self.assertEqual(adjacency(halo, np.array([[True]]), 8), (0, 1, 0))

    def test_gain_can_touch_built_pixels_in_other_county_or_outside_analysis_extent(self):
        index = CountyIndex({"100001": wgs84_geojson(box(1, 1, 60, 29)), "100002": wgs84_geojson(box(60, 1, 89, 29))})
        grid = aligned_grid(index.bounds)
        scope = WindowScope("two-counties", 2015, 2020, grid.fingerprint, 8)
        legend = {0: "nonbuilt", 1: "other", 8: "built"}
        transform = from_origin(-30, 30, 30, 30)
        with TemporaryDirectory() as storage:
            old_path = write_raster(Path(storage) / "old.tif", [[8, 0, 8, 1]], transform=transform)
            new_path = write_raster(Path(storage) / "new.tif", [[8, 8, 8, 8]], transform=transform)
            early = RasterSceneInput((old_path,), grid.crs, legend, 8)
            late = RasterSceneInput((new_path,), grid.crs, legend, 8)
            with open_aligned_scene(early, grid) as prev, open_aligned_scene(late, grid) as curr:
                parts = [aggregate_window(scope, part, index.ownership(grid, part.core),
                                          prev.read(part.halo), curr.read(part.core))
                         for part in iter_windows(grid, block_size=1)]
        self.assertEqual(parts[0].counties[1].adjacency, (1, 0, 0))
        self.assertEqual(parts[1].counties[1].pair.gain, 0)
        self.assertEqual(parts[2].counties[2].adjacency, (1, 0, 0))
        self.assertEqual(sum(tally.pair.gain for part in parts for tally in part.counties.values()), 2)
