"""Explainable, deterministic reliability-risk estimator for V4.

This module analyzes historical TCP probe observations. It does not predict
model inference quality or prove that a miner will become unavailable.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from math import sqrt
from statistics import median
from typing import Any, Iterable, Mapping


@dataclass(frozen=True)
class RiskResult:
    status: str
    risk_score: int | None
    risk_level: str
    observation_count: int
    successful_probes: int
    failed_probes: int
    failure_ratio: float | None
    median_latency_ms: float | None
    latency_cv: float | None
    degradation_ratio: float | None
    evidence: tuple[str, ...]
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["evidence"] = list(self.evidence)
        result["limitations"] = list(self.limitations)
        return result


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        # Naive timestamps are accepted as supplied; callers should prefer UTC.
        return parsed
    except ValueError:
        return None


def _valid_observations(
    observations: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    valid: list[dict[str, Any]] = []
    for item in observations:
        if not isinstance(item, Mapping):
            continue
        timestamp = _parse_timestamp(item.get("timestamp"))
        success = item.get("success")
        if timestamp is None or not isinstance(success, bool):
            continue
        latency = item.get("latency_ms")
        if success:
            if isinstance(latency, bool) or not isinstance(latency, (int, float)):
                continue
            if latency < 0:
                continue
            latency = float(latency)
        else:
            latency = None
        valid.append(
            {"timestamp": timestamp, "success": success, "latency_ms": latency}
        )
    valid.sort(key=lambda row: row["timestamp"])
    return valid


def estimate_miner_risk(
    observations: Iterable[Mapping[str, Any]],
    *,
    min_observations: int = 8,
    recent_window: int = 8,
) -> RiskResult:
    """Return an explainable 0–100 heuristic score from TCP probe history.

    A higher score means the supplied recent probe history contains more
    reachability/latency instability signals. It is not a probability.
    """
    if min_observations < 2:
        raise ValueError("min_observations must be at least 2")
    if recent_window < 2:
        raise ValueError("recent_window must be at least 2")

    rows = _valid_observations(observations)
    count = len(rows)
    successes = [row for row in rows if row["success"]]
    failures = count - len(successes)
    limitations: list[str] = [
        "TCP probe history measures reachability, not inference latency or model quality.",
        "The score is a heuristic, not a calibrated probability or guaranteed outage prediction.",
    ]

    if count < min_observations:
        limitations.append(
            f"At least {min_observations} valid observations are required."
        )
        return RiskResult(
            status="insufficient_data",
            risk_score=None,
            risk_level="unknown",
            observation_count=count,
            successful_probes=len(successes),
            failed_probes=failures,
            failure_ratio=None,
            median_latency_ms=None,
            latency_cv=None,
            degradation_ratio=None,
            evidence=(),
            limitations=tuple(limitations),
        )

    recent = rows[-recent_window:]
    recent_failures = sum(not row["success"] for row in recent)
    failure_ratio = recent_failures / len(recent)

    latencies = [row["latency_ms"] for row in successes]
    recent_latencies = [
        row["latency_ms"] for row in recent if row["success"]
    ]
    latency_cv: float | None = None
    if len(recent_latencies) >= 2:
        avg = sum(recent_latencies) / len(recent_latencies)
        if avg > 0:
            variance = sum((x - avg) ** 2 for x in recent_latencies) / len(recent_latencies)
            latency_cv = sqrt(variance) / avg

    degradation_ratio: float | None = None
    if len(latencies) >= 4 and len(recent_latencies) >= 2:
        baseline = latencies[:-len(recent_latencies)]
        if baseline:
            baseline_median = median(baseline)
            recent_median = median(recent_latencies)
            if baseline_median > 0:
                degradation_ratio = max(
                    0.0, (recent_median - baseline_median) / baseline_median
                )

    # Transparent weighted heuristic; each component is capped at 100.
    failure_component = min(100.0, failure_ratio * 100.0)
    instability_component = min(100.0, (latency_cv or 0.0) * 100.0)
    degradation_component = min(100.0, (degradation_ratio or 0.0) * 100.0)
    score = round(
        0.60 * failure_component
        + 0.25 * instability_component
        + 0.15 * degradation_component
    )
    score = max(0, min(100, score))

    evidence: list[str] = []
    if recent_failures:
        evidence.append(
            f"{recent_failures}/{len(recent)} recent TCP probes failed."
        )
    if latency_cv is not None and latency_cv >= 0.25:
        evidence.append(
            f"Recent successful-probe latency coefficient of variation is {latency_cv:.2f}."
        )
    if degradation_ratio is not None and degradation_ratio >= 0.25:
        evidence.append(
            f"Recent median TCP latency is {degradation_ratio:.0%} above baseline."
        )
    if not evidence:
        evidence.append("No elevated failure, instability, or degradation signal in this window.")

    if score >= 70:
        level = "high"
    elif score >= 35:
        level = "medium"
    else:
        level = "low"

    return RiskResult(
        status="ok",
        risk_score=score,
        risk_level=level,
        observation_count=count,
        successful_probes=len(successes),
        failed_probes=failures,
        failure_ratio=round(failure_ratio, 4),
        median_latency_ms=round(median(recent_latencies), 3) if recent_latencies else None,
        latency_cv=round(latency_cv, 4) if latency_cv is not None else None,
        degradation_ratio=round(degradation_ratio, 4) if degradation_ratio is not None else None,
        evidence=tuple(evidence),
        limitations=tuple(limitations),
    )
