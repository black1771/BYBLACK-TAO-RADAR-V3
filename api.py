import heapq
from collections import deque
import json
from datetime import datetime, timezone
from itertools import count
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from confidence_score import calculate_confidence

from miner_health import _to_finite_float, _to_nonneg_int, build_health_report, build_single_miner_health
from smart_selector import (
    DEFAULT_STALE_HOURS,
    VALID_SORT_FIELDS,
    build_smart_selection,
)
from v5.backtesting import walk_forward_backtest
from v5.reporting import build_reliability_report, load_history_records
from v5.probability_walk_forward import walk_forward_probability

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data" / "radar_snapshot_20261226.json"
HISTORY_FILE = BASE_DIR / "data" / "latency_history_20261226.jsonl"

app = FastAPI(
    title="BYBLACK TAO RADAR",
    description="Bittensor subnet and miner monitoring API",
    version="1.2.0"
)

def _history_timestamp_key(value):
    """Convert an ISO-8601 timestamp to a UTC epoch for chronological ordering."""
    if not isinstance(value, str) or not value.strip():
        return float("-inf")
    raw_timestamp = value.strip()
    if raw_timestamp.endswith("Z"):
        raw_timestamp = raw_timestamp[:-1] + "+00:00"
    try:
        parsed_timestamp = datetime.fromisoformat(raw_timestamp)
        if parsed_timestamp.tzinfo is None:
            parsed_timestamp = parsed_timestamp.replace(tzinfo=timezone.utc)
        return parsed_timestamp.timestamp()
    except (ValueError, OverflowError, OSError):
        return float("-inf")


def _build_health_report(data):
    try:
        return build_health_report(data, HISTORY_FILE)
    except (OSError, UnicodeDecodeError) as exc:
        raise HTTPException(503, "Miner history is unreadable") from exc


def _build_smart_selection(*args, **kwargs):
    try:
        return build_smart_selection(*args, **kwargs)
    except (OSError, UnicodeDecodeError) as exc:
        raise HTTPException(503, "Miner history is unreadable") from exc


