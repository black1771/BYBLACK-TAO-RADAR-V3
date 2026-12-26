"""BYBLACK TAO RADAR V2 — Yapılandırılabilir TCP Miner Tarama Motoru.

Özellikler:
- Yapılandırılabilir miner sınırı (varsayılan 20, üst sınır 150)
- Sınırlı eş zamanlı bağlantı havuzu (ThreadPoolExecutor + max workers)
- Global hız sınırlayıcı (ağ kaynaklarını aşırı tüketmemek için)
- Güvenli timeout ve bağlantı hatası yönetimi (tek miner hatası taramayı çökertmez)
- Atomik JSON çıktı yazımı ve her taramayı geçmişe (JSONL) kaydetme
- Aynı taramanın geçmişe iki kez kaydedilmesini önleme (batch + history dedupe)
- Canlı ilerleme çıktısı (yüzde, geçen süre, tahmini kalan süre, hata ve tekrar sayısı)

NOT: TCP bağlantı süresi ölçümü yalnızca ağ erişilebilirliğini gösterir;
AI yanıt süresi, protokol uyumluluğu veya model kalitesi ölçümü değildir.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import socket
import statistics
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

# Güvenli varsayılanlar ve sert üst sınırlar
DEFAULT_MAX_MINERS = 20
HARD_MAX_MINERS = 150

DEFAULT_WORKERS = 8
HARD_MAX_WORKERS = 20

DEFAULT_ATTEMPTS = 5
HARD_MAX_ATTEMPTS = 20

DEFAULT_TIMEOUT_SEC = 3.0
MIN_TIMEOUT_SEC = 0.1
MAX_TIMEOUT_SEC = 30.0

DEFAULT_ATTEMPT_DELAY_SEC = 0.4
MAX_ATTEMPT_DELAY_SEC = 10.0

DEFAULT_MAX_RPS = 20.0
MIN_MAX_RPS = 0.5
MAX_MAX_RPS = 100.0

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_PROBE_FILE = BASE_DIR / "data" / "miner_probe.json"
DEFAULT_OUTPUT_FILE = BASE_DIR / "data" / "latency_benchmark.json"
DEFAULT_HISTORY_FILE = BASE_DIR / "data" / "latency_history.jsonl"


@dataclass(frozen=True)
class ScanConfig:
    max_miners: int = DEFAULT_MAX_MINERS
    workers: int = DEFAULT_WORKERS
    attempts: int = DEFAULT_ATTEMPTS
    timeout: float = DEFAULT_TIMEOUT_SEC
    attempt_delay: float = DEFAULT_ATTEMPT_DELAY_SEC
    max_rps: float = DEFAULT_MAX_RPS
    include_unreachable: bool = False
    probe_file: Path = DEFAULT_PROBE_FILE
    output_file: Path = DEFAULT_OUTPUT_FILE
    history_file: Path = DEFAULT_HISTORY_FILE
    scan_id: str | None = None
    dry_run: bool = False
    quiet: bool = False

    def validate(self) -> None:
        if not (1 <= self.max_miners <= HARD_MAX_MINERS):
            raise ValueError(
                f"max_miners 1 ile {HARD_MAX_MINERS} arasında olmalıdır (verilen: {self.max_miners})."
            )
        if not (1 <= self.workers <= HARD_MAX_WORKERS):
            raise ValueError(
                f"workers 1 ile {HARD_MAX_WORKERS} arasında olmalıdır (verilen: {self.workers})."
            )
        if not (1 <= self.attempts <= HARD_MAX_ATTEMPTS):
            raise ValueError(
                f"attempts 1 ile {HARD_MAX_ATTEMPTS} arasında olmalıdır (verilen: {self.attempts})."
            )
        if not (MIN_TIMEOUT_SEC <= self.timeout <= MAX_TIMEOUT_SEC):
            raise ValueError(
                f"timeout {MIN_TIMEOUT_SEC} ile {MAX_TIMEOUT_SEC} sn arasında olmalıdır "
                f"(verilen: {self.timeout})."
            )
        if not (0.0 <= self.attempt_delay <= MAX_ATTEMPT_DELAY_SEC):
            raise ValueError(
                f"attempt_delay 0 ile {MAX_ATTEMPT_DELAY_SEC} sn arasında olmalıdır "
                f"(verilen: {self.attempt_delay})."
            )
        if not (MIN_MAX_RPS <= self.max_rps <= MAX_MAX_RPS):
            raise ValueError(
                f"max_rps {MIN_MAX_RPS} ile {MAX_MAX_RPS} bağlantı/sn arasında olmalıdır "
                f"(verilen: {self.max_rps})."
            )


class RateLimiter:
    """Tüm worker thread'ler arasında global TCP bağlantı hızı sınırlayıcısı."""

    def __init__(self, max_per_sec: float) -> None:
        if max_per_sec <= 0:
            raise ValueError("max_per_sec pozitif olmalıdır.")
        self._min_interval = 1.0 / max_per_sec
        self._lock = threading.Lock()
        self._next_allowed = 0.0

    def wait(self, stop_event: threading.Event | None = None) -> bool:
        """İzin verilen zamana kadar bekler. Durdurulursa False döner."""
        while True:
            if stop_event is not None and stop_event.is_set():
                return False
            with self._lock:
                now = time.monotonic()
                wait_for = self._next_allowed - now
                if wait_for <= 0:
                    self._next_allowed = now + self._min_interval
                    return True
            if stop_event is not None:
                if stop_event.wait(min(wait_for, 0.25)):
                    return False
            else:
                time.sleep(min(wait_for, 0.25))


