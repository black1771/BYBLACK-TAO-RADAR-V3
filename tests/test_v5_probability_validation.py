import unittest

from v5.probability_validation import validate_probabilities


class ProbabilityValidationTests(unittest.TestCase):

    def test_missing_probabilities_are_not_fabricated(self):
        rows = [
            {"risk_score": 10, "actual_failure": False},
            {"risk_score": 90, "actual_failure": True},
        ]
        result = validate_probabilities(rows)
        self.assertEqual(result["status"], "not_evaluable")
        self.assertIsNone(result["brier_score"])
        self.assertIsNone(result["roc_auc"])
        self.assertEqual(result["missing_probability_count"], 2)

    def test_single_class_is_not_evaluable(self):
        rows = [
            {"predicted_failure_probability": 0.1, "actual_failure": False},
            {"predicted_failure_probability": 0.2, "actual_failure": False},
        ]
        result = validate_probabilities(rows)
        self.assertEqual(result["status"], "partially_evaluated")
        self.assertIsNone(result["roc_auc"])
        self.assertAlmostEqual(result["brier_score"], 0.025)
        self.assertAlmostEqual(result["expected_calibration_error"], 0.15)

    def test_metrics_for_both_classes(self):
        rows = [
            {"predicted_failure_probability": 0.1, "actual_failure": False},
            {"predicted_failure_probability": 0.2, "actual_failure": False},
            {"predicted_failure_probability": 0.8, "actual_failure": True},
            {"predicted_failure_probability": 0.9, "actual_failure": True},
        ]
        result = validate_probabilities(rows)
        self.assertEqual(result["status"], "evaluated")
        self.assertAlmostEqual(result["roc_auc"], 1.0)
        self.assertAlmostEqual(result["brier_score"], 0.025)
        self.assertIsNotNone(result["expected_calibration_error"])

    def test_auc_ties_receive_half_credit(self):
        rows = [
            {"predicted_failure_probability": 0.5, "actual_failure": False},
            {"predicted_failure_probability": 0.5, "actual_failure": True},
        ]
        result = validate_probabilities(rows)
        self.assertAlmostEqual(result["roc_auc"], 0.5)

    def test_invalid_probabilities_are_rejected(self):
        rows = [
            {"predicted_failure_probability": 1.5, "actual_failure": True},
            {"predicted_failure_probability": -0.1, "actual_failure": False},
            {"predicted_failure_probability": 0.4, "actual_failure": "yes"},
        ]
        result = validate_probabilities(rows)
        self.assertEqual(result["status"], "not_evaluable")
        self.assertEqual(result["invalid_record_count"], 3)

    def test_invalid_bin_count(self):
        with self.assertRaises(ValueError):
            validate_probabilities([], bins=1)


if __name__ == "__main__":
    unittest.main()
