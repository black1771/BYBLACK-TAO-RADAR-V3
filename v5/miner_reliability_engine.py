"""V5 evidence-based miner reliability analysis.

This is a deterministic TCP-probe heuristic, not a calibrated
failure probability or a model-inference quality predictor.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from math import isfinite, sqrt
from statistics import median
from typing import Any


@dataclass(frozen=True)
class ReliabilityResult:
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
    confidence_level: str
    recovery_detected: bool
    evidence: tuple[str, ...]
    limitations: tuple[str, ...]
    assessment_quality: str
    available_components: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["evidence"] = list(self.evidence)
        result["limitations"] = list(self.limitations)
        return result


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None

    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))

        # Naive timestamps are interpreted as UTC.
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed.astimezone(timezone.utc)

    except (ValueError, TypeError, OverflowError):
        return None


def normalize_observations(
    observations: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Validate observations and return them in UTC chronological order."""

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

            latency = float(latency)

            if not isfinite(latency) or latency < 0:
                continue
        else:
            latency = None

        valid.append({
            "timestamp": timestamp,
            "success": success,
            "latency_ms": latency,
        })

    valid.sort(key=lambda row: row["timestamp"])
    return valid


def analyze_reliability(
    observations: Iterable[Mapping[str, Any]],
    *,
    min_observations: int = 8,
    recent_window: int = 8,
) -> ReliabilityResult:
    """Analyze recent TCP reliability using two equal observation windows."""

    if min_observations < 2:
        raise ValueError("min_observations must be at least 2")

    if recent_window < 2:
        raise ValueError("recent_window must be at least 2")

    rows = normalize_observations(observations)
    count = len(rows)

    successes = sum(row["success"] for row in rows)
    failures = count - successes

    limitations = (
        "TCP probes measure reachability, not inference latency or model quality.",
        "Risk score is a heuristic, not a calibrated failure probability.",
        "Sample support is descriptive and is not a statistical confidence interval.",
    )

    if count < min_observations:
        return ReliabilityResult(
            status="insufficient_data",
            risk_score=None,
            risk_level="unknown",
            observation_count=count,
            successful_probes=successes,
            failed_probes=failures,
            failure_ratio=None,
            median_latency_ms=None,
            latency_cv=None,
            degradation_ratio=None,
            confidence_level="insufficient",
            recovery_detected=False,
            evidence=(),
            limitations=limitations + (
                f"At least {min_observations} valid observations are required.",
            ),
            assessment_quality="insufficient",
            available_components=(),
        )

    recent = rows[-recent_window:]
    recent_failures = sum(not row["success"] for row in recent)
    failure_ratio = recent_failures / len(recent)

    recent_latencies = [
        row["latency_ms"]
        for row in recent
        if row["success"]
    ]

    latency_cv: float | None = None

    if len(recent_latencies) >= 2:
        average = sum(recent_latencies) / len(recent_latencies)

        if average > 0:
            variance = sum(
                (value - average) ** 2
                for value in recent_latencies
            ) / len(recent_latencies)

            latency_cv = sqrt(variance) / average

    # Compare equal-sized windows using ALL observations.
    # Failed probes remain in their original window.
    baseline_latencies: list[float] = []
    degradation_ratio: float | None = None

    if count >= recent_window * 2:
        baseline = rows[-(recent_window * 2):-recent_window]

        baseline_latencies = [
            row["latency_ms"]
            for row in baseline
            if row["success"]
        ]

        if len(baseline_latencies) >= 2 and len(recent_latencies) >= 2:
            baseline_median = median(baseline_latencies)
            recent_median = median(recent_latencies)

            if baseline_median > 0:
                degradation_ratio = max(
                    0.0,
                    (recent_median - baseline_median) / baseline_median,
                )

    # Score only measurable components. Missing latency evidence must not
    # silently become a zero-risk contribution.
    components: list[tuple[str, float, float]] = [
        ("failure_ratio", 0.60, min(100.0, failure_ratio * 100.0)),
    ]
    if latency_cv is not None:
        components.append((
            "latency_instability",
            0.25,
            min(100.0, latency_cv * 100.0),
        ))
    if degradation_ratio is not None:
        components.append((
            "latency_degradation",
            0.15,
            min(100.0, degradation_ratio * 100.0),
        ))

    available_weight = sum(weight for _, weight, _ in components)
    weighted_score = sum(
        weight * value for _, weight, value in components
    ) / available_weight
    score = max(0, min(100, round(weighted_score)))

    available_components = tuple(name for name, _, _ in components)
    if len(components) == 3:
        assessment_quality = "complete"
    elif len(components) == 2:
        assessment_quality = "partial"
    else:
        assessment_quality = "limited"

    if assessment_quality == "limited":
        # A single measurable signal is not enough to label overall risk.
        level = "unknown"
    elif score >= 70:
        level = "high"
    elif score >= 35:
        level = "medium"
    else:
        level = "low"

    if count < 15:
        confidence = "low"
    elif count < 30:
        confidence = "medium"
    else:
        confidence = "high"

    recovery_detected = (
        recent_failures > 0
        and len(rows) >= 2
        and rows[-1]["success"]
        and rows[-2]["success"]
    )

    evidence: list[str] = []

    if recent_failures:
        evidence.append(
            f"{recent_failures}/{len(recent)} recent TCP probes failed."
        )

    if latency_cv is not None and latency_cv >= 0.25:
        evidence.append(
            f"Recent latency coefficient of variation is {latency_cv:.2f}."
        )

    if degradation_ratio is not None and degradation_ratio >= 0.25:
        evidence.append(
            f"Recent median TCP latency is {degradation_ratio:.0%} above baseline."
        )

    if recovery_detected:
        evidence.append(
            "Two consecutive successful probes followed recent failures."
        )

    if assessment_quality != "complete":
        evidence.append(
            f"Assessment quality is {assessment_quality}: "
            f"{len(components)} of 3 risk components are measurable."
        )

    if not evidence:
        evidence.append(
            "No elevated failure, instability, or degradation signal detected."
        )

    return ReliabilityResult(
        status="ok",
        risk_score=score,
        risk_level=level,
        observation_count=count,
        successful_probes=successes,
        failed_probes=failures,
        failure_ratio=round(failure_ratio, 4),
        median_latency_ms=(
            round(median(recent_latencies), 3)
            if recent_latencies else None
        ),
        latency_cv=(
            round(latency_cv, 4)
            if latency_cv is not None else None
        ),
        degradation_ratio=(
            round(degradation_ratio, 4)
            if degradation_ratio is not None else None
        ),
        confidence_level=confidence,
        recovery_detected=recovery_detected,
        evidence=tuple(evidence),
        limitations=limitations + (
            "Assessment quality reports measurable risk components; "
            "it is not a statistical confidence measure.",
        ),
        assessment_quality=assessment_quality,
        available_components=available_components,
    )