def parse_endpoint(endpoint: Any) -> tuple[str, int] | None:
    """IPv4, IPv6 ([::1]:8091) veya hostname:port biçimini güvenli ayrıştırır."""
    if not isinstance(endpoint, str):
        return None
    raw = endpoint.strip()
    if not raw or any(ch.isspace() for ch in raw):
        return None
    if raw.startswith("["):
        end_bracket = raw.find("]")
        if end_bracket <= 1 or end_bracket + 2 > len(raw) or raw[end_bracket + 1] != ":":
            return None
        host = raw[1:end_bracket]
        port_str = raw[end_bracket + 2:]
    else:
        if ":" not in raw:
            return None
        host, port_str = raw.rsplit(":", 1)
        if ":" in host:
            return None
    if not host or not port_str.isdigit():
        return None
    port = int(port_str)
    if not (1 <= port <= 65535):
        return None
    return host, port


def classify_error(exc: BaseException) -> str:
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "timeout"
    if isinstance(exc, ConnectionRefusedError):
        return "connection_refused"
    if isinstance(exc, socket.gaierror):
        return "dns_error"
    if isinstance(exc, OSError):
        return "network_error"
    return "unexpected_error"


def _coerce_nonnegative_int(value: Any) -> int | None:
    """JSON içindeki netuid/uid alanlarını güvenli biçimde tam sayıya çevirir."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and value >= 0:
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def load_candidates(
    probe_file: Path,
    max_miners: int = DEFAULT_MAX_MINERS,
    include_unreachable: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """miner_probe.json içinden taranacak benzersiz miner adaylarını seçer."""
    if not (1 <= max_miners <= HARD_MAX_MINERS):
        raise ValueError(f"max_miners 1 ile {HARD_MAX_MINERS} arasında olmalıdır.")
    if not probe_file.exists():
        raise FileNotFoundError(f"Probe dosyası bulunamadı: {probe_file}")

    with probe_file.open(encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise ValueError("Probe JSON biçimi geçersiz: 'results' bir liste olmalıdır.")
    raw_results = data["results"]
    stats = {
        "total_in_probe": len(raw_results),
        "filtered_out": 0,
        "batch_duplicates": 0,
        "invalid_records": 0,
    }

    candidates: list[dict[str, Any]] = []
    for item in raw_results:
        if not isinstance(item, dict):
            stats["invalid_records"] += 1
            continue
        netuid = _coerce_nonnegative_int(item.get("netuid"))
        uid = _coerce_nonnegative_int(item.get("uid"))
        if netuid is None or uid is None:
            stats["invalid_records"] += 1
            continue
        tcp = item.get("tcp") if isinstance(item.get("tcp"), dict) else {}
        status = tcp.get("status")
        if not include_unreachable and status != "open":
            stats["filtered_out"] += 1
            continue
        candidates.append(item)

    def sort_key(x: dict[str, Any]) -> tuple[int, float, int, int]:
        tcp = x.get("tcp") if isinstance(x.get("tcp"), dict) else {}
        is_open = 0 if tcp.get("status") == "open" else 1
        lat = tcp.get("latency_ms")
        lat_val = float(lat) if isinstance(lat, (int, float)) and math.isfinite(float(lat)) else float("inf")
        return (
            is_open,
            lat_val,
            _coerce_nonnegative_int(x["netuid"]),
            _coerce_nonnegative_int(x["uid"]),
        )

    candidates.sort(key=sort_key)

    deduped: list[dict[str, Any]] = []
    seen_keys: set[tuple[int, int]] = set()
    for item in candidates:
        key = (
            _coerce_nonnegative_int(item["netuid"]),
            _coerce_nonnegative_int(item["uid"]),
        )
        if key in seen_keys:
            stats["batch_duplicates"] += 1
            continue
        seen_keys.add(key)
        deduped.append(item)

    selected = deduped[:max_miners]
    stats["unique_eligible"] = len(deduped)
    stats["selected"] = len(selected)
    return selected, stats


def make_history_dedupe_keys(record: dict[str, Any]) -> list[tuple[Any, ...]]:
    """Kayıt için hem scan_id hem içerik bazlı tekilleştirme anahtarları üretir."""
    keys: list[tuple[Any, ...]] = []
    netuid = record.get("netuid")
    uid = record.get("uid")
    scan_id = record.get("scan_id")
    if isinstance(scan_id, str) and scan_id.strip():
        keys.append(("scan_id", scan_id.strip(), netuid, uid))
    keys.append((
        "exact",
        record.get("measured_at"),
        netuid,
        uid,
        record.get("endpoint"),
        record.get("attempts"),
        record.get("success"),
        record.get("median_ms"),
        record.get("min_ms"),
        record.get("max_ms"),
    ))
    return keys


def load_existing_history_keys(history_file: Path) -> tuple[set[tuple[Any, ...]], int]:
    """Mevcut history JSONL dosyasındaki tekilleştirme anahtarlarını okur."""
    keys: set[tuple[Any, ...]] = set()
    skipped_corrupt = 0
    if not history_file.exists():
        return keys, skipped_corrupt

    with history_file.open(encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                item = json.loads(stripped)
            except json.JSONDecodeError:
                skipped_corrupt += 1
                continue
            if not isinstance(item, dict):
                skipped_corrupt += 1
                continue
            for key in make_history_dedupe_keys(item):
                keys.add(key)

    return keys, skipped_corrupt


def append_history_deduped(history_file: Path, records: list[dict[str, Any]]) -> dict[str, int]:
    """Kayıtları geçmişe çift kayıt oluşturmadan güvenli şekilde ekler."""
    history_file.parent.mkdir(parents=True, exist_ok=True)
    existing_keys, corrupt_lines = load_existing_history_keys(history_file)

    appended = 0
    duplicates_skipped = 0

    with history_file.open("a", encoding="utf-8") as f:
        for item in records:
            item_keys = make_history_dedupe_keys(item)
            if any(k in existing_keys for k in item_keys):
                duplicates_skipped += 1
                continue
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
            for k in item_keys:
                existing_keys.add(k)
            appended += 1
        f.flush()

    return {
        "appended": appended,
        "duplicates_skipped": duplicates_skipped,
        "corrupt_existing_lines": corrupt_lines,
    }


def write_json_atomic(path: Path, payload: Any) -> None:
    """JSON dosyasını yarım/bozuk kalmayacak şekilde atomik yazar."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def benchmark_single_miner(
    miner: dict[str, Any],
    *,
    scan_time: str,
    scan_id: str,
    attempts: int = DEFAULT_ATTEMPTS,
    timeout: float = DEFAULT_TIMEOUT_SEC,
    attempt_delay: float = DEFAULT_ATTEMPT_DELAY_SEC,
    rate_limiter: RateLimiter | None = None,
    stop_event: threading.Event | None = None,
    connector: Callable[..., Any] = socket.create_connection,
) -> dict[str, Any]:
    """Tek bir miner'ı güvenli şekilde ölçer; hiçbir bağlantı hatasını dışarı fırlatmaz."""
    endpoint = miner.get("endpoint")
    parsed = parse_endpoint(endpoint)
    samples: list[float] = []
    error_types: dict[str, int] = {}
    attempts_done = 0

    if parsed is None:
        error_types["invalid_endpoint"] = 1
        return {
            "scan_id": scan_id,
            "measured_at": scan_time,
            "netuid": int(miner["netuid"]),
            "uid": int(miner["uid"]),
            "endpoint": endpoint,
            "incentive": miner.get("incentive"),
            "success": 0,
            "attempts": attempts,
            "median_ms": None,
            "min_ms": None,
            "max_ms": None,
            "mean_ms": None,
            "errors": attempts,
            "error_types": error_types,
        }

    host, port = parsed
    for attempt_idx in range(attempts):
        if stop_event is not None and stop_event.is_set():
            break
        if rate_limiter is not None and not rate_limiter.wait(stop_event):
            break

        attempts_done += 1
        start = time.perf_counter()
        try:
            with connector((host, port), timeout=timeout):
                samples.append((time.perf_counter() - start) * 1000.0)
        except Exception as exc:
            kind = classify_error(exc)
            error_types[kind] = error_types.get(kind, 0) + 1

        if attempt_delay > 0 and attempt_idx < attempts - 1:
            if stop_event is not None:
                if stop_event.wait(attempt_delay):
                    break
            else:
                time.sleep(attempt_delay)

    # Gerçekleşen bağlantı denemelerini say; iptalden sonra hiç başlamayanlar
    # yapılmış deneme/hata olarak raporlanmamalıdır.
    effective_attempts = attempts_done
    error_count = max(0, effective_attempts - len(samples))

    return {
        "scan_id": scan_id,
        "measured_at": scan_time,
        "netuid": int(miner["netuid"]),
        "uid": int(miner["uid"]),
        "endpoint": endpoint,
        "incentive": miner.get("incentive"),
        "success": len(samples),
        "attempts": effective_attempts,
        "median_ms": round(statistics.median(samples), 2) if samples else None,
        "min_ms": round(min(samples), 2) if samples else None,
        "max_ms": round(max(samples), 2) if samples else None,
        "mean_ms": round(statistics.fmean(samples), 2) if samples else None,
        "errors": error_count,
        "error_types": error_types,
    }


