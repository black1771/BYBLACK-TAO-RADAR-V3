"""Miner Sağlık ve Güvenilirlik Analizi modülü (read-only).

Bu modül yalnızca geçmiş TCP bağlantı ölçümlerini (başarı oranı,
gecikme istatistiği, değişkenlik, kopma ve gecikme artışı eğilimleri)
analiz eder. Üretilen güvenilirlik puanı AI yanıt süresi, protokol
uyumluluğu veya model kalitesi ölçümü değildir.
"""

from __future__ import annotations

import json
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

FORMULA_VERSION = "1.0"

# Yeterli veri eşikleri
MIN_RECORDS_FOR_SCORE = 3
MIN_ATTEMPTS_FOR_SCORE = 10

# Puan ağırlıkları (toplam = 100)
WEIGHT_SUCCESS = 45.0
WEIGHT_STABILITY = 25.0
WEIGHT_LATENCY = 15.0
WEIGHT_RECENCY = 15.0

# Normalizasyon ve anomali eşikleri
CV_CAP = 0.75
LATENCY_REF_MS = 500.0
RECENT_WINDOW_MAX = 3

DROP_RECENT_RATE_THRESHOLD = 0.90
DROP_DELTA_THRESHOLD = 0.10

SPIKE_AVG_PCT_THRESHOLD = 35.0
SPIKE_AVG_MS_THRESHOLD = 15.0
SPIKE_LATEST_PCT_THRESHOLD = 50.0
SPIKE_LATEST_MS_THRESHOLD = 20.0

PENALTY_SPIKE_START_PCT = 20.0
PENALTY_SPIKE_MIN_MS = 10.0
PENALTY_SPIKE_FULL_SPAN_PCT = 80.0
PENALTY_SPIKE_MAX = 8.0
PENALTY_LATEST_SPIKE_MIN = 3.0

WARNING_TEXT = (
    "Güvenilirlik puanı yalnızca geçmiş TCP bağlantı ölçümlerine "
    "(başarı oranı, istikrar, gecikme ve güncel trend) dayanır. "
    "AI yanıt süresi, protokol uyumluluğu veya model kalitesi ölçümü değildir."
)


def _to_finite_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(num) or num < 0:
        return None
    return num


def _to_nonneg_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        if isinstance(value, float) and not value.is_integer():
            return None
        num = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if num < 0:
        return None
    return num


