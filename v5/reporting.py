"""V5 reporting helpers for V3 aggregate JSONL scan history."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
from typing import Any, Iterable, Mapping

from v5.miner_reliability_engine import analyze_reliability


def load_history_records(path: str | Path) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Load object records from JSONL, counting malformed/non-object lines."""
    source = Path(path)
    records: list[dict[str, Any]] = []
    malformed_lines = 0
    non_object_lines = 0

    with source.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                malformed_lines += 1
                continue
            if not isinstance(value, dict):
                non_object_lines += 1
                continue
            records.append(value)

    return records, {
        "valid_object_lines": len(records),
        "malformed_lines": malformed_lines,
        "non_object_lines": non_object_lines,
    }


def _valid_aggregate_record(record: Mapping[str, Any]) -> bool:
    """Reject malformed aggregate rows instead of counting them as failures."""
    timestamp = record.get("measured_at")
    if not isinstance(timestamp, str) or not timestamp.strip():
        return False
    try:
        datetime.fromisoformat(timestamp.strip().replace("Z", "+00:00"))
    except (TypeError, ValueError, OverflowError):
        return False

    netuid, uid = record.get("netuid"), record.get("uid")
    success, attempts = record.get("success"), record.get("attempts")
    if any(
        isinstance(value, bool) or not isinstance(value, int)
        for value in (netuid, uid, success, attempts)
    ):
        return False
    if netuid < 0 or uid < 0 or attempts < 1 or not 0 <= success <= attempts:
        return False
    if success > 0:
        latency = record.get("median_ms")
        if isinstance(latency, bool) or not isinstance(latency, (int, float)):
            return False
        try:
            if not isfinite(float(latency)) or latency < 0:
                return False
        except (TypeError, ValueError, OverflowError):
            return False
    return True


def _timestamp_key(value: Any) -> datetime:
    parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _to_observation(record: Mapping[str, Any]) -> dict[str, Any]:
    """Convert one aggregate scan to one conservative V5 observation.

    A scan is successful only when every TCP attempt succeeded. Partial
    success is treated as a failed scan and its aggregate latency is not used.
    """
    attempts = record.get("attempts")
    successes = record.get("success")
    successful_scan = (
        isinstance(attempts, int)
        and not isinstance(attempts, bool)
        and isinstance(successes, int)
        and not isinstance(successes, bool)
        and attempts > 0
        and successes == attempts
    )
    latency = record.get("median_ms") if successful_scan else None
    return {
        "timestamp": record.get("measured_at"),
        "success": successful_scan,
        "latency_ms": latency,
    }


def build_reliability_report(
    records: Iterable[Mapping[str, Any]],
    *,
    netuid: int | None = None,
    min_observations: int = 8,
    recent_window: int = 8,
    limit: int = 500,
) -> dict[str, Any]:
    """Analyze each miner's scan history without expanding attempts."""
    if min_observations < 2:
        raise ValueError("min_observations must be at least 2")
    if recent_window < 2:
        raise ValueError("recent_window must be at least 2")
    if limit < 1:
        raise ValueError("limit must be at least 1")

    grouped: dict[tuple[int, int], list[Mapping[str, Any]]] = defaultdict(list)
    rejected_records = 0
    for record in records:
        if not isinstance(record, Mapping) or not _valid_aggregate_record(record):
            rejected_records += 1
            continue
        miner_netuid = record["netuid"]
        miner_uid = record["uid"]
        if netuid is not None and miner_netuid != netuid:
            continue
        grouped[(miner_netuid, miner_uid)].append(record)

    results: list[dict[str, Any]] = []
    quality_counts: dict[str, int] = defaultdict(int)
    status_counts: dict[str, int] = defaultdict(int)

    for (miner_netuid, miner_uid), history in sorted(grouped.items()):
        observations = [_to_observation(row) for row in history]
        result = analyze_reliability(
            observations,
            min_observations=min_observations,
            recent_window=recent_window,
        )
        item = {
            "netuid": miner_netuid,
            "uid": miner_uid,
            "scan_count": len(history),
            "latest_measured_at": max(
                (row["measured_at"] for row in history),
                key=_timestamp_key,
                default=None,
            ),
            **result.to_dict(),
        }
        results.append(item)
        quality_counts[result.assessment_quality] += 1
        status_counts[result.status] += 1

    # Unknown/insufficient miners sort before scored miners only when requested
    # by the caller; this report preserves stable netuid/uid order.
    return {
        "status": "ok" if results else "no_data",
        "netuid_filter": netuid,
        "miner_count": len(results),
        "returned_count": min(len(results), limit),
        "rejected_records": rejected_records,
        "parameters": {
            "min_observations": min_observations,
            "recent_window": recent_window,
        },
        "summary": {
            "assessment_quality_counts": dict(sorted(quality_counts.items())),
            "status_counts": dict(sorted(status_counts.items())),
        },
        "results": results[:limit],
        "limitations": [
            "Each V3 aggregate scan is one observation; attempts are not expanded.",
            "A scan is successful only when success equals attempts.",
            "TCP reachability is not inference latency or model quality.",
            "The risk score is a heuristic, not a calibrated failure probability.",
        ],
    }
