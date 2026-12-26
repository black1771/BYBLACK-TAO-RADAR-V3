import argparse
import json
import math
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import bittensor as bt


MAX_LIMIT = 500
MIN_DELAY = 0.0
MAX_DELAY = 60.0
MAX_NETWORK_LENGTH = 128


def close_subtensor(subtensor):
    """Close the SDK client when the installed SDK exposes close()."""
    close = getattr(subtensor, "close", None)
    if callable(close):
        close()


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else 0.0
    except (TypeError, ValueError, OverflowError):
        return 0.0


def validate_options(network, limit, delay):
    if not isinstance(network, str) or not network.strip():
        raise ValueError("--network boş olamaz")
    network = network.strip()
    if len(network) > MAX_NETWORK_LENGTH:
        raise ValueError(f"--network en fazla {MAX_NETWORK_LENGTH} karakter olabilir")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"--limit 1 ile {MAX_LIMIT} arasında olmalı")
    if (
        isinstance(delay, bool)
        or not isinstance(delay, (int, float))
        or not math.isfinite(delay)
        or not MIN_DELAY <= delay <= MAX_DELAY
    ):
        raise ValueError(f"--delay {MIN_DELAY} ile {MAX_DELAY} saniye arasında olmalı")
    return network, limit, float(delay)


def atomic_write_text(path, content):
    """Write beside the destination, then atomically replace the old report."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temp_path = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, path)
        temp_path = None
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink()
            except FileNotFoundError:
                pass


def save_report(out, network, scanned, results, errors):
    report = {
        "network": network,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "scanned": scanned,
        "success_count": len(results),
        "error_count": len(errors),
        "subnets": results,
        "errors": errors,
    }
    content = json.dumps(report, indent=2) + "\n"
    atomic_write_text(Path(out) / "subnet_discovery.json", content)


def main():
    parser = argparse.ArgumentParser(description="Bittensor subnet discovery")
    parser.add_argument("--network", default="finney")
    parser.add_argument("--limit", type=int, default=142)
    parser.add_argument("--delay", type=float, default=0.3)
    args = parser.parse_args()

    try:
        network, limit, delay = validate_options(
            args.network, args.limit, args.delay
        )
    except ValueError as exc:
        parser.error(str(exc))

    out = Path("data")
    out.mkdir(exist_ok=True)

    print("BYBLACK TAO RADAR - SUBNET DISCOVERY")
    print("Network:", network)

    sub = bt.Subtensor(network=network)
    try:
        subnet_list = sub.subnets.all()[:limit]
    
        results = []
        errors = []
    
        for index, subnet in enumerate(subnet_list, 1):
            try:
                netuid = int(subnet.netuid)
            except (AttributeError, TypeError, ValueError, OverflowError) as exc:
                errors.append({"netuid": None, "error": f"Invalid subnet record: {exc}"})
                save_report(out, network, index, results, errors)
                continue
    
            print(
                f"[{index}/{len(subnet_list)}] Subnet {netuid} taranıyor...",
                flush=True
            )
    
            try:
                mg = sub.subnets.metagraph(netuid=netuid)
                neurons = list(mg)
    
                axon_count = sum(1 for neuron in neurons if neuron.axon is not None)
                incentives = [number(neuron.incentive) for neuron in neurons]
                emissions = [number(neuron.emission) for neuron in neurons]
    
                item = {
                    "netuid": netuid,
                    "state": str(getattr(subnet, "state", "unknown")),
                    "neuron_count": len(neurons),
                    "axon_count": axon_count,
                    "axon_ratio": round(axon_count / len(neurons), 4) if neurons else 0,
                    "nonzero_incentive": sum(value > 0 for value in incentives),
                    "max_incentive": max(incentives, default=0),
                    "nonzero_emission": sum(value > 0 for value in emissions),
                    "max_emission": max(emissions, default=0),
                    "scan_status": "success",
                }
                results.append(item)
    
                print(
                    f"  Neurons={len(neurons)} Axons={axon_count} "
                    f"Active incentives={item['nonzero_incentive']}"
                )
            except Exception as exc:
                errors.append({"netuid": netuid, "error": str(exc)})
                print("  ERROR:", str(exc)[:200])
    
            save_report(out, network, index, results, errors)
            time.sleep(delay)
    
        print("\n========== SCAN SUMMARY ==========")
        print("Scanned:", len(subnet_list))
        print("Successful:", len(results))
        print("Failed:", len(errors))
        print("Saved: data/subnet_discovery.json")
    finally:
        close_subtensor(sub)



if __name__ == "__main__":
    main()