def _parse_timestamp(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (ValueError, OverflowError, OSError):
        # Malformed or out-of-range offsets must not abort a whole health report.
        return None


def _round_or_none(value: float | None, digits: int = 2) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return round(value, digits)


def normalize_record(item: dict[str, Any], source: str = "history") -> dict[str, Any] | None:
    """Ham benchmark/history kaydını doğrulanmış standart yapıya çevirir."""
    if not isinstance(item, dict):
        return None

    netuid = _to_nonneg_int(item.get("netuid"))
    uid = _to_nonneg_int(item.get("uid"))
    if netuid is None or uid is None:
        return None

    attempts = _to_nonneg_int(item.get("attempts"))
    success = _to_nonneg_int(item.get("success"))
    if attempts is None or success is None or attempts <= 0:
        return None
    if success > attempts:
        return None

    median_ms = _to_finite_float(item.get("median_ms"))
    min_ms = _to_finite_float(item.get("min_ms"))
    max_ms = _to_finite_float(item.get("max_ms"))
    mean_ms = _to_finite_float(item.get("mean_ms"))

    if success == 0:
        median_ms = None
        min_ms = None
        max_ms = None
        mean_ms = None
    elif median_ms is not None:
        if min_ms is None:
            min_ms = median_ms
        if max_ms is None:
            max_ms = median_ms
        if min_ms > max_ms:
            min_ms, max_ms = max_ms, min_ms

    measured_at = item.get("measured_at")
    measured_at_str = measured_at.strip() if isinstance(measured_at, str) and measured_at.strip() else None

    return {
        "netuid": netuid,
        "uid": uid,
        "endpoint": item.get("endpoint") if isinstance(item.get("endpoint"), str) else None,
        "measured_at": measured_at_str,
        "attempts": attempts,
        "success": success,
        "median_ms": median_ms,
        "min_ms": min_ms,
        "max_ms": max_ms,
        "mean_ms": mean_ms,
        "source": source,
    }


def _dedupe_key(record: dict[str, Any]) -> tuple[Any, ...]:
    return (
        record["netuid"],
        record["uid"],
        record["measured_at"],
        record["endpoint"],
        record["attempts"],
        record["success"],
        record["median_ms"],
        record["min_ms"],
        record["max_ms"],
    )


def _sort_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Python's sort is stable, so equal/invalid timestamps retain input order.
    # Sorting in place avoids allocating both enumerate() tuples and a second
    # list of record references for large miner histories.
    def key_fn(rec: dict[str, Any]) -> tuple[int, float]:
        dt = _parse_timestamp(rec.get("measured_at"))
        if dt is None:
            return (1, 0.0)
        return (0, dt.timestamp())

    records.sort(key=key_fn)
    return records


def get_methodology() -> dict[str, Any]:
    """Güvenilirlik puanı formülünü ve eşiklerini makine/insan okunur döndürür."""
    return {
        "formula_version": FORMULA_VERSION,
        "formula_text": (
            "Toplam Puan = Başarı (0–45) + İstikrar (0–25) + "
            "Gecikme (0–15) + Güncel Trend (0–15)"
        ),
        "weights": {
            "success_rate": WEIGHT_SUCCESS,
            "stability": WEIGHT_STABILITY,
            "latency": WEIGHT_LATENCY,
            "recency": WEIGHT_RECENCY,
        },
        "thresholds": {
            "min_records": MIN_RECORDS_FOR_SCORE,
            "min_attempts": MIN_ATTEMPTS_FOR_SCORE,
            "cv_cap": CV_CAP,
            "latency_ref_ms": LATENCY_REF_MS,
            "recent_window_max": RECENT_WINDOW_MAX,
            "drop_recent_rate_threshold": DROP_RECENT_RATE_THRESHOLD,
            "drop_delta_threshold": DROP_DELTA_THRESHOLD,
            "spike_avg_pct_threshold": SPIKE_AVG_PCT_THRESHOLD,
            "spike_avg_ms_threshold": SPIKE_AVG_MS_THRESHOLD,
            "spike_latest_pct_threshold": SPIKE_LATEST_PCT_THRESHOLD,
            "spike_latest_ms_threshold": SPIKE_LATEST_MS_THRESHOLD,
        },
        "status_bands": {
            "healthy": {"label": "Sağlıklı", "rule": "Puan >= 85 ve kritik anomali yok"},
            "watch": {"label": "İzlenmeli", "rule": "65 <= Puan < 85 (veya >= 85 olup anomali varsa)"},
            "degraded": {"label": "Riskli", "rule": "Puan < 65 veya son ölçümlerde tam bağlantı kopması"},
            "insufficient_data": {
                "label": "Yetersiz Veri",
                "rule": f"<{MIN_RECORDS_FOR_SCORE} geçmiş ölçüm veya <{MIN_ATTEMPTS_FOR_SCORE} toplam TCP denemesi",
            },
        },
        "components": {
            "success_rate": "45 × (toplam_basarili / toplam_deneme)",
            "stability": f"25 × max(0, 1 − min(CV, {CV_CAP}) / {CV_CAP}), burada CV = std_sapma / ortalama",
            "latency": f"15 × max(0, 1 − min(medyan_ms, {int(LATENCY_REF_MS)}) / {int(LATENCY_REF_MS)})",
            "recency": "max(0, 15 − kopma_cezasi − gecikme_artisi_cezasi)",
        },
        "warning": WARNING_TEXT,
    }


def _split_recent_baseline(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    n = len(records)
    if n <= 1:
        return [], list(records)
    if n == 2:
        return records[:1], records[1:]
    if n == 3:
        return records[:2], records[2:]
    window = min(RECENT_WINDOW_MAX, n // 2)
    return records[:-window], records[-window:]


def analyze_miner_health(
    miner: dict[str, Any] | None,
    raw_history: list[dict[str, Any]],
) -> dict[str, Any]:
    """Tek bir miner'ın geçmiş TCP kayıtlarını analiz edip sağlık raporunu üretir."""
    netuid = _to_nonneg_int((miner or {}).get("netuid"))
    uid = _to_nonneg_int((miner or {}).get("uid"))
    if netuid is None and raw_history:
        netuid = _to_nonneg_int(raw_history[0].get("netuid"))
    if uid is None and raw_history:
        uid = _to_nonneg_int(raw_history[0].get("uid"))

    normalized: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    deduplicated = 0

    for item in raw_history:
        rec = normalize_record(item, source=str(item.get("_source", "history")))
        if rec is None:
            continue
        key = _dedupe_key(rec)
        if key in seen:
            deduplicated += 1
            continue
        seen.add(key)
        normalized.append(rec)

    # Geçmiş yoksa, çift sayımı önlemek koşuluyla snapshot içindeki tek benchmark'ı kullan.
    if not normalized and miner and isinstance(miner.get("benchmark"), dict):
        bench = dict(miner["benchmark"])
        bench.setdefault("netuid", netuid)
        bench.setdefault("uid", uid)
        bench.setdefault("endpoint", miner.get("endpoint"))
        rec = normalize_record(bench, source="snapshot_benchmark")
        if rec is not None:
            normalized.append(rec)

    records = _sort_records(normalized)
    record_count = len(records)

    total_attempts = sum(r["attempts"] for r in records)
    total_success = sum(r["success"] for r in records)
    total_failed_attempts = total_attempts - total_success
    failed_runs = sum(1 for r in records if r["success"] < r["attempts"])
    outage_runs = sum(1 for r in records if r["success"] == 0)
    success_rate = (total_success / total_attempts) if total_attempts > 0 else None
    success_rate_pct = (success_rate * 100.0) if success_rate is not None else None

    # Gecikme istatistikleri
    # Median/stddev require the median series; other latency aggregates can
    # be accumulated without allocating three additional per-record lists.
    valid_median_values: list[float] = []
    mean_total = 0.0
    mean_count = 0
    min_value: float | None = None
    max_value: float | None = None
    for record in records:
        median_value = record["median_ms"]
        if median_value is None:
            continue
        valid_median_values.append(median_value)
        mean_value = record["mean_ms"]
        if mean_value is not None:
            mean_total += mean_value
            mean_count += 1
        record_min = record["min_ms"]
        if record_min is not None:
            min_value = record_min if min_value is None else min(min_value, record_min)
        record_max = record["max_ms"]
        if record_max is not None:
            max_value = record_max if max_value is None else max(max_value, record_max)

    valid_latency_records = len(valid_median_values)
    if valid_median_values:
        if mean_count == valid_latency_records:
            avg_ms = mean_total / mean_count
            mean_source = "run_mean_ms"
        else:
            avg_ms = statistics.fmean(valid_median_values)
            mean_source = "run_median_ms"
        min_ms = min_value if min_value is not None else min(valid_median_values)
        max_ms = max_value if max_value is not None else max(valid_median_values)
        median_ms = statistics.median(valid_median_values)
        spread_ms = max_ms - min_ms
        cv_values = (
            [r["mean_ms"] for r in records if r["median_ms"] is not None and r["mean_ms"] is not None]
            if mean_source == "run_mean_ms"
            else valid_median_values
        )
        cv_avg_ms = statistics.fmean(cv_values) if cv_values else None
        std_ms = statistics.pstdev(cv_values) if len(cv_values) >= 2 else None
        cv = (
            std_ms / cv_avg_ms
            if std_ms is not None and cv_avg_ms is not None and cv_avg_ms > 0
            else (0.0 if std_ms == 0.0 else None)
        )
    else:
        avg_ms = None
        mean_source = None
        min_ms = None
        max_ms = None
        median_ms = None
        spread_ms = None
        std_ms = None
        cv = None

    unique_endpoints = sorted({r["endpoint"] for r in records if r.get("endpoint")})
    latest_endpoint = (
        records[-1]["endpoint"]
        if records and records[-1].get("endpoint")
        else (miner or {}).get("endpoint")
    )
    first_measured_at = next((r["measured_at"] for r in records if r["measured_at"]), None)
    last_measured_at = next((r["measured_at"] for r in reversed(records) if r["measured_at"]), None)

    has_sufficient_data = (
        record_count >= MIN_RECORDS_FOR_SCORE and total_attempts >= MIN_ATTEMPTS_FOR_SCORE
    )

    # Trend ve anomali analizi
    baseline_records, recent_records = _split_recent_baseline(records)
    recent_attempts = sum(r["attempts"] for r in recent_records)
    recent_success = sum(r["success"] for r in recent_records)
    recent_failed_attempts = recent_attempts - recent_success
    recent_success_rate = (recent_success / recent_attempts) if recent_attempts > 0 else None

    baseline_attempts = sum(r["attempts"] for r in baseline_records)
    baseline_success = sum(r["success"] for r in baseline_records)
    baseline_success_rate = (baseline_success / baseline_attempts) if baseline_attempts > 0 else None

    recent_latencies = [r["median_ms"] for r in recent_records if r["median_ms"] is not None]
    baseline_latencies = [r["median_ms"] for r in baseline_records if r["median_ms"] is not None]
    recent_avg_ms = statistics.fmean(recent_latencies) if recent_latencies else None
    baseline_avg_ms = statistics.fmean(baseline_latencies) if baseline_latencies else None
    latest_median_ms = records[-1]["median_ms"] if records else None

    latency_increase_ms = (
        (recent_avg_ms - baseline_avg_ms)
        if (recent_avg_ms is not None and baseline_avg_ms is not None)
        else None
    )
    latency_increase_pct = (
        ((recent_avg_ms - baseline_avg_ms) / baseline_avg_ms) * 100.0
        if (latency_increase_ms is not None and baseline_avg_ms and baseline_avg_ms > 0)
        else None
    )
    latest_increase_ms = (
        (latest_median_ms - baseline_avg_ms)
        if (latest_median_ms is not None and baseline_avg_ms is not None)
        else None
    )
    latest_increase_pct = (
        ((latest_median_ms - baseline_avg_ms) / baseline_avg_ms) * 100.0
        if (latest_increase_ms is not None and baseline_avg_ms and baseline_avg_ms > 0)
        else None
    )

    full_outage_detected = False
    connection_drop_detected = False
    latency_spike_detected = False
    anomalies: list[dict[str, Any]] = []

    if has_sufficient_data:
        full_outage_detected = any(r["success"] == 0 and r["attempts"] > 0 for r in recent_records)
        drop_vs_baseline = (
            baseline_success_rate is not None
            and recent_success_rate is not None
            and (baseline_success_rate - recent_success_rate) >= DROP_DELTA_THRESHOLD
        )
        connection_drop_detected = (
            full_outage_detected
            or (recent_success_rate is not None and recent_success_rate < DROP_RECENT_RATE_THRESHOLD)
            or drop_vs_baseline
        )

        avg_spike = (
            latency_increase_pct is not None
            and latency_increase_ms is not None
            and latency_increase_pct >= SPIKE_AVG_PCT_THRESHOLD
            and latency_increase_ms >= SPIKE_AVG_MS_THRESHOLD
        )
        latest_spike = (
            latest_increase_pct is not None
            and latest_increase_ms is not None
            and latest_increase_pct >= SPIKE_LATEST_PCT_THRESHOLD
            and latest_increase_ms >= SPIKE_LATEST_MS_THRESHOLD
        )
        latency_spike_detected = avg_spike or latest_spike

        if full_outage_detected:
            outage_rec = next(r for r in reversed(recent_records) if r["success"] == 0)
            anomalies.append({
                "code": "recent_outage",
                "severity": "critical",
                "message": (
                    f"Son ölçümlerde tam bağlantı kopması tespit edildi "
                    f"({outage_rec['success']}/{outage_rec['attempts']} başarılı)."
                ),
            })
        elif connection_drop_detected and recent_success_rate is not None:
            anomalies.append({
                "code": "connection_drop",
                "severity": "warning",
                "message": (
                    f"Son ölçümlerde TCP başarı oranı %{recent_success_rate * 100:.1f} "
                    f"seviyesine düştü ({recent_success}/{recent_attempts} başarılı)."
                ),
            })

        if latency_spike_detected:
            if avg_spike and baseline_avg_ms is not None and recent_avg_ms is not None and latency_increase_pct is not None:
                anomalies.append({
                    "code": "latency_spike",
                    "severity": "warning",
                    "message": (
                        f"Son ölçümlerde gecikme ortalaması baz değere göre "
                        f"%{latency_increase_pct:.1f} arttı "
                        f"({baseline_avg_ms:.2f} ms → {recent_avg_ms:.2f} ms)."
                    ),
                })
            elif baseline_avg_ms is not None and latest_median_ms is not None and latest_increase_pct is not None:
                anomalies.append({
                    "code": "latency_spike",
                    "severity": "warning",
                    "message": (
                        f"En son ölçüm gecikmesi baz değere göre "
                        f"%{latest_increase_pct:.1f} sıçradı "
                        f"({baseline_avg_ms:.2f} ms → {latest_median_ms:.2f} ms)."
                    ),
                })

    # Puanlama
    reliability_score: float | None = None
    health_status = "insufficient_data"
    health_label = "Yetersiz Veri"
    insufficient_reason: str | None = None
    score_breakdown: dict[str, Any]

    if not has_sufficient_data:
        if record_count == 0:
            insufficient_reason = (
                f"Henüz geçmiş benchmark ölçümü yok "
                f"(0/{MIN_RECORDS_FOR_SCORE} ölçüm, 0/{MIN_ATTEMPTS_FOR_SCORE} deneme)."
            )
        else:
            insufficient_reason = (
                f"Güvenilirlik puanı için en az {MIN_RECORDS_FOR_SCORE} geçmiş ölçüm ve "
                f"{MIN_ATTEMPTS_FOR_SCORE} TCP denemesi gerekli "
                f"(mevcut: {record_count}/{MIN_RECORDS_FOR_SCORE} ölçüm, "
                f"{total_attempts}/{MIN_ATTEMPTS_FOR_SCORE} deneme)."
            )
        score_breakdown = {
            "formula_version": FORMULA_VERSION,
            "formula_summary": (
                "Toplam Puan = Başarı (0–45) + İstikrar (0–25) + "
                "Gecikme (0–15) + Güncel Trend (0–15)"
            ),
            "scorable": False,
            "reason": insufficient_reason,
            "weights": {
                "success_rate": WEIGHT_SUCCESS,
                "stability": WEIGHT_STABILITY,
                "latency": WEIGHT_LATENCY,
                "recency": WEIGHT_RECENCY,
            },
            "components": [],
            "penalties": {
                "drop_penalty": 0.0,
                "spike_penalty": 0.0,
                "full_outage_detected": False,
            },
            "total_score": None,
        }
    else:
        assert success_rate is not None
        success_pts = WEIGHT_SUCCESS * success_rate
        success_calc = f"{WEIGHT_SUCCESS:.0f} × {success_rate:.4f} = {success_pts:.2f}"

        if valid_latency_records == 0:
            stability_pts = 0.0
            stability_calc = "Geçerli TCP gecikme ölçümü yok (tüm denemeler başarısız) = 0.00"
            latency_pts = 0.0
            latency_calc = "Geçerli TCP gecikme ölçümü yok = 0.00"
        else:
            if cv is None:
                stability_pts = 0.0
                stability_calc = (
                    "Tek başarılı gecikme ölçümü bulunduğu için istikrar "
                    "değişkenliği (CV) hesaplanamadı = 0.00"
                )
            else:
                cv_clamped = min(CV_CAP, max(0.0, cv))
                stability_pts = WEIGHT_STABILITY * (1.0 - (cv_clamped / CV_CAP))
                stability_calc = (
                    f"{WEIGHT_STABILITY:.0f} × (1 − {cv_clamped:.3f} / {CV_CAP:.2f}) "
                    f"= {stability_pts:.2f}"
                )

            assert median_ms is not None
            lat_clamped = min(LATENCY_REF_MS, max(0.0, median_ms))
            latency_pts = WEIGHT_LATENCY * (1.0 - (lat_clamped / LATENCY_REF_MS))
            latency_calc = (
                f"{WEIGHT_LATENCY:.0f} × (1 − {lat_clamped:.2f} / {LATENCY_REF_MS:.0f}) "
                f"= {latency_pts:.2f}"
            )

        if full_outage_detected:
            drop_penalty = WEIGHT_RECENCY
        elif recent_success_rate is not None:
            drop_penalty = min(10.0, WEIGHT_RECENCY * (1.0 - recent_success_rate))
        else:
            drop_penalty = 0.0

        spike_penalty = 0.0
        if (
            latency_increase_pct is not None
            and latency_increase_ms is not None
            and latency_increase_pct > PENALTY_SPIKE_START_PCT
            and latency_increase_ms >= PENALTY_SPIKE_MIN_MS
        ):
            spike_penalty = min(
                PENALTY_SPIKE_MAX,
                PENALTY_SPIKE_MAX * (latency_increase_pct - PENALTY_SPIKE_START_PCT) / PENALTY_SPIKE_FULL_SPAN_PCT,
            )
        if (
            latest_increase_pct is not None
            and latest_increase_ms is not None
            and latest_increase_pct >= SPIKE_LATEST_PCT_THRESHOLD
            and latest_increase_ms >= SPIKE_LATEST_MS_THRESHOLD
        ):
            spike_penalty = max(spike_penalty, PENALTY_LATEST_SPIKE_MIN)

        recency_pts = max(0.0, WEIGHT_RECENCY - drop_penalty - spike_penalty)
        recency_calc = (
            f"max(0, {WEIGHT_RECENCY:.0f} − {drop_penalty:.2f} [kopma] "
            f"− {spike_penalty:.2f} [gecikme artışı]) = {recency_pts:.2f}"
        )

        reliability_score = round(
            min(100.0, max(0.0, success_pts + stability_pts + latency_pts + recency_pts)),
            2,
        )

        if full_outage_detected or reliability_score < 65.0:
            health_status = "degraded"
            health_label = "Riskli"
        elif reliability_score >= 85.0 and not anomalies:
            health_status = "healthy"
            health_label = "Sağlıklı"
        else:
            health_status = "watch"
            health_label = "İzlenmeli"

        score_breakdown = {
            "formula_version": FORMULA_VERSION,
            "formula_summary": (
                "Toplam Puan = Başarı (0–45) + İstikrar (0–25) + "
                "Gecikme (0–15) + Güncel Trend (0–15)"
            ),
            "scorable": True,
            "reason": None,
            "weights": {
                "success_rate": WEIGHT_SUCCESS,
                "stability": WEIGHT_STABILITY,
                "latency": WEIGHT_LATENCY,
                "recency": WEIGHT_RECENCY,
            },
            "components": [
                {
                    "key": "success_rate",
                    "label": "TCP Bağlantı Başarı Oranı",
                    "raw_value": _round_or_none(success_rate_pct, 2),
                    "unit": "%",
                    "max_points": WEIGHT_SUCCESS,
                    "points": round(success_pts, 2),
                    "calculation": success_calc,
                },
                {
                    "key": "stability",
                    "label": "Gecikme İstikrarı (CV)",
                    "raw_value": _round_or_none(cv, 4),
                    "unit": "CV",
                    "max_points": WEIGHT_STABILITY,
                    "points": round(stability_pts, 2),
                    "calculation": stability_calc,
                },
                {
                    "key": "latency",
                    "label": "Medyan TCP Gecikme Seviyesi",
                    "raw_value": _round_or_none(median_ms, 2),
                    "unit": "ms",
                    "max_points": WEIGHT_LATENCY,
                    "points": round(latency_pts, 2),
                    "calculation": latency_calc,
                },
                {
                    "key": "recency",
                    "label": "Güncel Trend ve Anomali Direnci",
                    "raw_value": _round_or_none(recent_success_rate * 100.0 if recent_success_rate is not None else None, 2),
                    "unit": "% (son pencere)",
                    "max_points": WEIGHT_RECENCY,
                    "points": round(recency_pts, 2),
                    "calculation": recency_calc,
                },
            ],
            "penalties": {
                "drop_penalty": round(drop_penalty, 2),
                "spike_penalty": round(spike_penalty, 2),
                "full_outage_detected": full_outage_detected,
            },
            "total_score": reliability_score,
        }

    return {
        "netuid": netuid,
        "uid": uid,
        "hotkey": (miner or {}).get("hotkey"),
        "endpoint": latest_endpoint,
        "endpoint_changed": len(unique_endpoints) > 1,
        "incentive": (miner or {}).get("incentive"),
        "tcp_status": ((miner or {}).get("tcp") or {}).get("status"),
        "health_status": health_status,
        "health_label": health_label,
        "has_sufficient_data": has_sufficient_data,
        "insufficient_reason": insufficient_reason,
        "reliability_score": reliability_score,
        "record_count": record_count,
        "valid_latency_records": valid_latency_records,
        "deduplicated_records": deduplicated,
        "first_measured_at": first_measured_at,
        "last_measured_at": last_measured_at,
        "connection": {
            "total_success": total_success,
            "total_attempts": total_attempts,
            "total_failed": total_failed_attempts,
            "failed_runs": failed_runs,
            "outage_runs": outage_runs,
            "success_rate": _round_or_none(success_rate, 4),
            "success_rate_pct": _round_or_none(success_rate_pct, 2),
        },
        "latency": {
            "avg_ms": _round_or_none(avg_ms, 2),
            "min_ms": _round_or_none(min_ms, 2),
            "max_ms": _round_or_none(max_ms, 2),
            "median_ms": _round_or_none(median_ms, 2),
            "spread_ms": _round_or_none(spread_ms, 2),
            "std_ms": _round_or_none(std_ms, 2),
            "cv": _round_or_none(cv, 4),
            "mean_source": mean_source,
            "basis_note": (
                "Ortalama ve medyan değerleri geçmiş benchmark kayıtlarındaki "
                "run_mean_ms / run_median_ms değerlerinden, min/maks ise tüm "
                "kayıtlarda gözlenen uç TCP sürelerinden hesaplanır."
            ),
        },
        "recent_trend": {
            "baseline_records": len(baseline_records),
            "recent_records": len(recent_records),
            "baseline_success_rate_pct": _round_or_none(
                baseline_success_rate * 100.0 if baseline_success_rate is not None else None, 2
            ),
            "recent_success_rate_pct": _round_or_none(
                recent_success_rate * 100.0 if recent_success_rate is not None else None, 2
            ),
            "recent_success": recent_success,
            "recent_attempts": recent_attempts,
            "recent_failed_attempts": recent_failed_attempts,
            "baseline_avg_ms": _round_or_none(baseline_avg_ms, 2),
            "recent_avg_ms": _round_or_none(recent_avg_ms, 2),
            "latest_median_ms": _round_or_none(latest_median_ms, 2),
            "latency_increase_ms": _round_or_none(latency_increase_ms, 2),
            "latency_increase_pct": _round_or_none(latency_increase_pct, 2),
            "latest_increase_ms": _round_or_none(latest_increase_ms, 2),
            "latest_increase_pct": _round_or_none(latest_increase_pct, 2),
        },
        "flags": {
            "connection_drop_detected": connection_drop_detected,
            "full_outage_detected": full_outage_detected,
            "latency_spike_detected": latency_spike_detected,
            "anomaly_detected": bool(anomalies),
        },
        "anomalies": anomalies,
        "score_breakdown": score_breakdown,
        "measurement_basis": "TCP bağlantı ölçümü (AI yanıt süresi veya model kalitesi değildir)",
        "warning": WARNING_TEXT,
    }


def load_history_by_miner(history_file: Path) -> tuple[dict[tuple[int, int], list[dict[str, Any]]], dict[str, int]]:
    """latency_history.jsonl dosyasını miner bazında gruplayarak okur."""
    grouped: dict[tuple[int, int], list[dict[str, Any]]] = {}
    stats = {"loaded": 0, "skipped": 0}

    if not history_file.exists():
        return grouped, stats

    with history_file.open(encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                item = json.loads(stripped)
            except json.JSONDecodeError:
                stats["skipped"] += 1
                continue
            if not isinstance(item, dict):
                stats["skipped"] += 1
                continue
            netuid = _to_nonneg_int(item.get("netuid"))
            uid = _to_nonneg_int(item.get("uid"))
            if netuid is None or uid is None:
                stats["skipped"] += 1
                continue
            # json.loads already created a fresh dict for this line; tag it
            # directly instead of allocating a second full copy per history row.
            item["_source"] = "history"
            grouped.setdefault((netuid, uid), []).append(item)
            stats["loaded"] += 1

    return grouped, stats


def sort_health_reports(reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Puanlanmış miner'ları yüksekten düşüğe, Yetersiz Veri olanları sona sıralar."""
    def key_fn(r: dict[str, Any]) -> tuple[Any, ...]:
        if r["has_sufficient_data"] and r["reliability_score"] is not None:
            sr = r["connection"]["success_rate"]
            med = r["latency"]["median_ms"]
            return (
                0,
                -r["reliability_score"],
                -(sr if sr is not None else -1.0),
                med if med is not None else math.inf,
                r["netuid"] if r["netuid"] is not None else 999999,
                r["uid"] if r["uid"] is not None else 999999,
            )
        med = r["latency"]["median_ms"]
        return (
            1,
            -r["record_count"],
            -r["connection"]["total_attempts"],
            med if med is not None else math.inf,
            r["netuid"] if r["netuid"] is not None else 999999,
            r["uid"] if r["uid"] is not None else 999999,
        )

    sorted_list = sorted(reports, key=key_fn)
    rank = 1
    for item in sorted_list:
        if item["has_sufficient_data"] and item["reliability_score"] is not None:
            item["rank"] = rank
            rank += 1
        else:
            item["rank"] = None
    return sorted_list


def build_health_report(snapshot: dict[str, Any], history_file: Path) -> dict[str, Any]:
    """Snapshot ve history verilerini birleştirerek tüm miner'lar için sağlık raporu üretir."""
    history_map, hist_stats = load_history_by_miner(history_file)
    miners = snapshot.get("miners", []) if isinstance(snapshot, dict) else []

    miner_map: dict[tuple[int, int], dict[str, Any]] = {}
    for m in miners:
        if not isinstance(m, dict):
            continue
        netuid = _to_nonneg_int(m.get("netuid"))
        uid = _to_nonneg_int(m.get("uid"))
        if netuid is None or uid is None:
            continue
        miner_map[(netuid, uid)] = m

    all_keys = set(miner_map.keys()) | set(history_map.keys())
    reports: list[dict[str, Any]] = []
    dedup_total = 0

    for key in sorted(all_keys):
        report = analyze_miner_health(miner_map.get(key), history_map.get(key, []))
        dedup_total += report["deduplicated_records"]
        reports.append(report)

    ranked = sort_health_reports(reports)

    summary = {
        "total_miners": len(ranked),
        "scored_miners": sum(1 for r in ranked if r["has_sufficient_data"]),
        "insufficient_data": sum(1 for r in ranked if not r["has_sufficient_data"]),
        "healthy": sum(1 for r in ranked if r["health_status"] == "healthy"),
        "watch": sum(1 for r in ranked if r["health_status"] == "watch"),
        "degraded": sum(1 for r in ranked if r["health_status"] == "degraded"),
        "with_anomalies": sum(1 for r in ranked if r["flags"]["anomaly_detected"]),
        "connection_drops": sum(1 for r in ranked if r["flags"]["connection_drop_detected"]),
        "latency_spikes": sum(1 for r in ranked if r["flags"]["latency_spike_detected"]),
        "with_any_benchmark_data": sum(1 for r in ranked if r["record_count"] > 0),
    }

    return {
        "module": "Miner Sağlık ve Güvenilirlik Analizi",
        "ranking_basis": (
            "TCP bağlantı güvenilirlik puanı "
            "(başarı oranı, gecikme istikrarı, gecikme seviyesi ve güncel trend)"
        ),
        "warning": WARNING_TEXT,
        "data_source": {
            "snapshot_generated_at": snapshot.get("generated_at") if isinstance(snapshot, dict) else None,
            "history_file_exists": history_file.exists(),
            "history_records_loaded": hist_stats["loaded"],
            "history_records_skipped": hist_stats["skipped"],
            "history_records_deduplicated": dedup_total,
        },
        "methodology": get_methodology(),
        "summary": summary,
        "count": len(ranked),
        "results": ranked,
    }


def build_single_miner_health(
    snapshot: dict[str, Any],
    history_file: Path,
    netuid: int,
    uid: int,
) -> dict[str, Any] | None:
    """Tek bir (netuid, uid) çifti için sağlık raporunu üretir."""
    report = build_health_report(snapshot, history_file)
    for item in report["results"]:
        if item["netuid"] == netuid and item["uid"] == uid:
            result = dict(item)
            result["methodology"] = report["methodology"]
            return result
    return None
