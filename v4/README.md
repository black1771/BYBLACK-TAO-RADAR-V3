# BYBLACK TAO RADAR V4 — Reliability Intelligence

V4 is developed on the separate branch `v4/miner-failure-predictor`. The submitted V3 baseline and its demo remain untouched.

## First milestone: Miner Failure Risk (evidence-based)

This milestone adds a deterministic, explainable risk estimator over historical probe observations. It does **not** claim certainty that a miner will fail, and it does not infer model quality, inference latency, protocol correctness, or validator reliability from TCP probes.

### Observation contract

Each observation is a mapping with:
- `timestamp`: ISO-8601 string (UTC recommended)
- `success`: boolean TCP probe outcome
- `latency_ms`: non-negative number on successful probes; optional on failures

Observations must refer to one miner and be supplied in chronological order (the estimator sorts parseable timestamps defensively).

### Risk dimensions

- Recent failure ratio
- Latency instability (coefficient of variation over successful recent probes)
- Degradation trend (comparison of recent and baseline median latency)

The score is a transparent heuristic from 0–100, not a trained predictive model. It reports evidence counts and missing-data limitations. Insufficient observations produce an `insufficient_data` status rather than a fabricated risk estimate.

## Usage

From the repository root:

```python
from v4.miner_failure_predictor import estimate_miner_risk

result = estimate_miner_risk(observations)
print(result.to_dict())
```

## Next milestones

1. Subnet blast-radius graph from observed miner/subnet relationships.
2. Evidence ledger with stable hashes for every finding.
3. API and bilingual dashboard integration after contract review.
4. Backtesting against timestamped historical snapshots before describing any score as predictive.

## Measurement boundary

TCP connection establishment is a reachability signal only. It is not inference latency, model quality, protocol correctness, or validator reliability. Historical observations must never be displayed as current online status.
