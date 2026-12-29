import unittest
from datetime import timezone

from v5.miner_reliability_engine import (
    analyze_reliability,
    normalize_observations,
)


class V5ReliabilityTests(unittest.TestCase):

    def test_non_finite_latency_is_rejected(self):
        rows = [
            {
                "timestamp": "2026-12-28T00:00:00Z",
                "success": True,
                "latency_ms": float("nan"),
            },
            {
                "timestamp": "2026-12-28T00:01:00Z",
                "success": True,
                "latency_ms": float("inf"),
            },
        ]
        self.assertEqual(normalize_observations(rows), [])

    def test_timezone_is_normalized_to_utc(self):
        rows = [{
            "timestamp": "2026-12-28T03:00:00+03:00",
            "success": True,
            "latency_ms": 50,
        }]
        result = normalize_observations(rows)
        self.assertEqual(result[0]["timestamp"].utcoffset().total_seconds(), 0)

    def test_observations_are_chronologically_sorted(self):
        rows = [
            {"timestamp": "2026-12-28T00:02:00Z", "success": True, "latency_ms": 30},
            {"timestamp": "2026-12-28T00:01:00Z", "success": True, "latency_ms": 20},
        ]
        result = normalize_observations(rows)
        self.assertLess(result[0]["timestamp"], result[1]["timestamp"])

    def test_insufficient_data_is_not_zero_risk(self):
        rows = [
            {"timestamp": f"2026-12-28T00:0{i}:00Z", "success": True, "latency_ms": 30}
            for i in range(3)
        ]
        result = analyze_reliability(rows)
        self.assertEqual(result.status, "insufficient_data")
        self.assertIsNone(result.risk_score)


    def test_degradation_uses_separate_equal_observation_windows(self):
        rows = [
            {
                "timestamp": f"2026-12-28T00:{i:02d}:00Z",
                "success": True,
                "latency_ms": 100.0 if i < 4 else 200.0,
            }
            for i in range(8)
        ]

        result = analyze_reliability(rows, recent_window=4)
        self.assertEqual(result.degradation_ratio, 1.0)

    def test_recovery_detected_after_recent_failures(self):
        outcomes = [True, True, True, True, False, False, True, True]
        rows = [
            {
                "timestamp": f"2026-12-28T00:{i:02d}:00Z",
                "success": ok,
                "latency_ms": 100.0 if ok else None,
            }
            for i, ok in enumerate(outcomes)
        ]

        result = analyze_reliability(rows, recent_window=4)
        self.assertTrue(result.recovery_detected)
        self.assertTrue(any("consecutive successful" in item for item in result.evidence))

    def test_missing_latency_signals_are_not_silently_zero_risk(self):
        rows = [
            {
                "timestamp": f"2026-12-28T00:{i:02d}:00Z",
                "success": False,
                "latency_ms": None,
            }
            for i in range(8)
        ]
        result = analyze_reliability(rows, recent_window=4)
        self.assertEqual(result.assessment_quality, "limited")
        self.assertEqual(result.risk_level, "unknown")
        self.assertEqual(result.available_components, ("failure_ratio",))
        self.assertEqual(result.risk_score, 100)

    def test_partial_components_are_weight_normalized(self):
        rows = [
            {
                "timestamp": f"2026-12-28T00:{i:02d}:00Z",
                "success": True,
                "latency_ms": 0.0 if i < 2 else 200.0,
            }
            for i in range(4)
        ]
        result = analyze_reliability(rows, min_observations=2, recent_window=2)
        self.assertEqual(result.assessment_quality, "partial")
        self.assertEqual(
            result.available_components,
            ("failure_ratio", "latency_instability"),
        )
        self.assertNotEqual(result.risk_level, "unknown")

    def test_confidence_level_reflects_sample_size(self):
        rows = [
            {
                "timestamp": f"2026-12-28T00:{i:02d}:00Z",
                "success": True,
                "latency_ms": 100.0,
            }
            for i in range(16)
        ]

        result = analyze_reliability(rows, recent_window=4)
        self.assertEqual(result.confidence_level, "medium")


if __name__ == "__main__":
    unittest.main()
