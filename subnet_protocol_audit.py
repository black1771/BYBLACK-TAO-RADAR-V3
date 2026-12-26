import bittensor as bt

sub = bt.Subtensor(network="finney")

for netuid in [5, 13, 18, 32, 79]:
    print("\n" + "=" * 55)
    print("SUBNET:", netuid)

    try:
        info = sub.subnets.get(netuid)
        print(info)
    except Exception as e:
        print("SUBNET INFO ERROR:", e)

    try:
        mg = sub.subnets.metagraph(netuid=netuid)
        print("NEURONS:", len(mg.neurons))
        print("AXONS:", sum(1 for n in mg if n.axon is not None))
    except Exception as e:
        print("METAGRAPH ERROR:", e)
