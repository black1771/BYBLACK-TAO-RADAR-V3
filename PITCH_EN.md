# BYBLACK TAO RADAR V3 — Short Pitch (English)

## Track
2026 Bittensor Global Hackathon — Track 2: Developer Tools & Infrastructure.

## One-line pitch
Operational visibility for Bittensor subnet teams: discover subnet metadata, inspect miner TCP connectivity, retain measurement history, and understand evidence-backed operational signals through an open-source API and bilingual dashboard.

## The problem
Subnet developers and operators need reliable ways to inspect miner endpoints and understand connectivity over time. One-off checks do not reveal recurring failures, endpoint changes, stale measurements, or evidence gaps. Operational information is often scattered across scripts, chain queries, and manually maintained logs.

## The solution
BYBLACK TAO RADAR V3 combines Bittensor metadata discovery, bounded TCP probes, repeated connection-establishment benchmarks, historical records, evidence-confidence indicators, explainable Smart Selection, risk alerts, and a FastAPI dashboard.

## Why it matters
The tool helps subnet teams reduce manual operational work, inspect connectivity patterns, and make the evidence behind an operational decision more transparent. It is designed to complement existing Bittensor infrastructure and workflows.

## Proof of work
- Historical snapshot: 142 subnet metadata records, 150 tested miners across five subnets, and 450 TCP benchmark history records.
- Recorded Finney smoke test: five subnets queried, five endpoints tested, four TCP accepts, one endpoint unreachable at test time.
- Latest main-branch CI passed, including unit tests, JavaScript syntax checks, and Python compilation.
- Dashboard and Smart Selection verified in English and Turkish at desktop and 390px mobile widths.
- Public MIT-licensed repository: https://github.com/black1771/BYBLACK-TAO-RADAR-V3

## Business and adoption hypothesis
The first adoption path is self-hosted open-source tooling for subnet teams. Potential future offerings include hosted dashboards, longer-term history retention, alert integrations, and operational reporting. These are hypotheses to validate with users; no revenue or customer traction is claimed.

## Important scope boundary
TCP connection-establishment time is not model inference latency, model quality, protocol correctness, validator reliability, or a guarantee of future miner performance. Confidence Score describes evidence sufficiency/freshness, not miner quality.

## Project history disclosure
The project includes prior development and measurement artifacts, including a December 21, 2026 backup and a December 26, 2026 snapshot. It is not represented as a project created entirely from scratch for the hackathon. Incremental changes and evidence are traceable in the public Git history.
