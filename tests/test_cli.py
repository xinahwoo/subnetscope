import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from subnetscope.cli import main

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = str(ROOT / "data" / "sample_metagraph.json")
HEALTHY = str(ROOT / "data" / "sample_healthy.json")


def run(argv):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class TestCli(unittest.TestCase):
    def test_analyze_markdown(self):
        code, out, _ = run(["analyze", SAMPLE])
        self.assertEqual(code, 0)
        self.assertIn("Health score", out)
        self.assertIn("weight-copying", out)

    def test_analyze_json_is_valid_and_complete(self):
        code, out, _ = run(["analyze", SAMPLE, "--format", "json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["subnet"]["netuid"], 42)
        self.assertIn("gini_emission", data["concentration"])
        self.assertTrue(any(p["flagged"] for p in data["weight_copying"]))

    def test_analyze_out_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "report.md"
            code, _, _ = run(["analyze", SAMPLE, "--out", str(out_path)])
            self.assertEqual(code, 0)
            self.assertIn("SubnetScope report", out_path.read_text())

    def test_health_and_anomalies_and_validate(self):
        for argv in (["health", SAMPLE], ["anomalies", SAMPLE],
                     ["validate", SAMPLE]):
            code, out, _ = run(argv)
            self.assertEqual(code, 0, argv)
            self.assertTrue(out.strip())

    def test_copycheck_fail_on_flag(self):
        code, _, _ = run(["copycheck", SAMPLE, "--fail-on-flag"])
        self.assertEqual(code, 1)
        code, _, _ = run(["copycheck", HEALTHY, "--fail-on-flag"])
        self.assertEqual(code, 0)

    def test_simulate_text_and_json(self):
        code, out, _ = run(["simulate", SAMPLE, "cap:0.10", "sybil:20"])
        self.assertEqual(code, 0)
        self.assertIn("health delta", out)
        code, out, _ = run(["simulate", SAMPLE, "cap:0.10", "--format", "json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)[0]["scenario"], "cap:0.10")

    def test_compare(self):
        code, out, _ = run(["compare", SAMPLE, HEALTHY])
        self.assertEqual(code, 0)
        self.assertIn("netuid 42", out)
        self.assertIn("netuid 43", out)

    def test_selftest(self):
        code, out, _ = run(["selftest"])
        self.assertEqual(code, 0)
        self.assertIn("Synthetic metagraph suite", out)

    def test_missing_file_is_clean_error(self):
        code, _, err = run(["analyze", "data/does-not-exist.json"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)


if __name__ == "__main__":
    unittest.main()