def get_data():
    if not DATA_FILE.exists():
        raise HTTPException(503, "Radar snapshot not found")

    try:
        with DATA_FILE.open(encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(503, "Radar snapshot is unreadable or invalid") from exc

    if not isinstance(data, dict):
        raise HTTPException(503, "Radar snapshot has an invalid structure")
    if not isinstance(data.get("miners"), list) or not isinstance(data.get("subnets"), list):
        raise HTTPException(503, "Radar snapshot is missing miners or subnets lists")
    return data

@app.get("/")
def root():
    return {
        "project": "BYBLACK TAO RADAR",
        "version": "1.2.0",
        "status": "online",
        "docs": "/docs"
    }

@app.get("/health")
def health():
    return {"status": "healthy"}

@app.get("/api/summary")
def summary():
    data = get_data()
    return {
        "project": data["project"],
        "version": data["version"],
        "network": data["network"],
        "generated_at": data["generated_at"],
        "statistics": data["statistics"]
    }

@app.get("/api/subnets")
def list_subnets(
    search: str = "",
    limit: int = Query(50, ge=1, le=200)
):
    data = get_data()
    items = data["subnets"]

    if search:
        q = search.lower()
        items = [
            s for s in items
            if q in str(s.get("name") or "").lower()
            or q in str(s["netuid"])
        ]

    return {"count": len(items), "results": items[:limit]}

@app.get("/api/subnets/{netuid}")
def subnet_detail(netuid: int):
    data = get_data()

    for subnet in data["subnets"]:
        if subnet["netuid"] == netuid:
            miners = [
                m for m in data["miners"]
                if m["netuid"] == netuid
            ]
            return {"subnet": subnet, "miners": miners}

    raise HTTPException(404, "Subnet not found")

@app.get("/api/miners")
def list_miners(
    netuid: int | None = None,
    limit: int = Query(50, ge=1, le=200)
):
    data = get_data()
    items = data["miners"]

    if netuid is not None:
        items = [m for m in items if m["netuid"] == netuid]

    return {"count": len(items), "results": items[:limit]}

@app.get("/api/miners/top")
def top_miners(
    limit: int = Query(10, ge=1, le=50)
):
    data = get_data()

    items = [
        m for m in data["miners"]
        if m.get("benchmark")
        and m["benchmark"].get("median_ms") is not None
    ]

    items.sort(key=lambda m: m["benchmark"]["median_ms"])

    return {
        "ranking_basis": "TCP median latency",
        "warning": "Not AI response latency or model quality.",
        "results": items[:limit]
    }

VALID_HEALTH_STATUSES = {"healthy", "watch", "degraded", "insufficient_data"}

@app.get("/api/miners/health")
def miners_health(
    netuid: int | None = None,
    status: str | None = None,
    only_scored: bool = False,
    only_anomalies: bool = False,
    limit: int = Query(150, ge=1, le=500)
):
    if status is not None and status not in VALID_HEALTH_STATUSES:
        raise HTTPException(
            400,
            f"Invalid status filter. Expected one of: {', '.join(sorted(VALID_HEALTH_STATUSES))}"
        )

    data = get_data()
    report = _build_health_report(data)
    items = report["results"]

    if netuid is not None:
        items = [m for m in items if m["netuid"] == netuid]
    if status is not None:
        items = [m for m in items if m["health_status"] == status]
    if only_scored:
        items = [m for m in items if m["has_sufficient_data"]]
    if only_anomalies:
        items = [m for m in items if m["flags"]["anomaly_detected"]]

    return {
        **report,
        "count": len(items),
        "results": items[:limit],
    }

@app.get("/api/miners/smart-selection")
def miners_smart_selection(
    netuid: int | None = None,
    sort_by: str = "smart_score",
    limit: int = Query(10, ge=1, le=200),
    include_excluded: bool = False,
    exclude_anomalies: bool = False,
    max_age_hours: float = Query(DEFAULT_STALE_HOURS, gt=0, le=8760),
):
    if sort_by not in VALID_SORT_FIELDS:
        raise HTTPException(
            400,
            f"Invalid sort_by value. Expected one of: {', '.join(sorted(VALID_SORT_FIELDS))}"
        )

    data = get_data()
    return _build_smart_selection(
        data,
        HISTORY_FILE,
        netuid=netuid,
        sort_by=sort_by,
        limit=limit,
        include_excluded=include_excluded,
        exclude_anomalies=exclude_anomalies,
        max_age_hours=max_age_hours,
    )

@app.get("/api/miners/smart-selection/subnets/{netuid}")
def subnet_smart_selection(
    netuid: int,
    sort_by: str = "smart_score",
    limit: int = Query(10, ge=1, le=200),
    include_excluded: bool = False,
    exclude_anomalies: bool = False,
    max_age_hours: float = Query(DEFAULT_STALE_HOURS, gt=0, le=8760),
):
    if sort_by not in VALID_SORT_FIELDS:
        raise HTTPException(
            400,
            f"Invalid sort_by value. Expected one of: {', '.join(sorted(VALID_SORT_FIELDS))}"
        )

    data = get_data()
    has_subnet = any(s.get("netuid") == netuid for s in data.get("subnets", []))
    has_miner = any(m.get("netuid") == netuid for m in data.get("miners", []))
    if not has_subnet and not has_miner:
        raise HTTPException(404, "Subnet not found")

    return _build_smart_selection(
        data,
        HISTORY_FILE,
        netuid=netuid,
        sort_by=sort_by,
        limit=limit,
        include_excluded=include_excluded,
        exclude_anomalies=exclude_anomalies,
        max_age_hours=max_age_hours,
    )

@app.get("/api/miners/risk-alerts")
def miner_risk_alerts(
    netuid: int | None = None,
    confidence_below: float = Query(60.0, ge=0, le=100),
    max_age_hours: float = Query(DEFAULT_STALE_HOURS, gt=0, le=8760),
    limit: int = Query(100, ge=1, le=500),
):
    """Evidence and telemetry risk flags; not a prediction of miner failure."""
    data = get_data()
    # Risk alerts must cover every miner, not only an arbitrary first 200.
    # The snapshot itself bounds the candidate population for this request.
    report = _build_smart_selection(
        data, HISTORY_FILE, netuid=netuid, sort_by="confidence_score",
        limit=max(1, len(data.get("miners", []))), include_excluded=True,
        exclude_anomalies=False, max_age_hours=max_age_hours,
    )
    alerts = []
    for miner in report.get("top_recommendations", []):
        reasons = []
        score = miner.get("confidence_score")
        if isinstance(score, (int, float)) and score < confidence_below:
            reasons.append(f"Confidence Score düşük: {score:.2f} < {confidence_below:.2f}")
        flags = miner.get("flags") or {}
        if flags.get("anomaly_detected"):
            reasons.append("Ölçüm anomalisi")
        if flags.get("connection_drop_detected"):
            reasons.append("TCP bağlantı kopması")
        if flags.get("latency_spike_detected"):
            reasons.append("TCP gecikme artışı")
        if miner.get("endpoint_changed"):
            reasons.append("Endpoint değişikliği")
        if (miner.get("freshness") or {}).get("is_stale"):
            reasons.append("Ölçüm verisi eski")
        if miner.get("health_status") in ("degraded", "watch"):
            reasons.append(f"Sağlık durumu: {miner.get('health_label') or miner.get('health_status')}")
        if reasons:
            alerts.append({
                "netuid": miner.get("netuid"), "uid": miner.get("uid"),
                "subnet_name": miner.get("subnet_name"),
                "confidence_score": score, "smart_score": miner.get("smart_score"),
                "health_status": miner.get("health_status"),
                "severity": "high" if len(reasons) >= 3 or (isinstance(score, (int, float)) and score < 40) else "warning",
                "reasons": reasons,
                "detail_url": f"/api/miners/{miner.get('netuid')}/{miner.get('uid')}",
            })
    for miner in report.get("excluded_miners", []):
        reasons = [miner.get("exclusion_reason") or "Yetersiz ölçüm verisi"]
        score = miner.get("confidence_score")
        if isinstance(score, (int, float)) and score < confidence_below:
            reasons.append(f"Confidence Score düşük: {score:.2f} < {confidence_below:.2f}")
        if (miner.get("freshness") or {}).get("is_stale"):
            reasons.append("Ölçüm verisi eski")
        alerts.append({
            "netuid": miner.get("netuid"), "uid": miner.get("uid"),
            "subnet_name": None, "confidence_score": score,
            "smart_score": None, "health_status": miner.get("health_status"),
            "severity": "high" if isinstance(score, (int, float)) and score < 40 else "warning",
            "reasons": reasons,
            "detail_url": f"/api/miners/{miner.get('netuid')}/{miner.get('uid')}",
        })
    alerts.sort(key=lambda item: (0 if item["severity"] == "high" else 1,
                                  item["confidence_score"] if item["confidence_score"] is not None else 101))
    return {
        "count": len(alerts[:limit]), "total_alerts": len(alerts),
        "confidence_threshold": confidence_below,
        "results": alerts[:limit],
        "note": "Uyarılar veri güveni ve gözlenen TCP/sağlık sinyalleridir; miner arızası veya AI kalitesi tahmini değildir.",
    }


V5_HISTORY_FILE = BASE_DIR / "data" / "v5_probe_history.jsonl"
V5_LIVE_HISTORY_FILE = BASE_DIR / "data" / "v5_live_probe_history.jsonl"


def _load_v5_history():
    sources = [p for p in (HISTORY_FILE, V5_HISTORY_FILE, V5_LIVE_HISTORY_FILE) if p.exists()]
    if not sources:
        raise HTTPException(503, "Miner history not found")
    records = []
    stats = {
        "valid_object_lines": 0,
        "malformed_lines": 0,
        "non_object_lines": 0,
    }
    try:
        for source in sources:
            rows, counts = load_history_records(source)
            records.extend(rows)
            for key in stats:
                stats[key] += counts[key]
        return records, stats
    except (OSError, UnicodeDecodeError) as exc:
        raise HTTPException(503, "Miner history is unreadable") from exc


@app.get("/api/v5/miners/reliability")
def v5_miners_reliability(
    netuid: int | None = None,
    min_observations: int = Query(8, ge=2, le=1000),
    recent_window: int = Query(8, ge=2, le=1000),
    limit: int = Query(200, ge=1, le=500),
):
    """Return V5 evidence-based TCP reliability assessments by miner."""
    records, input_stats = _load_v5_history()
    report = build_reliability_report(
        records,
        netuid=netuid,
        min_observations=min_observations,
        recent_window=recent_window,
        limit=limit,
    )
    return {**report, "input": input_stats}


@app.get("/api/v5/backtesting")
def v5_backtesting(
    netuid: int | None = None,
    risk_threshold: int = Query(35, ge=0, le=100),
):
    """Return walk-forward evaluation using only prior aggregate scans."""
    records, input_stats = _load_v5_history()
    if netuid is not None:
        records = [row for row in records if row.get("netuid") == netuid]
    report = walk_forward_backtest(records, risk_threshold=risk_threshold)
    return {**report, "netuid_filter": netuid, "input": input_stats}




@app.get("/api/v5/probability-monitor")
def v5_probability_monitor(
    netuid: int | None = None,
    limit: int = Query(100, ge=1, le=500),
):
    """Live walk-forward scan-failure probability monitoring."""
    records, input_stats = _load_v5_history()

    if netuid is not None:
        records = [row for row in records if row.get("netuid") == netuid]

    report = walk_forward_probability(records)
    predictions = report["predictions"]

    return {
        "model": report["model"],
        "status": report["status"],
        "prior": report["prior"],
        "record_count": report["record_count"],
        "rejected_record_count": report["rejected_record_count"],
        "metrics": report["metrics"],
        "latest_predictions": predictions[-limit:],
        "input": input_stats,
        "limitations": report["assumptions"],
    }


@app.get("/api/miners/{netuid}/{uid}")
def miner_detail(netuid: int, uid: int):
    data = get_data()

    for miner in data["miners"]:
        if miner["netuid"] == netuid and miner["uid"] == uid:
            return miner

    raise HTTPException(404, "Miner not found")

@app.get("/dashboard")
def dashboard():
    return FileResponse(BASE_DIR / "dashboard.html")

@app.get("/smart-selection")
def smart_selection_page():
    return FileResponse(BASE_DIR / "smart_selection.html")

@app.get("/api/miners/{netuid}/{uid}/history")
def miner_history(
    netuid: int,
    uid: int,
    limit: int = Query(100, ge=1, le=1000)
):
    if not HISTORY_FILE.exists():
        return {
            "netuid": netuid,
            "uid": uid,
            "count": 0,
            "results": []
        }

    # Keep memory bounded by `limit` even when the JSONL history grows large.
    # Normalize ISO-8601 offsets before comparing timestamps; lexical ordering
    # is not chronological when records use different UTC offsets.
    newest = []
    sequence = count()
    matched_count = 0

    try:
        with HISTORY_FILE.open(encoding="utf-8") as f:
            for line in f:
                try:
                    item = json.loads(line)
                except (json.JSONDecodeError, TypeError):
                    continue

                if not isinstance(item, dict):
                    continue
                if item.get("netuid") != netuid or item.get("uid") != uid:
                    continue

                matched_count += 1
                timestamp_key = _history_timestamp_key(item.get("measured_at"))
                entry = (timestamp_key, next(sequence), item)
                if len(newest) < limit:
                    heapq.heappush(newest, entry)
                elif entry > newest[0]:
                    heapq.heapreplace(newest, entry)
    except (OSError, UnicodeDecodeError) as exc:
        raise HTTPException(503, "Miner history is unreadable") from exc

    results = [entry[2] for entry in sorted(newest, key=lambda x: (x[0], x[1]))]

    return {
        "netuid": netuid,
        "uid": uid,
        "count": matched_count,
        "results": results
    }


@app.get("/api/miners/{netuid}/{uid}/confidence-history")
def miner_confidence_history(netuid: int, uid: int, limit: int = Query(100, ge=1, le=1000)):
    """Return cumulative evidence-confidence estimates across recorded scans.

    These are reconstructed estimates, not persisted historical scores. Each
    point evaluates the evidence available up to that measurement; freshness
    is treated as fresh at the measurement instant.
    """
    if not HISTORY_FILE.exists():
        return {
            "netuid": netuid, "uid": uid, "count": 0, "results": [],
            "basis": "cumulative_measurement_evidence",
            "note": "Geçmiş ölçüm kaydı bulunamadı.",
        }

    records = []
    try:
        with HISTORY_FILE.open(encoding="utf-8") as f:
            for line in f:
                try:
                    item = json.loads(line)
                except (json.JSONDecodeError, TypeError):
                    continue
                if not isinstance(item, dict):
                    continue
                if item.get("netuid") == netuid and item.get("uid") == uid:
                    records.append(item)
    except (OSError, UnicodeDecodeError) as exc:
        raise HTTPException(503, "Miner history is unreadable") from exc

    # Keep the full series for cumulative calculations; limit only the response tail.
    # Use UTC chronology; lexical ISO strings misorder mixed UTC offsets.
    records.sort(key=lambda item: _history_timestamp_key(item.get("measured_at")))

    snapshot = get_data()
    miner = next(
        (m for m in snapshot.get("miners", [])
         if m.get("netuid") == netuid and m.get("uid") == uid),
        None,
    )
    if miner is None:
        raise HTTPException(404, "Miner not found")

    cumulative_records = 0
    cumulative_attempts = 0
    cumulative_valid = 0
    # Keep only the response tail; cumulative counters and trend still use
    # every chronologically ordered record.
    results = deque(maxlen=limit)
    first_score = None
    latest_score = None
    for item in records:
        cumulative_records += 1
        attempts = _to_nonneg_int(item.get("attempts"))
        if attempts is not None and attempts > 0:
            cumulative_attempts += attempts
        if any(
            _to_finite_float(item.get(key)) is not None
            for key in ("median_ms", "run_median_ms", "run_mean_ms")
        ):
            cumulative_valid += 1

        confidence = calculate_confidence(
            record_count=cumulative_records,
            total_attempts=cumulative_attempts,
            valid_latency_records=cumulative_valid,
            freshness={
                "status": "fresh", "label": "Güncel (ölçüm anında)",
                "is_stale": False, "age_hours": 0.0, "penalty": 0.0,
            },
            # Current snapshot flags have no historical timestamps. Do not
            # retroactively award protocol/AI-quality evidence to old records.
            protocol_tested=False,
            ai_quality_tested=False,
        )
        current_score = confidence["score"]
        if first_score is None:
            first_score = current_score
        latest_score = current_score
        results.append({
            "measured_at": item.get("measured_at"),
            "record_count": cumulative_records,
            "total_attempts": cumulative_attempts,
            "confidence_score": current_score,
            "confidence_level": confidence["level"],
            "confidence_reasons": confidence["reasons"],
        })

    # Trend uses the full history even though only the response tail is kept.
    score_change = (
        round(latest_score - first_score, 2)
        if first_score is not None and latest_score is not None
        else None
    )
    results = list(results)
    trend = (
        "improving" if score_change is not None and score_change >= 5.0
        else "declining" if score_change is not None and score_change <= -5.0
        else "stable" if score_change is not None
        else "insufficient_history"
    )
    return {
        "netuid": netuid,
        "uid": uid,
        "count": cumulative_records,
        "results": results,
        "trend": trend,
        "first_confidence_score": first_score,
        "latest_confidence_score": latest_score,
        "confidence_change": score_change,
        "confidence_loss_detected": trend == "declining",
        "basis": "cumulative_measurement_evidence",
        "historical_estimate": True,
        "note": (
            "Geçmiş puanlar, her ölçüm anına kadar biriken kayıt ve TCP denemeleriyle "
            "yeniden oluşturulmuş tahminlerdir; o tarihte saklanmış gerçek skorlar değildir. "
            "Tazelik, her ölçüm kendi anında güncel kabul edilerek hesaplanır. "
            "Protokol ve AI kalite testlerinin tarihçesi saklanmadığından geçmiş puanlara bu puanlar eklenmez. "
            "Kümülatif puan geçmişi veri birikimini gösterir; tek başına düşüş alarmı değildir. "
            "Anlık riskler /api/miners/risk-alerts uç noktasında güncel sinyallerle hesaplanır."
        ),
    }

@app.get("/api/miners/{netuid}/{uid}/health")
def miner_health_detail(netuid: int, uid: int):
    data = get_data()
    try:
        detail = build_single_miner_health(data, HISTORY_FILE, netuid, uid)
    except (OSError, UnicodeDecodeError) as exc:
        raise HTTPException(503, "Miner history is unreadable") from exc
    if detail is None:
        raise HTTPException(404, "Miner not found")
    return detail
