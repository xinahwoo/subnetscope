import math
import unittest

from subnetscope import metrics


class TestGini(unittest.TestCase):
    def test_equal_distribution_is_zero(self):
        self.assertAlmostEqual(metrics.gini([1, 1, 1, 1]), 0.0)

    def test_one_holder_approaches_one(self):
        self.assertAlmostEqual(metrics.gini([0, 0, 0, 10]), 0.75)

    def test_empty_and_zero(self):
        self.assertEqual(metrics.gini([]), 0.0)
        self.assertEqual(metrics.gini([0, 0]), 0.0)

    def test_scale_invariant(self):
        self.assertAlmostEqual(metrics.gini([1, 2, 9]),
                               metrics.gini([100, 200, 900]))


class TestConcentration(unittest.TestCase):
    def test_hhi_equal(self):
        self.assertAlmostEqual(metrics.hhi([1, 1, 1, 1]), 0.25)

    def test_hhi_monopoly(self):
        self.assertAlmostEqual(metrics.hhi([10, 0, 0]), 1.0)

    def test_effective_number(self):
        self.assertAlmostEqual(metrics.effective_number([1, 1, 1, 1]), 4.0)
        self.assertEqual(metrics.effective_number([0, 0]), 0.0)

    def test_top_share(self):
        self.assertAlmostEqual(metrics.top_share([5, 3, 2], 1), 0.5)
        self.assertAlmostEqual(metrics.top_share([5, 3, 2], 2), 0.8)

    def test_nakamoto(self):
        self.assertEqual(metrics.nakamoto_coefficient([60, 40]), 1)
        self.assertEqual(metrics.nakamoto_coefficient([30, 30, 30, 10]), 2)
        self.assertEqual(metrics.nakamoto_coefficient([25, 25, 25, 25]), 3)

    def test_entropy_max_for_equal(self):
        self.assertAlmostEqual(metrics.shannon_entropy([1, 1, 1, 1]),
                               math.log(4))


class TestCorrelation(unittest.TestCase):
    def test_pearson_perfect(self):
        self.assertAlmostEqual(metrics.pearson([1, 2, 3], [2, 4, 6]), 1.0)
        self.assertAlmostEqual(metrics.pearson([1, 2, 3], [6, 4, 2]), -1.0)

    def test_pearson_zero_variance(self):
        self.assertEqual(metrics.pearson([1, 1, 1], [1, 2, 3]), 0.0)

    def test_cosine(self):
        self.assertAlmostEqual(metrics.cosine([1, 0], [0, 1]), 0.0)
        self.assertAlmostEqual(metrics.cosine([3, 4], [3, 4]), 1.0)

    def test_jaccard(self):
        self.assertAlmostEqual(metrics.jaccard({1, 2}, {2, 3}), 1 / 3)
        self.assertEqual(metrics.jaccard(set(), set()), 1.0)


if __name__ == "__main__":
    unittest.main()
