"""Miner değerlendirmesinin veri güven düzeyini hesaplar.

Confidence Score, miner performansını ölçmez; mevcut değerlendirmeyi
hangi ölçüde destekleyen veri bulunduğunu açıklar.
"""
from __future__ import annotations

from typing import Any

CONFIDENCE_VERSION = "1.0"
WEIGHTS = {
    "history_records": 25.0,
    "tcp_attempts": 25.0,
    "freshness": 20.0,
    "valid_measurements": 15.0,
    "protocol_test": 10.0,
    "ai_quality_test": 5.0,
}
MIN_RECORDS = 3
MIN_ATTEMPTS = 10


def calculate_confidence(
    *,
    record_count: Any, total_attempts: Any, valid_latency_records: Any,
    freshness: dict[str, Any] | None, protocol_tested: bool = False,
    ai_quality_tested: bool = False,
) -> dict[str, Any]:
    """Return an explainable 0-100 evidence-confidence score."""
    def nonnegative_int(value: Any) -> int:
        if isinstance(value, bool):
            return 0
        try:
            result = int(value)
        except (TypeError, ValueError, OverflowError):
            return 0
        return max(0, result)

    records = nonnegative_int(record_count)
    attempts = nonnegative_int(total_attempts)
    valid = min(records, nonnegative_int(valid_latency_records))

    points: dict[str, float] = {}
    reasons: list[str] = []
    # Clamp integer numerators before float conversion: untrusted JSONL values
    # can contain arbitrarily large Python integers.
    points["history_records"] = WEIGHTS["history_records"] * min(records, MIN_RECORDS) / MIN_RECORDS
    points["tcp_attempts"] = WEIGHTS["tcp_attempts"] * min(attempts, MIN_ATTEMPTS) / MIN_ATTEMPTS

    status = (freshness or {}).get("status", "unknown")
    freshness_points = {"fresh": 20.0, "aging": 15.0, "stale": 7.0,
                        "critical_stale": 0.0, "unknown": 0.0}
    points["freshness"] = freshness_points.get(status, 0.0)

    # Ölçüm geçerliliği, kayıt sayısına oranlanır; latency hızı/CV puanlanmaz.
    points["valid_measurements"] = (WEIGHTS["valid_measurements"] * valid / records) if records else 0.0
    points["protocol_test"] = WEIGHTS["protocol_test"] if protocol_tested else 0.0
    points["ai_quality_test"] = WEIGHTS["ai_quality_test"] if ai_quality_tested else 0.0

    if records < MIN_RECORDS:
        reasons.append(f"Geçmiş kayıt yetersiz: {records}/{MIN_RECORDS}.")
    if attempts < MIN_ATTEMPTS:
        reasons.append(f"TCP denemesi yetersiz: {attempts}/{MIN_ATTEMPTS}.")
    if status == "unknown":
        reasons.append("Ölçüm tarihi bilinmiyor.")
    elif status in ("stale", "critical_stale"):
        reasons.append("Ölçüm geçmişi güncel değil.")
    elif status == "aging":
        reasons.append("Ölçüm yenilenmeli.")
    if records and valid < records:
        reasons.append(f"Geçerli gecikme ölçümü {valid}/{records} kayıt.")
    if not protocol_tested:
        reasons.append("Protokol testi yapılmadı.")
    if not ai_quality_tested:
        reasons.append("AI kalite testi yapılmadı.")

    score = round(min(100.0, max(0.0, sum(points.values()))), 2)
    level = "HIGH" if score >= 80 else "MEDIUM" if score >= 60 else "LOW"
    return {
        "version": CONFIDENCE_VERSION,
        "score": score,
        "level": level,
        "components": {key: round(value, 2) for key, value in points.items()},
        "weights": dict(WEIGHTS),
        "reasons": reasons,
        "is_performance_score": False,
    }
