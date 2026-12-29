# BYBLACK TAO RADAR V3

**A Bittensor subnet and miner observability prototype.**

BYBLACK TAO RADAR V3 collects subnet/miner metadata, probes miner TCP endpoints,
benchmarks connection-establishment latency, evaluates historical health signals,
and exposes the resulting snapshot through a FastAPI service and browser dashboard.

## What it currently measures

- Subnet discovery and subnet metadata.
- Miner endpoint reachability and TCP connection-establishment latency.
- Historical TCP success, connection drops, latency changes, and endpoint changes.
- Evidence-confidence scoring and transparent smart-selection explanations.
- API risk alerts and miner/subnet views.

> **Measurement boundary:** TCP latency is only the time needed to establish a TCP
> connection. It is not model inference latency, model quality, protocol correctness,
> validator reliability, or a guarantee of future miner performance. The Confidence
> Score describes the sufficiency/freshness of available evidence, not miner quality.

## Current snapshot

The included December 26, 2026 snapshot contains metadata for 142 subnets,
150 tested miners across five of those subnets, and a 450-record TCP benchmark
history. These are historical observations
from the included data files, not a claim that those miners are currently online.

## Requirements

- Python 3.10+
- FastAPI
- Uvicorn
- Bittensor SDK `>=11,<12` (needed by the network discovery/probe workflows)

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Run the API and dashboard

```bash
uvicorn api:app --host 127.0.0.1 --port 8000
```

Open:

- `http://127.0.0.1:8000/dashboard`
- `http://127.0.0.1:8000/smart-selection`
- `http://127.0.0.1:8000/docs`

The API reads the snapshot and history paths configured at the top of `api.py`.
The included configuration points to the December 26, 2026 data files.

## V5 Miner Reliability Engine

V5 analyzes the existing V3 aggregate TCP scan history and provides evidence-aware
per-miner reliability assessments plus walk-forward backtesting. It runs alongside,
not in place of, the existing V3/V4 analysis paths.

- Dashboard: the **V5 Miner Reliability Engine** panel at `/dashboard`.
- Per-miner report: `/api/v5/miners/reliability`.
- Walk-forward backtest: `/api/v5/backtesting`.
- CLI report: `python -m v5.cli --output reports/v5-report.json`.
- Documentation: [English V5 guide](v5/README.md) and [Turkish V5 guide](v5/README_TR.md).

**V5 evidence boundary:** The risk score is not a calibrated failure probability.
The included December 26 history has three snapshots for each of 150 miners and
2,250 successful TCP attempts, with no actual failure examples. Predictive ability
is therefore not validated. The default eight-observation threshold correctly
returns `insufficient_data` for this dataset.

## Run tests

```bash
python -m unittest discover -s tests -v
```

The project test suite is verified by GitHub Actions. The latest main-branch workflow
(run #312 for merge commit `f628cc6`) completed successfully, including dashboard
JavaScript syntax checks, unit tests, and Python compilation. A previous recorded full
run reported 100 passing unit tests.

## Hackathon submission materials

- [English submission brief](HACKATHON_SUBMISSION_EN.md)
- [English short pitch](PITCH_EN.md)
- [English demo recording script](DEMO_SCRIPT_EN.md)
- [Turkish competition handoff note](YARISMA_TESLIM_NOTU_TR.md)

## Main components

- `miner_probe.py` — miner endpoint probing.
- `latency_benchmark.py` — bounded TCP latency benchmarking and history writing.
- `miner_health.py` — historical health analysis.
- `confidence_score.py` — evidence-confidence calculation.
- `smart_selector.py` — explainable miner selection and exclusion logic.
- `build_radar_snapshot.py` — snapshot generation.
- `api.py` — FastAPI endpoints and dashboard serving, including V5 report/backtest routes.
- `v5/` — V5 reliability engine, walk-forward backtesting, JSONL reporting, and CLI.
- `data/` — included subnet, probe, benchmark, history, and snapshot data.
- `tests/` — unit and API tests.

## Safe operation

Start with dry-run/test modes where available. Network scans generate traffic to
third-party miner endpoints; use conservative concurrency/timeouts and comply with
the network's rules and applicable policies. Do not interpret a TCP-only ranking as
a recommendation of model quality or economic value.

## License

This project is released under the MIT License. See [LICENSE](LICENSE) for details.

## Hackathon project-history disclosure

This repository contains the BYBLACK TAO RADAR V3 development history and the December 26, 2026 data snapshot. A project backup dated December 21, 2026 and earlier development/measurement work exist. The 2026 Bittensor Global Hackathon submission must disclose this existing work clearly and distinguish any new features or development completed during the event by commit/date. This is not a new Bittensor subnet; it is intended for the Developer Tools & Infrastructure track as a subnet monitoring, TCP performance measurement, and developer observability tool.
