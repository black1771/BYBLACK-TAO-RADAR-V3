import json
import math
import tempfile
import unittest
from pathlib import Path

from atomic_file import atomic_write_text
from subnet_discovery import close_subtensor as close_discovery_subtensor, number, save_report, validate_options
from network_scanner import close_subtensor as close_network_subtensor, validate_netuid


class TestSubnetDiscoveryValidation(unittest.TestCase):
    def test_scanner_and_discovery_close_sdk_clients(self):
        class Client:
            def __init__(self):
                self.closed = False

            def close(self):
                self.closed = True

        for close in (close_network_subtensor, close_discovery_subtensor):
            client = Client()
            close(client)
            self.assertTrue(client.closed)

    def test_close_helpers_tolerate_missing_close(self):
        close_network_subtensor(None)
        close_discovery_subtensor(object())

    def test_network_scanner_netuid_validation(self):
        self.assertIsNone(validate_netuid(None))
        self.assertEqual(validate_netuid(0), 0)
        self.assertEqual(validate_netuid(65535), 65535)
        for value in (-1, 65536, 1.5, True, "5"):
            with self.subTest(netuid=value), self.assertRaises(ValueError):
                validate_netuid(value)

    def test_accepts_valid_options_and_normalizes_network(self):
        self.assertEqual(validate_options(" finney ", 142, 0.3), ("finney", 142, 0.3))
        self.assertEqual(validate_options("test", 1, 0), ("test", 1, 0.0))
        self.assertEqual(validate_options("local", 500, 60), ("local", 500, 60.0))

    def test_rejects_invalid_network(self):
        for network in ("", "   ", None, "x" * 129):
            with self.subTest(network=network), self.assertRaises(ValueError):
                validate_options(network, 10, 0.3)

    def test_rejects_out_of_range_limit(self):
        for limit in (0, -1, 501, 1.5, True):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                validate_options("finney", limit, 0.3)

    def test_rejects_invalid_delay(self):
        for delay in (-0.1, 60.1, float("nan"), float("inf"), -float("inf"), True):
            with self.subTest(delay=delay), self.assertRaises(ValueError):
                validate_options("finney", 10, delay)

    def test_atomic_write_replaces_existing_file_with_complete_content(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            path.write_text("old report", encoding="utf-8")
            atomic_write_text(path, '{"status":"complete"}\\n')
            self.assertEqual(path.read_text(encoding="utf-8"), '{"status":"complete"}\\n')
            self.assertEqual(list(Path(directory).glob("*.tmp")), [])

    def test_atomic_write_preserves_existing_file_when_replace_fails(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            path.write_text("old report", encoding="utf-8")
            with patch("atomic_file.os.replace", side_effect=OSError("simulated replace failure")):
                with self.assertRaises(OSError):
                    atomic_write_text(path, "new report")
            self.assertEqual(path.read_text(encoding="utf-8"), "old report")
            self.assertEqual(list(Path(directory).glob("*.tmp")), [])

    def test_save_report_persists_invalid_subnet_errors_without_successes(self):
        with tempfile.TemporaryDirectory() as directory:
            errors = [{"netuid": None, "error": "Invalid subnet record"}]
            save_report(directory, "finney", 1, [], errors)
            report_path = Path(directory) / "subnet_discovery.json"
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["scanned"], 1)
            self.assertEqual(report["success_count"], 0)
            self.assertEqual(report["error_count"], 1)
            self.assertEqual(report["errors"], errors)

    def test_nonfinite_or_invalid_metrics_fall_back_to_zero(self):
        for value in (float("nan"), float("inf"), -float("inf"), None, "bad"):
            with self.subTest(value=value):
                self.assertEqual(number(value), 0.0)
        self.assertEqual(number("1.25"), 1.25)


if __name__ == "__main__":
    unittest.main()
