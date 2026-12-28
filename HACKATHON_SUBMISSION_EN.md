# BYBLACK TAO RADAR V3 — Hackathon Submission

## Event and track
- **Event:** 2026 Bittensor Global Hackathon
- **Track:** Track 2 — Developer Tools & Infrastructure
- **Project:** BYBLACK TAO RADAR V3
- **Repository:** https://github.com/black1771/BYBLACK-TAO-RADAR-V3
- **License:** MIT

## One-sentence summary
An open-source observability toolkit that helps Bittensor subnet developers inspect subnet metadata, monitor miner TCP endpoint reachability, retain connection history, and understand evidence-backed operational signals through an API and bilingual dashboard.

## Problem
Subnet operators need a practical way to inspect miner endpoints and understand how connectivity behaves over time. A single ping or one-off latency number does not show repeated connection failures, endpoint changes, stale observations, or whether there is enough historical evidence to support a conclusion. Operational information is often spread across chain queries, scripts, and manually maintained records.

## Solution
RADAR combines:
1. Bittensor subnet/metagraph metadata discovery.
2. Bounded TCP endpoint probes with conservative concurrency and timeouts.
3. Repeated TCP connection-establishment benchmarks and JSON/JSONL history.
4. Miner health signals, evidence-confidence scoring, and explainable selection/exclusion reasons.
5. Risk-alert API endpoints and FastAPI dashboards in English and Turkish.

The tool is intended for subnet developers and operators. It is not a new subnet, validator incentive mechanism, or model-quality benchmark.

## Why it fits Bittensor
The project uses Bittensor SDK data to discover subnet and miner metadata and inspect the network endpoints exposed by miners. It provides operational visibility around the infrastructure that subnet teams build and maintain. It complements subnet development, testing, and monitoring workflows rather than claiming to replace validators or on-chain incentive mechanisms.

## Working prototype and evidence
- FastAPI service with dashboard, Smart Selection page, and API documentation.
- Historical package snapshot dated December 26, 2026: metadata for 142 subnets, 150 tested miners across five subnets, and 450 TCP benchmark history records.
- Recorded live Finney smoke test (December 26, 2026): queried five subnets (79, 32, 5, 13, 18), attempted five miner endpoints, observed four TCP accepts and one unreachable endpoint; four reachable miners completed two TCP benchmark attempts each.
- GitHub Actions run #312 for main commit `f628cc6` passed, including dashboard JavaScript syntax checks, unit tests, and Python compilation.
- Browser verification: Dashboard and Smart Selection checked in English and Turkish at desktop and 390px mobile viewport; all eight checks passed with no horizontal overflow.
- English and Turkish dashboard screenshots are included in the repository.

Evidence links:
- Repository: https://github.com/black1771/BYBLACK-TAO-RADAR-V3
- Main CI run: https://github.com/black1771/BYBLACK-TAO-RADAR-V3/actions/runs/52309731594
- Live Finney smoke-test workflow: https://github.com/black1771/BYBLACK-TAO-RADAR-V3/actions/runs/51949024199

## Measurement boundaries
TCP latency in this project measures only the time to establish a TCP connection. It does **not** measure model inference latency, model quality, protocol correctness, validator reliability, or future miner performance. The Confidence Score describes evidence sufficiency and freshness; it is not a miner quality score. Included snapshot and history values are historical observations, not a claim that endpoints are currently online.

## Technical architecture
- **Discovery:** Bittensor SDK subnet/metagraph metadata.
- **Probe and benchmark:** bounded TCP connection checks and repeated connection-establishment timing.
- **Persistence:** JSON/JSONL measurement history, deduplication, and atomic file writes.
- **Analysis:** health indicators, confidence/evidence sufficiency, anomaly and endpoint-change signals.
- **API and UI:** FastAPI endpoints, bilingual dashboard, Smart Selection explanations, and API docs.
- **Quality controls:** unit tests, JavaScript syntax checks, compile checks, conservative scan settings, and explicit measurement caveats.

## Developer adoption
The repository is public and MIT-licensed. Setup and run instructions are in README.md. The prototype is designed to be self-hosted by subnet developers; future work may explore hosted dashboards, alert integrations, and longer-term history retention. These are roadmap hypotheses, not existing paid services or proven revenue.

## Roadmap
1. Expand controlled connectivity observations across more subnet/operator environments.
2. Add optional, clearly separated workload/inference probes where an appropriate supported measurement interface exists.
3. Improve deployment and onboarding, including configuration validation and documented operational profiles.
4. Add alert integrations and multi-subnet comparison workflows.
5. Validate demand for hosted operations and longer-term history with actual subnet teams.

## Project history and prior-work disclosure
This project is **not claimed to have been created from scratch for the hackathon**. A project backup dated December 21, 2026, earlier development/measurement work, and the December 26, 2026 dataset existed before the final submission package was prepared. These baseline materials are disclosed so they are not misrepresented as newly created submission work.

The public repository, MIT licensing/documentation, recorded live Finney smoke-test evidence, and the bilingual dashboard/Smart Selection improvements were documented or added during the December 26–28, 2026 project finalization period. The bilingual work, CV consistency fixes, and related regression/browser checks are identifiable in the Git commit history. Judges should assess incremental work and evidence in context; no claim is made that the entire codebase or historical dataset was newly produced in the final days of the event.

## Demo deliverable
A live walkthrough or short screen-recorded video is still required as a final submission asset. Use the accompanying `DEMO_SCRIPT_EN.md` as the recording guide and attach the resulting public video URL to the HackQuest submission.

## Final submission checklist
- [x] Hackathon registration submitted (as confirmed by the project owner).
- [x] Correct track identified: Developer Tools & Infrastructure.
- [x] Public GitHub repository.
- [x] MIT license.
- [x] Working prototype and setup documentation.
- [x] Recorded live Finney TCP smoke-test evidence.
- [x] Latest main-branch CI success and bilingual desktop/mobile browser checks.
- [x] Project history and measurement limitations disclosed.
- [ ] Record and publish a clear live product walkthrough.
- [ ] Add the public demo URL to the final HackQuest project submission.
- [ ] Confirm the final submission form/platform status and save its confirmation.
