import json
import time
import argparse
from pathlib import Path
from datetime import datetime, timezone

import bittensor as bt


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--network", default="finney")
    parser.add_argument("--limit", type=int, default=142)
    parser.add_argument("--delay", type=float, default=0.3)
    args = parser.parse_args()

    out = Path("data")
    out.mkdir(exist_ok=True)

    print("BYBLACK TAO RADAR - SUBNET DISCOVERY")
    print("Network:", args.network)

    sub = bt.Subtensor(network=args.network)
    subnet_list = sub.subnets.all()[:args.limit]

    results = []
    errors = []

    for index, subnet in enumerate(subnet_list, 1):
        netuid = int(subnet.netuid)

        print(
            f"[{index}/{len(subnet_list)}] "
            f"Subnet {netuid} taranıyor...",
            flush=True
        )

        try:
            mg = sub.subnets.metagraph(netuid=netuid)
            neurons = list(mg)

            axon_count = sum(
                1 for n in neurons if n.axon is not None
            )

            incentives = [
                number(n.incentive) for n in neurons
            ]

            emissions = [
                number(n.emission) for n in neurons
            ]

            item = {
                "netuid": netuid,
                "state": str(getattr(subnet, "state", "unknown")),
                "neuron_count": len(neurons),
                "axon_count": axon_count,
                "axon_ratio": round(
                    axon_count / len(neurons), 4
                ) if neurons else 0,
                "nonzero_incentive": sum(
                    x > 0 for x in incentives
                ),
                "max_incentive": max(incentives, default=0),
                "nonzero_emission": sum(
                    x > 0 for x in emissions
                ),
                "max_emission": max(emissions, default=0),
                "scan_status": "success"
            }

            results.append(item)

            print(
                f"  Neurons={len(neurons)} "
                f"Axons={axon_count} "
                f"Active incentives={item['nonzero_incentive']}"
            )

        except Exception as exc:
            errors.append({
                "netuid": netuid,
                "error": str(exc)
            })
            print("  ERROR:", str(exc)[:200])

        # Her subnet sonrasında ara sonuçları kaydet.
        report = {
            "network": args.network,
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat(),
            "scanned": index,
            "success_count": len(results),
            "error_count": len(errors),
            "subnets": results,
            "errors": errors
        }

        (out / "subnet_discovery.json").write_text(
            json.dumps(report, indent=2),
            encoding="utf-8"
        )

        time.sleep(args.delay)

    print("\n========== SCAN SUMMARY ==========")
    print("Scanned:", len(subnet_list))
    print("Successful:", len(results))
    print("Failed:", len(errors))
    print("Saved: data/subnet_discovery.json")


if __name__ == "__main__":
    main()
