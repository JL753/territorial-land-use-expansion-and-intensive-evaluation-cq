from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from django.test import TestCase
from pyproj import Transformer
from rasterio.transform import from_origin
from rasterio.windows import Window
from shapely.geometry import Polygon, box

from apps.analysis.coverage import CountyIndex, count_period, merge_period_counts, period_metrics
from apps.analysis.grid import RasterSceneInput, aligned_grid, iter_windows, open_aligned_scene, read_aligned
from apps.analysis.tests.fixtures import wgs84_geojson, write_raster


class AlignedGridTests(TestCase):
    def test_origin_is_aligned_in_metres(self):
        grid = aligned_grid((2.0, -7.0, 89.0, 80.0))
        self.assertEqual((grid.width, grid.height), (3, 4))
        self.assertEqual((grid.transform.c, grid.transform.f), (0.0, 90.0))
        self.assertEqual(grid.bounds, (0.0, -30.0, 90.0, 90.0))
        self.assertEqual((grid.crs, grid.pixel_area_km2, grid.resampling), ("EPSG:6933", 0.0009, "nearest"))
        self.assertEqual(grid.fingerprint, aligned_grid(grid.bounds).fingerprint)

    def test_invalid_extents_rejected(self):
        for bounds in ((0, 0, 1), (0, 0, 0, 1), (1, 0, 0, 1), (0, 5, 1, 3),
                       (0, 0, 1, float("inf")), (0, float("nan"), 1, 2), (0, 0, 1e100, 10)):
            with self.subTest(bounds=bounds), self.assertRaisesRegex(ValueError, "extent|grid"):
                aligned_grid(bounds)

    def test_two_dimensional_windows_and_unclipped_halo(self):
        grid = aligned_grid((0, 0, 513 * 30, 514 * 30))
        windows = list(iter_windows(grid))
        self.assertEqual([part.index for part in windows], [0, 1, 2, 3])
        self.assertEqual([part.core for part in windows], [
            Window(0, 0, 512, 512), Window(512, 0, 1, 512),
            Window(0, 512, 512, 2), Window(512, 512, 1, 2),
        ])
        self.assertEqual(windows[0].halo, Window(-1, -1, 514, 514))
        self.assertEqual(windows[-1].halo, Window(511, 511, 3, 4))
        with self.assertRaisesRegex(ValueError, "512"):
            list(iter_windows(grid, block_size=513))


class CountyOwnershipTests(TestCase):
    def test_projected_hole_is_not_owned_or_in_polygon_area(self):
        polygon = Polygon(box(1, 1, 89, 89).exterior.coords, [box(31, 31, 59, 59).exterior.coords])
        index = CountyIndex({"100001": wgs84_geojson(polygon)})
        grid = aligned_grid(index.bounds)
        core = next(iter_windows(grid)).core
        self.assertEqual(index.county_codes, {1: "100001"})
        self.assertAlmostEqual(index.county_areas_km2[1], (88 * 88 - 28 * 28) / 1e6, places=9)
        np.testing.assert_array_equal(index.ownership(grid, core), [[1, 1, 1], [1, 0, 1], [1, 1, 1]])

    def test_touching_counties_independent_of_input_order_and_window_size(self):
        left = wgs84_geojson(box(1, 1, 45, 59))
        right = wgs84_geojson(box(45, 1, 89, 59))
        index = CountyIndex({"100002": right, "100001": left})
        grid = aligned_grid(index.bounds)
        full = index.ownership(grid, next(iter_windows(grid)).core)
        self.assertEqual(index.county_codes, {1: "100001", 2: "100002"})
        self.assertTrue(np.all(full[:, 0] == 1))
        self.assertTrue(np.all(full[:, -1] == 2))
        self.assertTrue(np.all(full[:, 1] > 0))  # centres on the shared edge are not lost
        for part in iter_windows(grid, block_size=1):
            row, col = part.core.row_off, part.core.col_off
            self.assertEqual(index.ownership(grid, part.core).item(), full[row, col])

    def test_shared_wgs84_edge_with_different_vertex_sampling(self):
        lower = Polygon([(100, 30), (101, 30), (101, 31), (100.5, 30.5)])
        upper = Polygon([(100, 30), (101, 31), (100, 31)])
        self.assertTrue(lower.touches(upper))
        index = CountyIndex({"100001": lower, "100002": upper})
        project = Transformer.from_crs("EPSG:4326", "EPSG:6933", always_xy=True)
        west, south = project.transform(100, 30)
        east, north = project.transform(101, 31)
        self.assertAlmostEqual(sum(index.county_areas_km2.values()), (east - west) * (north - south) / 1e6, places=5)
        x, y = project.transform(100.5, 30.5)
        grid = aligned_grid((x - 60, y - 60, x + 60, y + 60))
        owners = index.ownership(grid, next(iter_windows(grid)).core)
        self.assertEqual(set(np.unique(owners)), {1, 2})

    def test_overlap_is_rejected_even_if_it_contains_no_pixel_centre(self):
        left = wgs84_geojson(box(1, 1, 11, 11))
        right = wgs84_geojson(box(6, 6, 14, 14))
        with self.assertRaisesRegex(ValueError, "overlap"):
            CountyIndex({"100001": left, "100002": right})

    def test_invalid_wgs84_geometry_rejected(self):
        for geom in (box(100, 91, 101, 92), Polygon([(1, 1), (2, 2), (2, 1), (1, 2)])):
            with self.subTest(geom=geom), self.assertRaisesRegex(ValueError, "geometry"):
                CountyIndex({"100001": geom})


