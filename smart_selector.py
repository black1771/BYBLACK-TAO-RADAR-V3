"""Akıllı Miner Seçim Motoru (read-only).

Bittensor ağındaki miner'ları tüm subnet'ler bazında;
- Miner sağlık/güvenilirlik puanı (miner_health.py),
- TCP bağlantı başarı oranı,
- Gecikme istikrarı (CV),
- Subnet içi göreli ekonomik sinyal (incentive oranı),
- Veri tazeliği, endpoint değişimi, kopma ve ani gecikme artışı riskleri
üzerinden değerlendirir ve seçim gerekçesiyle sıralar.

ÖNEMLİ:
- Yetersiz verili miner'lar öneri listesinden çıkarılır.
- TCP bağlantısı AI yanıt süresi veya model kalitesi değildir.
- Gerçek protokol testi yapılmamışsa başarılı olarak gösterilmez.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from confidence_score import calculate_confidence

from miner_health import (
    CV_CAP,
    MIN_ATTEMPTS_FOR_SCORE,
    MIN_RECORDS_FOR_SCORE,
    _parse_timestamp,
    _round_or_none,
    _to_finite_float,
    _to_nonneg_int,
    build_health_report,
)

ALGORITHM_VERSION = "1.0"

# Seçim puanı ağırlıkları (toplam = 100)
WEIGHT_HEALTH = 45.0
WEIGHT_TCP_SUCCESS = 20.0
WEIGHT_STABILITY = 15.0
WEIGHT_ECONOMIC = 10.0
WEIGHT_FRESHNESS_STABILITY = 10.0

# Tazelik eşikleri (saat)
FRESH_HOURS = 6.0
DEFAULT_STALE_HOURS = 24.0
CRITICAL_STALE_HOURS = 72.0

# Ceza katsayıları (Güncellik ve Kararlılık bileşeni içinde)
PENALTY_AGING = 1.5
PENALTY_STALE = 3.5
PENALTY_CRITICAL_STALE = 5.0
PENALTY_ENDPOINT_CHANGE = 2.0
PENALTY_LATENCY_SPIKE = 3.0
PENALTY_CONNECTION_DROP = 2.5
PENALTY_FULL_OUTAGE = 5.0

VALID_SORT_FIELDS = {
    "smart_score",
    "subnet",
    "health_score",
    "success_rate",
    "median_ms",
    "incentive",
    "confidence_score",
}

TCP_WARNING = (
    "Akıllı seçim puanı yalnızca geçmiş TCP bağlantı ölçümlerine ve snapshot "
    "içindeki ekonomik/ağ sinyallerine dayanır. AI yanıt süresi, model kalitesi "
    "veya gerçek Bittensor protokol başarısı ölçümü değildir."
)

PROTOCOL_WARNING = (
    "Gerçek protokol veya AI kalite testi yapılmamış miner'lar 'TEST EDİLMEDİ' "
    "olarak işaretlenir ve hiçbir koşulda doğrulanmış/başarılı olarak gösterilmez."
)


def _compute_age_hours(ts_str: str | None, now: datetime) -> float | None:
    dt = _parse_timestamp(ts_str)
    if dt is None:
        return None
    diff = (now - dt).total_seconds() / 3600.0
    return max(0.0, diff)


def _classify_freshness(
    age_hours: float | None,
    stale_hours: float = DEFAULT_STALE_HOURS,
) -> dict[str, Any]:
    critical_hours = max(CRITICAL_STALE_HOURS, stale_hours * 3.0)
    if age_hours is None:
        return {
            "status": "unknown",
            "label": "Tarih Bilinmiyor",
            "is_stale": True,
            "age_hours": None,
            "penalty": PENALTY_CRITICAL_STALE,
            "message": "Ölçüm zaman damgası bulunamadığı için veri güncelliği doğrulanamıyor.",
        }
    if age_hours > critical_hours:
        return {
            "status": "critical_stale",
            "label": "Çok Eski Veri",
            "is_stale": True,
            "age_hours": round(age_hours, 2),
            "penalty": PENALTY_CRITICAL_STALE,
            "message": (
                f"Veriler çok eski ({age_hours:.1f} saat; kritik eşik: {critical_hours:.0f} saat). "
                "Yeni benchmark ölçümü alınmadan karar verilmemelidir."
            ),
        }
    if age_hours > stale_hours:
        return {
            "status": "stale",
            "label": "Eski Veri",
            "is_stale": True,
            "age_hours": round(age_hours, 2),
            "penalty": PENALTY_STALE,
            "message": (
                f"Veriler eski ({age_hours:.1f} saat; eşik: {stale_hours:.0f} saat). "
                "Güncel bağlantı durumu farklı olabilir."
            ),
        }
    if age_hours > FRESH_HOURS:
        return {
            "status": "aging",
            "label": "Kısmen Eski",
            "is_stale": False,
            "age_hours": round(age_hours, 2),
            "penalty": PENALTY_AGING,
            "message": f"Son ölçüm {age_hours:.1f} saat önce alındı (yenileme önerilir).",
        }
    return {
        "status": "fresh",
        "label": "Güncel",
        "is_stale": False,
        "age_hours": round(age_hours, 2),
        "penalty": 0.0,
        "message": f"Son ölçüm güncel ({age_hours:.1f} saat önce).",
    }


def get_selection_algorithm() -> dict[str, Any]:
    return {
        "version": ALGORITHM_VERSION,
        "name": "Akıllı Miner Seçim Algoritması",
        "formula_text": (
            "Seçim Puanı = Sağlık (0–45) + TCP Başarı (0–20) + "
            "İstikrar (0–15) + Ekonomik Sinyal (0–10) + Güncellik/Kararlılık (0–10)"
        ),
        "weights": {
            "health_score": WEIGHT_HEALTH,
            "tcp_success": WEIGHT_TCP_SUCCESS,
            "stability": WEIGHT_STABILITY,
            "economic": WEIGHT_ECONOMIC,
            "freshness_stability": WEIGHT_FRESHNESS_STABILITY,
        },
        "eligibility": {
            "min_records": MIN_RECORDS_FOR_SCORE,
            "min_attempts": MIN_ATTEMPTS_FOR_SCORE,
            "insufficient_data_policy": "Yetersiz verili miner'lar öneri listesinden çıkarılır.",
        },
        "freshness_thresholds_hours": {
            "fresh_max": FRESH_HOURS,
            "stale_default": DEFAULT_STALE_HOURS,
            "critical_stale": CRITICAL_STALE_HOURS,
        },
        "penalties": {
            "aging": PENALTY_AGING,
            "stale": PENALTY_STALE,
            "critical_stale": PENALTY_CRITICAL_STALE,
            "endpoint_change": PENALTY_ENDPOINT_CHANGE,
            "latency_spike": PENALTY_LATENCY_SPIKE,
            "connection_drop": PENALTY_CONNECTION_DROP,
            "full_outage": PENALTY_FULL_OUTAGE,
        },
        "economic_basis": (
            "Ekonomik bileşen, snapshot'taki subnet içi göreli incentive oranına "
            "(incentive / subnet_max_incentive) dayanır. Gerçek sorgu fiyatı veya "
            "barındırma maliyeti verisi içermez."
        ),
        "warning": TCP_WARNING,
        "protocol_warning": PROTOCOL_WARNING,
    }


def _build_reasons(
    health: dict[str, Any],
    freshness: dict[str, Any],
    economic_ratio: float | None,
    incentive: float | None,
    protocol_tested: bool,
    ai_quality_tested: bool,
) -> tuple[list[str], list[str]]:
    positives: list[str] = []
    warnings: list[str] = []

    rel = health.get("reliability_score")
    if rel is not None:
        if rel >= 85.0:
            positives.append(f"Yüksek miner sağlık puanı ({rel:.2f}/100).")
        elif rel >= 65.0:
            positives.append(f"Orta seviye miner sağlık puanı ({rel:.2f}/100).")
        else:
            warnings.append(f"Düşük miner sağlık puanı ({rel:.2f}/100).")

    conn = health.get("connection") or {}
    sr_pct = conn.get("success_rate_pct")
    if sr_pct is not None and conn.get("total_attempts", 0) > 0:
        if sr_pct >= 98.0:
            positives.append(
                f"TCP bağlantı başarısı çok yüksek (%{sr_pct:.1f}, "
                f"{conn['total_success']}/{conn['total_attempts']})."
            )
        elif sr_pct >= 90.0:
            positives.append(
                f"TCP bağlantı başarısı kabul edilebilir (%{sr_pct:.1f}, "
                f"{conn['total_success']}/{conn['total_attempts']})."
            )
        else:
            warnings.append(
                f"TCP bağlantı başarısı düşük (%{sr_pct:.1f}, "
                f"{conn['total_success']}/{conn['total_attempts']})."
            )

    lat = health.get("latency") or {}
    cv = lat.get("cv")
    if cv is not None:
        if cv <= 0.15:
            positives.append(f"Gecikme istikrarı yüksek (CV={cv:.3f}, medyan={lat.get('median_ms')} ms).")
        elif cv <= 0.35:
            positives.append(f"Gecikme dalgalanması dengeli (CV={cv:.3f}, medyan={lat.get('median_ms')} ms).")
        else:
            warnings.append(f"Gecikme dalgalanması yüksek (CV={cv:.3f}).")

    if economic_ratio is not None and incentive is not None:
        if economic_ratio >= 0.75:
            positives.append(
                f"Subnet içi incentive oranı güçlü (%{economic_ratio * 100:.1f}, incentive={incentive:.6f})."
            )
        elif economic_ratio >= 0.35:
            positives.append(
                f"Subnet içi incentive oranı orta (%{economic_ratio * 100:.1f}, incentive={incentive:.6f})."
            )
        else:
            warnings.append(
                f"Subnet içi incentive oranı düşük (%{economic_ratio * 100:.1f}, incentive={incentive:.6f})."
            )
    else:
        warnings.append("Ekonomik karşılaştırma için subnet içi incentive verisi bulunmuyor.")

    flags = health.get("flags") or {}
    if flags.get("full_outage_detected"):
        warnings.append("Son ölçümlerde tam bağlantı kopması tespit edildi.")
    elif flags.get("connection_drop_detected"):
        warnings.append("Son ölçümlerde bağlantı kopması / başarı düşüşü tespit edildi.")
    if flags.get("latency_spike_detected"):
        rt = health.get("recent_trend") or {}
        pct = rt.get("latency_increase_pct")
        lpct = rt.get("latest_increase_pct")
        delta_txt = (
            f" (+%{pct:.1f})" if pct is not None else (f" (+%{lpct:.1f})" if lpct is not None else "")
        )
        warnings.append(f"Son ölçümlerde ani gecikme artışı tespit edildi{delta_txt}.")
    if health.get("endpoint_changed"):
        warnings.append("Ölçüm geçmişinde endpoint değişikliği tespit edildi.")

    if freshness["is_stale"] or freshness["status"] == "aging":
        warnings.append(freshness["message"])
    else:
        positives.append(freshness["message"])

    if not protocol_tested:
        warnings.append("Protokol testi yapılmadı (başarılı kabul edilmedi).")
    if not ai_quality_tested:
        warnings.append("AI kalite testi yapılmadı (TCP verisi AI performansı değildir).")

    return positives, warnings


def _sort_candidates(items: list[dict[str, Any]], sort_by: str) -> list[dict[str, Any]]:
    if sort_by == "confidence_score":
        return sorted(
            items,
            key=lambda x: (
                -(x.get("confidence_score") if x.get("confidence_score") is not None else -1.0),
                -x["smart_score"],
                x["netuid"] if x["netuid"] is not None else 999999,
                x["uid"] if x["uid"] is not None else 999999,
            ),
        )
    if sort_by == "subnet":
        return sorted(
            items,
            key=lambda x: (
                x["netuid"] if x["netuid"] is not None else 999999,
                -x["smart_score"],
                x["uid"] if x["uid"] is not None else 999999,
            ),
        )
    if sort_by == "health_score":
        return sorted(
            items,
            key=lambda x: (
                -(x["reliability_score"] if x["reliability_score"] is not None else -1.0),
                -x["smart_score"],
                x["netuid"] if x["netuid"] is not None else 999999,
                x["uid"] if x["uid"] is not None else 999999,
            ),
        )
    if sort_by == "success_rate":
        return sorted(
            items,
            key=lambda x: (
                -(x["connection"]["success_rate"] if x["connection"]["success_rate"] is not None else -1.0),
                -x["smart_score"],
                x["netuid"] if x["netuid"] is not None else 999999,
                x["uid"] if x["uid"] is not None else 999999,
            ),
        )
    if sort_by == "median_ms":
        return sorted(
            items,
            key=lambda x: (
                x["latency"]["median_ms"] if x["latency"]["median_ms"] is not None else float("inf"),
                -x["smart_score"],
                x["netuid"] if x["netuid"] is not None else 999999,
                x["uid"] if x["uid"] is not None else 999999,
            ),
        )
    if sort_by == "incentive":
        return sorted(
            items,
            key=lambda x: (
                -(x["incentive"] if x["incentive"] is not None else -1.0),
                -x["smart_score"],
                x["netuid"] if x["netuid"] is not None else 999999,
                x["uid"] if x["uid"] is not None else 999999,
            ),
        )
    return sorted(
        items,
        key=lambda x: (
            1 if x["flags"]["full_outage_detected"] else 0,
            -x["smart_score"],
            -(x["reliability_score"] if x["reliability_score"] is not None else -1.0),
            x["latency"]["median_ms"] if x["latency"]["median_ms"] is not None else float("inf"),
            x["netuid"] if x["netuid"] is not None else 999999,
            x["uid"] if x["uid"] is not None else 999999,
        ),
    )


def build_smart_selection(
    snapshot: dict[str, Any],
    history_file: Path,
    *,
    netuid: int | None = None,
    sort_by: str = "smart_score",
    limit: int = 10,
    include_excluded: bool = False,
    exclude_anomalies: bool = False,
    max_age_hours: float = DEFAULT_STALE_HOURS,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Tüm subnet'lerdeki miner'ları analiz eder ve Akıllı Miner Seçim raporunu döndürür."""
    if sort_by not in VALID_SORT_FIELDS:
        raise ValueError(
            f"Invalid sort_by value '{sort_by}'. Expected one of: {', '.join(sorted(VALID_SORT_FIELDS))}"
        )

    eval_now = now.astimezone(timezone.utc) if now is not None else datetime.now(timezone.utc)
    if eval_now.tzinfo is None:
        eval_now = eval_now.replace(tzinfo=timezone.utc)

    health_report = build_health_report(snapshot, history_file)
    all_health = health_report["results"]

    # Snapshot metaveri haritaları
    subnet_meta: dict[int, dict[str, Any]] = {}
    for s in (snapshot.get("subnets", []) if isinstance(snapshot, dict) else []):
        if isinstance(s, dict):
            sn = _to_nonneg_int(s.get("netuid"))
            if sn is not None:
                subnet_meta[sn] = s

    miner_meta: dict[tuple[int, int], dict[str, Any]] = {}
    subnet_max_incentive: dict[int, float] = defaultdict(float)
    for m in (snapshot.get("miners", []) if isinstance(snapshot, dict) else []):
        if not isinstance(m, dict):
            continue
        sn = _to_nonneg_int(m.get("netuid"))
        uid = _to_nonneg_int(m.get("uid"))
        if sn is None or uid is None:
            continue
        key = (sn, uid)
        miner_meta[key] = m
        inc = _to_finite_float(m.get("incentive"))
        if inc is not None and inc > subnet_max_incentive[sn]:
            subnet_max_incentive[sn] = inc

    snapshot_age_hours = _compute_age_hours(
        snapshot.get("generated_at") if isinstance(snapshot, dict) else None, eval_now
    )
    snapshot_freshness = _classify_freshness(snapshot_age_hours, stale_hours=max_age_hours)

    latest_history_ts: str | None = None
    latest_history_dt: datetime | None = None
    for h in all_health:
        dt = _parse_timestamp(h.get("last_measured_at"))
        if dt is not None and (latest_history_dt is None or dt > latest_history_dt):
            latest_history_dt = dt
            latest_history_ts = h.get("last_measured_at")
    history_age_hours = _compute_age_hours(latest_history_ts, eval_now)
    history_freshness = _classify_freshness(history_age_hours, stale_hours=max_age_hours)

    eligible_all: list[dict[str, Any]] = []
    excluded_all: list[dict[str, Any]] = []
    per_subnet_stats: dict[int, dict[str, Any]] = defaultdict(
        lambda: {
            "total_miners": 0,
            "eligible_count": 0,
            "excluded_insufficient_count": 0,
            "excluded_anomaly_count": 0,
            "stale_count": 0,
            "anomaly_count": 0,
            "endpoint_changed_count": 0,
            "connection_drop_count": 0,
            "latency_spike_count": 0,
            "candidates": [],
        }
    )

    # Tüm subnetlerin (filter yoksa) en azından meta bilgisini hazırla
    for sn in subnet_meta:
        if netuid is None or sn == netuid:
            _ = per_subnet_stats[sn]

    for h in all_health:
        sn = int(h["netuid"]) if h["netuid"] is not None else -1
        uid = int(h["uid"]) if h["uid"] is not None else -1
        if netuid is not None and sn != netuid:
            continue

        m = miner_meta.get((sn, uid), {})
        protocol_tested = bool(m.get("protocol_tested", False))
        ai_quality_tested = bool(m.get("ai_quality_tested", False))
        endpoint_verified = bool(m.get("endpoint_verified", False))
        incentive = _to_finite_float(m.get("incentive", h.get("incentive")))
        max_inc = subnet_max_incentive.get(sn, 0.0)
        economic_ratio = (incentive / max_inc) if (incentive is not None and max_inc > 0) else None

        freshness = _classify_freshness(
            _compute_age_hours(h.get("last_measured_at"), eval_now),
            stale_hours=max_age_hours,
        )
        confidence = calculate_confidence(
            record_count=h.get("record_count"),
            total_attempts=(h.get("connection") or {}).get("total_attempts"),
            valid_latency_records=h.get("valid_latency_records"),
            freshness=freshness,
            protocol_tested=protocol_tested,
            ai_quality_tested=ai_quality_tested,
        )

        st = per_subnet_stats[sn]
        st["total_miners"] += 1
        if freshness["is_stale"]:
            st["stale_count"] += 1
        if h["flags"]["anomaly_detected"]:
            st["anomaly_count"] += 1
        if h["endpoint_changed"]:
            st["endpoint_changed_count"] += 1
        if h["flags"]["connection_drop_detected"]:
            st["connection_drop_count"] += 1
        if h["flags"]["latency_spike_detected"]:
            st["latency_spike_count"] += 1

        if not h["has_sufficient_data"] or h["reliability_score"] is None:
            st["excluded_insufficient_count"] += 1
            excluded_all.append({
                "netuid": h["netuid"],
                "uid": h["uid"],
                "endpoint": h["endpoint"],
                "health_status": h["health_status"],
                "health_label": h["health_label"],
                "record_count": h["record_count"],
                "total_attempts": h["connection"]["total_attempts"],
                "success_rate_pct": h["connection"]["success_rate_pct"],
                "median_ms": h["latency"]["median_ms"],
                "incentive": _round_or_none(incentive, 8),
                "freshness": freshness,
                "confidence": confidence,
                "confidence_score": confidence["score"],
                "confidence_level": confidence["level"],
                "confidence_reasons": confidence["reasons"],
                "exclusion_code": "insufficient_data",
                "exclusion_reason": (
                    h.get("insufficient_reason")
                    or "Yeterli geçmiş TCP ölçüm verisi bulunmadığı için öneri listesinden çıkarıldı."
                ),
                "protocol_tested": protocol_tested,
                "ai_quality_tested": ai_quality_tested,
                "endpoint_verified": endpoint_verified,
            })
            continue

        if exclude_anomalies and h["flags"]["anomaly_detected"]:
            st["excluded_anomaly_count"] += 1
            excluded_all.append({
                "netuid": h["netuid"],
                "uid": h["uid"],
                "endpoint": h["endpoint"],
                "health_status": h["health_status"],
                "health_label": h["health_label"],
                "record_count": h["record_count"],
                "total_attempts": h["connection"]["total_attempts"],
                "success_rate_pct": h["connection"]["success_rate_pct"],
                "median_ms": h["latency"]["median_ms"],
                "incentive": _round_or_none(incentive, 8),
                "freshness": freshness,
                "confidence": confidence,
                "confidence_score": confidence["score"],
                "confidence_level": confidence["level"],
                "confidence_reasons": confidence["reasons"],
                "exclusion_code": "active_anomaly",
                "exclusion_reason": "Aktif bağlantı kopması veya gecikme artışı anomalisi nedeniyle filtrelendi.",
                "protocol_tested": protocol_tested,
                "ai_quality_tested": ai_quality_tested,
                "endpoint_verified": endpoint_verified,
            })
            continue

        # Akıllı seçim puanı hesaplama
        rel_score = float(h["reliability_score"])
        health_pts = WEIGHT_HEALTH * (rel_score / 100.0)

        sr = h["connection"]["success_rate"]
        tcp_pts = WEIGHT_TCP_SUCCESS * (float(sr) if sr is not None else 0.0)

        cv = h["latency"]["cv"]
        if cv is None:
            stab_pts = 0.0
            stab_calc = "Tek geçerli gecikme ölçümü veya sıfır başarı nedeniyle = 0.00"
        else:
            cv_clamped = min(CV_CAP, max(0.0, float(cv)))
            stab_pts = WEIGHT_STABILITY * (1.0 - (cv_clamped / CV_CAP))
            stab_calc = f"{WEIGHT_STABILITY:.0f} × (1 − {cv_clamped:.3f} / {CV_CAP:.2f}) = {stab_pts:.2f}"

        if economic_ratio is None:
            econ_pts = 0.0
            econ_calc = "Ekonomik veri yok (incentive / subnet_max = yok) = 0.00"
        else:
            ratio_clamped = min(1.0, max(0.0, economic_ratio))
            econ_pts = WEIGHT_ECONOMIC * ratio_clamped
            econ_calc = f"{WEIGHT_ECONOMIC:.0f} × {ratio_clamped:.4f} = {econ_pts:.2f}"

        flags = h["flags"]
        penalties = {
            "freshness_penalty": freshness["penalty"],
            "endpoint_change_penalty": PENALTY_ENDPOINT_CHANGE if h["endpoint_changed"] else 0.0,
            "latency_spike_penalty": PENALTY_LATENCY_SPIKE if flags["latency_spike_detected"] else 0.0,
            "connection_drop_penalty": (
                PENALTY_FULL_OUTAGE
                if flags["full_outage_detected"]
                else (PENALTY_CONNECTION_DROP if flags["connection_drop_detected"] else 0.0)
            ),
        }
        total_penalty = sum(penalties.values())
        fresh_stab_pts = max(0.0, WEIGHT_FRESHNESS_STABILITY - total_penalty)
        fresh_stab_calc = (
            f"max(0, {WEIGHT_FRESHNESS_STABILITY:.0f} − {penalties['freshness_penalty']:.2f} [tazelik] "
            f"− {penalties['endpoint_change_penalty']:.2f} [endpoint] "
            f"− {penalties['latency_spike_penalty']:.2f} [gecikme artışı] "
            f"− {penalties['connection_drop_penalty']:.2f} [kopma]) = {fresh_stab_pts:.2f}"
        )

        smart_score = round(
            min(100.0, max(0.0, health_pts + tcp_pts + stab_pts + econ_pts + fresh_stab_pts)),
            2,
        )

        if flags["full_outage_detected"] or smart_score < 60.0:
            tier = "caution"
            tier_label = "Dikkatli İzle"
        elif (
            smart_score >= 80.0
            and not flags["connection_drop_detected"]
            and not flags["latency_spike_detected"]
            and freshness["status"] != "critical_stale"
        ):
            tier = "strong"
            tier_label = "Güçlü TCP Adayı"
        else:
            tier = "candidate"
            tier_label = "Aday"

        positives, warnings = _build_reasons(
            h, freshness, economic_ratio, incentive, protocol_tested, ai_quality_tested
        )

        candidate = {
            "netuid": h["netuid"],
            "subnet_name": (subnet_meta.get(sn) or {}).get("name"),
            "uid": h["uid"],
            "hotkey": h["hotkey"],
            "endpoint": h["endpoint"],
            "endpoint_changed": h["endpoint_changed"],
            "endpoint_verified": endpoint_verified,
            "protocol_tested": protocol_tested,
            "protocol_status": "TEST EDİLDİ" if protocol_tested else "TEST EDİLMEDİ",
            "ai_quality_tested": ai_quality_tested,
            "ai_quality_status": "TEST EDİLDİ" if ai_quality_tested else "TEST EDİLMEDİ",
            "smart_score": smart_score,
            "confidence": confidence,
            "confidence_score": confidence["score"],
            "confidence_level": confidence["level"],
            "confidence_reasons": confidence["reasons"],
            "tier": tier,
            "tier_label": tier_label,
            "reliability_score": h["reliability_score"],
            "health_status": h["health_status"],
            "health_label": h["health_label"],
            "incentive": _round_or_none(incentive, 8),
            "subnet_max_incentive": _round_or_none(max_inc if max_inc > 0 else None, 8),
            "subnet_incentive_ratio": _round_or_none(economic_ratio, 4),
            "record_count": h["record_count"],
            "first_measured_at": h["first_measured_at"],
            "last_measured_at": h["last_measured_at"],
            "connection": h["connection"],
            "latency": h["latency"],
            "recent_trend": h["recent_trend"],
            "flags": h["flags"],
            "anomalies": h["anomalies"],
            "freshness": freshness,
            "selection_reasons": {
                "positive": positives,
                "warnings": warnings,
                "summary": (
                    (positives[0] if positives else "TCP ölçümleri mevcut.")
                    + (f" Uyarı: {warnings[0]}" if warnings else "")
                ),
            },
            "score_breakdown": {
                "formula_version": ALGORITHM_VERSION,
                "formula_text": get_selection_algorithm()["formula_text"],
                "components": [
                    {
                        "key": "health_score",
                        "label": "Miner Sağlık Puanı",
                        "raw_value": _round_or_none(rel_score, 2),
                        "unit": "/ 100",
                        "max_points": WEIGHT_HEALTH,
                        "points": round(health_pts, 2),
                        "calculation": f"{WEIGHT_HEALTH:.0f} × ({rel_score:.2f} / 100) = {health_pts:.2f}",
                    },
                    {
                        "key": "tcp_success",
                        "label": "TCP Bağlantı Başarısı",
                        "raw_value": h["connection"]["success_rate_pct"],
                        "unit": "%",
                        "max_points": WEIGHT_TCP_SUCCESS,
                        "points": round(tcp_pts, 2),
                        "calculation": f"{WEIGHT_TCP_SUCCESS:.0f} × {(sr if sr is not None else 0.0):.4f} = {tcp_pts:.2f}",
                    },
                    {
                        "key": "stability",
                        "label": "Gecikme İstikrarı (CV)",
                        "raw_value": _round_or_none(cv, 4),
                        "unit": "CV",
                        "max_points": WEIGHT_STABILITY,
                        "points": round(stab_pts, 2),
                        "calculation": stab_calc,
                    },
                    {
                        "key": "economic",
                        "label": "Ekonomik Sinyal (Subnet İçi Incentive)",
                        "raw_value": _round_or_none(economic_ratio * 100.0 if economic_ratio is not None else None, 2),
                        "unit": "%",
                        "max_points": WEIGHT_ECONOMIC,
                        "points": round(econ_pts, 2),
                        "calculation": econ_calc,
                    },
                    {
                        "key": "freshness_stability",
                        "label": "Güncellik ve Kararlılık",
                        "raw_value": freshness["age_hours"],
                        "unit": "saat",
                        "max_points": WEIGHT_FRESHNESS_STABILITY,
                        "points": round(fresh_stab_pts, 2),
                        "calculation": fresh_stab_calc,
                    },
                ],
                "penalties": {k: round(v, 2) for k, v in penalties.items()},
                "total_score": smart_score,
            },
            "history_url": f"/api/miners/{h['netuid']}/{h['uid']}/history",
            "health_url": f"/api/miners/{h['netuid']}/{h['uid']}/health",
        }

        eligible_all.append(candidate)
        st["eligible_count"] += 1
        st["candidates"].append(candidate)

    # Sıralama
    sorted_candidates = _sort_candidates(eligible_all, sort_by)
    for idx, item in enumerate(sorted_candidates, start=1):
        item["rank"] = idx

    # Subnet bazlı özet ve sıralama
    subnet_rankings: list[dict[str, Any]] = []
    for sn in sorted(per_subnet_stats.keys()):
        st = per_subnet_stats[sn]
        sn_meta = subnet_meta.get(sn, {})
        sn_sorted = _sort_candidates(st["candidates"], "smart_score")
        for idx, c in enumerate(sn_sorted, start=1):
            c["subnet_rank"] = idx
        subnet_rankings.append({
            "netuid": sn,
            "name": sn_meta.get("name"),
            "state": sn_meta.get("state"),
            "total_miners": st["total_miners"],
            "eligible_count": st["eligible_count"],
            "excluded_insufficient_count": st["excluded_insufficient_count"],
            "excluded_anomaly_count": st["excluded_anomaly_count"],
            "stale_count": st["stale_count"],
            "anomaly_count": st["anomaly_count"],
            "endpoint_changed_count": st["endpoint_changed_count"],
            "connection_drop_count": st["connection_drop_count"],
            "latency_spike_count": st["latency_spike_count"],
            "top_miners": sn_sorted[:10],
        })

    # Genel veri tazeliği uyarısı
    stale_warnings: list[str] = []
    if snapshot_freshness["is_stale"]:
        stale_warnings.append(f"Snapshot: {snapshot_freshness['message']}")
    if history_freshness["is_stale"]:
        stale_warnings.append(f"Ölçüm geçmişi: {history_freshness['message']}")
    elif history_freshness["status"] == "aging":
        stale_warnings.append(f"Ölçüm geçmişi: {history_freshness['message']}")

    any_data_stale = snapshot_freshness["is_stale"] or history_freshness["is_stale"]

    summary = {
        "evaluated_at": eval_now.isoformat(),
        "subnets_analyzed": len(subnet_rankings),
        "subnets_with_miners": sum(1 for s in subnet_rankings if s["total_miners"] > 0),
        "total_miners_analyzed": len(eligible_all) + len(excluded_all),
        "eligible_candidates": len(eligible_all),
        "recommended_count": min(limit, len(sorted_candidates)),
        "strong_candidates": sum(1 for c in eligible_all if c["tier"] == "strong"),
        "candidates": sum(1 for c in eligible_all if c["tier"] == "candidate"),
        "caution_candidates": sum(1 for c in eligible_all if c["tier"] == "caution"),
        "excluded_insufficient_data": sum(
            1 for e in excluded_all if e["exclusion_code"] == "insufficient_data"
        ),
        "excluded_anomalies": sum(
            1 for e in excluded_all if e["exclusion_code"] == "active_anomaly"
        ),
        "stale_miners": sum(s["stale_count"] for s in subnet_rankings),
        "endpoint_changed_miners": sum(s["endpoint_changed_count"] for s in subnet_rankings),
        "connection_drop_miners": sum(s["connection_drop_count"] for s in subnet_rankings),
        "latency_spike_miners": sum(s["latency_spike_count"] for s in subnet_rankings),
        "protocol_tested_miners": sum(
            1 for m in miner_meta.values() if m.get("protocol_tested")
        ),
        "ai_quality_tested_miners": sum(
            1 for m in miner_meta.values() if m.get("ai_quality_tested")
        ),
    }

    return {
        "module": "Akıllı Miner Seçim Motoru",
        "filter": {
            "netuid": netuid,
            "sort_by": sort_by,
            "limit": limit,
            "include_excluded": include_excluded,
            "exclude_anomalies": exclude_anomalies,
            "max_age_hours": max_age_hours,
        },
        "algorithm": get_selection_algorithm(),
        "confidence_policy": {
            "version": "1.0",
            "purpose": "Değerlendirmeyi destekleyen verinin yeterliliği; performans puanı değildir.",
            "levels": {"HIGH": "80-100", "MEDIUM": "60-79.99", "LOW": "0-59.99"},
        },
        "warning": TCP_WARNING,
        "protocol_warning": PROTOCOL_WARNING,
        "data_freshness": {
            "evaluated_at": eval_now.isoformat(),
            "snapshot_generated_at": snapshot.get("generated_at") if isinstance(snapshot, dict) else None,
            "snapshot": snapshot_freshness,
            "latest_history_measured_at": latest_history_ts,
            "history": history_freshness,
            "any_stale": any_data_stale,
            "warnings": stale_warnings,
        },
        "summary": summary,
        "count": len(sorted_candidates[:limit]),
        "top_recommendations": sorted_candidates[:limit],
        "subnet_rankings": subnet_rankings,
        "excluded_summary": {
            "total_excluded": len(excluded_all),
            "insufficient_data": summary["excluded_insufficient_data"],
            "active_anomaly": summary["excluded_anomalies"],
            "policy": (
                f"En az {MIN_RECORDS_FOR_SCORE} geçmiş ölçüm ve "
                f"{MIN_ATTEMPTS_FOR_SCORE} TCP denemesi olmayan miner'lar "
                "öneri listesinden çıkarılır."
            ),
        },
        "excluded_miners": excluded_all if include_excluded else [],
    }
