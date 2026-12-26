#!/usr/bin/env python3
import argparse
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from dataclasses import fields, is_dataclass

import bittensor as bt

from atomic_file import atomic_write_text


def serialize(obj):
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, bytes):
        return obj.hex()
    if isinstance(obj, dict):
        return {str(k): serialize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [serialize(v) for v in obj]
    if is_dataclass(obj):
        return serialize({
            f.name: getattr(obj, f.name)
            for f in fields(obj)
        })
    if hasattr(obj, "model_dump"):
        return serialize(obj.model_dump())
    if hasattr(obj, "__dict__"):
        return serialize(vars(obj))
    return str(obj)


def close_subtensor(subtensor):
    """Close the SDK client when the installed SDK exposes close()."""
    if subtensor is None:
        return
    close = getattr(subtensor, "close", None)
    if callable(close):
        close()


def validate_netuid(netuid):
    if netuid is None:
        return None
    if isinstance(netuid, bool) or not isinstance(netuid, int) or not 0 <= netuid <= 65535:
        raise ValueError("--netuid 0 ile 65535 arasında bir tam sayı olmalı")
    return netuid


def main():
    parser = argparse.ArgumentParser(
        description="BYBLACK TAO RADAR - Network Scanner"
    )
    parser.add_argument(
        "--network",
        default="finney",
        choices=["finney", "test"],
    )
    parser.add_argument("--netuid", type=int, default=None)
    parser.add_argument("--output", default="data")
    args = parser.parse_args()
    try:
        args.netuid = validate_netuid(args.netuid)
    except ValueError as exc:
        parser.error(str(exc))

    logging.basicConfig(
        level=logging.WARNING,
        format="%(levelname)s: %(message)s",
    )

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 55)
    print("       BYBLACK TAO RADAR - NETWORK SCANNER")
    print("=" * 55)
    print(f"Network: {args.network}")
    print("Connecting to Bittensor...")

    sub = None
    try:
        sub = bt.Subtensor(network=args.network)

        print("Fetching subnet list...")
        subnets = sub.subnets.all()

        subnet_data = serialize(subnets)

        result = {
            "project": "BYBLACK TAO RADAR",
            "network": args.network,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "subnet_count": len(subnets),
            "subnets": subnet_data,
        }

        subnet_file = output_dir / "subnets.json"
        atomic_write_text(
            subnet_file,
            json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        )

        print(f"Subnets found: {len(subnets)}")
        print(f"Saved: {subnet_file}")

        if args.netuid is not None:
            print(f"\nFetching metagraph for subnet {args.netuid}...")

            mg = sub.subnets.metagraph(netuid=args.netuid)

            neurons = []

            for n in mg:
                neurons.append({
                    "uid": n.uid,
                    "hotkey": n.hotkey,
                    "coldkey": n.coldkey,
                    "incentive": serialize(n.incentive),
                    "dividends": serialize(n.dividends),
                    "rank": serialize(n.rank),
                    "trust": serialize(n.trust),
                    "consensus": serialize(n.consensus),
                    "emission": serialize(n.emission),
                    "alpha_stake": serialize(n.alpha_stake),
                    "tao_stake": serialize(n.tao_stake),
                    "total_stake": serialize(n.total_stake),
                    "axon": serialize(n.axon),
                })

            graph_data = {
                "network": args.network,
                "netuid": args.netuid,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "neuron_count": len(neurons),
                "neurons": neurons,
            }

            graph_file = output_dir / f"metagraph_{args.netuid}.json"
            atomic_write_text(
                graph_file,
                json.dumps(graph_data, indent=2, ensure_ascii=False) + "\n",
            )

            print(f"Neurons found: {len(neurons)}")
            print(f"Saved: {graph_file}")

        print("\nSCAN COMPLETED SUCCESSFULLY")

    except Exception as exc:
        print(f"\nSCAN FAILED: {type(exc).__name__}: {exc}")
        raise SystemExit(1)
    finally:
        close_subtensor(sub)


if __name__ == "__main__":
    main()
