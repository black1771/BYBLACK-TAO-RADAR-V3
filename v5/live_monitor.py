"""Recurring miner discovery and TCP failure-history collection."""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

from latency_benchmark import ScanConfig, run_benchmark

BASE_DIR = Path(__file__).resolve().parent.parent
LIVE_HISTORY = BASE_DIR / "data" / "v5_live_probe_history.jsonl"
LIVE_OUTPUT = BASE_DIR / "data" / "v5_live_probe_latest.json"


def build_parser():
    parser = argparse.ArgumentParser(
        description="BYBLACK TAO RADAR V5.1 live miner monitor"
    )
    parser.add_argument("--netuids", default="79,32,5,13,18")
    parser.add_argument("--top", type=int, default=30)
    parser.add_argument("--cycles", type=int, default=1,
                        help="1=tek tarama, 0=sürekli çalış")
    parser.add_argument("--interval", type=int, default=900,
                        help="Tarama aralığı saniye; minimum 60")
    parser.add_argument("--max-miners", type=int, default=150)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--attempts", type=int, default=5)
    parser.add_argument("--timeout", type=float, default=3.0)
    parser.add_argument("--delay", type=float, default=0.4)
    parser.add_argument("--max-rps", type=float, default=5.0)
    parser.add_argument("--quiet", action="store_true")
    return parser


def run_cycle(args, *, probe_runner=None, benchmark_runner=None):
    if probe_runner is None:
        probe_runner = subprocess.run
    if benchmark_runner is None:
        benchmark_runner = run_benchmark

    probe_command = [
        sys.executable,
        str(BASE_DIR / "miner_probe.py"),
        "--netuids", args.netuids,
        "--top", str(args.top),
        "--timeout", str(args.timeout),
    ]

    # Refresh subnet/miner endpoints before each benchmark cycle.
    probe_runner(probe_command, cwd=BASE_DIR, check=True)

    config = ScanConfig(
        max_miners=args.max_miners,
        workers=args.workers,
        attempts=args.attempts,
        timeout=args.timeout,
        attempt_delay=args.delay,
        max_rps=args.max_rps,
        include_unreachable=True,
        probe_file=BASE_DIR / "data" / "miner_probe.json",
        output_file=LIVE_OUTPUT,
        history_file=LIVE_HISTORY,
        quiet=args.quiet,
    )

    return benchmark_runner(config)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.cycles < 0:
        parser.error("--cycles 0 veya pozitif olmalı")
    if args.interval < 60:
        parser.error("--interval en az 60 saniye olmalı")
    if not 1 <= args.top <= 150:
        parser.error("--top 1-150 arasında olmalı")
    if not 1 <= args.max_miners <= 150:
        parser.error("--max-miners 1-150 arasında olmalı")

    cycle = 0

    try:
        while args.cycles == 0 or cycle < args.cycles:
            cycle += 1
            print(f"\n===== CANLI TARAMA {cycle} =====", flush=True)

            summary = run_cycle(args)

            print("Tamamlanan:", summary["completed_count"])
            print("Erişilebilir:", summary["reachable_miners"])
            print("Ulaşılamayan:", summary["unreachable_miners"])
            print("Başarısız probe:", summary["total_errors"])
            print("Geçmişe eklenen:", summary["history"]["appended"])
            print("Canlı geçmiş:", LIVE_HISTORY)

            if args.cycles and cycle >= args.cycles:
                break

            print(f"\nSonraki tarama {args.interval} saniye sonra.", flush=True)
            time.sleep(args.interval)

    except KeyboardInterrupt:
        print("\nCanlı izleme kullanıcı tarafından durduruldu.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
