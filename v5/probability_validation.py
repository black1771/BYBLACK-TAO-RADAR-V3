"""Probability metrics with explicit single-class handling."""

from math import isfinite


def _valid_probability(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and isfinite(value)
        and 0.0 <= value <= 1.0
    )


def _auc(pairs):
    positives = [p for p, y in pairs if y]
    negatives = [p for p, y in pairs if not y]
    wins = sum(
        1.0 if pos > neg else 0.5 if pos == neg else 0.0
        for pos in positives for neg in negatives
    )
    return wins / (len(positives) * len(negatives))


def validate_probabilities(predictions, bins=10):
    if not isinstance(bins, int) or isinstance(bins, bool) or bins < 2:
        raise ValueError("bins must be an integer >= 2")

    valid, missing, invalid = [], 0, 0

    for row in predictions:
        if not isinstance(row, dict):
            invalid += 1
            continue

        p = row.get("predicted_failure_probability")
        actual = row.get("actual_failure")

        if p is None:
            missing += 1
        elif not _valid_probability(p) or not isinstance(actual, bool):
            invalid += 1
        else:
            valid.append((float(p), actual))

    positives = sum(y for _, y in valid)
    negatives = len(valid) - positives

    result = {
        "status": "not_evaluable",
        "sample_count": len(valid),
        "missing_probability_count": missing,
        "invalid_record_count": invalid,
        "positive_count": positives,
        "negative_count": negatives,
        "brier_score": None,
        "roc_auc": None,
        "expected_calibration_error": None,
        "calibration_bins": [],
        "limitations": [],
    }

    if not valid:
        result["limitations"].append("No valid probability predictions.")
        return result

    # Brier and ECE are computable even with a single outcome class.
    result["brier_score"] = sum(
        (p - float(y)) ** 2 for p, y in valid
    ) / len(valid)

    weighted_error = 0.0
    calibration = []

    for index in range(bins):
        lower, upper = index / bins, (index + 1) / bins
        members = [
            (p, y) for p, y in valid
            if lower <= p < upper or (index == bins - 1 and p == 1.0)
        ]
        if not members:
            continue

        mean_p = sum(p for p, _ in members) / len(members)
        observed = sum(y for _, y in members) / len(members)
        gap = abs(mean_p - observed)
        weighted_error += len(members) / len(valid) * gap

        calibration.append({
            "lower_bound": lower,
            "upper_bound": upper,
            "count": len(members),
            "mean_predicted_probability": mean_p,
            "observed_failure_rate": observed,
            "absolute_gap": gap,
        })

    result["expected_calibration_error"] = weighted_error
    result["calibration_bins"] = calibration

    if positives and negatives:
        result["roc_auc"] = _auc(valid)
        result["status"] = "evaluated"
    else:
        result["status"] = "partially_evaluated"
        result["limitations"].append(
            "ROC AUC unavailable: both outcome classes are required."
        )

    if len(valid) < 30:
        result["limitations"].append(
            "Small evaluation sample; metrics may be unstable."
        )

    return result
