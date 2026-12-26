import json
import tempfile
import unittest
from pathlib import Path

from candidate_audit import close_subtensor, load_benchmarks


class TestCandidateAudit(unittest.TestCase):
    def test_close_subtensor_calls_sdk_close(self):
        class Client:
            closed = False

            def close(self):
                self.closed = True

        client = Client()
        close_subtensor(client)
        self.assertTrue(client.closed)

    def test_close_subtensor_tolerates_clients_without_close(self):
        close_subtensor(object())

    def test_loads_jsonl_benchmark_history(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.jsonl"
            path.write_text(
                json.dumps({"netuid": 5, "uid": 2, "median_ms": 12.5}) + "\n"
                + json.dumps({"netuid": 13, "uid": 4, "median_ms": 20.0}) + "\n",
                encoding="utf-8",
            )
            self.assertEqual(
                load_benchmarks(path),
                [
                    {"netuid": 5, "uid": 2, "median_ms": 12.5},
                    {"netuid": 13, "uid": 4, "median_ms": 20.0},
                ],
            )

    def test_ignores_blank_lines_and_non_candidate_records(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.jsonl"
            path.write_text(
                "\n" + json.dumps({"scan_id": "x"}) + "\n"
                + json.dumps({"netuid": 5, "uid": 2}) + "\n",
                encoding="utf-8",
            )
            self.assertEqual(load_benchmarks(path), [{"netuid": 5, "uid": 2}])

    def test_rejects_invalid_json_with_line_number(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.jsonl"
            path.write_text("{}\nnot-json\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "line 2"):
                load_benchmarks(path)

    def test_missing_file_raises_clear_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.jsonl"
            with self.assertRaisesRegex(FileNotFoundError, "Benchmark history not found"):
                load_benchmarks(path)


if __name__ == "__main__":
    unittest.main()
