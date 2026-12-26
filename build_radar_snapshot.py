"""Build a radar snapshot from the checked-in subnet, probe and TCP history data."""
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from atomic_file import atomic_write_text

DATA = Path(__file__).resolve().parent / "data"


def load_json(data_dir: Path, name: str) -> dict[str, Any]:
    path = data_dir / name
    with path.open(encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def load_history(data_dir: Path, name: str = "latency_history_20261226.jsonl") -> list[dict[str, Any]]:
    path = data_dir / name
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON in {path}:{line_number}") from exc
            if not isinstance(item, dict):
                raise ValueError(f"Expected an object in {path}:{line_number}")
            rows.append(item)
    return rows


def build_snapshot(data_dir: Path = DATA) -> dict[str, Any]:
    subnets = load_json(data_dir, "subnets.json")
    discovery = load_json(data_dir, "subnet_discovery.json")
    probes = load_json(data_dir, "miner_probe.json")
    deep = load_json(data_dir, "subnet_deep_audit.json")
    history = load_history(data_dir)

    discovery_map = {
        item["netuid"]: item for item in discovery.get("subnets", [])
        if isinstance(item, dict) and item.get("netuid") is not None
    }
    deep_subnets = deep.get("subnets", {})
    identity_map = {
        int(key): value.get("subnet_identity")
        for key, value in deep_subnets.items() if isinstance(value, dict)
    }

    # Keep the latest benchmark row per miner; JSONL is the actual packaged source.
    benchmark_map: dict[tuple[int, int], dict[str, Any]] = {}
    for row in history:
        if row.get("netuid") is None or row.get("uid") is None:
            continue
        key = (int(row["netuid"]), int(row["uid"]))
        previous = benchmark_map.get(key)
        if previous is None or str(row.get("measured_at", "")) >= str(previous.get("measured_at", "")):
            benchmark_map[key] = row

    miners = []
    for probe in probes.get("results", []):
        if not isinstance(probe, dict) or probe.get("netuid") is None or probe.get("uid") is None:
            continue
        key = (int(probe["netuid"]), int(probe["uid"]))
        benchmark = benchmark_map.get(key)
        tcp = probe.get("tcp") if isinstance(probe.get("tcp"), dict) else {}
        miners.append({
            "netuid": key[0],
            "uid": key[1],
            "hotkey": probe.get("hotkey"),
            "endpoint": probe.get("endpoint"),
            "incentive": probe.get("incentive"),
            "dividends": probe.get("dividends"),
            "tcp": tcp,
            "benchmark": {
                field: benchmark.get(field)
                for field in ("success", "attempts", "median_ms", "min_ms", "max_ms")
            } if benchmark else None,
            "endpoint_verified": False,
            "endpoint_status": (
                "tcp_reachable" if tcp.get("status") == "open"
                else "tcp_unreachable" if tcp.get("status") == "unreachable"
                else "not_tested"
            ),
            "protocol_tested": False,
            "ai_quality_tested": False,
        })

    radar_subnets = []
    for subnet in subnets.get("subnets", []):
        netuid = subnet.get("netuid")
        if netuid is None:
            continue
        discovered = discovery_map.get(netuid, {})
        identity = identity_map.get(int(netuid))
        radar_subnets.append({
            "netuid": netuid,
            "name": identity.get("subnet_name") if identity else None,
            "description": identity.get("description") if identity else None,
            "github": identity.get("github_repo") if identity else None,
            "website": identity.get("subnet_url") if identity else None,
            "tempo": subnet.get("tempo"),
            "burn": subnet.get("burn"),
            "neuron_count": subnet.get("neuron_count"),
            "axon_count": discovered.get("axon_count"),
            "axon_ratio": discovered.get("axon_ratio"),
            "state": subnet.get("state"),
            "identity_available": identity is not None,
        })

    return {
        "project": "BYBLACK TAO RADAR",
        "version": "1.0.0",
        "network": probes.get("network", "finney"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "statistics": {
            "subnets": len(radar_subnets),
            "miners_tested": len(miners),
            "tcp_open": sum(1 for miner in miners if miner["tcp"].get("status") == "open"),
            "benchmarked": sum(1 for miner in miners if miner["benchmark"] is not None),
            "protocol_tested": 0,
            "ai_quality_tested": 0,
        },
        "subnets": radar_subnets,
        "miners": miners,
    }


def main() -> None:
    snapshot = build_snapshot()
    output = DATA / "radar_snapshot_20261226.json"
    atomic_write_text(output, json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n")
    print(f"Snapshot saved: {output}")
    print(f"Subnets: {snapshot['statistics']['subnets']}")
    print(f"Miners: {snapshot['statistics']['miners_tested']}")
    print(f"TCP open: {snapshot['statistics']['tcp_open']}")
    print(f"Benchmarked: {snapshot['statistics']['benchmarked']}")


if __name__ == "__main__":
    main()