class AlignedSceneTests(TestCase):
    legend = {0: "water", 1: "other", 8: "target"}

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.grid = aligned_grid((0, 0, 60, 60))
        self.core = next(iter_windows(self.grid)).core

    def raster(self, filename, pixels, *, transform=None, **kwargs):
        return write_raster(self.folder / filename, np.array(pixels, dtype="uint8"),
                            transform=transform or self.grid.transform, **kwargs)

    def scene(self, *paths, crs="EPSG:6933"):
        return RasterSceneInput(paths, crs, self.legend, 8)

    def test_valid_zero_and_nodata_mosaic_into_owned_counts(self):
        path = self.raster("scene.tif", [[0, 8], [1, 255]], nodata=255)
        index = CountyIndex({"100001": wgs84_geojson(box(1, 1, 59, 59))})
        pixels = read_aligned(self.scene(path), self.grid, self.core)
        np.testing.assert_array_equal(pixels, [[0, 8], [1, -1]])
        counts = count_period(index.ownership(self.grid, self.core), pixels, 8)[1]
        self.assertEqual((counts.owned, counts.valid, counts.built), (4, 3, 1))
        self.assertEqual(counts.classes, {0: 1, 1: 1, 8: 1})
        whole = period_metrics(counts, index.county_areas_km2[1])
        self.assertIsNone(whole.target_area_km2)
        self.assertEqual(whole.coverage.exclusion, "below_minimum_coverage")
        partial = period_metrics(counts, index.county_areas_km2[1], minimum_coverage=0.75)
        self.assertEqual(partial.target_area_km2, 0.0009)
        self.assertEqual(partial.coverage.status, "partial")
        self.assertEqual(partial.coverage.fraction, 0.75)
        with open_aligned_scene(self.scene(path), self.grid) as reader:
            one_cell = [count_period(index.ownership(self.grid, part.core), reader.read(part.core), 8)[1]
                        for part in iter_windows(self.grid, block_size=1)]
        self.assertEqual(merge_period_counts(one_cell), counts)

    def test_internal_mask_takes_precedence_over_nodata_metadata(self):
        path = self.raster("mask.tif", [[0, 9], [8, 1]], nodata=0, mask=[[255, 0], [255, 255]])
        np.testing.assert_array_equal(read_aligned(self.scene(path), self.grid, self.core), [[0, -1], [8, 1]])

    def test_empty_source_coverage_and_halo_fill_with_minus_one(self):
        path = self.raster("empty.tif", [[255, 255], [255, 255]], nodata=255)
        halo = next(iter_windows(self.grid)).halo
        np.testing.assert_array_equal(read_aligned(self.scene(path), self.grid, halo), np.full((4, 4), -1))
        path = self.raster("one.tif", [[0]])
        np.testing.assert_array_equal(read_aligned(self.scene(path), self.grid, halo), [
            [-1, -1, -1, -1], [-1, 0, -1, -1], [-1, -1, -1, -1], [-1, -1, -1, -1],
        ])

    def test_wgs84_scene_is_read_on_equal_area_grid(self):
        inverse = Transformer.from_crs("EPSG:6933", "EPSG:4326", always_xy=True)
        x0, y0 = 10_800_000, 3_600_000
        west, south = inverse.transform(x0, y0)
        east, north = inverse.transform(x0 + 60, y0 + 60)
        path = self.raster("wgs84.tif", [[8, 1], [0, 8]], crs="EPSG:4326",
                           transform=from_origin(west, north, (east - west) / 2, (north - south) / 2))
        grid = aligned_grid((x0, y0, x0 + 60, y0 + 60))
        np.testing.assert_array_equal(read_aligned(self.scene(path, crs="EPSG:4326"), grid, self.core),
                                      [[8, 1], [0, 8]])

    def test_adjacent_tiles_mosaic_independently_of_order(self):
        west = self.raster("west.tif", [[8], [1]])
        east = self.raster("east.tif", [[0], [8]], transform=from_origin(30, 60, 30, 30))
        for paths in ((west, east), (east, west)):
            np.testing.assert_array_equal(read_aligned(self.scene(*paths), self.grid, self.core),
                                          [[8, 0], [1, 8]])

    def test_incompatible_overlapping_tiles_rejected_before_sampling(self):
        west = self.raster("west.tif", [[8]], transform=from_origin(0, 60, 29, 30))
        east = self.raster("east.tif", [[1]], transform=from_origin(20, 60, 40, 30))
        for paths in ((west, east), (east, west)):
            with self.assertRaisesRegex(ValueError, "overlap"):
                read_aligned(self.scene(*paths), self.grid, self.core)

    def test_crs_must_be_explicit_and_consistent(self):
        path = self.raster("scene.tif", [[1]])
        for crs in (None, "EPSG:9999999", "EPSG:4326"):
            with self.subTest(crs=crs), self.assertRaisesRegex(ValueError, "CRS"):
                read_aligned(self.scene(path, crs=crs), self.grid, self.core)
        no_embedded_crs = self.raster("no-crs.tif", [[8]], crs=None)
        np.testing.assert_array_equal(read_aligned(self.scene(no_embedded_crs), self.grid, self.core),
                                      [[8, -1], [-1, -1]])

    def test_unknown_class_is_not_silently_missing(self):
        path = self.raster("unknown.tif", [[0, 9]])
        with self.assertRaisesRegex(ValueError, "unknown class"):
            read_aligned(self.scene(path), self.grid, self.core)

    def test_window_read_rejects_nonintegral_or_unboundedRequests(self):
        path = self.raster("scene.tif", [[0]])
        grid = aligned_grid((0, 0, 1000 * 30, 60))
        for window in (Window(0.5, 0, 1, 1), Window(-2, 0, 2, 2), Window(0, 0, 515, 2)):
            with self.subTest(window=window), self.assertRaisesRegex(ValueError, "window"):
                read_aligned(self.scene(path), grid, window)

    def test_scene_inputs_snapshot_paths_and_legend(self):
        paths = [self.folder / "scene.tif"]
        labels = {"0": "other", "8": "target"}
        scene = RasterSceneInput(paths, "EPSG:6933", labels, 8)
        paths.clear()
        labels["8"] = "changed"
        self.assertEqual(len(scene.tile_paths), 1)
        self.assertEqual(scene.legend, {0: "other", 8: "target"})
        with self.assertRaises(TypeError):
            scene.legend[0] = "changed"


