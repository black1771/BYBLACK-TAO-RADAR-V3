import json
import socket
import time
import argparse
from pathlib import Path
from datetime import datetime, timezone

import bittensor as bt


def get_endpoint(axon):
    if axon is None:
        return None

    if isinstance(axon, str):
        value = axon
    elif isinstance(axon, dict):
        ip = axon.get("ip")
        port = axon.get("port")
        if ip and port:
            value = f"{ip}:{port}"
        else:
            return None
    else:
        ip = getattr(axon, "ip", None)
        port = getattr(axon, "port", None)
        if ip and port:
            value = f"{ip}:{port}"
        else:
            value = str(axon)

    try:
        host, port = value.rsplit(":", 1)
        return host.strip("[]"), int(port)
    except (ValueError, TypeError):
        return None


def check_tcp(host, port, timeout=3):
    start = time.perf_counter()

    try:
        with socket.create_connection(
            (host, port), timeout=timeout
        ):
            latency = (time.perf_counter() - start) * 1000
            return {
                "status": "open",
                "latency_ms": round(latency, 2)
            }
    except Exception as exc:
        return {
            "status": "unreachable",
            "error": str(exc)
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--netuids",
        default="79,32,5,13,18"
    )
    parser.add_argument("--top", type=int, default=30)
    parser.add_argument("--timeout", type=float, default=3)
    args = parser.parse_args()

    netuids = [
        int(x.strip())
        for x in args.netuids.split(",")
        if x.strip()
    ]

    sub = bt.Subtensor(network="finney")
    results = []
    cache = {}

    for netuid in netuids:
        print(f"\n===== SUBNET {netuid} =====")

        try:
            mg = sub.subnets.metagraph(netuid=netuid)
            neurons = list(mg)

            candidates = []

            for n in neurons:
                endpoint = get_endpoint(n.axon)

                if endpoint is None:
                    continue

                candidates.append({
                    "netuid": netuid,
                    "uid": int(n.uid),
                    "hotkey": str(n.hotkey),
                    "incentive": float(n.incentive),
                    "dividends": float(n.dividends),
                    "endpoint": f"{endpoint[0]}:{endpoint[1]}",
                    "_host": endpoint[0],
                    "_port": endpoint[1]
                })

            candidates.sort(
                key=lambda x: x["incentive"],
                reverse=True
            )

            candidates = candidates[:args.top]

            print(
                f"Axon bulunan: {sum(n.axon is not None for n in neurons)}"
            )
            print(f"Test edilecek: {len(candidates)}")

            for item in candidates:
                key = (item["_host"], item["_port"])

                if key not in cache:
                    cache[key] = check_tcp(
                        item["_host"],
                        item["_port"],
                        args.timeout
                    )
                    time.sleep(0.1)

                item["tcp"] = cache[key]
                item.pop("_host")
                item.pop("_port")

                results.append(item)

                print(
                    f"UID {item['uid']:3} | "
                    f"{item['endpoint']:25} | "
                    f"{item['tcp']['status']} | "
                    f"{item['tcp'].get('latency_ms', '-')} ms"
                )

        except Exception as exc:
            print("SUBNET ERROR:", str(exc))

    results.sort(
        key=lambda x: (
            x["tcp"]["status"] == "open",
            -x["tcp"].get("latency_ms", 999999),
            x["incentive"]
        ),
        reverse=True
    )

    output = {
        "network": "finney",
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
        "tested_subnets": netuids,
        "total_tested": len(results),
        "tcp_open": sum(
            x["tcp"]["status"] == "open" for x in results
        ),
        "results": results
    }

    Path("data").mkdir(exist_ok=True)

    Path("data/miner_probe.json").write_text(
        json.dumps(output, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    print("\n===== PROBE SUMMARY =====")
    print("Test edilen:", len(results))
    print("TCP açık:", output["tcp_open"])
    print("Kaydedildi: data/miner_probe.json")


if __name__ == "__main__":
    main()
