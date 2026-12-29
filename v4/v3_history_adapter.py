"""Read-only adapter for V3 aggregate TCP latency history."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from v4.miner_failure_predictor import estimate_miner_risk


def load_v3_history(path: str | Path) -> dict[tuple[int, int], list[dict[str, Any]]]:
    """Convert V3 aggregate records into predictor-compatible observations.

    V3 stores successful/attempt counts and an aggregate median latency.
    Each attempt is expanded into a boolean observation. Successful attempts
    inherit the record's median latency as an estimate, not a raw measurement.
    """

    source = Path(path)
    grouped: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)

    if not source.exists():
        raise FileNotFoundError(source)

    for line_number, line in enumerate(source.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue

        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue

        if not isinstance(record, dict):
            continue

        try:
            netuid = record["netuid"]
            uid = record["uid"]
            success_count = record["success"]
            attempts = record["attempts"]
            timestamp = record["measured_at"]
            median_ms = record["median_ms"]

            if any(isinstance(v, bool) or not isinstance(v, int)
                   for v in (netuid, uid, success_count, attempts)):
                continue

            if attempts < 1 or success_count < 0 or success_count > attempts:
                continue

            if not isinstance(timestamp, str):
                continue

            parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            timestamp = parsed.isoformat()

            if success_count > 0:
                if (isinstance(median_ms, bool)
                        or not isinstance(median_ms, (int, float))
                        or median_ms < 0):
                    continue
                median_ms = float(median_ms)

        except (KeyError, TypeError, ValueError):
            continue

        key = (netuid, uid)

        for index in range(attempts):
            succeeded = index < success_count
            grouped[key].append({
                "timestamp": timestamp,
                "success": succeeded,
                "latency_ms": median_ms if succeeded else None,
            })

    for observations in grouped.values():
        observations.sort(key=lambda item: item["timestamp"])

    return dict(grouped)


def analyze_v3_history(path: str | Path) -> list[dict[str, Any]]:
    """Return one explainable risk result per miner."""

    miners = load_v3_history(path)
    results = []

    for (netuid, uid), observations in sorted(miners.items()):
        risk = estimate_miner_risk(observations)

        results.append({
            "netuid": netuid,
            "uid": uid,
            "risk": risk.to_dict(),
            "data_notes": [
                "V3 success/attempt counts were expanded into attempt observations.",
                "Successful-attempt latency uses the V3 aggregate median_ms, not raw probe latency.",
                "TCP reachability is not inference latency or model quality.",
            ],
        })

    return results
