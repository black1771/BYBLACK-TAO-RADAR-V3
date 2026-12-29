import json
import socket
import sys
import tempfile
import threading
import time
import unittest
from contextlib import nullcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import latency_benchmark as lb
import miner_health as mh


def write_probe(path: Path, count: int, *, include_unreachable: int = 0, duplicate_first: bool = False):
    results = []
    for i in range(count):
        results.append({
            "netuid": 5 + (i % 5),
            "uid": i + 1,
            "endpoint": f"10.0.{(i // 250) % 255}.{(i % 250) + 1}:8091",
            "incentive": 0.001 * (i + 1),
            "tcp": {"status": "open", "latency_ms": 10.0 + (i % 50)},
        })
    if duplicate_first and results:
        dup = dict(results[0])
        dup["tcp"] = {"status": "open", "latency_ms": 99.0}
        results.append(dup)
    for j in range(include_unreachable):
        results.append({
            "netuid": 79,
            "uid": 1000 + j,
            "endpoint": f"10.9.9.{j + 1}:8091",
            "incentive": 0.0,
            "tcp": {"status": "unreachable", "error": "refused"},
        })
    path.write_text(json.dumps({"results": results}), encoding="utf-8")


def fast_ok_connector(addr, timeout=3.0):
    time.sleep(0.002)
    return nullcontext()


