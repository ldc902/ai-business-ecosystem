# Draft listing — CSV Schema Guard local setup

**Status:** draft only. Not published, not sold, and not buyer-validated.

## Fixed-scope first-week pilot

**Title:** Set Up a Local CSV Export Change Guard

**One-line promise:** Schedule a local check that compares one recurring CSV export with a known-good baseline and produces a private drift report when its structure or basic quality changes.

**For:** Small operations teams, analysts, and freelancers who receive the same CSV export repeatedly from a vendor, marketplace, CRM, or internal system and need an early warning before an import/report breaks.

**Includes:**
- CSV Schema Guard CLI 0.1.0 (Python 3.11+, standard library only).
- One baseline created from a buyer-approved known-good export.
- One local daily or weekly check: cron setup guidance and runner on macOS/Linux; documented manual CLI invocation on Windows. Windows Task Scheduler automation is not included in this release.
- A private JSON report directory and a synthetic drift test.
- One short handoff guide and one clarification/revision round.
- POSIX shell runner for macOS/Linux; Windows PowerShell installer and manual CLI use. The Windows Task Scheduler wrapper remains a separate unvalidated change and is excluded from the offer.

**First-pilot price hypothesis:** US$39 fixed price for one CSV, one local machine, one scheduled check, and one handoff. This is unvalidated; not a market-established price or revenue prediction.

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

The buyer approves the baseline; the agreed local invocation creates a new non-overwriting report; the synthetic drift fixture returns exit code 1; an unchanged fixture returns 0; invalid input/configuration returns 2; and the original source remains unchanged. On macOS/Linux, the included POSIX runner may be scheduled through cron. On Windows, the current offer includes direct/manual CLI invocation only; Windows Task Scheduler automation is excluded until the explicit-path runner passes Windows verification.

## Buyer prerequisites

The buyer must have an eligible local machine, Python 3.11+, a stable export path or customer-controlled latest-file copy, permission to schedule a local command, and an approved known-good export. The buyer retains the source data and manifests.

## Unsent proposal

See UPWORK_PROPOSAL_DRAFT.md. Edit all identity/experience claims and submit only from the real seller's authorized account after the seller reviews the current buyer requirement and platform terms.

## Do not claim

Zero false positives, complete data correctness, compliance certification, accounting accuracy, automatic repairs, or guaranteed revenue. A public listing, buyer, paid order, or payout does not exist until independently verified.


## Competitive positioning (internal seller note)

This is not generic CSV cleanup. Current marketplace starter listings for one-off cleanup are commonly priced around US$20–60, while reusable Python recurring validation workflows appear around US$45–60 and higher for broader scopes. These are active listing prices, not verified completed sales. The US$39 pilot hypothesis is a deliberately narrow one-feed setup price. Differentiate on a buyer-approved baseline, recurring structural drift signal, local-only processing, private non-overwriting reports, and a clear human-review boundary. Do not claim that it cleans, repairs, reconciles business meaning, or replaces an enterprise data-quality platform.
