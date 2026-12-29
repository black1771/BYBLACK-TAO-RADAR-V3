"""Command-line V5 reliability and walk-forward report runner."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from v5.backtesting import walk_forward_backtest
from v5.reporting import build_reliability_report, load_history_records


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analyze BYBLACK TAO RADAR V3 aggregate history with V5."
    )
    parser.add_argument(
        "--history", type=Path,
        default=Path("data/latency_history_20261226.jsonl"),
        help="V3 aggregate JSONL history path.",
    )
    parser.add_argument("--netuid", type=int, default=None)
    parser.add_argument("--min-observations", type=int, default=8)
    parser.add_argument("--recent-window", type=int, default=8)
    parser.add_argument("--risk-threshold", type=int, default=35)
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument(
        "--output", type=Path, default=None,
        help="Optional JSON output path. Defaults to stdout.",
    )
    return parser


def run(args: argparse.Namespace) -> dict[str, Any]:
    records, input_stats = load_history_records(args.history)
    report = build_reliability_report(
        records,
        netuid=args.netuid,
        min_observations=args.min_observations,
        recent_window=args.recent_window,
        limit=args.limit,
    )
    backtest_records = [
        row for row in records
        if args.netuid is None or row.get("netuid") == args.netuid
    ]
    backtest = walk_forward_backtest(
        backtest_records,
        risk_threshold=args.risk_threshold,
    )
    return {
        "project": "BYBLACK TAO RADAR",
        "engine": "V5 Miner Reliability Engine",
        "input": {
            "history_path": str(args.history),
            **input_stats,
        },
        "reliability_report": report,
        "walk_forward_backtest": backtest,
    }


def main() -> int:
    args = build_parser().parse_args()
    if not args.history.is_file():
        raise SystemExit(f"History file not found: {args.history}")
    result = run(args)
    rendered = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
        print(f"V5 report written: {args.output}")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
