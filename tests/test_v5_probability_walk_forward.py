import unittest

from v5.probability_walk_forward import walk_forward_probability


class WalkForwardProbabilityTests(unittest.TestCase):

    def test_first_prediction_uses_prior_only(self):
        rows = [{
            "measured_at": "2026-01-01T00:00:00+00:00",
            "success": 5,
            "attempts": 5,
            "uid": 1,
        }]
        result = walk_forward_probability(rows)
        self.assertAlmostEqual(
            result["predictions"][0]["predicted_failure_probability"],
            0.05,
        )

    def test_same_timestamp_cannot_leak_labels(self):
        rows = [
            {
                "measured_at": "2026-01-01T00:00:00+00:00",
                "success": 0, "attempts": 5, "uid": 1,
            },
            {
                "measured_at": "2026-01-01T00:00:00+00:00",
                "success": 5, "attempts": 5, "uid": 2,
            },
        ]
        result = walk_forward_probability(rows)
        probabilities = [
            p["predicted_failure_probability"]
            for p in result["predictions"]
        ]
        self.assertEqual(probabilities, [0.05, 0.05])

    def test_later_prediction_uses_prior_failure(self):
        rows = [
            {
                "measured_at": "2026-01-01T00:00:00+00:00",
                "success": 0, "attempts": 5, "uid": 1,
            },
            {
                "measured_at": "2026-01-02T00:00:00+00:00",
                "success": 5, "attempts": 5, "uid": 1,
            },
        ]
        result = walk_forward_probability(rows)
        self.assertAlmostEqual(
            result["predictions"][1]["predicted_failure_probability"],
            2 / 21,
        )

    def test_order_does_not_change_chronological_predictions(self):
        rows = [
            {
                "measured_at": "2026-01-02T00:00:00+00:00",
                "success": 5, "attempts": 5, "uid": 2,
            },
            {
                "measured_at": "2026-01-01T00:00:00+00:00",
                "success": 0, "attempts": 5, "uid": 1,
            },
        ]
        result = walk_forward_probability(rows)
        self.assertEqual(result["predictions"][0]["uid"], 1)
        self.assertEqual(result["predictions"][1]["uid"], 2)

    def test_invalid_prior_is_rejected(self):
        with self.assertRaises(ValueError):
            walk_forward_probability([], prior_alpha=0)

    def test_invalid_rows_are_counted(self):
        result = walk_forward_probability([
            {"measured_at": "bad", "success": 5, "attempts": 5}
        ])
        self.assertEqual(result["rejected_record_count"], 1)
        self.assertEqual(result["record_count"], 0)


if __name__ == "__main__":
    unittest.main()
