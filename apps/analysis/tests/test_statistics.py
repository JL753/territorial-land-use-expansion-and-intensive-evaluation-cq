from django.test import SimpleTestCase

from apps.analysis.statistics import equal_county_means, spearman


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
