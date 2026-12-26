import argparse
import json
from pathlib import Path

import bittensor as bt


def load_benchmarks(path):
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"Benchmark history not found: {source}")

    records = []
    with source.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number}: {exc}") from exc
            if isinstance(item, dict) and "netuid" in item and "uid" in item:
                records.append(item)
    return records


def close_subtensor(subtensor):
    """Close the SDK client after an audit, if supported."""
    close = getattr(subtensor, "close", None)
    if callable(close):
        close()


def main():
    parser = argparse.ArgumentParser(description="Compare historical TCP endpoints with current metagraph data")
    parser.add_argument("--network", default="finney")
    parser.add_argument("--history", default="data/latency_history_20261226.jsonl")
    args = parser.parse_args()

    try:
        benchmarks = load_benchmarks(args.history)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    if not args.network.strip():
        parser.error("--network cannot be empty")

    sub = bt.Subtensor(network=args.network.strip())
    print("\n===== BYBLACK CANDIDATE AUDIT =====")

    grouped = {}
    for item in benchmarks:
        try:
            netuid, uid = int(item["netuid"]), int(item["uid"])
        except (TypeError, ValueError, OverflowError):
            continue
        grouped.setdefault(netuid, {})[uid] = item

    try:
        for netuid in sorted(grouped):
            print(f"\n========== SUBNET {netuid} ==========")
            try:
                metagraph = sub.subnets.metagraph(netuid=netuid)
            except Exception as exc:
                print("METAGRAPH ERROR:", exc)
                continue
    
            neurons_by_uid = {int(neuron.uid): neuron for neuron in metagraph}
            for uid, item in sorted(grouped[netuid].items()):
                neuron = neurons_by_uid.get(uid)
                if neuron is None:
                    print(f"UID {uid}: no longer present in metagraph")
                    continue
    
                current = neuron.axon or "NO AXON"
                print(f"\nUID: {uid}")
                print("HOTKEY:", neuron.hotkey)
                print("OLD ENDPOINT:", item.get("endpoint", ""))
                print("CURRENT ENDPOINT:", current)
                print("INCENTIVE:", float(neuron.incentive))
                print("DIVIDENDS:", float(neuron.dividends))
                print("PREVIOUS MEDIAN:", item.get("median_ms"), "ms")
                print("PREVIOUS SUCCESS:", item.get("success"), "/", item.get("attempts"))
                print("ENDPOINT MATCH:", current == item.get("endpoint"))
    finally:
        close_subtensor(sub)



if __name__ == "__main__":
    main()