class PeriodCoverageTests(TestCase):
    def test_noncounty_pixels_do_not_affect_coverage_or_target_counts(self):
        (counts,) = count_period(np.array([[0, 1], [0, 1]]), np.array([[8, 0], [-1, 1]]), 8).values()
        metrics = period_metrics(counts, 0.01)
        self.assertEqual((counts.owned, counts.valid), (2, 2))
        self.assertEqual(metrics.coverage.fraction, 1.0)
        self.assertEqual(metrics.target_area_km2, 0.0)

    def test_missing_is_not_zero_target_area(self):
        counts = count_period(np.array([[1]]), np.array([[-1]]), 8)[1]
        metrics = period_metrics(counts, 0.01, minimum_coverage=0.01)
        self.assertEqual(metrics.coverage.exclusion, "no_valid_pixels")
        self.assertEqual(metrics.coverage.fraction, 0.0)
        self.assertIsNone(metrics.target_area_km2)
        empty = period_metrics(merge_period_counts([]), 0.01)
        self.assertEqual(empty.coverage.exclusion, "no_owned_pixels")
        self.assertIsNone(empty.coverage.fraction)

    def test_coverage_threshold_must_be_positive_and_at_most_one(self):
        counts = count_period(np.array([[1]]), np.array([[0]]), 8)[1]
        for threshold in (0.0, 1.1, float("nan"), float("inf"), True):
            with self.subTest(threshold=threshold), self.assertRaisesRegex(ValueError, "minimum_coverage"):
                period_metrics(counts, 0.0009, minimum_coverage=threshold)
