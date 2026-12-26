import argparse
import json
import socket
import time
from datetime import datetime, timezone
from pathlib import Path

import bittensor as bt

from atomic_file import atomic_write_text


MAX_TOP = 150
MIN_TIMEOUT = 0.1
MAX_TIMEOUT = 30.0
MAX_NETUIDS = 32
MAX_NETUID = 65535


def close_subtensor(subtensor):
    """Close the SDK client when the installed SDK exposes close()."""
    close = getattr(subtensor, "close", None)
    if callable(close):
        close()


def format_endpoint(host, port):
    """Return an endpoint string that remains unambiguous for IPv6."""
    host = str(host).strip()
    if ":" in host and not (host.startswith("[") and host.endswith("]")):
        host = f"[{host}]"
    return f"{host}:{int(port)}"


def get_endpoint(axon):
    if axon is None:
        return None

    if isinstance(axon, str):
        value = axon
    elif isinstance(axon, dict):
        ip = axon.get("ip")
        port = axon.get("port")
        if ip is None or port is None:
            return None
        try:
            value = format_endpoint(ip, port)
        except (ValueError, TypeError):
            return None
    else:
        ip = getattr(axon, "ip", None)
        port = getattr(axon, "port", None)
        if ip is not None and port is not None:
            try:
                value = format_endpoint(ip, port)
            except (ValueError, TypeError):
                return None
        else:
            value = str(axon)

    try:
        host, raw_port = value.rsplit(":", 1)
        host = host.strip()
        if host.startswith("[") and host.endswith("]"):
            host = host[1:-1]
        port = int(raw_port)
        if not host or not 1 <= port <= 65535:
            return None
        return host, port
    except (ValueError, TypeError):
        return None


def parse_netuids(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("--netuids boş olamaz")

    try:
        netuids = [int(part.strip()) for part in value.split(",") if part.strip()]
    except ValueError as exc:
        raise ValueError("--netuids yalnızca virgülle ayrılmış tam sayılar içermeli") from exc

    if not netuids:
        raise ValueError("En az bir netuid belirtmelisin")
    if len(netuids) > MAX_NETUIDS:
        raise ValueError(f"En fazla {MAX_NETUIDS} subnet belirtilebilir")
    if any(n < 0 or n > MAX_NETUID for n in netuids):
        raise ValueError(f"Netuid değerleri 0 ile {MAX_NETUID} arasında olmalı")
    if len(set(netuids)) != len(netuids):
        raise ValueError("--netuids içinde tekrar eden değer var")
    return netuids


def validate_probe_options(netuids, top, timeout):
    parsed_netuids = parse_netuids(netuids) if isinstance(netuids, str) else list(netuids)
    if not parsed_netuids or len(parsed_netuids) > MAX_NETUIDS:
        raise ValueError(f"1 ile {MAX_NETUIDS} arasında netuid gerekli")
    if len(set(parsed_netuids)) != len(parsed_netuids):
        raise ValueError("Tekrarlanan netuid kabul edilmez")
    if any(not isinstance(n, int) or n < 0 or n > MAX_NETUID for n in parsed_netuids):
        raise ValueError(f"Netuid değerleri 0 ile {MAX_NETUID} arasında olmalı")
    if not isinstance(top, int) or not 1 <= top <= MAX_TOP:
        raise ValueError(f"--top 1 ile {MAX_TOP} arasında olmalı")
    if not isinstance(timeout, (int, float)) or not MIN_TIMEOUT <= timeout <= MAX_TIMEOUT:
        raise ValueError(f"--timeout {MIN_TIMEOUT} ile {MAX_TIMEOUT} saniye arasında olmalı")
    return parsed_netuids


def check_tcp(host, port, timeout=3):
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            latency = (time.perf_counter() - start) * 1000
            return {"status": "open", "latency_ms": round(latency, 2)}
    except (OSError, TimeoutError) as exc:
        return {"status": "unreachable", "error": str(exc)}


def main():
    parser = argparse.ArgumentParser(description="Bittensor miner TCP endpoint probe")
    parser.add_argument("--netuids", default="79,32,5,13,18")
    parser.add_argument("--top", type=int, default=30, help=f"Subnet başına aday sayısı (1-{MAX_TOP})")
    parser.add_argument("--timeout", type=float, default=3, help=f"TCP timeout ({MIN_TIMEOUT}-{MAX_TIMEOUT} saniye)")
    args = parser.parse_args()

    try:
        netuids = validate_probe_options(args.netuids, args.top, args.timeout)
    except ValueError as exc:
        parser.error(str(exc))

    sub = bt.Subtensor(network="finney")
    results = []
    cache = {}

    try:
        for netuid in netuids:
            print(f"\\n===== SUBNET {netuid} =====")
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
                        "endpoint": format_endpoint(*endpoint),
                        "_host": endpoint[0],
                        "_port": endpoint[1],
                    })
    
                candidates.sort(key=lambda x: x["incentive"], reverse=True)
                candidates = candidates[:args.top]
                print(f"Axon bulunan: {sum(n.axon is not None for n in neurons)}")
                print(f"Test edilecek: {len(candidates)}")
    
                for item in candidates:
                    key = (item["_host"], item["_port"])
                    if key not in cache:
                        cache[key] = check_tcp(item["_host"], item["_port"], args.timeout)
                        time.sleep(0.1)
                    item["tcp"] = cache[key]
                    item.pop("_host")
                    item.pop("_port")
                    results.append(item)
                    print(
                        f"UID {item['uid']:3} | {item['endpoint']:35} | "
                        f"{item['tcp']['status']} | {item['tcp'].get('latency_ms', '-')} ms"
                    )
            except Exception as exc:
                print("SUBNET ERROR:", str(exc))
    
        results.sort(
            key=lambda x: (
                x["tcp"]["status"] == "open",
                -x["tcp"].get("latency_ms", 999999),
                x["incentive"],
            ),
            reverse=True,
        )
        output = {
            "network": "finney",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "tested_subnets": netuids,
            "total_tested": len(results),
            "tcp_open": sum(x["tcp"]["status"] == "open" for x in results),
            "results": results,
        }
        Path("data").mkdir(exist_ok=True)
        atomic_write_text(
            Path("data/miner_probe.json"),
            json.dumps(output, indent=2, ensure_ascii=False) + "\n",
        )
        print("\\n===== PROBE SUMMARY =====")
        print("Test edilen:", len(results))
        print("TCP açık:", output["tcp_open"])
        print("Kaydedildi: data/miner_probe.json")
    finally:
        close_subtensor(sub)



if __name__ == "__main__":
    main()
