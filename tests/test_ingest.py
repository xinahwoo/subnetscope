import json
import tempfile
import unittest
from pathlib import Path

from subnetscope.ingest import IngestError, JsonFileSource, load_source, parse_metagraph

ROOT = Path(__file__).resolve().parent.parent


def minimal(**overrides):
    data = {
        "subnet": {"netuid": 9, "name": "T", "tempo": 100},
        "block": 500,
        "neurons": [
            {"uid": 0, "validator_permit": True, "stake": 100,
             "weights": {"1": 0.7, "2": 0.3}},
            {"uid": 1, "emission": 0.6},
            {"uid": 2, "emission": 0.4},
        ],
    }
    data.update(overrides)
    return data


class TestParse(unittest.TestCase):
    def test_minimal(self):
        meta = parse_metagraph(minimal())
        self.assertEqual(meta.netuid, 9)
        self.assertEqual(len(meta.validators), 1)
        self.assertEqual(len(meta.miners), 2)
        self.assertEqual(meta.validators[0].weights, {1: 0.7, 2: 0.3})

    def test_weights_as_aligned_list(self):
        data = minimal()
        data["neurons"][0]["weights"] = [0.0, 0.7, 0.3]
        meta = parse_metagraph(data)
        self.assertEqual(meta.validators[0].weights, {1: 0.7, 2: 0.3})

    def test_weights_as_objects(self):
        data = minimal()
        data["neurons"][0]["weights"] = [
            {"uid": 1, "weight": 0.7}, {"uid": 2, "weight": 0.3}]
        meta = parse_metagraph(data)
        self.assertEqual(meta.validators[0].weights, {1: 0.7, 2: 0.3})

    def test_missing_uid_rejected(self):
        data = minimal()
        del data["neurons"][1]["uid"]
        with self.assertRaises(IngestError):
            parse_metagraph(data)

    def test_duplicate_uid_rejected(self):
        data = minimal()
        data["neurons"][2]["uid"] = 1
        with self.assertRaises(IngestError):
            parse_metagraph(data)

    def test_empty_neurons_rejected(self):
        with self.assertRaises(IngestError):
            parse_metagraph(minimal(neurons=[]))

    def test_non_object_rejected(self):
        with self.assertRaises(IngestError):
            parse_metagraph([1, 2, 3])


class TestFileSource(unittest.TestCase):
    def test_sample_files_load(self):
        for name in ("sample_metagraph.json", "sample_healthy.json"):
            meta = JsonFileSource(ROOT / "data" / name).load()
            self.assertEqual(len(meta.neurons), 24)
            self.assertEqual(len(meta.validators), 6)

    def test_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(IngestError):
                JsonFileSource(path).load()

    def test_missing_file(self):
        with self.assertRaises(IngestError):
            JsonFileSource(ROOT / "data" / "nope.json").load()

    def test_live_spec_without_sdk_gives_install_hint(self):
        # The SDK is intentionally not a dependency; if it happens to be
        # installed in the test environment this test is not meaningful.
        try:
            import bittensor  # noqa: F401
        except ImportError:
            with self.assertRaises(IngestError) as ctx:
                load_source("live:1@finney")
            self.assertIn("pip install bittensor", str(ctx.exception))

    def test_bad_live_spec(self):
        with self.assertRaises(IngestError):
            load_source("live:abc")


if __name__ == "__main__":
    unittest.main()
