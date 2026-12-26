import json
from pathlib import Path
from datetime import datetime, timezone

DATA = Path(__file__).resolve().parent / "data"

def load(name):
    with open(DATA / name) as f:
        return json.load(f)

subnets = load("subnets.json")
discovery = load("subnet_discovery.json")
probes = load("miner_probe.json")
benchmarks = load("latency_benchmark_live150_20261226.json")
deep = load("subnet_deep_audit.json")

discovery_map = {
    x["netuid"]: x for x in discovery["subnets"]
}

identity_map = {
    int(k): v.get("subnet_identity")
    for k, v in deep["subnets"].items()
}

benchmark_map = {
    (x["netuid"], x["uid"]): x
    for x in benchmarks
}

miners = []

for p in probes["results"]:
    key = (p["netuid"], p["uid"])
    benchmark = benchmark_map.get(key, {})

    miners.append({
        "netuid": p["netuid"],
        "uid": p["uid"],
        "hotkey": p["hotkey"],
        "endpoint": p["endpoint"],
        "incentive": p.get("incentive"),
        "dividends": p.get("dividends"),
        "tcp": p.get("tcp"),
        "benchmark": {
            "success": benchmark.get("success"),
            "attempts": benchmark.get("attempts"),
            "median_ms": benchmark.get("median_ms"),
            "min_ms": benchmark.get("min_ms"),
            "max_ms": benchmark.get("max_ms"),
        } if benchmark else None,
        "endpoint_verified": False,
        "endpoint_status": (
            "tcp_reachable"
            if (p.get("tcp") or {}).get("status") == "open"
            else "tcp_unreachable"
            if (p.get("tcp") or {}).get("status") == "unreachable"
            else "not_tested"
        ),
        "protocol_tested": False,
        "ai_quality_tested": False,
    })

radar_subnets = []

for s in subnets["subnets"]:
    netuid = s["netuid"]
    d = discovery_map.get(netuid, {})
    identity = identity_map.get(netuid)

    radar_subnets.append({
        "netuid": netuid,
        "name": identity.get("subnet_name") if identity else None,
        "description": identity.get("description") if identity else None,
        "github": identity.get("github_repo") if identity else None,
        "website": identity.get("subnet_url") if identity else None,
        "tempo": s.get("tempo"),
        "burn": s.get("burn"),
        "neuron_count": s.get("neuron_count"),
        "axon_count": d.get("axon_count"),
        "axon_ratio": d.get("axon_ratio"),
        "state": s.get("state"),
        "identity_available": identity is not None,
    })

snapshot = {
    "project": "BYBLACK TAO RADAR",
    "version": "1.0.0",
    "network": "finney",
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "statistics": {
        "subnets": len(radar_subnets),
        "miners_tested": len(miners),
        "tcp_open": sum(
            1 for m in miners
            if m.get("tcp", {}).get("status") == "open"
        ),
        "benchmarked": sum(
            1 for m in miners if m["benchmark"] is not None
        ),
        "protocol_tested": 0,
        "ai_quality_tested": 0,
    },
    "subnets": radar_subnets,
    "miners": miners,
}

output = DATA / "radar_snapshot_20261226.json"

with open(output, "w") as f:
    json.dump(snapshot, f, indent=2, ensure_ascii=False)

print("\n===== BYBLACK TAO RADAR V1 =====")
print("Subnets:", len(radar_subnets))
print("Tested miners:", len(miners))
print("TCP open:", snapshot["statistics"]["tcp_open"])
print("Benchmarked:", snapshot["statistics"]["benchmarked"])
print("Saved:", output)
print("\nTOP 10 TCP CANDIDATES:")

ranked = sorted(
    [m for m in miners if m["benchmark"]],
    key=lambda x: x["benchmark"]["median_ms"]
)

for m in ranked[:10]:
    print(
        f"SN{m['netuid']} UID{m['uid']} | "
        f"{m['benchmark']['median_ms']} ms | "
        f"Incentive: {m['incentive']:.6f}"
    )
