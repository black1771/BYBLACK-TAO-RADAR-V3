# BYBLACK TAO RADAR V3 — Demo Recording Script

**Target length:** 3–4 minutes  
**Audience:** Bittensor subnet developers, infrastructure operators, hackathon judges  
**Language:** English narration; show the EN dashboard (the TR toggle can be shown briefly).

## Before recording
1. Start the project using the README setup instructions.
2. Run the API locally: `uvicorn api:app --host 127.0.0.1 --port 8000`.
3. Open `/dashboard`, `/smart-selection`, and `/docs`.
4. Use the included historical snapshot. Label it clearly as a dated snapshot.
5. Do not imply that historical miners are currently online. Do not describe TCP timing as inference latency or model quality.
6. Hide terminal paths, personal accounts, wallet secrets, API keys, and unrelated desktop notifications.

## Shot list and narration

### 0:00–0:25 — The problem
**Show:** Project title and dashboard overview.

**Say:**  
“Bittensor subnet teams need practical visibility into miner endpoints and operational connectivity. A single ping or isolated latency number does not explain repeated failures, endpoint changes, stale observations, or whether there is enough evidence to make a decision. BYBLACK TAO RADAR V3 brings these signals into one open-source workflow.”

### 0:25–0:55 — What the system does
**Show:** A short terminal view of the API starting, then the dashboard.

**Say:**  
“RADAR reads subnet and metagraph metadata through the Bittensor SDK, performs bounded TCP endpoint checks, records repeated connection-establishment measurements, and exposes the results through a FastAPI service and browser dashboard.”

### 0:55–1:35 — Dashboard and network overview
**Show:** Dashboard cards, subnet overview, miner table, and language toggle.

**Say:**  
“The dashboard gives operators a consolidated view of subnet and miner observations. The interface supports English and Turkish. The included dataset is a historical snapshot dated December 26, 2026, containing metadata for 142 subnets, 150 tested miners across five subnets, and 450 TCP benchmark history records.”

### 1:35–2:15 — Smart Selection and evidence
**Show:** Smart Selection page, candidate/exclusion reasons, Confidence Score, and health details.

**Say:**  
“Smart Selection makes its reasoning visible. It combines historical TCP connection signals and available network/economic metadata, explains exclusions, and distinguishes insufficient evidence from a healthy observation. Confidence Score represents evidence sufficiency and freshness; it is not a miner quality rating.”

### 2:15–2:45 — History and risk signals
**Show:** Miner history, latency history, endpoint-change or stale-data alert if present in the snapshot.

**Say:**  
“Historical records make changes easier to inspect: connection drops, latency variation, stale data, and endpoint changes can be surfaced for follow-up. These are operational signals, not guarantees of future performance.”

### 2:45–3:15 — Validation
**Show:** GitHub Actions success page and repository tests/docs.

**Say:**  
“The repository includes automated tests, JavaScript syntax checks, and Python compilation checks. The latest main-branch workflow passed. A recorded small-scope Finney smoke test queried five subnets and tested five endpoints; four accepted TCP connections and one was unreachable at that time.”

### 3:15–3:35 — Honest measurement boundary and close
**Show:** README measurement-boundary section and repository URL.

**Say:**  
“An important boundary: TCP connection-establishment time is not model inference latency, model quality, protocol correctness, or validator reliability. RADAR is an open-source developer observability tool for Bittensor subnet teams. The code, setup instructions, API documentation, and evidence are available in the public repository.”

## Recording checklist
- [ ] Capture at 1080p or higher with readable browser text.
- [ ] Keep the dashboard and browser language set to English for the main walkthrough.
- [ ] Show the project running, not only static screenshots.
- [ ] Show Smart Selection explanations and historical views.
- [ ] Show CI and the public repository.
- [ ] Include the measurement-boundary statement.
- [ ] Upload the final video to a public or judge-accessible location.
- [ ] Paste the video URL into the HackQuest final submission and verify it opens in a signed-out browser.
