import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import api
from v5.reporting import build_reliability_report, load_history_records


class V5ReportingTests(unittest.TestCase):
    def test_loader_counts_malformed_and_non_object_lines(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "history.jsonl"
            path.write_text('{"ok": 1}\nnot-json\n[]\n', encoding="utf-8")
            records, stats = load_history_records(path)
        self.assertEqual(records, [{"ok": 1}])
        self.assertEqual(stats["valid_object_lines"], 1)
        self.assertEqual(stats["malformed_lines"], 1)
        self.assertEqual(stats["non_object_lines"], 1)

    def test_report_does_not_turn_malformed_aggregate_rows_into_failures(self):
        records = [
            {
                "netuid": 1, "uid": 7,
                "measured_at": f"2026-12-28T00:0{i}:00Z",
                "success": 5, "attempts": 5, "median_ms": 30.0,
            }
            for i in range(3)
        ]
        records.append({"netuid": 1, "uid": 7, "measured_at": "bad-time"})
        report = build_reliability_report(records)
        miner = report["results"][0]
        self.assertEqual(report["rejected_records"], 1)
        self.assertEqual(miner["scan_count"], 3)
        self.assertEqual(miner["successful_probes"], 3)
        self.assertEqual(miner["failed_probes"], 0)
        self.assertEqual(miner["status"], "insufficient_data")

    def test_partial_scan_counts_as_failed_scan_and_one_observation(self):
        records = [
            {
                "netuid": 1, "uid": 7,
                "measured_at": f"2026-12-28T00:0{i}:00Z",
                "success": 4 if i == 2 else 5,
                "attempts": 5,
                "median_ms": 30.0,
            }
            for i in range(3)
        ]
        report = build_reliability_report(
            records, min_observations=2, recent_window=2
        )
        miner = report["results"][0]
        self.assertEqual(miner["scan_count"], 3)
        self.assertEqual(miner["observation_count"], 3)
        self.assertEqual(miner["failed_probes"], 1)

    def test_latest_timestamp_uses_utc_order_not_lexical_order(self):
        records = [
            {
                "netuid": 1, "uid": 7,
                "measured_at": "2026-12-28T03:00:00+03:00",
                "success": 5, "attempts": 5, "median_ms": 30.0,
            },
            {
                "netuid": 1, "uid": 7,
                "measured_at": "2026-12-28T00:01:00+00:00",
                "success": 5, "attempts": 5, "median_ms": 30.0,
            },
        ]
        report = build_reliability_report(records, min_observations=2, recent_window=2)
        self.assertEqual(
            report["results"][0]["latest_measured_at"],
            "2026-12-28T00:01:00+00:00",
        )

    def test_netuid_filter_and_limit(self):
        records = []
        for netuid in (1, 2):
            records.append({
                "netuid": netuid, "uid": 3,
                "measured_at": "2026-12-28T00:00:00Z",
                "success": 1, "attempts": 1, "median_ms": 20.0,
            })
        report = build_reliability_report(records, netuid=2, limit=1)
        self.assertEqual(report["miner_count"], 1)
        self.assertEqual(report["results"][0]["netuid"], 2)


class V5ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.history = Path(self.tmp.name) / "history.jsonl"
        self.client = TestClient(api.app)
        self.v5_history = Path(self.tmp.name) / "v5_history.jsonl"
        self.patch = patch.object(api, "HISTORY_FILE", self.history)
        self.v5_patch = patch.object(api, "V5_HISTORY_FILE", self.v5_history)
        self.patch.start()
        self.v5_patch.start()

    def tearDown(self):
        self.v5_patch.stop()
        self.patch.stop()
        self.tmp.cleanup()

    def _write_rows(self, rows):
        self.history.write_text(
            "\n".join(json.dumps(row) for row in rows) + "\n",
            encoding="utf-8",
        )

    def test_reliability_endpoint_exposes_insufficient_history_honestly(self):
        self._write_rows([
            {
                "netuid": 1, "uid": 2,
                "measured_at": f"2026-12-28T00:0{i}:00Z",
                "success": 5, "attempts": 5, "median_ms": 30.0,
            }
            for i in range(3)
        ])
        response = self.client.get("/api/v5/miners/reliability")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["miner_count"], 1)
        self.assertEqual(body["results"][0]["status"], "insufficient_data")
        self.assertIsNone(body["results"][0]["risk_score"])

    def test_reliability_endpoint_accepts_explicit_small_window(self):
        self._write_rows([
            {
                "netuid": 1, "uid": 2,
                "measured_at": f"2026-12-28T00:0{i}:00Z",
                "success": 5, "attempts": 5, "median_ms": 30.0,
            }
            for i in range(3)
        ])
        response = self.client.get(
            "/api/v5/miners/reliability?min_observations=2&recent_window=2"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["assessment_quality"], "partial")

    def test_backtesting_endpoint_returns_no_positive_cases(self):
        self._write_rows([
            {
                "netuid": 1, "uid": 2,
                "measured_at": f"2026-12-28T00:0{i}:00Z",
                "success": 5, "attempts": 5, "median_ms": 30.0,
            }
            for i in range(3)
        ])
        response = self.client.get("/api/v5/backtesting")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "no_positive_cases")
        self.assertIsNone(response.json()["metrics"]["recall"])

    def test_v5_endpoint_returns_503_when_history_missing(self):
        response = self.client.get("/api/v5/backtesting")
        self.assertEqual(response.status_code, 503)

    def test_v5_endpoint_returns_503_for_unreadable_history(self):
        self.history.write_bytes(b"\xff\xfe")
        response = self.client.get("/api/v5/backtesting")
        self.assertEqual(response.status_code, 503)
        self.assertIn("history", response.json()["detail"].lower())

    def test_v5_endpoint_rejects_invalid_parameters(self):
        response = self.client.get("/api/v5/miners/reliability?recent_window=1")
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
