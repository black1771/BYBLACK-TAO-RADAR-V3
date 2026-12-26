import unittest
from confidence_score import calculate_confidence


class TestConfidenceScore(unittest.TestCase):
    def test_full_evidence_scores_100(self):
        result = calculate_confidence(
            record_count=3, total_attempts=10, valid_latency_records=3,
            freshness={"status": "fresh"}, protocol_tested=True,
            ai_quality_tested=True,
        )
        self.assertEqual(result["score"], 100.0)
        self.assertEqual(result["level"], "HIGH")

    def test_no_evidence_scores_low_and_explains(self):
        result = calculate_confidence(
            record_count=0, total_attempts=0, valid_latency_records=0,
            freshness={"status": "unknown"},
        )
        self.assertEqual(result["score"], 0.0)
        self.assertEqual(result["level"], "LOW")
        self.assertTrue(any("Protokol testi" in r for r in result["reasons"]))
        self.assertTrue(any("AI kalite testi" in r for r in result["reasons"]))

    def test_stale_data_reduces_confidence(self):
        fresh = calculate_confidence(record_count=3, total_attempts=10,
            valid_latency_records=3, freshness={"status": "fresh"})
        stale = calculate_confidence(record_count=3, total_attempts=10,
            valid_latency_records=3, freshness={"status": "critical_stale"})
        self.assertEqual(fresh["score"] - stale["score"], 20.0)

    def test_invalid_measurements_reduce_component(self):
        result = calculate_confidence(record_count=4, total_attempts=12,
            valid_latency_records=2, freshness={"status": "fresh"})
        self.assertEqual(result["components"]["valid_measurements"], 7.5)

    def test_bad_inputs_are_safe(self):
        result = calculate_confidence(record_count="bad", total_attempts=-5,
            valid_latency_records=None, freshness=None)
        self.assertEqual(result["score"], 0.0)

    def test_extremely_large_attempt_count_is_safe(self):
        result = calculate_confidence(
            record_count=3, total_attempts=10**10000,
            valid_latency_records=3, freshness={"status": "fresh"},
        )
        self.assertEqual(result["components"]["tcp_attempts"], 25.0)
        self.assertEqual(result["score"], 80.0)


if __name__ == "__main__":
    unittest.main()
