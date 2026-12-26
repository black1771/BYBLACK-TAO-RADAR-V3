import json
import tempfile
import unittest
from pathlib import Path

import sys
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build_radar_snapshot import build_snapshot, load_history


class TestSnapshotBuilder(unittest.TestCase):
    def test_builds_snapshot_from_jsonl_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "subnets.json").write_text(json.dumps({"subnets":[{"netuid":5,"tempo":10}]}), encoding="utf-8")
            (data / "subnet_discovery.json").write_text(json.dumps({"subnets":[{"netuid":5,"axon_count":1,"axon_ratio":1.0}]}), encoding="utf-8")
            (data / "miner_probe.json").write_text(json.dumps({"network":"finney","results":[{"netuid":5,"uid":2,"hotkey":"hk","endpoint":"127.0.0.1:1","tcp":{"status":"open"}}]}), encoding="utf-8")
            (data / "subnet_deep_audit.json").write_text(json.dumps({"subnets":{"5":{"subnet_identity":{"subnet_name":"Test"}}}}), encoding="utf-8")
            (data / "latency_history_20261226.jsonl").write_text(
                json.dumps({"netuid":5,"uid":2,"measured_at":"2026-01-01T00:00:00Z","success":4,"attempts":5,"median_ms":12.5})+"\n",
                encoding="utf-8",
            )
            result = build_snapshot(data)
        self.assertEqual(result["statistics"]["miners_tested"], 1)
        self.assertEqual(result["statistics"]["benchmarked"], 1)
        self.assertEqual(result["miners"][0]["benchmark"]["median_ms"], 12.5)
        self.assertEqual(result["subnets"][0]["name"], "Test")
        self.assertFalse(result["miners"][0]["protocol_tested"])

    def test_history_rejects_invalid_json_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "latency_history_20261226.jsonl"
            path.write_text("{broken\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_history(Path(tmp))


if __name__ == "__main__":
    unittest.main()
