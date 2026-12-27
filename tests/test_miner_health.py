import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import HTTPException

import api
import miner_health as mh


def make_rec(
    measured_at,
    median_ms=40.0,
    min_ms=None,
    max_ms=None,
    success=5,
    attempts=5,
    netuid=5,
    uid=1,
    endpoint="1.2.3.4:8091",
    mean_ms=None,
):
    rec = {
        "measured_at": measured_at,
        "netuid": netuid,
        "uid": uid,
        "endpoint": endpoint,
        "success": success,
        "attempts": attempts,
        "median_ms": median_ms,
        "min_ms": median_ms if min_ms is None else min_ms,
        "max_ms": median_ms if max_ms is None else max_ms,
    }
    if mean_ms is not None:
        rec["mean_ms"] = mean_ms
    return rec


class TestMinerHealthAnalysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # API route tests use the immutable V2 fixture. Production api.py keeps
        # pointing at the current live150 snapshot/history; isolate test inputs.
        cls._original_data_file = api.DATA_FILE
        cls._original_history_file = api.HISTORY_FILE
        api.DATA_FILE = ROOT / "data" / "radar_snapshot.json"
        api.HISTORY_FILE = ROOT / "data" / "latency_history.jsonl"

    @classmethod
    def tearDownClass(cls):
        api.DATA_FILE = cls._original_data_file
        api.HISTORY_FILE = cls._original_history_file
        super().tearDownClass()

    def test_nonfinite_integer_fields_are_rejected_safely(self):
        for value in (float("inf"), float("-inf"), float("nan")):
            with self.subTest(value=value):
                record = make_rec("2026-12-21T10:00:00+00:00")
                record["netuid"] = value
                self.assertIsNone(mh.normalize_record(record))
        self.assertIsNone(mh._to_nonneg_int(float("inf")))

    def test_huge_integer_latency_is_rejected_without_crashing(self):
        record = make_rec("2026-12-21T10:00:00+00:00")
        record["median_ms"] = 10 ** 10000
        self.assertIsNone(mh.normalize_record(record)["median_ms"])
        self.assertIsNone(mh._to_finite_float(10 ** 10000))

    def test_insufficient_data_cases(self):
        miner = {"netuid": 5, "uid": 10, "endpoint": "1.1.1.1:8000", "tcp": {"status": "open"}}

        # 0 kayıt
        r0 = mh.analyze_miner_health(miner, [])
        self.assertFalse(r0["has_sufficient_data"])
        self.assertEqual(r0["health_status"], "insufficient_data")
        self.assertEqual(r0["health_label"], "Yetersiz Veri")
        self.assertIsNone(r0["reliability_score"])
        self.assertIn("0/3", r0["insufficient_reason"])

        # 1 kayıt / 5 deneme (gerçek V2 veri durumu)
        r1 = mh.analyze_miner_health(miner, [make_rec("2026-12-21T10:00:00+00:00", 42.0, 30.0, 60.0)])
        self.assertFalse(r1["has_sufficient_data"])
        self.assertEqual(r1["health_label"], "Yetersiz Veri")
        self.assertIsNone(r1["reliability_score"])
        self.assertEqual(r1["connection"]["success_rate_pct"], 100.0)
        self.assertEqual(r1["latency"]["min_ms"], 30.0)
        self.assertEqual(r1["latency"]["max_ms"], 60.0)
        self.assertEqual(r1["latency"]["median_ms"], 42.0)

        # 2 kayıt / 10 deneme (< 3 kayıt)
        r2 = mh.analyze_miner_health(
            miner,
            [
                make_rec("2026-12-21T10:00:00+00:00", 40.0),
                make_rec("2026-12-21T11:00:00+00:00", 41.0),
            ],
        )
        self.assertFalse(r2["has_sufficient_data"])
        self.assertIsNone(r2["reliability_score"])

        # 3 kayıt ama toplam 9 deneme (< 10 deneme)
        r3 = mh.analyze_miner_health(
            miner,
            [
                make_rec("2026-12-21T10:00:00+00:00", 40.0, success=3, attempts=3),
                make_rec("2026-12-21T11:00:00+00:00", 41.0, success=3, attempts=3),
                make_rec("2026-12-21T12:00:00+00:00", 39.0, success=3, attempts=3),
            ],
        )
        self.assertFalse(r3["has_sufficient_data"])
        self.assertIsNone(r3["reliability_score"])
        self.assertIn("9/10", r3["insufficient_reason"])

    def test_exact_score_formula_and_breakdown(self):
        # 4 sabit ölçüm: 50 ms median, 100% başarı, CV = 0, anomali yok
        # Beklenen:
        #   success   = 45 * 1.0 = 45.00
        #   stability = 25 * (1 - 0/0.75) = 25.00
        #   latency   = 15 * (1 - 50/500) = 13.50
        #   recency   = 15 - 0 - 0 = 15.00
        #   total     = 98.50
        history = [
            make_rec(f"2026-12-21T1{i}:00:00+00:00", median_ms=50.0, min_ms=45.0, max_ms=55.0)
            for i in range(4)
        ]
        res = mh.analyze_miner_health({"netuid": 5, "uid": 1}, history)
        self.assertTrue(res["has_sufficient_data"])
        self.assertEqual(res["health_status"], "healthy")
        self.assertEqual(res["health_label"], "Sağlıklı")
        self.assertAlmostEqual(res["reliability_score"], 98.5, places=2)
        self.assertFalse(res["flags"]["anomaly_detected"])
        self.assertEqual(res["latency"]["avg_ms"], 50.0)
        self.assertEqual(res["latency"]["min_ms"], 45.0)
        self.assertEqual(res["latency"]["max_ms"], 55.0)
        self.assertEqual(res["latency"]["median_ms"], 50.0)
        self.assertEqual(res["latency"]["mean_source"], "run_median_ms")

        comps = res["score_breakdown"]["components"]
        self.assertEqual(len(comps), 4)
        self.assertAlmostEqual(sum(c["points"] for c in comps), res["reliability_score"], places=2)
        for c in comps:
            self.assertIn("=", c["calculation"])
        self.assertIn("AI yanıt süresi", res["warning"])

    def test_uses_run_mean_ms_when_present_on_all_records(self):
        history = [
            make_rec("2026-12-21T10:00:00+00:00", median_ms=40.0, mean_ms=42.0),
            make_rec("2026-12-21T11:00:00+00:00", median_ms=40.0, mean_ms=48.0),
            make_rec("2026-12-21T12:00:00+00:00", median_ms=40.0, mean_ms=45.0),
        ]
        res = mh.analyze_miner_health({"netuid": 5, "uid": 2}, history)
        self.assertEqual(res["latency"]["mean_source"], "run_mean_ms")
        self.assertEqual(res["latency"]["avg_ms"], 45.0)
        self.assertEqual(res["latency"]["median_ms"], 40.0)
        self.assertAlmostEqual(res["latency"]["std_ms"], 2.45, places=2)
        self.assertAlmostEqual(res["latency"]["cv"], 0.0544, places=4)

    def test_connection_drop_and_full_outage_detection(self):
        # Kısmi kopma (son pencerede başarı oranı 6/10 = %60)
        partial = [
            make_rec("2026-12-21T10:00:00+00:00", 40.0, success=5, attempts=5),
            make_rec("2026-12-21T11:00:00+00:00", 42.0, success=5, attempts=5),
            make_rec("2026-12-21T12:00:00+00:00", 43.0, success=3, attempts=5),
            make_rec("2026-12-21T13:00:00+00:00", 44.0, success=3, attempts=5),
        ]
        rp = mh.analyze_miner_health({"netuid": 5, "uid": 3}, partial)
        self.assertTrue(rp["flags"]["connection_drop_detected"])
        self.assertFalse(rp["flags"]["full_outage_detected"])
        self.assertEqual(rp["connection"]["success_rate_pct"], 80.0)
        self.assertGreater(rp["score_breakdown"]["penalties"]["drop_penalty"], 0)
        self.assertTrue(any(a["code"] == "connection_drop" for a in rp["anomalies"]))

        # Tam kopma (0/5)
        outage = [
            make_rec("2026-12-21T10:00:00+00:00", 35.0, success=5, attempts=5),
            make_rec("2026-12-21T11:00:00+00:00", 35.0, success=5, attempts=5),
            make_rec("2026-12-21T12:00:00+00:00", None, success=0, attempts=5),
        ]
        ro = mh.analyze_miner_health({"netuid": 5, "uid": 4}, outage)
        self.assertTrue(ro["flags"]["full_outage_detected"])
        self.assertTrue(ro["flags"]["connection_drop_detected"])
        self.assertEqual(ro["health_status"], "degraded")
        self.assertEqual(ro["health_label"], "Riskli")
        self.assertEqual(ro["score_breakdown"]["penalties"]["drop_penalty"], 15.0)
        self.assertTrue(any(a["code"] == "recent_outage" and a["severity"] == "critical" for a in ro["anomalies"]))

    def test_all_failed_miner_is_scored_degraded_not_insufficient(self):
        history = [
            make_rec("2026-12-21T10:00:00+00:00", None, success=0, attempts=5),
            make_rec("2026-12-21T11:00:00+00:00", None, success=0, attempts=5),
            make_rec("2026-12-21T12:00:00+00:00", None, success=0, attempts=5),
        ]
        res = mh.analyze_miner_health({"netuid": 5, "uid": 9}, history)
        self.assertTrue(res["has_sufficient_data"])
        self.assertEqual(res["health_status"], "degraded")
        self.assertEqual(res["reliability_score"], 0.0)
        self.assertEqual(res["connection"]["success_rate_pct"], 0.0)
        self.assertIsNone(res["latency"]["median_ms"])

    def test_latency_spike_and_no_false_positive_on_tiny_latency(self):
        spike_hist = [
            make_rec("2026-12-21T10:00:00+00:00", 40.0),
            make_rec("2026-12-21T11:00:00+00:00", 42.0),
            make_rec("2026-12-21T12:00:00+00:00", 39.0),
            make_rec("2026-12-21T13:00:00+00:00", 85.0),
            make_rec("2026-12-21T14:00:00+00:00", 95.0),
        ]
        rs = mh.analyze_miner_health({"netuid": 5, "uid": 5}, spike_hist)
        self.assertTrue(rs["flags"]["latency_spike_detected"])
        self.assertGreater(rs["score_breakdown"]["penalties"]["spike_penalty"], 0)
        self.assertTrue(any(a["code"] == "latency_spike" for a in rs["anomalies"]))

        # Küçük gecikme değişimi (5 ms -> 8 ms = +%60 ama sadece +3 ms): alarm olmamalı
        tiny_hist = [
            make_rec("2026-12-21T10:00:00+00:00", 5.0),
            make_rec("2026-12-21T11:00:00+00:00", 5.0),
            make_rec("2026-12-21T12:00:00+00:00", 8.0),
        ]
        rt = mh.analyze_miner_health({"netuid": 5, "uid": 6}, tiny_hist)
        self.assertFalse(rt["flags"]["latency_spike_detected"])
        self.assertEqual(rt["score_breakdown"]["penalties"]["spike_penalty"], 0.0)

    def test_ranking_prefers_reliable_over_faster_unstable(self):
        steady_slower = mh.analyze_miner_health(
            {"netuid": 5, "uid": 100},
            [make_rec(f"2026-12-21T1{i}:00:00+00:00", 55.0) for i in range(4)],
        )
        fast_unstable = mh.analyze_miner_health(
            {"netuid": 5, "uid": 101},
            [
                make_rec("2026-12-21T10:00:00+00:00", 20.0, success=5, attempts=5),
                make_rec("2026-12-21T11:00:00+00:00", 25.0, success=3, attempts=5),
                make_rec("2026-12-21T12:00:00+00:00", 90.0, success=2, attempts=5),
                make_rec("2026-12-21T13:00:00+00:00", 120.0, success=1, attempts=5),
            ],
        )
        insufficient = mh.analyze_miner_health(
            {"netuid": 5, "uid": 102},
            [make_rec("2026-12-21T10:00:00+00:00", 10.0)],
        )

        ranked = mh.sort_health_reports([insufficient, fast_unstable, steady_slower])
        self.assertEqual([r["uid"] for r in ranked], [100, 101, 102])
        self.assertEqual([r["rank"] for r in ranked], [1, 2, None])

    def test_timestamp_parser_rejects_utc_conversion_overflow(self):
        self.assertIsNone(mh._parse_timestamp("0001-01-01T00:00:00+23:59"))
        self.assertIsNone(mh._parse_timestamp("9999-12-31T23:59:59-23:59"))

    def test_endpoint_change_and_deduplication_and_corrupt_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            hfile = Path(tmp) / "history.jsonl"
            lines = [
                json.dumps(make_rec("2026-12-21T10:00:00+00:00", 40.0, endpoint="1.1.1.1:8000")),
                json.dumps(make_rec("2026-12-21T10:00:00+00:00", 40.0, endpoint="1.1.1.1:8000")),  # duplicate
                "{broken json",
                json.dumps({"netuid": 5, "uid": 1, "attempts": 5, "success": 99}),  # invalid success > attempts
                json.dumps(make_rec("2026-12-21T11:00:00+00:00", 42.0, endpoint="2.2.2.2:8000")),
                json.dumps(make_rec("2026-12-21T12:00:00+00:00", 41.0, endpoint="2.2.2.2:8000")),
            ]
            hfile.write_text("\n".join(lines) + "\n", encoding="utf-8")

            snapshot = {
                "generated_at": "2026-12-21T12:05:00+00:00",
                "miners": [{"netuid": 5, "uid": 1, "endpoint": "2.2.2.2:8000", "benchmark": {"attempts": 5, "success": 5, "median_ms": 41.0}}],
            }
            report = mh.build_health_report(snapshot, hfile)
            self.assertEqual(report["data_source"]["history_records_skipped"], 1)
            self.assertEqual(report["data_source"]["history_records_deduplicated"], 1)
            item = report["results"][0]
            self.assertEqual(item["record_count"], 3)  # snapshot benchmark NOT double-counted
            self.assertTrue(item["endpoint_changed"])
            self.assertEqual(item["endpoint"], "2.2.2.2:8000")

    def test_history_loader_tags_parsed_rows_without_changing_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            hfile = Path(tmp) / "history.jsonl"
            original = make_rec("2026-12-21T10:00:00+00:00", 40.0)
            hfile.write_text(json.dumps(original) + "\n", encoding="utf-8")
            grouped, stats = mh.load_history_by_miner(hfile)
            self.assertEqual(stats, {"loaded": 1, "skipped": 0})
            loaded = grouped[(5, 1)][0]
            self.assertEqual(loaded["_source"], "history")
            self.assertEqual(
                {key: value for key, value in loaded.items() if key != "_source"},
                original,
            )

    def test_snapshot_benchmark_fallback_when_history_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "nope.jsonl"
            snapshot = {
                "generated_at": "2026-12-21T12:05:00+00:00",
                "miners": [{
                    "netuid": 18,
                    "uid": 223,
                    "endpoint": "65.109.90.172:8091",
                    "benchmark": {"attempts": 5, "success": 5, "median_ms": 44.33, "min_ms": 34.53, "max_ms": 60.66},
                }],
            }
            report = mh.build_health_report(snapshot, missing)
            self.assertFalse(report["data_source"]["history_file_exists"])
            self.assertEqual(report["results"][0]["record_count"], 1)
            self.assertEqual(report["results"][0]["health_label"], "Yetersiz Veri")

    def test_real_v2_dataset_read_only(self):
        data = json.loads((ROOT / "data" / "radar_snapshot.json").read_text(encoding="utf-8"))
        report = mh.build_health_report(data, ROOT / "data" / "latency_history.jsonl")
        self.assertEqual(report["summary"]["total_miners"], 150)
        self.assertEqual(report["summary"]["with_any_benchmark_data"], 20)
        self.assertEqual(report["summary"]["scored_miners"], 0)
        self.assertEqual(report["summary"]["insufficient_data"], 150)
        self.assertEqual(report["data_source"]["history_records_loaded"], 20)
        self.assertEqual(report["data_source"]["history_records_skipped"], 0)

    def test_api_routes_existing_and_new(self):
        # Mevcut endpointler bozulmamış olmalı
        self.assertEqual(api.health()["status"], "healthy")
        self.assertEqual(api.summary()["statistics"]["subnets"], 142)
        self.assertEqual(api.list_subnets(search="", limit=50)["count"], 142)
        self.assertEqual(api.list_miners(netuid=None, limit=50)["count"], 150)
        self.assertEqual(len(api.top_miners(limit=10)["results"]), 10)
        self.assertEqual(api.miner_detail(18, 223)["uid"], 223)
        self.assertEqual(api.miner_history(18, 223, limit=100)["count"], 1)

        # Yeni endpointler
        res = api.miners_health(netuid=None, status=None, only_scored=False, only_anomalies=False, limit=150)
        self.assertEqual(res["count"], 150)
        self.assertEqual(len(res["results"]), 150)
        self.assertIn("warning", res)
        self.assertIn("methodology", res)

        filtered = api.miners_health(netuid=18, status="insufficient_data", only_scored=False, only_anomalies=False, limit=50)
        self.assertGreater(filtered["count"], 0)
        self.assertTrue(all(x["netuid"] == 18 for x in filtered["results"]))

        with self.assertRaises(HTTPException) as ctx:
            api.miners_health(netuid=None, status="invalid_status", only_scored=False, only_anomalies=False, limit=50)
        self.assertEqual(ctx.exception.status_code, 400)

        single = api.miner_health_detail(18, 223)
        self.assertEqual(single["netuid"], 18)
        self.assertEqual(single["uid"], 223)
        self.assertEqual(single["health_label"], "Yetersiz Veri")
        self.assertIn("score_breakdown", single)

        with self.assertRaises(HTTPException) as ctx404:
            api.miner_health_detail(999, 999)
        self.assertEqual(ctx404.exception.status_code, 404)

    def test_api_health_filter_with_synthetic_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            hfile = Path(tmp) / "history.jsonl"
            records = (
                [make_rec(f"2026-12-21T1{i}:00:00+00:00", 40.0, netuid=5, uid=1) for i in range(4)]
                + [
                    make_rec("2026-12-21T10:00:00+00:00", 40.0, netuid=5, uid=2, success=5, attempts=5),
                    make_rec("2026-12-21T11:00:00+00:00", 40.0, netuid=5, uid=2, success=5, attempts=5),
                    make_rec("2026-12-21T12:00:00+00:00", 95.0, netuid=5, uid=2, success=0, attempts=5),
                ]
            )
            hfile.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

            with mock.patch.object(api, "HISTORY_FILE", hfile):
                scored = api.miners_health(netuid=5, status=None, only_scored=True, only_anomalies=False, limit=50)
                self.assertEqual(scored["count"], 2)
                self.assertEqual(scored["results"][0]["uid"], 1)
                self.assertEqual(scored["results"][1]["uid"], 2)

                anomalies = api.miners_health(netuid=5, status=None, only_scored=False, only_anomalies=True, limit=50)
                self.assertEqual(anomalies["count"], 1)
                self.assertEqual(anomalies["results"][0]["uid"], 2)

                degraded = api.miners_health(netuid=5, status="degraded", only_scored=False, only_anomalies=False, limit=50)
                self.assertEqual(degraded["count"], 1)
                self.assertEqual(degraded["results"][0]["uid"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
