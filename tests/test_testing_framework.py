import unittest

from subnetscope.testing_framework import (
    check_monotonicity,
    check_sybil_resistance,
    proportional_mechanism,
    run_mechanism_suite,
    run_synthetic_suite,
    softmax_mechanism,
    sqrt_mechanism,
    topk_mechanism,
)

SCORES = {0: 0.9, 1: 0.6, 2: 0.4, 3: 0.2, 4: 0.1}


class TestMechanismProbes(unittest.TestCase):
    def test_proportional_passes_everything(self):
        results = run_mechanism_suite(proportional_mechanism, SCORES)
        self.assertTrue(all(r.passed for r in results),
                        [r.detail for r in results if not r.passed])

    def test_sqrt_is_sybil_vulnerable(self):
        result = check_sybil_resistance(sqrt_mechanism, SCORES)
        self.assertFalse(result.passed)

    def test_proportional_is_sybil_neutral(self):
        self.assertTrue(check_sybil_resistance(proportional_mechanism, SCORES).passed)

    def test_monotonicity_catches_inverted_mechanism(self):
        def inverted(scores):
            total = sum(1.0 / s for s in scores.values())
            return {uid: (1.0 / s) / total for uid, s in scores.items()}

        self.assertFalse(check_monotonicity(inverted, SCORES).passed)

    def test_softmax_and_topk_are_monotonic(self):
        self.assertTrue(check_monotonicity(softmax_mechanism(0.2), SCORES).passed)
        self.assertTrue(check_monotonicity(topk_mechanism(2), SCORES).passed)

    def test_synthetic_suite_passes(self):
        results = run_synthetic_suite()
        self.assertTrue(all(r.passed for r in results),
                        [r.detail for r in results if not r.passed])


if __name__ == "__main__":
    unittest.main()
