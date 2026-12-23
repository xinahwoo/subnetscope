import unittest
from pathlib import Path

from subnetscope.analysis import analyse, anomalies, concentration, health, weight_copying
from subnetscope.ingest import JsonFileSource
from subnetscope.testing_framework import synthetic_metagraph

ROOT = Path(__file__).resolve().parent.parent


class TestSampleData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.problem = analyse(JsonFileSource(ROOT / "data" / "sample_metagraph.json").load())
        cls.healthy = analyse(JsonFileSource(ROOT / "data" / "sample_healthy.json").load())

    def test_planted_copying_pair_flagged_exactly_once(self):
        flagged = [p for p in self.problem.copy_pairs if p.flagged]
        self.assertEqual(len(flagged), 1)
        self.assertEqual({flagged[0].validator_a, flagged[0].validator_b}, {0, 1})
        self.assertGreater(flagged[0].pearson, 0.99)

    def test_healthy_has_no_flagged_pairs_or_anomalies(self):
        self.assertFalse([p for p in self.healthy.copy_pairs if p.flagged])
        self.assertEqual(self.healthy.anomalies, ())

    def test_planted_anomalies_found(self):
        codes = {a.code for a in self.problem.anomalies}
        self.assertTrue(
            {"emission-whale", "inactive-earner", "weight-copying",
             "coldkey-cluster", "stale"} <= codes)

    def test_healthy_outscores_problematic(self):
        self.assertGreater(self.healthy.health.score, self.problem.health.score)
        self.assertEqual(self.healthy.health.grade, "A")

    def test_health_components_weighted_to_score(self):
        total = sum(c.score * c.weight for c in self.problem.health.components)
        self.assertAlmostEqual(total, self.problem.health.score)
        self.assertAlmostEqual(
            sum(c.weight for c in self.problem.health.components), 1.0)


class TestSyntheticScenarios(unittest.TestCase):
    def test_concentrated_has_high_gini(self):
        conc = concentration(synthetic_metagraph("concentrated"))
        self.assertGreater(conc.gini_emission, 0.7)
        self.assertGreater(conc.top1_emission_share, 0.5)

    def test_copying_scenario_flagged(self):
        pairs = weight_copying(synthetic_metagraph("copying"))
        self.assertTrue(any(p.flagged for p in pairs))

    def test_stale_scenario_flagged(self):
        codes = {a.code for a in anomalies(synthetic_metagraph("stale"))}
        self.assertIn("stale", codes)

    def test_synthetic_is_deterministic(self):
        a = synthetic_metagraph("healthy", seed=3)
        b = synthetic_metagraph("healthy", seed=3)
        self.assertEqual([n.emission for n in a.neurons],
                         [n.emission for n in b.neurons])

    def test_health_score_bounds(self):
        for scenario in ("healthy", "concentrated", "copying", "stale"):
            score = health(synthetic_metagraph(scenario)).score
            self.assertGreaterEqual(score, 0.0)
            self.assertLessEqual(score, 100.0)


if __name__ == "__main__":
    unittest.main()
