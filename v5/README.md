# V5 Miner Reliability Engine

V5 adds an evidence-aware TCP reliability analysis, walk-forward backtesting,
JSONL reporting, FastAPI endpoints, and a dashboard panel to BYBLACK TAO RADAR.
It consumes the existing V3 aggregate scan history without changing the V3 or V4
analysis paths.

## Measurement boundary

- TCP probes measure endpoint reachability and TCP connection-establishment time.
  They do not measure inference latency, protocol correctness, validator quality,
  or model quality.
- `risk_score` is a 0–100 heuristic score, not a calibrated failure probability.
- `confidence_level` is a descriptive sample-count label, not a statistical
  confidence interval.
- V3 aggregate scans remain one observation each. Individual attempts are never
  expanded into pseudo-independent observations.

## Reliability analysis

```python
from v5.miner_reliability_engine import analyze_reliability

observations = [
    {"timestamp": "2026-12-28T00:00:00Z", "success": True, "latency_ms": 32.5},
    {"timestamp": "2026-12-28T00:01:00Z", "success": False, "latency_ms": None},
]
result = analyze_reliability(observations, min_observations=2, recent_window=2)
print(result.to_dict())
```

Observations are validated, normalized to UTC, and sorted chronologically.
Failed probes remain in their original observation windows and have
`latency_ms=None`.

### Risk components

| Component | Weight | Meaning |
|---|---:|---|
| Failure ratio | 60% | Failed probes in the recent window |
| Latency instability | 25% | Population coefficient of variation of successful recent probes |
| Latency degradation | 15% | Positive median-latency increase versus the preceding equal-sized window |

Only measurable components participate in the weighted score; their weights are
renormalized to sum to 100%. Missing evidence is not silently treated as a
zero-risk measurement.

### Assessment quality

- `complete`: all three risk components were measurable.
- `partial`: two components were measurable.
- `limited`: only the failure-ratio component was measurable. A numeric score is
  retained for transparency, but `risk_level` is `unknown`.
- `insufficient`: fewer than `min_observations` valid observations were available;
  `risk_score` is `None`.

`available_components` shows which signals contributed to each score.
Assessment quality is not a statistical confidence measure.

## JSONL report and CLI

From the repository root:

```bash
python -m v5.cli \
  --history data/latency_history_20261226.jsonl \
  --min-observations 8 \
  --recent-window 8 \
  --risk-threshold 35 \
  --output reports/v5-report.json
```

The JSON report includes input-line diagnostics, per-miner reliability
assessments, and walk-forward backtest metrics. Malformed JSON lines and
non-object JSON values are counted and skipped. Malformed aggregate records are
rejected rather than misclassified as failed scans.

## FastAPI endpoints

Start the existing API:

```bash
uvicorn api:app --host 127.0.0.1 --port 8000
```

- `GET /api/v5/miners/reliability` — per-miner V5 analysis; optional `netuid`,
  `min_observations`, `recent_window`, and `limit` query parameters.
- `GET /api/v5/backtesting` — walk-forward metrics; optional `netuid` and
  `risk_threshold` query parameters.
- `/dashboard` — includes the V5 status panel and an exploratory two-observation
  view. The default panel uses eight observations.

Example:

```bash
curl 'http://127.0.0.1:8000/api/v5/miners/reliability?min_observations=2&recent_window=2'
curl 'http://127.0.0.1:8000/api/v5/backtesting?risk_threshold=35'
```

## Included-history evaluation

The included `data/latency_history_20261226.jsonl` contains 450 aggregate records,
150 `(netuid, uid)` miners, and three snapshots per miner. The 2,250 recorded TCP
attempts all succeeded. Consequently, walk-forward evaluation produces 150
predictions but zero actual failure cases. Precision, recall, and F1 are therefore
not estimable. The reported 100% accuracy is a class-imbalance result and is not
evidence that failure prediction has been validated.

The default eight-observation reliability window correctly reports insufficient
history for this three-snapshot dataset. The dashboard's two-observation mode is
exploratory only and must not be represented as strong statistical evidence.

## Tests

```bash
python -m unittest \
  tests.test_v5_reliability_engine \
  tests.test_v5_backtesting \
  tests.test_v5_reporting_api \
  tests.test_v5_cli -v
```

## V5.1 live monitoring

The live monitor refreshes miner endpoints through the existing Bittensor
discovery workflow, then runs the existing bounded TCP benchmark including
previously unreachable endpoints. Each aggregate scan is appended to:

`data/v5_live_probe_history.jsonl`

Start one scan:

```bash
python -m v5.live_monitor --cycles 1
