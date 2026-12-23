import unittest
from pathlib import Path

from subnetscope.ingest import JsonFileSource
from subnetscope.simulate import ScenarioError, run_scenario

ROOT = Path(__file__).resolve().parent.parent


class TestScenarios(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta = JsonFileSource(ROOT / "data" / "sample_metagraph.json").load()

    def test_cap_reduces_top_share_and_preserves_total(self):
        result = run_scenario(self.meta, "cap:0.10")
        self.assertLessEqual(result.after["top1_share"], 0.1001)
        self.assertAlmostEqual(result.before["total_emission"],
                               result.after["total_emission"], places=5)
        self.assertLess(result.after["gini_emission"],
                        result.before["gini_emission"])

    def test_sharpen_below_one_flattens(self):
        result = run_scenario(self.meta, "sharpen:0.5")
        self.assertLess(result.after["gini_emission"],
                        result.before["gini_emission"])

    def test_sharpen_above_one_concentrates(self):
        result = run_scenario(self.meta, "sharpen:2")
        self.assertGreater(result.after["gini_emission"],
                           result.before["gini_emission"])

    def test_dropout_removes_top_emitter(self):
        result = run_scenario(self.meta, "dropout:1")
        self.assertLess(result.after["top1_share"],
                        result.before["top1_share"])
        self.assertAlmostEqual(result.before["total_emission"],
                               result.after["total_emission"], places=5)

    def test_sybil_adds_neurons_and_dilutes(self):
        result = run_scenario(self.meta, "sybil:20")
        self.assertEqual(result.after["neurons"], result.before["neurons"] + 20)
        self.assertLess(result.after["top1_share"],
                        result.before["top1_share"])

    def test_scale_is_concentration_invariant(self):
        result = run_scenario(self.meta, "scale:2.0")
        self.assertAlmostEqual(result.before["gini_emission"],
                               result.after["gini_emission"], places=6)
        self.assertAlmostEqual(result.after["total_emission"],
                               2 * result.before["total_emission"], places=5)

    def test_unknown_scenario_rejected(self):
        with self.assertRaises(ScenarioError):
            run_scenario(self.meta, "moon:100")

    def test_invalid_values_rejected(self):
        for spec in ("cap:0", "cap:2", "sharpen:0", "dropout:0",
                     "sybil:0", "scale:-1", "cap:abc"):
            with self.assertRaises(ScenarioError, msg=spec):
                run_scenario(self.meta, spec)


if __name__ == "__main__":
    unittest.main()
