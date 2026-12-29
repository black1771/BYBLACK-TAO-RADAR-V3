import json
import tempfile
import unittest
from pathlib import Path

from v5.cli import build_parser, run


class V5CliTests(unittest.TestCase):
    def test_cli_run_builds_reliability_and_backtest_reports(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            history = root / "history.jsonl"
            rows = [
                {
                    "netuid": 1, "uid": 2,
                    "measured_at": f"2026-12-28T00:0{i}:00Z",
                    "success": 5, "attempts": 5, "median_ms": 30.0,
                }
                for i in range(3)
            ]
            history.write_text(
                "\n".join(json.dumps(row) for row in rows) + "\n",
                encoding="utf-8",
            )
            args = build_parser().parse_args([
                "--history", str(history),
                "--min-observations", "2",
                "--recent-window", "2",
            ])
            result = run(args)

        self.assertEqual(result["input"]["valid_object_lines"], 3)
        self.assertEqual(result["reliability_report"]["miner_count"], 1)
        self.assertEqual(result["walk_forward_backtest"]["prediction_count"], 1)


if __name__ == "__main__":
    unittest.main()
