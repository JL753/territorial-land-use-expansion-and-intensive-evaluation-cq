import numpy as np
from django.test import SimpleTestCase

from apps.analysis.topsis import rank_by_year, sensitivity, simplex_weights, topsis


class TopsisTests(SimpleTestCase):
    def test_pooled_normalization_and_constant_exclusion(self):
        values = np.array([[1., 1., 7.], [2., 3., 7.], [3., 5., 7.]])
        result = topsis(values)
        self.assertEqual(result.kept, (0, 1))
        self.assertEqual(result.minima, (1., 1.))
        self.assertEqual(result.maxima, (3., 5.))
        self.assertAlmostEqual(sum(result.weights), 1.0)
        self.assertEqual(result.values, (0.0, 0.5, 1.0))

    def test_candidate_from_earlier_year_shares_later_ideal_points(self):
        early = [[1.], [3.]]
        pooled = topsis(np.array([*early, [9.], [10.]]), mode="equal")
        separate = topsis(np.array(early), mode="equal")
        self.assertAlmostEqual(pooled.values[1], 2/9)
        self.assertEqual(separate.values[1], 1.0)

    def test_tied_scores_keep_same_rank_by_year(self):
        keys = [("420103", 2020), ("420101", 2020), ("420102", 2020), ("420102", 2015)]
        self.assertEqual(rank_by_year(keys, [.9, .9, .4, .4]), (1, 1, 3, 1))

    def test_simplex_uses_actual_effective_dimensions(self):
        self.assertEqual(len(set(simplex_weights(3))), 66)
        self.assertEqual(len(set(simplex_weights(5))), 1001)
        self.assertEqual(len(set(simplex_weights(2))), 11)
        self.assertEqual(list(simplex_weights(1)), [(10,)])
        matrix = np.array([[1, 3, 7], [2, 2, 7], [3, 1, 7]], dtype=float)
        scan = sensitivity(matrix, [("420101", 2020), ("420102", 2020), ("420103", 2020)])
        self.assertEqual(scan.combinations, 11)
        self.assertEqual(scan.rank_ranges, ((1, 3), (1, 2), (1, 3)))

    def test_no_imputation_or_constant_scores(self):
        for values in ([[1], [1]], [[float("nan")], [1]], [[1.]]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                topsis(np.array(values))
        with self.assertRaises(ValueError):
            topsis(np.array([[0., 1.], [1., 0.]]), "custom", [0., 0.])


    def test_five_indicator_sensitivity_scans_the_full_weight_simplex(self):
        matrix = np.array([
            [1., 5., 2., 4., 8.],
            [2., 3., 4., 3., 6.],
            [3., 1., 6., 2., 4.],
        ])
        scan = sensitivity(matrix, [("420101", 2020), ("420102", 2020), ("420103", 2020)])
        self.assertEqual(scan.combinations, 1001)
        self.assertEqual(len(scan.rank_ranges), 3)
