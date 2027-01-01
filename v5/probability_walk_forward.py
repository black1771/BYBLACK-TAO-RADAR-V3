"""Leakage-safe Bayesian baseline for future miner scan failures."""

from collections import defaultdict
from datetime import datetime
from math import isfinite

from v5.probability_validation import validate_probabilities


def walk_forward_probability(
    records,
    prior_alpha=1.0,
    prior_beta=19.0,
):
    """
    Predict whether each miner's next scan will contain >=1 failed probe.

    Uses only records with strictly earlier timestamps.
    Records sharing a timestamp are predicted as one batch before
    any outcomes from that timestamp are added to history.

    Beta prior: alpha=1, beta=19 (5% prior scan-failure rate).
    This is an explicit configurable assumption, not a learned fact.
    """
    if (
        not isinstance(prior_alpha, (int, float))
        or isinstance(prior_alpha, bool)
        or not isfinite(prior_alpha)
        or prior_alpha <= 0
    ):
        raise ValueError("prior_alpha must be a positive finite number")

    if (
        not isinstance(prior_beta, (int, float))
        or isinstance(prior_beta, bool)
        or not isfinite(prior_beta)
        or prior_beta <= 0
    ):
        raise ValueError("prior_beta must be a positive finite number")

    batches = defaultdict(list)
    rejected = 0

    for row in records:
        if not isinstance(row, dict):
            rejected += 1
            continue

        timestamp = row.get("measured_at")
        success = row.get("success")
        attempts = row.get("attempts")

        try:
            moment = datetime.fromisoformat(
                str(timestamp).replace("Z", "+00:00")
            )
            if moment.tzinfo is None:
                rejected += 1
                continue
            moment = moment.timestamp()
        except (TypeError, ValueError, OverflowError):
            rejected += 1
            continue

        if (
            not isinstance(success, int)
            or isinstance(success, bool)
            or not isinstance(attempts, int)
            or isinstance(attempts, bool)
            or attempts <= 0
            or success < 0
            or success > attempts
        ):
            rejected += 1
            continue

        batches[moment].append((row, success, attempts))

    prior_failed_scans = 0
    prior_successful_scans = 0
    predictions = []

    for moment in sorted(batches):
        batch = batches[moment]

        # Predict the entire timestamp batch before observing its labels.
        denominator = (
            prior_alpha
            + prior_beta
            + prior_failed_scans
            + prior_successful_scans
        )
        probability = (
            prior_alpha + prior_failed_scans
        ) / denominator

        for row, success, attempts in batch:
            predictions.append({
                "netuid": row.get("netuid"),
                "uid": row.get("uid"),
                "measured_at": row.get("measured_at"),
                "predicted_failure_probability": probability,
                "actual_failure": success < attempts,
                "success": success,
                "attempts": attempts,
            })

        # Outcomes become available only to later timestamps.
        for _, success, attempts in batch:
            if success < attempts:
                prior_failed_scans += 1
            else:
                prior_successful_scans += 1

    metrics = validate_probabilities(predictions)

    return {
        "model": "bayesian_historical_scan_rate_baseline",
        "status": metrics["status"],
        "prior": {
            "alpha": prior_alpha,
            "beta": prior_beta,
            "assumed_initial_scan_failure_rate": (
                prior_alpha / (prior_alpha + prior_beta)
            ),
        },
        "assumptions": [
            "One input record represents one miner scan.",
            "Failure means success is lower than attempts.",
            "Only strictly earlier timestamps are used for prediction.",
            "Records with identical timestamps are evaluated as one batch.",
            "The model estimates scan-level failure frequency, not calibrated "
            "individual probe failure probability.",
            "The Bayesian prior is an explicit assumption, not learned data.",
            "This pooled baseline does not model miner-specific differences.",
        ],
        "record_count": len(predictions),
        "rejected_record_count": rejected,
        "predictions": predictions,
        "metrics": metrics,
    }
