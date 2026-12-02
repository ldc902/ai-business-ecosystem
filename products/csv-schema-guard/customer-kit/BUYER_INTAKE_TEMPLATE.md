# Buyer intake — CSV Schema Guard local setup

**Purpose:** confirm that one recurring CSV feed fits the fixed-scope pilot. Complete this before accepting a funded milestone. Do not attach the buyer's real CSV, baseline manifest, raw rows, screenshots of customer records, credentials or production report.

## 1. Scope fit

- One recurring UTF-8 / UTF-8-BOM CSV: Yes / No
- One local machine: Yes / No
- One daily or weekly check: Yes / No
- One buyer-approved baseline: Yes / No
- One private report directory: Yes / No
- No request for data repair, source-system connector, hosted dashboard, email/Slack alert, scraping or automatic retrieval: Yes / No

Any "No" means stop and re-scope or decline before accepting the contract.

## 2. Operating environment

- Operating system: Windows 10/11 / macOS / Linux
- Python version (3.11+ required):
- Can the buyer run a local command in their own environment? Yes / No
- Export cadence: Daily / Weekly / Other:
- Does the export path remain stable? Yes / No
- If the upstream filename changes, does the buyer control a safe latest-file copy step? Yes / No
- Delimiter: Comma / Semicolon / Tab / Pipe / Unsure
- Encoding: UTF-8 / UTF-8-BOM / Unsure
- Approximate size: ___ MiB; ___ rows; ___ columns
- Header row present and unique? Yes / No / Unsure

Do not send actual local usernames, full filesystem paths, server names, access tokens or connection strings. Use placeholders such as `<EXPORT_DIR>/latest.csv`.

## 3. Data eligibility

The initial pilot does not accept personal data, payroll, health data, bank/payment records, identity information, credentials, or confidential customer files.

- Buyer confirms the feed contains none of the excluded data: Yes / No / Unsure
- Buyer confirms they are authorized to create and use the baseline: Yes / No
- Buyer confirms the source file will stay on the buyer's device: Yes / No
- Buyer confirms no remote desktop or seller access to the source data is required: Yes / No

Any "No" or "Unsure" means do not receive or process the file. This checklist is not a complete data-classification or privacy review.

## 4. Baseline and comparison agreement

The buyer must choose and approve a known-good export. The buyer creates the baseline locally with the command in the handoff guide; the real file and generated baseline remain under the buyer's control.

- What makes this export "known-good"? (Describe process, not row values.)
- Are column additions/removals expected? If yes, which general change types?
- Are column reordering or type shifts expected?
- Is a large row-count change normal for this feed?
- Who will review exit code 1 and decide whether a change is expected?
- Where will the buyer store private reports?
- How long will reports be retained?

Do not ask the buyer to paste header names if they may disclose confidential business information. A synthetic schema or approximate counts are sufficient for initial setup guidance.

## 5. Platform and scheduler boundary

- macOS/Linux: the included POSIX runner may be configured with cron by the buyer.
- Windows: this starter kit supports direct/manual CLI execution. Windows Task Scheduler automation is not included until the separate explicit-path runner has passed Windows verification.
- The buyer configures the correct latest-export path or a safe local copy/rotation step.
- The tool does not send email/Slack/webhook notifications; a human reviews the local report.

## 6. Acceptance

The buyer agrees to run the synthetic acceptance checks:
- unchanged sample -> exit code 0;
- known-drift sample -> exit code 1;
- missing/invalid input -> exit code 2;
- an existing report is not overwritten;
- the source CSV and approved baseline remain unchanged.

The buyer then creates their real baseline locally and confirms that one local comparison produces a new private report. Drift is a review signal, not proof of error.

## 7. Contract and start gate

- The exact one-feed scope and revision boundary are written into the funded contract.
- The fixed price and delivery date are accepted by both parties.
- The fixed-price milestone is funded before work begins.
- No unpaid custom features, additional feeds, sensitive-data processing or unsupported platform configuration are included.

**Do not begin until scope, eligibility, acceptance and funding all pass.**