def format_progress_line(
    completed: int,
    total: int,
    result: dict[str, Any],
    elapsed_sec: float,
    error_miners: int,
) -> str:
    pct = (completed / total * 100.0) if total > 0 else 100.0
    eta_sec = (elapsed_sec / completed) * (total - completed) if completed > 0 else 0.0
    med = result.get("median_ms")
    med_txt = f"{med:6.2f} ms" if med is not None else "    HATA "
    return (
        f"[{completed:3}/{total:3} | {pct:5.1f}%] "
        f"SN {result['netuid']:3} UID {result['uid']:3} | "
        f"{result['success']}/{result['attempts']} | "
        f"MEDYAN {med_txt} | "
        f"geçen: {elapsed_sec:5.1f}s | kalan≈{eta_sec:5.1f}s | "
        f"ulaşılamayan: {error_miners}"
    )


def run_benchmark(
    config: ScanConfig,
    *,
    connector: Callable[..., Any] = socket.create_connection,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
    scan_time: str | None = None,
) -> dict[str, Any]:
    """Yapılandırılmış TCP latency taramasını güvenli ve kontrollü çalıştırır."""
    config.validate()

    candidates, load_stats = load_candidates(
        config.probe_file,
        max_miners=config.max_miners,
        include_unreachable=config.include_unreachable,
    )

    resolved_scan_time = scan_time or datetime.now(timezone.utc).isoformat()
    resolved_scan_id = config.scan_id or f"scan-{resolved_scan_time}"

    if config.dry_run:
        return {
            "dry_run": True,
            "scan_id": resolved_scan_id,
            "measured_at": resolved_scan_time,
            "config": {
                "max_miners": config.max_miners,
                "workers": config.workers,
                "attempts": config.attempts,
                "timeout": config.timeout,
                "attempt_delay": config.attempt_delay,
                "max_rps": config.max_rps,
                "include_unreachable": config.include_unreachable,
            },
            "load_stats": load_stats,
            "selected_count": len(candidates),
            "results": [],
            "history": {"appended": 0, "duplicates_skipped": 0, "corrupt_existing_lines": 0},
            "interrupted": False,
            "elapsed_sec": 0.0,
        }

    total = len(candidates)
    worker_count = max(1, min(config.workers, total if total > 0 else 1))
    rate_limiter = RateLimiter(config.max_rps)
    stop_event = threading.Event()
    started = time.monotonic()

    results_by_idx: dict[int, dict[str, Any]] = {}
    completed = 0
    error_miners = 0
    interrupted = False

    def _safe_worker(idx: int, miner: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        try:
            res = benchmark_single_miner(
                miner,
                scan_time=resolved_scan_time,
                scan_id=resolved_scan_id,
                attempts=config.attempts,
                timeout=config.timeout,
                attempt_delay=config.attempt_delay,
                rate_limiter=rate_limiter,
                stop_event=stop_event,
                connector=connector,
            )
            return idx, res
        except Exception as exc:  # Son savunma hattı: tek miner asla havuzu çökertmez
            return idx, {
                "scan_id": resolved_scan_id,
                "measured_at": resolved_scan_time,
                "netuid": int(miner.get("netuid", -1)),
                "uid": int(miner.get("uid", -1)),
                "endpoint": miner.get("endpoint"),
                "incentive": miner.get("incentive"),
                "success": 0,
                "attempts": config.attempts,
                "median_ms": None,
                "min_ms": None,
                "max_ms": None,
                "mean_ms": None,
                "errors": config.attempts,
                "error_types": {classify_error(exc): config.attempts},
            }

    if total > 0:
        executor = ThreadPoolExecutor(max_workers=worker_count)
        future_map = {
            executor.submit(_safe_worker, idx, miner): idx
            for idx, miner in enumerate(candidates)
        }
        try:
            for future in as_completed(future_map):
                idx, res = future.result()
                results_by_idx[idx] = res
                completed += 1
                if res["success"] == 0:
                    error_miners += 1
                elapsed = time.monotonic() - started
                if not config.quiet:
                    print(
                        format_progress_line(completed, total, res, elapsed, error_miners),
                        flush=True,
                    )
                if progress_callback is not None:
                    progress_callback({
                        "completed": completed,
                        "total": total,
                        "percent": round(completed / total * 100.0, 1),
                        "elapsed_sec": round(elapsed, 2),
                        "error_miners": error_miners,
                        "result": res,
                    })
        except KeyboardInterrupt:
            interrupted = True
            stop_event.set()
            if not config.quiet:
                print("\nTarama kullanıcı tarafından durduruldu; tamamlanan kayıtlar kaydediliyor...", flush=True)
            for fut in future_map:
                fut.cancel()
        finally:
            executor.shutdown(wait=True, cancel_futures=interrupted)

    ordered_results = [results_by_idx[i] for i in sorted(results_by_idx)]
    write_json_atomic(config.output_file, ordered_results)
    history_stats = append_history_deduped(config.history_file, ordered_results)

    elapsed_total = round(time.monotonic() - started, 3)
    reachable_miners = sum(1 for r in ordered_results if r["success"] > 0)
    total_errors = sum(r["errors"] for r in ordered_results)

    error_breakdown: dict[str, int] = {}
    for r in ordered_results:
        for kind, count in (r.get("error_types") or {}).items():
            error_breakdown[kind] = error_breakdown.get(kind, 0) + count

    return {
        "dry_run": False,
        "scan_id": resolved_scan_id,
        "measured_at": resolved_scan_time,
        "config": {
            "max_miners": config.max_miners,
            "workers": worker_count,
            "attempts": config.attempts,
            "timeout": config.timeout,
            "attempt_delay": config.attempt_delay,
            "max_rps": config.max_rps,
            "include_unreachable": config.include_unreachable,
        },
        "load_stats": load_stats,
        "selected_count": total,
        "completed_count": len(ordered_results),
        "reachable_miners": reachable_miners,
        "unreachable_miners": len(ordered_results) - reachable_miners,
        "total_errors": total_errors,
        "error_breakdown": error_breakdown,
        "results": ordered_results,
        "history": history_stats,
        "interrupted": interrupted,
        "elapsed_sec": elapsed_total,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="BYBLACK TAO RADAR V2 — Yapılandırılabilir TCP miner tarama motoru"
    )
    parser.add_argument(
        "--max-miners",
        type=int,
        default=DEFAULT_MAX_MINERS,
        help=f"Taranacak maksimum miner sayısı (varsayılan: {DEFAULT_MAX_MINERS}, üst sınır: {HARD_MAX_MINERS})",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help=f"Eş zamanlı bağlantı worker sayısı (varsayılan: {DEFAULT_WORKERS}, üst sınır: {HARD_MAX_WORKERS})",
    )
    parser.add_argument(
        "--attempts",
        type=int,
        default=DEFAULT_ATTEMPTS,
        help=f"Miner başına TCP deneme sayısı (varsayılan: {DEFAULT_ATTEMPTS}, üst sınır: {HARD_MAX_ATTEMPTS})",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SEC,
        help=f"Bağlantı zaman aşımı saniye (varsayılan: {DEFAULT_TIMEOUT_SEC})",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=DEFAULT_ATTEMPT_DELAY_SEC,
        help=f"Aynı miner'ın iki denemesi arası bekleme saniye (varsayılan: {DEFAULT_ATTEMPT_DELAY_SEC})",
    )
    parser.add_argument(
        "--max-rps",
        type=float,
        default=DEFAULT_MAX_RPS,
        help=f"Global maksimum TCP bağlantı/saniye limiti (varsayılan: {DEFAULT_MAX_RPS})",
    )
    parser.add_argument(
        "--scan-id",
        type=str,
        default=None,
        help="Tekrar çalıştırmada çift kaydı önlemek için opsiyonel tarama kimliği",
    )
    parser.add_argument(
        "--probe-file",
        type=Path,
        default=DEFAULT_PROBE_FILE,
        help="Kaynak miner probe JSON dosyası",
    )
    parser.add_argument(
        "--output-file",
        type=Path,
        default=DEFAULT_OUTPUT_FILE,
        help="Benchmark çıktı JSON dosyası",
    )
    parser.add_argument(
        "--history-file",
        type=Path,
        default=DEFAULT_HISTORY_FILE,
        help="Geçmiş JSONL dosyası",
    )
    parser.add_argument(
        "--include-unreachable",
        action="store_true",
        help="Önceki probe'da unreachable olan miner'ları da dene",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Ağ bağlantısı açmadan ve dosya yazmadan tarama planını göster",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Satır bazlı ilerleme çıktısını gizle",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    config = ScanConfig(
        max_miners=args.max_miners,
        workers=args.workers,
        attempts=args.attempts,
        timeout=args.timeout,
        attempt_delay=args.delay,
        max_rps=args.max_rps,
        include_unreachable=args.include_unreachable,
        probe_file=args.probe_file,
        output_file=args.output_file,
        history_file=args.history_file,
        scan_id=args.scan_id,
        dry_run=args.dry_run,
        quiet=args.quiet,
    )

    try:
        summary = run_benchmark(config)
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"HATA: {exc}")
        return 2

    if summary["dry_run"]:
        print("\n===== DRY-RUN TARAMA PLANI =====")
        print("Scan ID:", summary["scan_id"])
        print("Probe toplam kayıt:", summary["load_stats"]["total_in_probe"])
        print("Seçilen benzersiz miner:", summary["selected_count"])
        print("Worker / max_rps:", summary["config"]["workers"], "/", summary["config"]["max_rps"])
        print("Deneme / timeout / delay:", summary["config"]["attempts"], "/", summary["config"]["timeout"], "/", summary["config"]["attempt_delay"])
        print("Ağ bağlantısı açılmadı ve dosya yazılmadı.")
        return 0

    print("\n===== TARAMA ÖZETİ =====")
    print("Scan ID:", summary["scan_id"])
    print(f"Tamamlanan: {summary['completed_count']}/{summary['selected_count']}")
    print(f"Erişilebilir: {summary['reachable_miners']} | Ulaşılamayan: {summary['unreachable_miners']}")
    print(f"Toplam deneme hatası: {summary['total_errors']} | Dağılım: {summary['error_breakdown']}")
    print(
        f"Geçmişe eklenen: {summary['history']['appended']} | "
        f"Çift kayıt atlanan: {summary['history']['duplicates_skipped']}"
    )
    print(f"Süre: {summary['elapsed_sec']} sn | Kaydedildi: {config.output_file}")
    if summary["interrupted"]:
        print("Durum: Kullanıcı tarafından durduruldu (kısmi sonuçlar güvenli şekilde kaydedildi).")
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
