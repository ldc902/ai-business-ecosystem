# Draft listing — CSV Schema Guard local setup

**Status:** draft only. Not published, not sold, and not buyer-validated.

## Fixed-scope first-week pilot

**Title:** Set Up a Local CSV Export Change Guard

**One-line promise:** Schedule a local check that compares one recurring CSV export with a known-good baseline and produces a private drift report when its structure or basic quality changes.

**For:** Small operations teams, analysts, and freelancers who receive the same CSV export repeatedly from a vendor, marketplace, CRM, or internal system and need an early warning before an import/report breaks.

**Includes:**
- CSV Schema Guard CLI 0.1.0 (Python 3.11+, standard library only).
- One baseline created from a buyer-approved known-good export.
- One schedule-ready Windows Task Scheduler or cron command; the buyer runs and owns the schedule locally using the handoff guide.
- A private JSON report directory and a synthetic drift test.
- One short handoff guide and one clarification/revision round.
- Windows PowerShell and POSIX shell runner scripts.

**First-pilot price hypothesis:** US$39 fixed price for one CSV, one buyer-operated local machine, one scheduled check and one handoff. This is unvalidated; not a market-established price or revenue prediction.

## What it detects

Added/removed columns, reordered columns, likely type changes, increased missing-value ratios, material row-count shifts, delimiter changes, and malformed row widths. The report contains structure and aggregate measures only, not cell values.

## Important limits

- Local-only; no file upload, hosted dashboard, external API, or model-provider calls.
- UTF-8/UTF-8-BOM CSV only; 25 MiB, 250,000 data-row, and 500-column limits.
- Python 3.11+ required.
- Type inference is heuristic; unusual dates/numbers may be classified as text or mixed.
- A drift report is a review signal, not proof of data corruption or business impact.
- No automatic correction, email/Slack/webhook alert, source-system integration, or new-file discovery.
- The input path must resolve to the latest export; if filenames rotate, the buyer configures their own safe copy step.
- No sensitive personal, health, payroll, financial, identity, credential, or confidential customer data in this initial pilot.

## Acceptance

The baseline is approved by the buyer; a scheduled run creates a new non-overwriting report; the synthetic drift fixture returns exit code 1; an unchanged fixture returns 0; invalid input/configuration returns 2; the original source remains unchanged.

## Buyer prerequisites

The buyer must have an eligible local machine, Python 3.11+, a stable export path or customer-controlled latest-file copy, permission to run and schedule a local command, and an approved known-good export. The buyer retains and operates the source data, baseline and manifests. The seller provides instructions and support but does not need remote-desktop access, admin credentials, passwords or OTPs.

## Unsent proposal

See UPWORK_PROPOSAL_DRAFT.md. Edit all identity/experience claims and submit only from the real seller's authorized account after the seller reviews the current buyer requirement and platform terms.

## Do not claim

Zero false positives, complete data correctness, compliance certification, accounting accuracy, automatic repairs, or guaranteed revenue. A public listing, buyer, paid order, or payout does not exist until independently verified.


## Buyer-operated delivery boundary

The seller provides the package, installation/run guide, schedule-ready command and acceptance checklist. The buyer runs baseline creation and the scheduled task under their own local account. No raw customer CSV needs to be sent to the seller; use synthetic data or a redacted schema description for clarification. A request for remote administration, live CRM access, sensitive data or source-system integration is outside this first pilot.


## Synthetic demonstration evidence

A reproducible synthetic before/after example is documented in [Stage 34 — CSV Schema Guard Synthetic Demo Pack](../../docs/STAGE_34_CSV_SCHEMA_GUARD_SYNTHETIC_DEMO_PACK_2026-11-30.md). The separate demo ZIP contains the two sample CSVs, generated baseline, unchanged report and drift report. It demonstrates exit code 0 for unchanged input and exit code 1 for the intentionally changed fixture. It uses fictional values only; it is not customer work, a testimonial, or a claim of business-data correctness.

The demonstration bundle is shared separately from the repository. It is not part of the published 0.1.0 distribution.


Buyer fit and pre-sale scope checks are in [PILOT_READINESS_CHECKLIST.md](PILOT_READINESS_CHECKLIST.md). It deliberately asks for high-level setup facts only; exact file paths, column names, raw exports, credentials and sensitive data stay with the buyer.


## Consolidated buyer evaluation bundle

Stage 35 documents the consolidated 0.1.0 buyer evaluation kit, which combines the release distribution, buyer setup guide, readiness checklist, synthetic demonstration, reports and SHA-256 manifest. The ZIP is shared separately in the conversation; it is not committed as a binary or published to a marketplace. Its package SHA-256 is `763354890059645478bf465a841fc84dc79aa0d9a1fa0830f81bd1b5ad9c6408`.
