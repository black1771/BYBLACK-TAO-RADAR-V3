import unittest
from unittest.mock import Mock

from v5.live_monitor import run_cycle


class LiveMonitorTests(unittest.TestCase):

    def test_cycle_refreshes_probe_then_runs_failure_collection(self):
        args = Mock()
        args.netuids = "5"
        args.top = 2
        args.timeout = 1.0
        args.max_miners = 2
        args.workers = 1
        args.attempts = 2
        args.delay = 0.0
        args.max_rps = 1.0
        args.quiet = True

        calls = []

        def probe_runner(command, **kwargs):
            calls.append(("probe", command, kwargs))

        def benchmark_runner(config):
            calls.append(("benchmark", config))
            return {"completed_count": 2}

        result = run_cycle(
            args,
            probe_runner=probe_runner,
            benchmark_runner=benchmark_runner,
        )

        self.assertEqual(result["completed_count"], 2)
        self.assertEqual(calls[0][0], "probe")
        self.assertEqual(calls[1][0], "benchmark")

        config = calls[1][1]
        self.assertTrue(config.include_unreachable)
        self.assertEqual(config.max_miners, 2)
        self.assertEqual(
            config.history_file.name,
            "v5_live_probe_history.jsonl",
        )


if __name__ == "__main__":
    unittest.main()
