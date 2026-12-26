import json
import os
from datetime import datetime, timezone

import bittensor as bt

from atomic_file import atomic_write_text


NETUIDS = [5, 13, 18, 32, 79]


def close_subtensor(subtensor):
    """Close the SDK client when the installed SDK exposes close()."""
    close = getattr(subtensor, "close", None)
    if callable(close):
        close()


def safe_call(subnets, name, netuid):
    try:
        fn = getattr(subnets, name)
        return fn(netuid=netuid)
    except Exception as exc:
        return {"error": str(exc)}


def main():
    sub = bt.Subtensor(network="finney")
    results = {}

    try:
        for netuid in NETUIDS:
            print(f"\n{'=' * 55}")
            print(f"SUBNET {netuid}")
    
            item = {}
    
            for method in [
                "subnet",
                "subnet_identity",
                "subnet_hyperparameters",
                "subnet_state",
                "services",
            ]:
                print(f"Reading {method}...")
                value = safe_call(sub.subnets, method, netuid)
                item[method] = value
    
                if method == "services" and isinstance(value, dict):
                    print("Published services:", len(value))
                    for hotkey, service in value.items():
                        print(" ", hotkey, "=>", service)
    
            results[str(netuid)] = item
    
            print("Identity:", item["subnet_identity"])
            print("Subnet:", item["subnet"])
            print("Lifecycle:", item["subnet_state"])
    
        os.makedirs("data", exist_ok=True)
    
        output = {
            "network": "finney",
            "collected_at": datetime.now(timezone.utc).isoformat(),
            "subnets": results,
        }
    
        atomic_write_text(
            "data/subnet_deep_audit.json",
            json.dumps(output, indent=2, default=str) + "\\n",
        )
    
        print("\nSaved: data/subnet_deep_audit.json")
        print("Audit complete.")
    finally:
        close_subtensor(sub)



if __name__ == "__main__":
    main()
