"""Walk-forward backtesting for aggregated V3 miner scan records."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from math import isfinite
from typing import Any, Iterable, Mapping

from v5.miner_reliability_engine import analyze_reliability


def _parse_record_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def _valid_record(record: Mapping[str, Any]) -> bool:
    try:
        parsed = _parse_record_timestamp(record.get("measured_at"))
        if parsed is None:
            return False

        netuid = record["netuid"]
        uid = record["uid"]
        success = record["success"]
        attempts = record["attempts"]
        latency = record.get("median_ms")

        if any(
            isinstance(x, bool) or not isinstance(x, int)
            for x in (netuid, uid, success, attempts)
        ):
            return False

        if netuid < 0 or uid < 0 or attempts < 1 or success < 0 or success > attempts:
            return False

        if success > 0:
            if isinstance(latency, bool) or not isinstance(latency, (int, float)):
                return False
            if not isfinite(float(latency)) or latency < 0:
                return False

        return True

    except (KeyError, TypeError, ValueError, OverflowError):
        return False


def walk_forward_backtest(
    records: Iterable[Mapping[str, Any]],
    *,
    risk_threshold: int = 35,
) -> dict[str, Any]:
    """Predict each miner's next scan using only its earlier scan records."""

    if (
        isinstance(risk_threshold, bool)
        or not isinstance(risk_threshold, int)
        or not 0 <= risk_threshold <= 100
    ):
        raise ValueError("risk_threshold must be an integer between 0 and 100")

    grouped: dict[tuple[int, int], list[Mapping[str, Any]]] = defaultdict(list)

    for record in records:
        if not isinstance(record, Mapping) or not _valid_record(record):
            continue

        key = (record["netuid"], record["uid"])
        grouped[key].append(record)

    predictions = []

    for (netuid, uid), history in sorted(grouped.items()):
        history.sort(key=lambda r: _parse_record_timestamp(r["measured_at"]))

        # Each aggregate scan remains ONE observation.
        for index in range(2, len(history)):
            past = history[:index]
            future = history[index]

            observations = []

            for scan in past:
                successful = scan["success"] == scan["attempts"]
                observations.append({
                    "timestamp": scan["measured_at"],
                    "success": successful,
                    "latency_ms": (
                        float(scan["median_ms"]) if successful else None
                    ),
                })

            result = analyze_reliability(
                observations,
                min_observations=2,
                recent_window=2,
            )

            if result.risk_score is None:
                continue

            predicted_failure = result.risk_score >= risk_threshold
            actual_failure = future["success"] < future["attempts"]

            predictions.append({
                "netuid": netuid,
                "uid": uid,
                "risk_score": result.risk_score,
                "risk_level": result.risk_level,
                "assessment_quality": result.assessment_quality,
                "available_components": list(result.available_components),
                "predicted_failure": predicted_failure,
                "actual_failure": actual_failure,
                "future_timestamp": future["measured_at"],
            })

    tp = sum(p["predicted_failure"] and p["actual_failure"] for p in predictions)
    fp = sum(p["predicted_failure"] and not p["actual_failure"] for p in predictions)
    tn = sum(not p["predicted_failure"] and not p["actual_failure"] for p in predictions)
    fn = sum(not p["predicted_failure"] and p["actual_failure"] for p in predictions)

    positive_count = tp + fn
    predicted_positive = tp + fp
    negative_count = tn + fp

    precision = tp / predicted_positive if predicted_positive else None
    recall = tp / positive_count if positive_count else None

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None and recall is not None
        and precision + recall > 0
        else None
    )

    accuracy = (
        (tp + tn) / len(predictions)
        if predictions else None
    )

    false_positive_rate = (
        fp / negative_count
        if negative_count else None
    )

    status = (
        "no_positive_cases"
        if predictions and positive_count == 0
        else "ok" if predictions
        else "insufficient_data"
    )

    return {
        "status": status,
        "prediction_count": len(predictions),
        "miners_evaluated": len({(p["netuid"], p["uid"]) for p in predictions}),
        "actual_failures": positive_count,
        "confusion_matrix": {
            "true_positive": tp,
            "false_positive": fp,
            "true_negative": tn,
            "false_negative": fn,
        },
        "metrics": {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "accuracy": accuracy,
            "false_positive_rate": false_positive_rate,
        },
        "predictions": predictions,
        "limitations": [
            "Each aggregate scan is one observation; attempts are not expanded.",
            "Predictions use only scans preceding the evaluated future scan.",
            "No positive failure cases means recall and F1 cannot be established.",
            "Three snapshots provide very limited temporal validation.",
        ],
    }
