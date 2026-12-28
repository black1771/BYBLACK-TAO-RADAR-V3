import unittest

from v4.miner_failure_predictor import estimate_miner_risk


def make_rows(outcomes, latencies=None):
    latencies = latencies or [100.0] * len(outcomes)
    return [
        {
            "timestamp": f"2026-12-28T00:{i:02d}:00+00:00",
            "success": ok,
            "latency_ms": latencies[i] if ok else None,
        }
        for i, ok in enumerate(outcomes)
    ]


class MinerFailurePredictorTests(unittest.TestCase):
    def test_insufficient_data_is_unknown_not_zero_risk(self):
        result = estimate_miner_risk(make_rows([True, True, False]))
        self.assertEqual(result.status, "insufficient_data")
        self.assertIsNone(result.risk_score)
        self.assertEqual(result.risk_level, "unknown")

    def test_stable_history_has_low_risk(self):
        result = estimate_miner_risk(make_rows([True] * 10))
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.risk_score, 0)
        self.assertEqual(result.risk_level, "low")

    def test_recent_failures_increase_risk(self):
        result = estimate_miner_risk(
            make_rows([True] * 6 + [False] * 4)
        )
        self.assertGreaterEqual(result.risk_score, 25)
        self.assertEqual(result.failed_probes, 4)
        self.assertTrue(any("probes failed" in item for item in result.evidence))

    def test_invalid_rows_are_ignored(self):
        rows = make_rows([True] * 8)
        rows += [{"timestamp": "bad", "success": True, "latency_ms": 10}]
        rows += [{"timestamp": "2026-12-28T01:00:00Z", "success": 1, "latency_ms": 10}]
        result = estimate_miner_risk(rows)
        self.assertEqual(result.observation_count, 8)

    def test_score_is_bounded(self):
        result = estimate_miner_risk(make_rows([False] * 10))
        self.assertGreaterEqual(result.risk_score, 0)
        self.assertLessEqual(result.risk_score, 100)

    def test_bad_window_configuration_rejected(self):
        with self.assertRaises(ValueError):
            estimate_miner_risk(make_rows([True] * 10), recent_window=1)

    def test_result_is_serializable(self):
        result = estimate_miner_risk(make_rows([True] * 10))
        payload = result.to_dict()
        self.assertIn("limitations", payload)
        self.assertIn("evidence", payload)


if __name__ == "__main__":
    unittest.main()
