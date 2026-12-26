import argparse

import bittensor as bt


DEFAULT_NETUIDS = [5, 13, 18, 32, 79]


def close_subtensor(subtensor):
    """Close the SDK client when the installed SDK exposes close()."""
    close = getattr(subtensor, "close", None)
    if callable(close):
        close()


def main():
    parser = argparse.ArgumentParser(description="Bittensor subnet protocol audit")
    parser.add_argument("--network", default="finney")
    parser.add_argument("--netuids", default=",".join(map(str, DEFAULT_NETUIDS)))
    args = parser.parse_args()

    try:
        netuids = [int(value.strip()) for value in args.netuids.split(",") if value.strip()]
        if not netuids or any(value < 0 or value > 65535 for value in netuids):
            raise ValueError("netuids must be between 0 and 65535")
        if len(set(netuids)) != len(netuids):
            raise ValueError("duplicate netuid")
        if not args.network.strip():
            raise ValueError("network cannot be empty")
    except ValueError as exc:
        parser.error(str(exc))

    sub = bt.Subtensor(network=args.network.strip())

    try:
        for netuid in netuids:
            print("\n" + "=" * 55)
            print("SUBNET:", netuid)
    
            try:
                info = sub.subnets.info(netuid)
                print(info)
            except Exception as exc:
                print("SUBNET INFO ERROR:", exc)
    
            try:
                metagraph = sub.subnets.metagraph(netuid=netuid)
                neurons = list(metagraph)
                print("NEURONS:", len(neurons))
                print("AXONS:", sum(1 for neuron in neurons if neuron.axon is not None))
            except Exception as exc:
                print("METAGRAPH ERROR:", exc)
    finally:
        close_subtensor(sub)



if __name__ == "__main__":
    main()
