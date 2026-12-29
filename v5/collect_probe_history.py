"""Import the latest miner_probe.json snapshot into V5 JSONL history."""
import json
import math
from datetime import datetime
from pathlib import Path

SOURCE = Path("data/miner_probe.json")
DESTINATION = Path("data/v5_probe_history.jsonl")


def import_snapshot(source=SOURCE, destination=DESTINATION):
    source = Path(source)
    destination = Path(destination)

    if not source.exists():
        raise FileNotFoundError(f"Probe snapshot bulunamadi: {source}")

    payload = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Probe dosyasi JSON nesnesi degil.")

    measured_at = payload.get("timestamp")
    if not isinstance(measured_at, str):
        raise ValueError("Probe timestamp alani eksik.")
    datetime.fromisoformat(measured_at.replace("Z", "+00:00"))

    results = payload.get("results")
    if not isinstance(results, list):
        raise ValueError("Probe results listesi eksik.")

    destination.parent.mkdir(parents=True, exist_ok=True)

    known = set()
    if destination.exists():
        with destination.open(encoding="utf-8") as handle:
            for line in handle:
                try:
                    row = json.loads(line)
                    if isinstance(row, dict):
                        known.add((
                            row.get("measured_at"),
                            row.get("netuid"),
                            row.get("uid"),
                        ))
                except (json.JSONDecodeError, TypeError):
                    continue

    additions = []
    skipped = 0

    for item in results:
        if not isinstance(item, dict):
            skipped += 1
            continue

        netuid, uid = item.get("netuid"), item.get("uid")
        if any(isinstance(v, bool) or not isinstance(v, int)
               for v in (netuid, uid)) or netuid < 0 or uid < 0:
            skipped += 1
            continue

        key = (measured_at, netuid, uid)
        if key in known:
            skipped += 1
            continue

        tcp = item.get("tcp")
        if not isinstance(tcp, dict):
            skipped += 1
            continue

        success = int(tcp.get("status") == "open")
        latency = tcp.get("latency_ms") if success else None

        if success:
            if (isinstance(latency, bool)
                    or not isinstance(latency, (int, float))
                    or not math.isfinite(float(latency))
                    or latency < 0):
                skipped += 1
                continue

        row = {
            "measured_at": measured_at,
            "netuid": netuid,
            "uid": uid,
            "endpoint": item.get("endpoint"),
            "incentive": item.get("incentive"),
            "success": success,
            "attempts": 1,
            "median_ms": latency,
            "min_ms": latency,
            "max_ms": latency,
        }
        additions.append(json.dumps(row, ensure_ascii=False))
        known.add(key)

    if additions:
        with destination.open("a", encoding="utf-8") as handle:
            handle.write("\n".join(additions) + "\n")

    return {
        "added": len(additions),
        "skipped": skipped,
        "file": str(destination),
    }


if __name__ == "__main__":
    result = import_snapshot()
    print("V5 gecmis aktarimi tamamlandi:")
    print("Eklenen:", result["added"])
    print("Atlanan:", result["skipped"])
    print("Dosya:", result["file"])
