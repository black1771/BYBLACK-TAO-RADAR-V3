import unittest
from v5.backtesting import walk_forward_backtest


class V5BacktestingTests(unittest.TestCase):

    def make_records(self):
        return [
            {
                "netuid": 18,
                "uid": 1,
                "measured_at": f"2026-12-26T09:{minute:02d}:00+00:00",
                "success": success,
                "attempts": 5,
                "median_ms": 30.0,
            }
            for minute, success in [(0, 5), (10, 5), (20, 4)]
        ]

    def test_no_positive_cases_do_not_claim_predictive_metrics(self):
        records = self.make_records()
        records[2]["success"] = 5
        result = walk_forward_backtest(records)

        self.assertEqual(result["status"], "no_positive_cases")
        self.assertIsNone(result["metrics"]["precision"])
        self.assertIsNone(result["metrics"]["recall"])
        self.assertIsNone(result["metrics"]["f1"])

    def test_partial_failure_is_a_real_failure_label(self):
        result = walk_forward_backtest(self.make_records())

        self.assertEqual(result["actual_failures"], 1)
        self.assertEqual(result["prediction_count"], 1)
        prediction = result["predictions"][0]
        self.assertIn(prediction["assessment_quality"], {"partial", "complete", "limited"})
        self.assertIn("available_components", prediction)

    def test_timezone_ordering_uses_actual_time(self):
        records = [
            {
                "netuid": 18, "uid": 2,
                "measured_at": "2026-12-26T03:00:00+03:00",
                "success": 5, "attempts": 5, "median_ms": 30.0,
            },
            {
                "netuid": 18, "uid": 2,
                "measured_at": "2026-12-26T00:01:00+00:00",
                "success": 5, "attempts": 5, "median_ms": 31.0,
            },
            {
                "netuid": 18, "uid": 2,
                "measured_at": "2026-12-26T00:02:00+00:00",
                "success": 5, "attempts": 5, "median_ms": 32.0,
            },
        ]

        result = walk_forward_backtest(records)
        self.assertEqual(result["prediction_count"], 1)
        self.assertEqual(
            result["predictions"][0]["future_timestamp"],
            "2026-12-26T00:02:00+00:00",
        )


    def test_naive_timestamps_are_consistently_interpreted_as_utc(self):
        records = [
            {
                "netuid": 18, "uid": 3,
                "measured_at": f"2026-12-26T00:{minute:02d}:00",
                "success": 5, "attempts": 5, "median_ms": 30.0,
            }
            for minute in (0, 1, 2)
        ]
        result = walk_forward_backtest(records)
        self.assertEqual(result["prediction_count"], 1)

    def test_invalid_risk_threshold_is_rejected(self):
        for threshold in (-1, 101, True, 35.5):
            with self.subTest(threshold=threshold):
                with self.assertRaises(ValueError):
                    walk_forward_backtest([], risk_threshold=threshold)

    def test_malformed_timestamp_is_ignored(self):
        records = self.make_records()
        records[1]["measured_at"] = "not-a-date"
        result = walk_forward_backtest(records)
        self.assertEqual(result["prediction_count"], 0)
        self.assertEqual(result["status"], "insufficient_data")


if __name__ == "__main__":
    unittest.main()
