from django.test import SimpleTestCase

from apps.analysis.results import _adjacency_from_series


class AdjacencyChartTests(SimpleTestCase):
    def test_aggregates_counties_periods_and_keeps_unknown_out_of_known_share(self):
        evidence = "a" * 64
        series = [
            {"region_code": "990101", "start_year": 2015, "year": 2020, "metric": "adjacent_pixels",
             "value": 4, "evidence_key": evidence},
            {"region_code": "990101", "start_year": 2015, "year": 2020, "metric": "non_adjacent_pixels",
             "value": 2, "evidence_key": evidence},
            {"region_code": "990101", "start_year": 2015, "year": 2020, "metric": "unknown_adjacency_pixels",
             "value": 1, "evidence_key": evidence},
            {"region_code": "990101", "start_year": 2015, "year": 2020, "metric": "displacement_m",
             "value": 30.0, "evidence_key": evidence},
            {"region_code": "990101", "start_year": 2015, "year": 2020, "metric": "bearing_deg",
             "value": 90.0, "evidence_key": evidence},
        ]
        rows = _adjacency_from_series(series)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["known_gain_pixels"], 6)
        self.assertAlmostEqual(row["adjacent_share_known"], 4 / 6)
        self.assertAlmostEqual(row["unknown_share_total"], 1 / 7)
        self.assertEqual(row["displacement_m"], 30.0)
        self.assertEqual(row["bearing_deg"], 90.0)
        self.assertEqual(row["evidence_key"], evidence)

    def test_missing_counts_and_zero_denominators_remain_null(self):
        series = [
            {"region_code": "990102", "start_year": 2015, "year": 2020, "metric": "adjacent_pixels",
             "value": None, "evidence_key": "b" * 64},
            {"region_code": "990102", "start_year": 2015, "year": 2020, "metric": "non_adjacent_pixels",
             "value": None, "evidence_key": "b" * 64},
            {"region_code": "990102", "start_year": 2015, "year": 2020, "metric": "unknown_adjacency_pixels",
             "value": None, "evidence_key": "b" * 64},
        ]
        row = _adjacency_from_series(series)[0]
        self.assertIsNone(row["known_gain_pixels"])
        self.assertIsNone(row["adjacent_share_known"])
        self.assertIsNone(row["unknown_share_total"])

        zero_series = [
            {"region_code": "990103", "start_year": 2015, "year": 2020, "metric": "adjacent_pixels",
             "value": 0, "evidence_key": "c" * 64},
            {"region_code": "990103", "start_year": 2015, "year": 2020, "metric": "non_adjacent_pixels",
             "value": 0, "evidence_key": "c" * 64},
            {"region_code": "990103", "start_year": 2015, "year": 2020, "metric": "unknown_adjacency_pixels",
             "value": 0, "evidence_key": "c" * 64},
        ]
        zero = _adjacency_from_series(zero_series)[0]
        self.assertEqual(zero["known_gain_pixels"], 0)
        self.assertIsNone(zero["adjacent_share_known"])
        self.assertIsNone(zero["unknown_share_total"])
