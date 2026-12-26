from django.test import SimpleTestCase
from shapely.geometry import box, mapping

from apps.analysis.spatial_autocorrelation import compute_spatial_autocorrelation, queen_neighbors


def geo(geometry):
    return mapping(geometry)


class SpatialAutocorrelationTests(SimpleTestCase):
    def test_queen_contiguity_includes_shared_edges_and_corner_touches(self):
        geometries = {
            "A": geo(box(0, 0, 1, 1)),
            "B": geo(box(1, 0, 2, 1)),
            "C": geo(box(1, 1, 2, 2)),
            "D": geo(box(5, 5, 6, 6)),
        }
        neighbors = queen_neighbors(geometries)
        self.assertEqual(neighbors["A"], ("B", "C"))
        self.assertEqual(neighbors["B"], ("A", "C"))
        self.assertEqual(neighbors["C"], ("A", "B"))
        self.assertEqual(neighbors["D"], ())

    def test_global_and_local_statistics_are_reproducible_and_fdr_adjusted(self):
        geometries = {
            "A": geo(box(0, 0, 1, 1)),
            "B": geo(box(1, 0, 2, 1)),
            "C": geo(box(0, 1, 1, 2)),
            "D": geo(box(1, 1, 2, 2)),
        }
        values = {
            "expansion_intensity_pct": {"A": 1, "B": 2, "C": 3, "D": 4},
            "intensive_score": {"A": 4, "B": 3, "C": 2, "D": 1},
        }
        first = compute_spatial_autocorrelation(values, geometries, seed=77, permutations=99)
        second = compute_spatial_autocorrelation(values, geometries, seed=77, permutations=99)
        self.assertEqual(first, second)
        self.assertTrue(first["available"])
        self.assertEqual(first["weights"], "queen_contiguity_row_standardized")
        for key in ("expansion_intensity_pct", "intensive_score"):
            result = first[key]
            self.assertEqual(result["global_moran"]["n"], 4)
            self.assertIsNotNone(result["global_moran"]["i"])
            self.assertGreaterEqual(result["global_moran"]["p_value"], 0)
            self.assertLessEqual(result["global_moran"]["p_value"], 1)
            self.assertEqual(len(result["local"]), 4)
            self.assertTrue(all(0 <= row["q_value"] <= 1 for row in result["local"]))

    def test_island_counties_are_reported_and_excluded_from_spatial_sample(self):
        geometries = {
            "A": geo(box(0, 0, 1, 1)),
            "B": geo(box(1, 0, 2, 1)),
            "C": geo(box(2, 0, 3, 1)),
            "D": geo(box(8, 8, 9, 9)),
        }
        values = {"expansion_intensity_pct": {"A": 1, "B": 2, "C": 3, "D": 4},
                  "intensive_score": {"A": 4, "B": 3, "C": 2, "D": 1}}
        result = compute_spatial_autocorrelation(values, geometries, seed=3, permutations=99)
        self.assertEqual(result["expansion_intensity_pct"]["global_moran"]["n"], 3)
        self.assertEqual(result["expansion_intensity_pct"]["islands"], ["D"])
        self.assertEqual(len(result["expansion_intensity_pct"]["local"]), 3)

    def test_constant_input_and_no_neighbor_samples_are_explicitly_unavailable(self):
        connected = {"A": geo(box(0, 0, 1, 1)), "B": geo(box(1, 0, 2, 1)),
                     "C": geo(box(0, 1, 1, 2)), "D": geo(box(1, 1, 2, 2))}
        constant = compute_spatial_autocorrelation(
            {"expansion_intensity_pct": dict.fromkeys(connected, 1)}, connected, seed=5, permutations=99,
        )
        self.assertEqual(constant["expansion_intensity_pct"]["global_moran"]["reason"], "constant_input")
        self.assertEqual(constant["expansion_intensity_pct"]["local"], [])

        isolated = {code: geo(box(index * 3, 0, index * 3 + 1, 1))
                    for index, code in enumerate(("A", "B", "C"))}
        no_neighbors = compute_spatial_autocorrelation(
            {"expansion_intensity_pct": {"A": 1, "B": 2, "C": 3}}, isolated, seed=5, permutations=99,
        )
        self.assertEqual(no_neighbors["expansion_intensity_pct"]["global_moran"]["reason"], "too_few_neighbors")
        self.assertEqual(no_neighbors["expansion_intensity_pct"]["islands"], ["A", "B", "C"])

    def test_invalid_or_overlapping_geometry_is_not_silently_repaired(self):
        invalid = {
            "A": {"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]},
        }
        result = compute_spatial_autocorrelation(
            {"expansion_intensity_pct": {"A": 1}}, invalid, seed=1, permutations=99,
        )
        self.assertFalse(result["available"])
        self.assertEqual(result["reason"], "invalid_geometry")
        self.assertEqual(result["expansion_intensity_pct"]["global_moran"]["reason"], "invalid_geometry")

        overlapping = {"A": geo(box(0, 0, 2, 2)), "B": geo(box(1, 1, 3, 3))}
        overlap_result = compute_spatial_autocorrelation(
            {"expansion_intensity_pct": {"A": 1, "B": 2}}, overlapping, seed=1, permutations=99,
        )
        self.assertFalse(overlap_result["available"])
        self.assertEqual(overlap_result["reason"], "invalid_geometry")
