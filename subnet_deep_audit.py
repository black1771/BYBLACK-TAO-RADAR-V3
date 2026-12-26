import bittensor as bt
import json
import os
from datetime import datetime, timezone

NETUIDS = [5, 13, 18, 32, 79]

sub = bt.Subtensor(network="finney")
results = {}

def safe_call(name, netuid):
    try:
        fn = getattr(sub.subnets, name)
        return fn(netuid=netuid)
    except Exception as e:
        return {"error": str(e)}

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
        value = safe_call(method, netuid)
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

with open("data/subnet_deep_audit.json", "w") as f:
    json.dump(output, f, indent=2, default=str)

print("\nSaved: data/subnet_deep_audit.json")
print("Audit complete.")
