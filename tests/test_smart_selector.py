import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import HTTPException

import api
import smart_selector as ss

FIXED_NOW = datetime(2026, 12, 21, 15, 0, 0, tzinfo=timezone.utc)


def rec(
    measured_at,
    netuid=5,
    uid=1,
    median_ms=40.0,
    success=5,
    attempts=5,
    endpoint="1.2.3.4:8091",
):
    return {
        "measured_at": measured_at,
        "netuid": netuid,
        "uid": uid,
        "endpoint": endpoint,
        "median_ms": median_ms,
        "min_ms": None if median_ms is None else max(1.0, median_ms - 3.0),
        "max_ms": None if median_ms is None else median_ms + 3.0,
        "success": success,
        "attempts": attempts,
    }


def write_history(path: Path, rows: list[dict]):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


class TestSmartSelector(unittest.TestCase):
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

    def test_exact_score_formula_and_protocol_honesty(self):
        # 4 sabit kayıt, 50 ms, %100 başarı, CV=0, güncel (1 saat önce), subnet max incentive = miner incentive
        # Health score = 45 + 25 + 13.5 + 15 = 98.50
        # Smart score:
        #   health    = 45 * 0.985 = 44.325
        #   tcp       = 20 * 1.0   = 20.00
        #   stability = 15 * 1.0   = 15.00
        #   economic  = 10 * 1.0   = 10.00
        #   freshness = 10 - 0     = 10.00
        #   total     = 99.33 (round(99.325, 2) -> 99.33)
        snapshot = {
            "generated_at": "2026-12-21T14:30:00+00:00",
            "subnets": [{"netuid": 5, "name": "TestSN", "state": "started"}],
            "miners": [{
                "netuid": 5,
                "uid": 1,
                "endpoint": "1.2.3.4:8091",
                "incentive": 0.01,
                "protocol_tested": False,
                "ai_quality_tested": False,
                "endpoint_verified": False,
            }],
        }
        history = [
            rec(f"2026-12-21T1{i}:00:00+00:00", netuid=5, uid=1, median_ms=50.0)
            for i in range(1, 5)
        ]
        with tempfile.TemporaryDirectory() as tmp:
            hfile = Path(tmp) / "h.jsonl"
            write_history(hfile, history)
            report = ss.build_smart_selection(snapshot, hfile, now=FIXED_NOW)

        self.assertEqual(report["count"], 1)
        cand = report["top_recommendations"][0]
        self.assertEqual(cand["tier"], "strong")
        self.assertEqual(cand["tier_label"], "Güçlü TCP Adayı")
        self.assertAlmostEqual(cand["smart_score"], round(45 * 0.985 + 20 + 15 + 10 + 10, 2), places=2)
        self.assertFalse(cand["protocol_tested"])
        self.assertEqual(cand["protocol_status"], "TEST EDİLMEDİ")
        self.assertFalse(cand["ai_quality_tested"])
        self.assertEqual(cand["ai_quality_status"], "TEST EDİLMEDİ")
        self.assertFalse(cand["freshness"]["is_stale"])
        self.assertEqual(len(cand["score_breakdown"]["components"]), 5)
        self.assertTrue(any("Protokol testi yapılmadı" in w for w in cand["selection_reasons"]["warnings"]))
        self.assertTrue(any("AI kalite testi yapılmadı" in w for w in cand["selection_reasons"]["warnings"]))

    def test_top_10_limit_and_excludes_insufficient_data(self):
        miners = []
        history = []
        # 12 uygun miner
        for uid in range(1, 13):
            miners.append({
                "netuid": 5 if uid <= 6 else 18,
                "uid": uid,
                "endpoint": f"10.0.0.{uid}:8091",
                "incentive": 0.001 * uid,
                "protocol_tested": False,
                "ai_quality_tested": False,
            })
            for h in range(1, 5):
                history.append(
                    rec(
                        f"2026-12-21T1{h}:00:00+00:00",
                        netuid=5 if uid <= 6 else 18,
                        uid=uid,
                        median_ms=30.0 + uid * 2,
                        endpoint=f"10.0.0.{uid}:8091",
                    )
                )
        # 3 yetersiz verili miner (sadece 1 kayıt)
        for uid in (90, 91, 92):
            miners.append({"netuid": 5, "uid": uid, "endpoint": f"10.0.1.{uid}:8091", "incentive": 0.99})
            history.append(rec("2026-12-21T14:00:00+00:00", netuid=5, uid=uid, median_ms=5.0))

        snapshot = {
            "generated_at": "2026-12-21T14:30:00+00:00",
            "subnets": [{"netuid": 5, "state": "started"}, {"netuid": 18, "state": "started"}],
            "miners": miners,
        }
        with tempfile.TemporaryDirectory() as tmp:
            hfile = Path(tmp) / "h.jsonl"
            write_history(hfile, history)
            report = ss.build_smart_selection(snapshot, hfile, limit=10, include_excluded=True, now=FIXED_NOW)

        self.assertEqual(report["summary"]["eligible_candidates"], 12)
        self.assertEqual(report["summary"]["excluded_insufficient_data"], 3)
        self.assertEqual(len(report["top_recommendations"]), 10)
        self.assertTrue(all(x["uid"] not in (90, 91, 92) for x in report["top_recommendations"]))
        self.assertEqual(len(report["excluded_miners"]), 3)
        self.assertTrue(all(e["exclusion_code"] == "insufficient_data" for e in report["excluded_miners"]))

    def test_penalizes_endpoint_change_latency_spike_and_drops(self):
        snapshot = {
            "generated_at": "2026-12-21T14:30:00+00:00",
            "subnets": [{"netuid": 5, "state": "started"}],
            "miners": [
                {"netuid": 5, "uid": 1, "endpoint": "1.1.1.1:8091", "incentive": 0.01},
                {"netuid": 5, "uid": 2, "endpoint": "9.9.9.9:8091", "incentive": 0.01},
                {"netuid": 5, "uid": 3, "endpoint": "3.3.3.3:8091", "incentive": 0.01},
            ],
        }
        history = [
            # UID 1: istikrarlı
            rec("2026-12-21T11:00:00+00:00", 5, 1, 50.0, 5, 5, "1.1.1.1:8091"),
            rec("2026-12-21T12:00:00+00:00", 5, 1, 50.0, 5, 5, "1.1.1.1:8091"),
            rec("2026-12-21T13:00:00+00:00", 5, 1, 50.0, 5, 5, "1.1.1.1:8091"),
            rec("2026-12-21T14:00:00+00:00", 5, 1, 50.0, 5, 5, "1.1.1.1:8091"),
            # UID 2: hızlı başlıyor ama endpoint değişimi + gecikme artışı + kopma
            rec("2026-12-21T11:00:00+00:00", 5, 2, 20.0, 5, 5, "2.2.2.2:8091"),
            rec("2026-12-21T12:00:00+00:00", 5, 2, 22.0, 5, 5, "2.2.2.2:8091"),
            rec("2026-12-21T13:00:00+00:00", 5, 2, 95.0, 3, 5, "9.9.9.9:8091"),
            rec("2026-12-21T14:00:00+00:00", 5, 2, 110.0, 3, 5, "9.9.9.9:8091"),
            # UID 3: tam kopma
            rec("2026-12-21T11:00:00+00:00", 5, 3, 25.0, 5, 5, "3.3.3.3:8091"),
            rec("2026-12-21T12:00:00+00:00", 5, 3, 25.0, 5, 5, "3.3.3.3:8091"),
            rec("2026-12-21T13:00:00+00:00", 5, 3, None, 0, 5, "3.3.3.3:8091"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            hfile = Path(tmp) / "h.jsonl"
            write_history(hfile, history)
            report = ss.build_smart_selection(snapshot, hfile, limit=10, now=FIXED_NOW)
            filtered = ss.build_smart_selection(snapshot, hfile, exclude_anomalies=True, now=FIXED_NOW)

        order = [c["uid"] for c in report["top_recommendations"]]
        self.assertEqual(order, [1, 2, 3])

        uid2 = report["top_recommendations"][1]
        self.assertTrue(uid2["endpoint_changed"])
        self.assertTrue(uid2["flags"]["latency_spike_detected"])
        self.assertTrue(uid2["flags"]["connection_drop_detected"])
        self.assertEqual(uid2["score_breakdown"]["penalties"]["endpoint_change_penalty"], 2.0)
        self.assertEqual(uid2["score_breakdown"]["penalties"]["latency_spike_penalty"], 3.0)
        self.assertEqual(uid2["score_breakdown"]["penalties"]["connection_drop_penalty"], 2.5)

        uid3 = report["top_recommendations"][2]
        self.assertTrue(uid3["flags"]["full_outage_detected"])
        self.assertEqual(uid3["tier"], "caution")
        self.assertEqual(uid3["score_breakdown"]["penalties"]["connection_drop_penalty"], 5.0)

        # exclude_anomalies=True sadece temiz UID 1'i bırakmalı
        self.assertEqual([c["uid"] for c in filtered["top_recommendations"]], [1])
        self.assertEqual(filtered["summary"]["excluded_anomalies"], 2)

    def test_stale_data_detection_flags_and_penalizes(self):
        snapshot = {
            "generated_at": "2026-12-18T00:00:00+00:00",  # > 72 saat önce
            "subnets": [{"netuid": 5, "state": "started"}],
            "miners": [{"netuid": 5, "uid": 1, "endpoint": "1.1.1.1:8091", "incentive": 0.01}],
        }
        history = [
            rec("2026-12-17T10:00:00+00:00", 5, 1, 40.0),
            rec("2026-12-17T11:00:00+00:00", 5, 1, 40.0),
            rec("2026-12-17T12:00:00+00:00", 5, 1, 40.0),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            hfile = Path(tmp) / "h.jsonl"
            write_history(hfile, history)
            report = ss.build_smart_selection(snapshot, hfile, max_age_hours=24.0, now=FIXED_NOW)

        self.assertTrue(report["data_freshness"]["any_stale"])
        self.assertEqual(report["data_freshness"]["snapshot"]["status"], "critical_stale")
        self.assertEqual(report["data_freshness"]["history"]["status"], "critical_stale")
        cand = report["top_recommendations"][0]
        self.assertTrue(cand["freshness"]["is_stale"])
        self.assertEqual(cand["score_breakdown"]["penalties"]["freshness_penalty"], 5.0)
        self.assertNotEqual(cand["tier"], "strong")  # çok eski veri strong olmamalı

    def test_sort_by_modes_and_invalid_sort(self):
        snapshot = {
            "generated_at": "2026-12-21T14:30:00+00:00",
            "subnets": [{"netuid": 5}, {"netuid": 18}],
            "miners": [
                {"netuid": 18, "uid": 1, "incentive": 0.1},
                {"netuid": 5, "uid": 2, "incentive": 0.002},
            ],
        }
        history = [
            *[rec(f"2026-12-21T1{i}:00:00+00:00", 18, 1, 70.0) for i in range(1, 5)],
            *[rec(f"2026-12-21T1{i}:00:00+00:00", 5, 2, 30.0) for i in range(1, 5)],
        ]
        with tempfile.TemporaryDirectory() as tmp:
            hfile = Path(tmp) / "h.jsonl"
            write_history(hfile, history)
            by_sn = ss.build_smart_selection(snapshot, hfile, sort_by="subnet", now=FIXED_NOW)
            self.assertEqual([c["netuid"] for c in by_sn["top_recommendations"]], [5, 18])

            by_med = ss.build_smart_selection(snapshot, hfile, sort_by="median_ms", now=FIXED_NOW)
            self.assertEqual([c["uid"] for c in by_med["top_recommendations"]], [2, 1])

            by_inc = ss.build_smart_selection(snapshot, hfile, sort_by="incentive", now=FIXED_NOW)
            self.assertEqual([c["uid"] for c in by_inc["top_recommendations"]], [1, 2])

            with self.assertRaises(ValueError):
                ss.build_smart_selection(snapshot, hfile, sort_by="unknown", now=FIXED_NOW)


    def test_confidence_score_sort_is_independent_of_smart_score(self):
        items = [
            {"netuid": 1, "uid": 1, "confidence_score": 55.0, "smart_score": 95.0},
            {"netuid": 1, "uid": 2, "confidence_score": 90.0, "smart_score": 60.0},
        ]
        ordered = ss._sort_candidates(items, "confidence_score")
        self.assertEqual([x["uid"] for x in ordered], [2, 1])

    def test_real_v2_dataset_honest_exclusion(self):
        data = json.loads((ROOT / "data" / "radar_snapshot.json").read_text(encoding="utf-8"))
        report = ss.build_smart_selection(data, ROOT / "data" / "latency_history.jsonl")
        self.assertEqual(report["summary"]["subnets_analyzed"], 142)
        self.assertEqual(report["summary"]["total_miners_analyzed"], 150)
        self.assertEqual(report["summary"]["eligible_candidates"], 0)
        self.assertEqual(report["summary"]["excluded_insufficient_data"], 150)
        self.assertEqual(report["summary"]["protocol_tested_miners"], 0)
        self.assertEqual(report["summary"]["ai_quality_tested_miners"], 0)
        self.assertEqual(report["top_recommendations"], [])

    def test_confidence_history_limit_preserves_full_cumulative_basis(self):
        snapshot = {
            "generated_at": "2026-12-21T14:30:00+00:00",
            "subnets": [{"netuid": 5, "name": "TestSN"}],
            "miners": [{
                "netuid": 5, "uid": 1, "endpoint": "1.2.3.4:8091",
                "protocol_tested": True, "ai_quality_tested": True,
            }],
        }
        rows = [
            rec(f"2026-12-21T{hour}:00:00+00:00", netuid=5, uid=1,
                median_ms=40.0, success=5, attempts=5)
            for hour in (10, 11, 12, 13)
        ]
        with tempfile.TemporaryDirectory() as tmp:
            data_file = Path(tmp) / "snapshot.json"
            history_file = Path(tmp) / "history.jsonl"
            data_file.write_text(json.dumps(snapshot), encoding="utf-8")
            write_history(history_file, rows)
            with mock.patch.object(api, "DATA_FILE", data_file), mock.patch.object(api, "HISTORY_FILE", history_file):
                result = api.miner_confidence_history(5, 1, limit=2)

        self.assertEqual(result["count"], 4)
        self.assertEqual(len(result["results"]), 2)
        self.assertEqual([x["record_count"] for x in result["results"]], [3, 4])
        self.assertEqual([x["total_attempts"] for x in result["results"]], [15, 20])
        self.assertEqual(result["results"][-1]["measured_at"], "2026-12-21T13:00:00+00:00")
        # Current snapshot test flags are not historical evidence and must not
        # be retroactively credited to earlier measurement points.
        self.assertEqual(result["results"][-1]["confidence_score"], 85.0)
        self.assertEqual(result["trend"], "improving")
        self.assertGreater(result["confidence_change"], 5.0)

        self.assertTrue(any("Protokol testi yapılmadı" in reason for reason in result["results"][-1]["confidence_reasons"]))
        self.assertTrue(any("AI kalite testi yapılmadı" in reason for reason in result["results"][-1]["confidence_reasons"]))

    def test_risk_alerts_scan_all_miners_beyond_200(self):
        miners = [
            {
                "netuid": 5, "uid": uid, "confidence_score": 20.0,
                "smart_score": None, "health_status": "insufficient_data",
                "freshness": {"is_stale": False},
            }
            for uid in range(250)
        ]
        data = {"miners": [{} for _ in range(250)]}
        fake_report = {
            "top_recommendations": miners,
            "excluded_miners": [],
        }
        with mock.patch.object(api, "get_data", return_value=data), \
             mock.patch.object(api, "build_smart_selection", return_value=fake_report) as build:
            result = api.miner_risk_alerts(
                netuid=None, confidence_below=60.0,
                max_age_hours=24.0, limit=500,
            )

        self.assertEqual(build.call_args.kwargs["limit"], 250)
        self.assertEqual(result["total_alerts"], 250)
        self.assertEqual(result["count"], 250)

    def test_api_endpoints(self):
        res = api.miners_smart_selection(
            netuid=None, sort_by="smart_score", limit=10,
            include_excluded=False, exclude_anomalies=False, max_age_hours=24.0
        )
        self.assertEqual(res["summary"]["total_miners_analyzed"], 150)
        self.assertIn("data_freshness", res)
        self.assertIn("subnet_rankings", res)

        sn_res = api.subnet_smart_selection(
            netuid=18, sort_by="smart_score", limit=10,
            include_excluded=True, exclude_anomalies=False, max_age_hours=24.0
        )
        self.assertEqual(sn_res["summary"]["total_miners_analyzed"], 30)
        self.assertEqual(len(sn_res["excluded_miners"]), 30)

        with self.assertRaises(HTTPException) as ctx400:
            api.miners_smart_selection(
                netuid=None, sort_by="bad_field", limit=10,
                include_excluded=False, exclude_anomalies=False, max_age_hours=24.0
            )
        self.assertEqual(ctx400.exception.status_code, 400)

        with self.assertRaises(HTTPException) as ctx404:
            api.subnet_smart_selection(
                netuid=99999, sort_by="smart_score", limit=10,
                include_excluded=False, exclude_anomalies=False, max_age_hours=24.0
            )
        self.assertEqual(ctx404.exception.status_code, 404)


    def test_malformed_snapshot_ids_are_skipped_safely(self):
        snapshot = {
            "generated_at": "2026-12-21T14:30:00+00:00",
            "subnets": [
                {"netuid": "not-a-number"},
                {"netuid": float("inf")},
                {"netuid": 5},
            ],
            "miners": [
                {"netuid": "bad", "uid": 1, "incentive": 1.0},
                {"netuid": 5, "uid": float("inf"), "incentive": 1.0},
                {"netuid": 5, "uid": 1, "incentive": 0.01},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            hfile = Path(tmp) / "h.jsonl"
            write_history(hfile, [
                rec(f"2026-12-21T1{i}:00:00+00:00", netuid=5, uid=1)
                for i in range(1, 5)
            ])
            report = ss.build_smart_selection(snapshot, hfile, now=FIXED_NOW)

        self.assertEqual(report["summary"]["total_miners_analyzed"], 1)
        self.assertEqual(report["summary"]["subnets_analyzed"], 1)
        self.assertEqual([x["uid"] for x in report["top_recommendations"]], [1])


    def test_confidence_history_ignores_nonfinite_attempt_counts(self):
        snapshot = {
            "generated_at": "2026-12-21T14:30:00+00:00",
            "subnets": [{"netuid": 5}],
            "miners": [{"netuid": 5, "uid": 1}],
        }
        rows = [
            rec("2026-12-21T10:00:00+00:00", netuid=5, uid=1, attempts=5),
            rec("2026-12-21T11:00:00+00:00", netuid=5, uid=1, attempts=5),
        ]
        rows.append({
            **rec("2026-12-21T12:00:00+00:00", netuid=5, uid=1),
            "attempts": float("inf"),
        })
        with tempfile.TemporaryDirectory() as tmp:
            data_file = Path(tmp) / "snapshot.json"
            history_file = Path(tmp) / "history.jsonl"
            data_file.write_text(json.dumps(snapshot), encoding="utf-8")
            write_history(history_file, rows)
            with mock.patch.object(api, "DATA_FILE", data_file), mock.patch.object(api, "HISTORY_FILE", history_file):
                result = api.miner_confidence_history(5, 1, limit=10)

        self.assertEqual(result["count"], 3)
        self.assertEqual([x["total_attempts"] for x in result["results"]], [5, 10, 10])


    def test_confidence_history_does_not_count_nonfinite_latency(self):
        snapshot = {
            "generated_at": "2026-12-21T14:30:00+00:00",
            "subnets": [{"netuid": 5}],
            "miners": [{"netuid": 5, "uid": 1}],
        }
        rows = [
            rec("2026-12-21T10:00:00+00:00", netuid=5, uid=1, median_ms=40.0),
            rec("2026-12-21T11:00:00+00:00", netuid=5, uid=1, median_ms=40.0),
            {
                **rec("2026-12-21T12:00:00+00:00", netuid=5, uid=1),
                "median_ms": float("inf"),
                "run_median_ms": float("nan"),
                "run_mean_ms": float("-inf"),
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            data_file = Path(tmp) / "snapshot.json"
            history_file = Path(tmp) / "history.jsonl"
            data_file.write_text(json.dumps(snapshot), encoding="utf-8")
            write_history(history_file, rows)
            with mock.patch.object(api, "DATA_FILE", data_file), mock.patch.object(api, "HISTORY_FILE", history_file):
                result = api.miner_confidence_history(5, 1, limit=10)

        self.assertEqual(result["count"], 3)
        self.assertEqual([x["record_count"] for x in result["results"]], [1, 2, 3])
        self.assertEqual([x["total_attempts"] for x in result["results"]], [5, 10, 15])
        self.assertEqual(result["results"][-1]["confidence_score"], 80.0)
        self.assertTrue(any("Geçerli gecikme ölçümü 2/3 kayıt" in reason for reason in result["results"][-1]["confidence_reasons"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
