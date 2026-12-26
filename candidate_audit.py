import json
import bittensor as bt

with open("data/latency_benchmark.json") as f:
    benchmarks = json.load(f)

sub = bt.Subtensor(network="finney")

print("\n===== BYBLACK CANDIDATE AUDIT =====")

for netuid in sorted(set(x["netuid"] for x in benchmarks)):
    print(f"\n========== SUBNET {netuid} ==========")

    mg = sub.subnets.metagraph(netuid=netuid)

    for item in benchmarks:
        if item["netuid"] != netuid:
            continue

        uid = item["uid"]

        if uid >= len(mg.neurons):
            continue

        n = mg.neurons[uid]
        axon = n.axon

        current = str(axon) if axon else "NO AXON"

        print(f"\nUID: {uid}")
        print("HOTKEY:", n.hotkey)
        print("OLD ENDPOINT:", item["endpoint"])
        print("CURRENT ENDPOINT:", current)
        print("INCENTIVE:", float(n.incentive))
        print("DIVIDENDS:", float(n.dividends))
        print("PREVIOUS MEDIAN:", item["median_ms"], "ms")
        print("PREVIOUS SUCCESS:", item["success"], "/", item["attempts"])

        print(
            "ENDPOINT MATCH:",
            current == item["endpoint"]
        )
