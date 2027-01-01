import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import api


class ProbabilityMonitorApiTests(unittest.TestCase):

    def test_live_probability_endpoint(self):
        with tempfile.TemporaryDirectory() as temp:
            history = Path(temp) / "live.jsonl"
            rows = [
                {
                    "netuid": 5,
                    "uid": 10,
                    "measured_at": "2027-01-01T10:00:00+00:00",
                    "success": 0,
                    "attempts": 5,
                    "median_ms": None,
                },
                {
                    "netuid": 5,
                    "uid": 10,
                    "measured_at": "2027-01-01T10:01:00+00:00",
                    "success": 5,
                    "attempts": 5,
                    "median_ms": 30.0,
                },
            ]
            history.write_text(
                "\n".join(json.dumps(row) for row in rows) + "\n",
                encoding="utf-8",
            )

            with (
                patch.object(api, "HISTORY_FILE", Path(temp) / "missing.jsonl"),
                patch.object(api, "V5_HISTORY_FILE", Path(temp) / "missing2.jsonl"),
                patch.object(api, "V5_LIVE_HISTORY_FILE", history),
            ):
                response = TestClient(api.app).get(
                    "/api/v5/probability-monitor"
                )

            self.assertEqual(response.status_code, 200)
            body = response.json()
            self.assertEqual(body["record_count"], 2)
            self.assertEqual(body["metrics"]["positive_count"], 1)
            self.assertEqual(body["metrics"]["negative_count"], 1)
            self.assertEqual(body["status"], "evaluated")


if __name__ == "__main__":
    unittest.main()