class TestLatencyBenchmarkScanner(unittest.TestCase):
    def test_01_config_validation_and_bounds(self):
        # Varsayılan 20, üst sınır 150
        self.assertEqual(lb.DEFAULT_MAX_MINERS, 20)
        self.assertEqual(lb.HARD_MAX_MINERS, 150)
        lb.ScanConfig(max_miners=150, workers=20, attempts=20, timeout=0.1, max_rps=100.0).validate()

        for bad in (
            dict(max_miners=0),
            dict(max_miners=151),
            dict(workers=0),
            dict(workers=21),
            dict(attempts=0),
            dict(attempts=21),
            dict(timeout=0.0),
            dict(timeout=31.0),
            dict(attempt_delay=-0.1),
            dict(max_rps=0.0),
            dict(max_rps=101.0),
        ):
            with self.assertRaises(ValueError, msg=str(bad)):
                lb.ScanConfig(**bad).validate()

    def test_02_configurable_max_miners_up_to_150(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            probe = t / "probe.json"
            out = t / "bench.json"
            hist = t / "history.jsonl"
            write_probe(probe, 160)

            cfg20 = lb.ScanConfig(
                max_miners=20, workers=8, attempts=2, attempt_delay=0.0, max_rps=100.0,
                probe_file=probe, output_file=out, history_file=hist, quiet=True,
                scan_id="scan-20",
            )
            r20 = lb.run_benchmark(cfg20, connector=fast_ok_connector, scan_time="2026-12-21T15:00:00+00:00")
            self.assertEqual(r20["selected_count"], 20)
            self.assertEqual(r20["completed_count"], 20)
            self.assertEqual(r20["history"]["appended"], 20)

            cfg150 = lb.ScanConfig(
                max_miners=150, workers=10, attempts=1, attempt_delay=0.0, max_rps=100.0,
                probe_file=probe, output_file=out, history_file=hist, quiet=True,
                scan_id="scan-150",
            )
            r150 = lb.run_benchmark(cfg150, connector=fast_ok_connector, scan_time="2026-12-21T16:00:00+00:00")
            self.assertEqual(r150["selected_count"], 150)
            self.assertEqual(r150["completed_count"], 150)
            self.assertEqual(r150["reachable_miners"], 150)
            self.assertEqual(r150["history"]["appended"], 150)
            saved_out = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(len(saved_out), 150)

    def test_03_bounded_concurrency_enforced(self):
        lock = threading.Lock()
        active = 0
        peak = 0

        def tracking_connector(addr, timeout=3.0):
            nonlocal active, peak
            with lock:
                active += 1
                if active > peak:
                    peak = active
            try:
                time.sleep(0.02)
                return nullcontext()
            finally:
                with lock:
                    active -= 1

        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            probe = t / "probe.json"
            write_probe(probe, 16)
            cfg = lb.ScanConfig(
                max_miners=16, workers=3, attempts=2, attempt_delay=0.0, max_rps=100.0,
                probe_file=probe, output_file=t / "out.json", history_file=t / "h.jsonl", quiet=True,
            )
            res = lb.run_benchmark(cfg, connector=tracking_connector)
            self.assertEqual(res["completed_count"], 16)
            self.assertLessEqual(peak, 3)
            self.assertGreaterEqual(peak, 2)

    def test_04_parse_endpoint_edge_cases(self):
        self.assertEqual(lb.parse_endpoint("1.2.3.4:8091"), ("1.2.3.4", 8091))
        self.assertEqual(lb.parse_endpoint("[::1]:8091"), ("::1", 8091))
        self.assertEqual(lb.parse_endpoint("miner.example.com:443"), ("miner.example.com", 443))
        for bad in (None, "", "bad", "1.2.3.4:0", "1.2.3.4:70000", "1.2.3.4:abc", "1.2.3.4: 80", "2001:db8::1:80", "[::1]80"):
            self.assertIsNone(lb.parse_endpoint(bad), f"Should reject {bad!r}")

    def test_05_timeout_and_connection_errors_handled_safely(self):
        calls = 0

        def mixed_error_connector(addr, timeout=3.0):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise TimeoutError("timed out")
            if calls == 2:
                raise ConnectionRefusedError("refused")
            if calls == 3:
                raise socket.gaierror("dns fail")
            return nullcontext()

        miner = {"netuid": 5, "uid": 1, "endpoint": "10.0.0.1:8091", "incentive": 0.01}
        res = lb.benchmark_single_miner(
            miner,
            scan_time="2026-12-21T15:00:00+00:00",
            scan_id="s1",
            attempts=4,
            timeout=0.5,
            attempt_delay=0.0,
            connector=mixed_error_connector,
        )
        self.assertEqual(res["success"], 1)
        self.assertEqual(res["attempts"], 4)
        self.assertEqual(res["errors"], 3)
        self.assertEqual(res["error_types"], {"timeout": 1, "connection_refused": 1, "dns_error": 1})
        self.assertIsNotNone(res["median_ms"])

    def test_06_single_miner_crash_does_not_abort_scan(self):
        def flaky_connector(addr, timeout=3.0):
            if addr[0] == "10.0.0.2":
                raise RuntimeError("unexpected boom")
            return nullcontext()

        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            probe = t / "probe.json"
            write_probe(probe, 5)
            # 1 miner'a bozuk endpoint ver
            data = json.loads(probe.read_text(encoding="utf-8"))
            data["results"][2]["endpoint"] = "not-an-endpoint"
            probe.write_text(json.dumps(data), encoding="utf-8")

            cfg = lb.ScanConfig(
                max_miners=5, workers=2, attempts=2, attempt_delay=0.0, max_rps=100.0,
                probe_file=probe, output_file=t / "out.json", history_file=t / "h.jsonl", quiet=True,
            )
            res = lb.run_benchmark(cfg, connector=flaky_connector)
            self.assertEqual(res["completed_count"], 5)
            self.assertEqual(res["reachable_miners"], 3)
            self.assertEqual(res["unreachable_miners"], 2)
            self.assertIn("unexpected_error", res["error_breakdown"])
            self.assertIn("invalid_endpoint", res["error_breakdown"])

    def test_07_deduplicates_candidates_within_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "probe.json"
            write_probe(probe, 4, include_unreachable=2, duplicate_first=True)
            selected, stats = lb.load_candidates(probe, max_miners=20, include_unreachable=False)
            self.assertEqual(len(selected), 4)
            self.assertEqual(stats["batch_duplicates"], 1)
            self.assertEqual(stats["filtered_out"], 2)
            # İlk eklenen en düşük gecikmeli open kayıt korunmalı
            self.assertEqual(selected[0]["tcp"]["latency_ms"], 10.0)

    def test_08_prevents_duplicate_history_by_scan_id_and_exact_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            hist = Path(tmp) / "history.jsonl"
            records = [
                {
                    "scan_id": "scan-abc",
                    "measured_at": "2026-12-21T15:00:00+00:00",
                    "netuid": 5,
                    "uid": 1,
                    "endpoint": "10.0.0.1:8091",
                    "incentive": 0.01,
                    "success": 5,
                    "attempts": 5,
                    "median_ms": 40.0,
                    "min_ms": 38.0,
                    "max_ms": 44.0,
                }
            ]
            first = lb.append_history_deduped(hist, records)
            second = lb.append_history_deduped(hist, records)
            # Farklı scan_id ama birebir aynı içerik -> yine atlanmalı
            same_content = [dict(records[0], scan_id="scan-other")]
            third = lb.append_history_deduped(hist, same_content)

            self.assertEqual(first["appended"], 1)
            self.assertEqual(second["appended"], 0)
            self.assertEqual(second["duplicates_skipped"], 1)
            self.assertEqual(third["appended"], 0)
            self.assertEqual(third["duplicates_skipped"], 1)
            self.assertEqual(len(hist.read_text(encoding="utf-8").splitlines()), 1)

    def test_09_skips_corrupt_existing_history_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            hist = Path(tmp) / "history.jsonl"
            hist.write_text("{broken json\n\n", encoding="utf-8")
            res = lb.append_history_deduped(hist, [{
                "scan_id": "s1",
                "measured_at": "2026-12-21T15:00:00+00:00",
                "netuid": 5,
                "uid": 1,
                "endpoint": "10.0.0.1:8091",
                "success": 5,
                "attempts": 5,
                "median_ms": 35.0,
                "min_ms": 30.0,
                "max_ms": 40.0,
            }])
            self.assertEqual(res["corrupt_existing_lines"], 1)
            self.assertEqual(res["appended"], 1)

    def test_10_progress_callback_and_format(self):
        events = []
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            probe = t / "probe.json"
            write_probe(probe, 5)
            cfg = lb.ScanConfig(
                max_miners=5, workers=2, attempts=2, attempt_delay=0.0, max_rps=100.0,
                probe_file=probe, output_file=t / "out.json", history_file=t / "h.jsonl", quiet=True,
            )
            lb.run_benchmark(cfg, connector=fast_ok_connector, progress_callback=events.append)

        self.assertEqual(len(events), 5)
        self.assertEqual([e["completed"] for e in events], [1, 2, 3, 4, 5])
        self.assertEqual(events[-1]["percent"], 100.0)
        line = lb.format_progress_line(5, 10, events[-1]["result"], 2.5, 0)
        self.assertIn("5/ 10", line)
        self.assertIn("50.0%", line)
        self.assertIn("kalan≈", line)

    def test_11_rate_limiter_spaces_calls(self):
        limiter = lb.RateLimiter(max_per_sec=20.0)  # min interval 50 ms
        timestamps = []
        lock = threading.Lock()

        def worker():
            if limiter.wait():
                with lock:
                    timestamps.append(time.monotonic())

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()

        self.assertEqual(len(timestamps), 4)
        span = max(timestamps) - min(timestamps)
        # 4 çağrı @ 20 rps => en az ~0.15s yayılmalı (küçük toleransla 0.12s)
        self.assertGreaterEqual(span, 0.12)

    def test_12_real_loopback_tcp_socket_scan(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        port = srv.getsockname()[1]
        srv.listen(16)
        stop = threading.Event()

        def accept_loop():
            srv.settimeout(0.1)
            while not stop.is_set():
                try:
                    conn, _ = srv.accept()
                    conn.close()
                except socket.timeout:
                    continue
                except OSError:
                    break

        th = threading.Thread(target=accept_loop, daemon=True)
        th.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                t = Path(tmp)
                probe = t / "probe.json"
                probe.write_text(json.dumps({
                    "results": [{
                        "netuid": 5,
                        "uid": 1,
                        "endpoint": f"127.0.0.1:{port}",
                        "incentive": 0.01,
                        "tcp": {"status": "open", "latency_ms": 1.0},
                    }]
                }), encoding="utf-8")
                cfg = lb.ScanConfig(
                    max_miners=1, workers=1, attempts=3, timeout=1.0,
                    attempt_delay=0.0, max_rps=50.0,
                    probe_file=probe, output_file=t / "out.json", history_file=t / "h.jsonl", quiet=True,
                )
                res = lb.run_benchmark(cfg)
                self.assertEqual(res["reachable_miners"], 1)
                self.assertEqual(res["results"][0]["success"], 3)
                self.assertIsNotNone(res["results"][0]["median_ms"])
                self.assertIsNotNone(res["results"][0]["mean_ms"])
        finally:
            stop.set()
            srv.close()
            th.join(timeout=2)

    def test_13_dry_run_on_real_probe_file_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "should_not_exist.json"
            hist = Path(tmp) / "should_not_exist.jsonl"
            probe_data = json.loads(
                (ROOT / "data" / "miner_probe.json").read_text(encoding="utf-8")
            )
            expected_selected = sum(
                1 for row in probe_data["results"]
                if row.get("tcp", {}).get("status") == "open"
            )
            cfg = lb.ScanConfig(
                max_miners=150,
                workers=8,
                probe_file=ROOT / "data" / "miner_probe.json",
                output_file=out,
                history_file=hist,
                dry_run=True,
                quiet=True,
            )
            summary = lb.run_benchmark(cfg)
            self.assertTrue(summary["dry_run"])
            self.assertEqual(summary["selected_count"], expected_selected)
            self.assertFalse(out.exists())
            self.assertFalse(hist.exists())

    def test_14_output_schema_compatible_with_miner_health(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            probe = t / "probe.json"
            out = t / "out.json"
            hist = t / "h.jsonl"
            write_probe(probe, 2)

            for i in range(3):
                cfg = lb.ScanConfig(
                    max_miners=2, workers=2, attempts=4, attempt_delay=0.0, max_rps=100.0,
                    probe_file=probe, output_file=out, history_file=hist, quiet=True,
                    scan_id=f"run-{i}",
                )
                lb.run_benchmark(
                    cfg,
                    connector=fast_ok_connector,
                    scan_time=f"2026-12-21T1{i}:00:00+00:00",
                )

            snapshot = {
                "generated_at": "2026-12-21T13:00:00+00:00",
                "miners": [{"netuid": 5, "uid": 1}, {"netuid": 6, "uid": 2}],
            }
            report = mh.build_health_report(snapshot, hist)
            self.assertEqual(report["summary"]["scored_miners"], 2)
            self.assertEqual(report["results"][0]["latency"]["mean_source"], "run_mean_ms")


    def test_15_malformed_probe_shape_is_rejected_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "probe.json"
            probe.write_text(json.dumps({"results": "not-a-list"}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "results"):
                lb.load_candidates(probe, max_miners=10)

    def test_16_invalid_miner_ids_are_skipped_without_crashing(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "probe.json"
            probe.write_text(json.dumps({"results": [
                {"netuid": "bad", "uid": 1, "endpoint": "127.0.0.1:9", "tcp": {"status": "open"}},
                {"netuid": 1, "uid": True, "endpoint": "127.0.0.1:9", "tcp": {"status": "open"}},
                {"netuid": "2", "uid": "3", "endpoint": "127.0.0.1:9", "tcp": {"status": "open", "latency_ms": 2.0}},
            ]}), encoding="utf-8")
            selected, stats = lb.load_candidates(probe, max_miners=10)
            self.assertEqual(len(selected), 1)
            self.assertEqual(stats["invalid_records"], 2)
            self.assertEqual(selected[0]["netuid"], "2")

    def test_17_pre_cancelled_miner_does_not_count_unstarted_attempts(self):
        stop = threading.Event()
        stop.set()
        result = lb.benchmark_single_miner(
            {"netuid": 1, "uid": 2, "endpoint": "127.0.0.1:9"},
            scan_time="2026-12-21T15:00:00+00:00",
            scan_id="cancelled",
            attempts=5,
            attempt_delay=0.0,
            stop_event=stop,
            connector=fast_ok_connector,
        )
        self.assertEqual(result["attempts"], 0)
        self.assertEqual(result["success"], 0)
        self.assertEqual(result["errors"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
