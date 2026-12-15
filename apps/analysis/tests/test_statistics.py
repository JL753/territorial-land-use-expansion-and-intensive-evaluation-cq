from django.test import SimpleTestCase

from apps.analysis.statistics import equal_county_means, indicator_correlations, median_quadrants, spearman


class StatisticsTests(SimpleTestCase):
    def test_spearman_reversed_and_matched_pairs_only(self):
        result = spearman([(1, 5), (2, 4), (3, 1), (None, 7), (4, None)])
        self.assertEqual(result.n, 3)
        self.assertAlmostEqual(result.rho, -1)

    def test_ties_use_average_rank(self):
        result = spearman([(1, 1), (1, 3), (3, 4), (4, 4)])
        self.assertEqual(result.n, 4)
        self.assertAlmostEqual(result.rho, 8/9)

    def test_constant_or_too_few_pairs_have_no_coefficient(self):
        for pairs, expected in [([(1, 9), (2, 6)], "too_few_pairs"), ([(1, 2), (1, 3), (1, 4)], "constant_input")]:
            outcome = spearman(pairs)
            self.assertIsNone(outcome.rho)
            self.assertEqual(outcome.reason, expected)

    def test_groups_are_equal_county_means_with_coverage(self):
        result = equal_county_means({"A": .8, "B": .2, "C": None}, {"g": ["A", "A", "B", "C"], "empty": ["C"]})
        self.assertEqual(result["g"].mean, .5)
        self.assertEqual((result["g"].valid, result["g"].members), (2, 3))
        self.assertAlmostEqual(result["g"].coverage, 2/3)
        self.assertIsNone(result["empty"].mean)


    def test_indicator_correlations_are_calculated_within_each_year(self):
        keys = [("A", 2020), ("B", 2020), ("C", 2020), ("A", 2021), ("B", 2021), ("C", 2021)]
        values = [[1, 3], [2, 2], [3, 1], [1, 1], [2, 2], [3, 3]]
        rows = indicator_correlations(keys, ["population", "gdp"], values,
                                      {"population": "人口", "gdp": "GDP"})
        self.assertEqual(len(rows), 2)
        self.assertEqual([row["year"] for row in rows], [2020, 2021])
        self.assertEqual([row["rho"] for row in rows], [-1.0, 1.0])
        self.assertTrue(all(row["high_correlation"] for row in rows))
        self.assertEqual(rows[0]["indicator_a_label"], "人口")


    def test_median_quadrants_cover_all_four_relative_groups(self):
        result = median_quadrants(
            {"A": 1, "B": 3, "C": 1, "D": 3},
            {"A": 1, "B": 1, "C": 3, "D": 3},
        )
        self.assertEqual((result["x_threshold"], result["y_threshold"]), (2, 2))
        self.assertEqual({item["region_code"]: item["quadrant"] for item in result["points"]},
                         {"A": "LL", "B": "HL", "C": "LH", "D": "HH"})
