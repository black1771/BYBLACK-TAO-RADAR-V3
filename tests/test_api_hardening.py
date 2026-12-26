import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import api


class TestApiHardening(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.snapshot = self.base / "snapshot.json"
        self.history = self.base / "history.jsonl"
        self.client = TestClient(api.app)
        self.data_patch = patch.object(api, "DATA_FILE", self.snapshot)
        self.history_patch = patch.object(api, "HISTORY_FILE", self.history)
        self.data_patch.start()
        self.history_patch.start()

    def tearDown(self):
        self.data_patch.stop()
        self.history_patch.stop()
        self.tmp.cleanup()

    def test_invalid_snapshot_returns_controlled_503(self):
        self.snapshot.write_text("{broken", encoding="utf-8")
        response = self.client.get("/api/miners/health")
        self.assertEqual(response.status_code, 503)
        self.assertIn("invalid", response.json()["detail"].lower())

    def test_snapshot_wrong_shape_returns_503(self):
        self.snapshot.write_text(json.dumps({"miners": {}}), encoding="utf-8")
        response = self.client.get("/api/miners/health")
        self.assertEqual(response.status_code, 503)

    def test_history_ignores_corrupt_and_non_object_lines(self):
        self.history.write_text(
            "{bad json}\n[]\n"
            + json.dumps({"netuid": 1, "uid": 2, "measured_at": "2026-01-01T00:00:00Z"})
            + "\n",
            encoding="utf-8",
        )
        response = self.client.get("/api/miners/1/2/history")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(len(response.json()["results"]), 1)

    def test_history_limit_bounds_returned_records_and_keeps_newest(self):
        rows = [
            {"netuid": 1, "uid": 2, "measured_at": f"2026-01-01T00:00:{i:02d}Z", "success": i}
            for i in range(10)
        ]
        self.history.write_text("\n".join(json.dumps(x) for x in rows) + "\n", encoding="utf-8")
        response = self.client.get("/api/miners/1/2/history?limit=3")
        body = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["count"], 10)
        self.assertEqual([x["success"] for x in body["results"]], [7, 8, 9])


    def test_history_orders_mixed_timezone_offsets_chronologically(self):
        rows = [
            {"netuid": 1, "uid": 2, "measured_at": "2026-01-01T00:30:00+02:00", "success": 1},
            {"netuid": 1, "uid": 2, "measured_at": "2026-01-01T00:00:00Z", "success": 2},
        ]
        self.history.write_text("\n".join(json.dumps(x) for x in rows) + "\n", encoding="utf-8")
        response = self.client.get("/api/miners/1/2/history?limit=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["success"], 2)

    def test_confidence_history_reconstructs_cumulative_estimates(self):
        self.snapshot.write_text(json.dumps({
            "miners": [{
                "netuid": 1, "uid": 2,
                "protocol_tested": False, "ai_quality_tested": False,
            }],
            "subnets": [],
        }), encoding="utf-8")
        rows = [
            {"netuid": 1, "uid": 2, "measured_at": f"2026-01-01T00:0{i}:00Z",
             "attempts": 5, "success": 5, "median_ms": 40.0}
            for i in range(3)
        ]
        self.history.write_text("\n".join(json.dumps(x) for x in rows) + "\n", encoding="utf-8")
        response = self.client.get("/api/miners/1/2/confidence-history")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["count"], 3)
        self.assertTrue(body["historical_estimate"])
        self.assertEqual([x["record_count"] for x in body["results"]], [1, 2, 3])
        self.assertEqual([x["total_attempts"] for x in body["results"]], [5, 10, 15])
        self.assertLessEqual(body["results"][0]["confidence_score"], body["results"][-1]["confidence_score"])
        self.assertIn(body["trend"], ("improving", "stable", "declining"))
        self.assertFalse(body["confidence_loss_detected"])

    def test_confidence_history_orders_mixed_timezone_offsets_chronologically(self):
        self.snapshot.write_text(json.dumps({
            "miners": [{"netuid": 1, "uid": 2}],
            "subnets": [],
        }), encoding="utf-8")
        rows = [
            {"netuid": 1, "uid": 2, "measured_at": "2026-01-01T00:30:00+02:00",
             "attempts": 2, "success": 2, "median_ms": 40.0},
            {"netuid": 1, "uid": 2, "measured_at": "2026-01-01T00:00:00Z",
             "attempts": 3, "success": 3, "median_ms": 42.0},
        ]
        self.history.write_text("\n".join(json.dumps(x) for x in rows) + "\n", encoding="utf-8")
        response = self.client.get("/api/miners/1/2/confidence-history")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(
            [item["measured_at"] for item in body["results"]],
            ["2026-01-01T00:30:00+02:00", "2026-01-01T00:00:00Z"],
        )
        self.assertEqual([item["total_attempts"] for item in body["results"]], [2, 5])

    def test_confidence_history_limit_keeps_tail_and_full_history_trend(self):
        self.snapshot.write_text(json.dumps({
            "miners": [{"netuid": 1, "uid": 2}],
            "subnets": [],
        }), encoding="utf-8")
        rows = [
            {"netuid": 1, "uid": 2, "measured_at": f"2026-01-01T00:0{i}:00Z",
             "attempts": 5, "success": 5, "median_ms": 40.0}
            for i in range(4)
        ]
        self.history.write_text("\n".join(json.dumps(x) for x in rows) + "\n", encoding="utf-8")

        full = self.client.get("/api/miners/1/2/confidence-history").json()
        limited_response = self.client.get("/api/miners/1/2/confidence-history?limit=2")
        self.assertEqual(limited_response.status_code, 200)
        limited = limited_response.json()

        self.assertEqual(limited["count"], 4)
        self.assertEqual(len(limited["results"]), 2)
        self.assertEqual([item["record_count"] for item in limited["results"]], [3, 4])
        self.assertEqual([item["total_attempts"] for item in limited["results"]], [15, 20])
        self.assertEqual(limited["first_confidence_score"], full["first_confidence_score"])
        self.assertEqual(limited["latest_confidence_score"], full["latest_confidence_score"])
        self.assertEqual(limited["confidence_change"], full["confidence_change"])
        self.assertEqual(limited["trend"], full["trend"])

    def test_confidence_history_rejects_invalid_limit(self):
        response = self.client.get("/api/miners/1/2/confidence-history?limit=0")
        self.assertEqual(response.status_code, 422)


    def test_risk_alerts_report_low_confidence_and_telemetry_flags(self):
        candidate = {
            "netuid": 5, "uid": 9, "subnet_name": "Test",
            "confidence_score": 42.0, "smart_score": 71.0,
            "health_status": "degraded", "health_label": "Zayıf",
            "flags": {"anomaly_detected": True, "connection_drop_detected": True,
                      "latency_spike_detected": False},
            "endpoint_changed": False,
            "freshness": {"is_stale": False},
        }
        with patch.object(api, "get_data", return_value={"miners": [], "subnets": []}), \
             patch.object(api, "build_smart_selection", return_value={"top_recommendations": [candidate]}):
            response = self.client.get("/api/miners/risk-alerts")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["total_alerts"], 1)
        self.assertEqual(body["results"][0]["severity"], "high")
        self.assertGreaterEqual(len(body["results"][0]["reasons"]), 3)

    def test_risk_alerts_treat_insufficient_data_as_warning(self):
        excluded = {
            "netuid": 5,
            "uid": 9,
            "exclusion_reason": "Yetersiz ölçüm verisi",
            "confidence_score": 50.0,
            "freshness": {"is_stale": False},
        }
        with patch.object(api, "get_data", return_value={"miners": [], "subnets": []}), \
             patch.object(api, "build_smart_selection", return_value={
                 "top_recommendations": [],
                 "excluded_miners": [excluded],
             }):
            response = self.client.get("/api/miners/risk-alerts")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["severity"], "warning")

    def test_risk_alerts_validate_threshold(self):
        response = self.client.get("/api/miners/risk-alerts?confidence_below=101")
        self.assertEqual(response.status_code, 422)

    def test_health_endpoint_returns_503_for_invalid_utf8_history(self):
        self.history.write_bytes(b"\xff\xfe")
        self.snapshot.write_text(json.dumps({"miners": [], "subnets": []}), encoding="utf-8")
        response = self.client.get("/api/miners/health")
        self.assertEqual(response.status_code, 503)
        self.assertIn("history", response.json()["detail"].lower())

    def test_smart_selection_returns_503_for_unreadable_history(self):
        self.history.write_bytes(b"\xff\xfe")
        self.snapshot.write_text(json.dumps({"miners": [], "subnets": []}), encoding="utf-8")
        response = self.client.get("/api/miners/smart-selection")
        self.assertEqual(response.status_code, 503)
        self.assertIn("history", response.json()["detail"].lower())

    def test_history_rejects_invalid_limit(self):
        response = self.client.get("/api/miners/1/2/history?limit=0")
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
