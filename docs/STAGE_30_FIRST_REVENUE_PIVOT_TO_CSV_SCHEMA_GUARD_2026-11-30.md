# Stage 30 — first-revenue focus reset: CSV Schema Guard setup pilot (2026-11-30)

## Decision

**Move the first-revenue experiment from AI-assisted short-form video production to the local CSV Schema Guard setup service.** Keep short-form advertising in the portfolio as a secondary offer, but do not prioritize buyer acquisition for it until its production and market-fit gaps are closed.

This is a capability-and-risk decision, not a claim that CSV Schema Guard demand has been proven. The first objective remains one funded, fixed-scope pilot by 7 December 2026; revenue, order volume and payout timing are not guaranteed.

## Why the priority changed

### Short-form video is not ready for the buyer requirements currently visible

The current buyer-footage editor can create a 10–20 second vertical, silent, watermarked review MP4 from local buyer-authorized footage. It does not generate footage, add licensed music or source audio, render a 30–45 second edit, or export a CapCut/Premiere editable project.

The current public leads are poor fits:
- The restaurant AI-video listing pays USD 7 per finished 10–20 second video, but requires 5+ years of editing, recent AI-video experience, KIE.ai generation, audio, several hook variants and prior AI-video sample links. Our local editor does not meet those requirements.
- The USD 15 paid test requests 30–45 seconds, licensed music, no watermark and a CapCut/Premiere project. Those requirements remain unsupported.
- The USD 500/month fine-art editor role supplies footage, but asks for 20 shorts per month, a long-form 10–20 minute edit, music, and a portfolio of 2–3 short-form examples.
- AIDO's USD 50–150/video range is attractive, but its official role asks for a strong portfolio, hands-on AI image/video experience, music/sound, motion typography and 9:16/1:1/16:9 output. Its short creative challenge is unpaid by default unless AIDO uses it.

The fictional vector-motion sample is useful for visual review but is not client work, AI-generated footage, or proof of commercial ad-editing experience. We should not use it to imply that those briefs can be fulfilled today.

### CSV Schema Guard is a narrower, already-implemented service

The existing tool:
- runs locally with Python 3.11+ and the standard library;
- creates a baseline from a buyer-approved, known-good UTF-8/UTF-8-BOM CSV;
- compares a later export for added/removed/reordered columns, likely type changes, null-rate increases, row-count shifts, delimiter changes and malformed row widths;
- writes a local JSON drift report without copying cell values into the schema manifest;
- returns exit codes 0 (no material drift), 1 (drift detected; human review required) and 2 (invalid input/configuration/output);
- includes Windows PowerShell and POSIX shell scheduled-runner scripts.

The setup offer is deliberately one CSV, one baseline, one local machine and one daily/weekly scheduled check. It does not require AI generation, a hosted service, media licensing or uploading the buyer's CSV to a model provider. This makes it the closest match to a product that can be truthfully demonstrated and handed over now.

### Market evidence is mixed and must be interpreted carefully

The latest search did **not** identify a clear, newly posted Upwork job specifically asking for recurring CSV schema-drift monitoring. Therefore demand for this precise setup service is still unvalidated.

However, current public Upwork Project Catalog pages show adjacent CSV validation and automation offers at several price points:
- A repeatable CSV report with validation and exception tracking: USD 99, one CSV, up to 10,000 rows, reusable Python script and one revision (https://www.upwork.com/services/product/development-it-a-repeatable-csv-report-with-validation-and-exception-tracking-2113640063952854040).
- A clean CSV plus reusable Python validation script: USD 45, one file, up to 5,000 rows/20 columns and up to three agreed rules (https://www.upwork.com/services/product/development-it-a-cleaned-transformed-and-validated-csv-or-excel-dataset-with-python-2091391652728295556).
- A Python script for a recurring Excel/CSV report: starter package USD 40, delivery shown as three days (https://www.upwork.com/services/product/development-it-a-python-script-that-automates-your-excel-or-csv-report-2126680209632889985).
- A CSV/XML/JSON parser with validation reports: starter package USD 40 (https://www.upwork.com/services/product/development-it-a-csv-xml-or-json-parser-with-clear-validation-reports-2113757306934643921).
- A local repeatable CSV cleanup/validation script offer: USD 60/120/180 tiers (https://www.upwork.com/services/product/development-it-clean-csv-files-and-a-reusable-python-cleaning-script-2118149797398434575).

One separate Upwork job for Excel-to-CRM transfer showed a USD 20 fixed budget, but it requires contact/company data preparation and HubSpot/Pipedrive import; it is not a fit for this privacy-minimized first pilot and should not be pursued (https://www.upwork.com/freelance-jobs/apply/Excel-CRM-Data-Transfer-Specialist-HubSpot-Pipedrive_~022112236260583569272/).

These are competitor listing prices and one low-budget job snapshot, **not verified sales, completed orders or proof of demand**. They also include broader or different functionality than our schema-drift monitor. Our USD 39 pilot remains an unvalidated price hypothesis, not a market-established price. No direct job specifically requesting recurring CSV schema-drift monitoring was identified in this search snapshot.

## Updated first-sale offer

**Title:** Set Up a Local CSV Export Change Guard

**Buyer problem:** a recurring vendor, marketplace, CRM or internal export can change its columns, order, data types or completeness without warning, causing downstream imports and reports to fail.

**Fixed scope — USD 39 hypothesis (buyer-operated local setup):**
1. One UTF-8/UTF-8-BOM CSV format, up to the existing 25 MiB / 250,000-row / 500-column limits.
2. One buyer-approved, known-good baseline.
3. One local machine (Windows, macOS or Linux) with Python 3.11+.
4. One schedule-ready daily or weekly comparison command; the buyer configures and runs it under their own Task Scheduler/cron account using the handoff guide.
5. One private, non-overwriting JSON report directory.
6. One synthetic drift demonstration and one concise handoff guide.
7. One clarification/revision round within the same agreed schema and machine.

The buyer retains the source CSV, creates the approved baseline and runs the scheduled workflow on their own machine. The seller provides the handoff guide and written clarification; the seller does not require remote-desktop access or admin control. For the first pilot, the seller only needs a redacted schema description and synthetic or non-sensitive sample rows where feasible. No live CRM, account credentials, API keys, private databases or customer exports need to be shared.

**Distribution status:** the main-branch 0.1.0 wheel/source bundle has a successful GitHub build and an independently verified offline smoke test. See [Stage 31 — Artifact Verification](STAGE_31_CSV_SCHEMA_GUARD_ARTIFACT_VERIFICATION_2026-11-30.md). The pilot kit uses the main release's PATH-based runner instructions; the newer explicit executable overrides remain on unmerged PR #111 and are not part of version 0.1.0.

### Explicit exclusions

No data cleansing or automatic repair, fuzzy deduplication, email/phone verification, enrichment, scraping, live API/CRM integration, multi-feed monitoring, Slack/email/webhook alerts, hosted dashboard, changing-file-name discovery, accounting validation, or guarantee that downstream imports succeed. The tool reports structural drift; the buyer's data owner decides whether a change is expected.

Do not use the first pilot for personal, payroll, financial, health, identity, credential, regulated or confidential customer data. Column names and filenames can themselves be sensitive and should remain private.

## Acceptance criteria

A pilot is ready to hand over when:
1. The exact package version and installation instructions are verified.
2. The buyer approves the known-good baseline.
3. An unchanged sample returns exit code 0.
4. A known drift sample returns exit code 1 and identifies the expected structural changes.
5. Invalid input or baseline returns exit code 2.
6. The scheduled runner writes a new report without overwriting the baseline, source file or prior report.
7. The buyer can run the command independently from the handoff instructions.
8. The original source CSV remains unchanged.
9. Actual setup time, support time, platform fee and any other direct costs are recorded for the unit-economics calculation.

Hosted Python 3.11/3.12 CI remains blocked before runner allocation in issue #102. Do not claim the current tests passed until they actually execute. A local owner-run validation is required before accepting a funded service obligation.

## Seven-day execution plan: 30 November–7 December 2026

| Date | Internal work | Evidence / owner boundary |
|---|---|---|
| **30 Nov** | Freeze the one-export/one-baseline/one-schedule scope; refresh buyer-fit research; verify the sample fixtures, runner instructions and existing package metadata | No listing publication, buyer contact or account changes |
| **1 Dec** | After included CI allowance resets, run the Python 3.11/3.12 workflow manually if runner allocation is available; otherwise record that it remains blocked and perform an isolated local validation | Do not change billing/payment settings just to unlock CI |
| **2 Dec** | Prepare a sanitized demonstration pack using only the included synthetic baseline/changed CSVs and expected JSON drift report | No customer data or sensitive columns |
| **3 Dec** | Review the USD 39 listing copy, scope, fee assumptions and unit economics; confirm the current package install works on the chosen operating system | Owner reviews profile and platform terms |
| **4–5 Dec** | Identify only buyers who explicitly need recurring CSV export/schema checks; prepare tailored, truthful proposal drafts | Owner must personally approve and submit any proposal; do not send unsolicited messages |
| **6–7 Dec** | If a funded milestone exists, configure one buyer-approved local export check and hand over the guide | No unfunded work; no sensitive-data processing; record revenue only after actual funded/accepted payment evidence |

If no buyer funds the service by 7 December, record zero realized revenue and revise the offer/channel. Do not count proposal value or marketplace catalog prices as income.

## Secondary offers and future gates

- **Short-form ads:** retain the creative-pack and buyer-footage editor work; do not apply to AI-generation or 30–45-second/music/editable-project jobs until those capabilities, licensing and a truthful portfolio exist.
- **CSV Quality Starter:** keep as a future data-quality service only after its CI/release hardening and a more precise buyer scope are validated. Do not combine it with Schema Guard into an open-ended data-cleaning promise.
- **Multi-agent development ecosystem:** continue the governed engineering work in PR #111, but do not claim autonomous development or deploy untested code.
- **SaaS subscriptions and recurring service:** consider a monthly local monitoring retainer only after a successful setup pilot demonstrates recurring need and support effort.

## Current action status

- The CSV Schema Guard listing and proposal remain drafts.
- No Upwork listing has been published.
- No buyer has been contacted and no proposal has been submitted.
- No customer CSV, sensitive data or credentials have been received.
- No funded contract, revenue or payout is claimed.
- No paid account, advertising, subscription, external service or infrastructure spend was initiated.

## Additional market snapshot reviewed on 30 November 2026

- Upwork Project Catalog, repeatable CSV report/exception tracking, USD 99: https://www.upwork.com/services/product/development-it-a-repeatable-csv-report-with-validation-and-exception-tracking-2113640063952854040
- Upwork Project Catalog, clean CSV and reusable Python script, USD 45: https://www.upwork.com/services/product/development-it-a-cleaned-transformed-and-validated-csv-or-excel-dataset-with-python-2091391652728295556
- Upwork Project Catalog, recurring CSV/Excel report Python script, USD 40: https://www.upwork.com/services/product/development-it-a-python-script-that-automates-your-excel-or-csv-report-2126680209632889985
- Upwork Project Catalog, CSV/XML/JSON validation parser, USD 40: https://www.upwork.com/services/product/development-it-a-csv-xml-or-json-parser-with-clear-validation-reports-2113757306934643921
- Upwork Project Catalog, CSV cleaning and reusable Python script, USD 60/120/180: https://www.upwork.com/services/product/development-it-clean-csv-files-and-a-reusable-python-cleaning-script-2118149797398434575
- Upwork job, Excel-to-CRM transfer, USD 20 fixed; excluded because it requires contact/company data and CRM import: https://www.upwork.com/freelance-jobs/apply/Excel-CRM-Data-Transfer-Specialist-HubSpot-Pipedrive_~022112236260583569272/

## Sources reviewed on 30 November 2026

- Upwork restaurant AI-video listing: https://www.upwork.com/freelance-jobs/apply/Video-Editor-for-Short-Form-Restaurant-Ads-per-Video-Videos-Week-Long-Term_~022125900527493849322/
- Upwork short-form paid test with 30–45 second/music/editable-project requirements: https://www.upwork.com/freelance-jobs/apply/Short-Form-Video-Editor-Reels-TikTok-Shorts-Paid-Test-Then-Ongoing-Per-Video-Work_~022126255567981283446/
- Upwork fine-art video editor monthly role: https://www.upwork.com/freelance-jobs/apply/Video-Editor-for-YouTube-Shorts-Reels-TikTok-Ongoing-Monthly-Work_~022127268008096116680/
- Official AIDO role: https://aidopro.live/careers/video-editor-ai-creative-producer
- Upwork repeatable CSV report service listing: https://www.upwork.com/services/product/development-it-a-repeatable-csv-report-with-validation-and-exception-tracking-2113640063952854040
- Upwork CSV import dashboard service: https://www.upwork.com/services/product/development-it-a-custom-python-csv-import-dashboard-with-validation-and-error-reports-2109238013713835416
- Upwork validated CSV import-script package: https://www.upwork.com/services/product/development-it-a-validated-csv-import-script-for-your-products-or-business-data-2115394325323254715

The online listing snapshots are leads and competitor offers only; the owner must inspect current pages and terms before any platform action.


## Buyer-operated local delivery correction (30 November 2026)

The setup service does not require seller access to the buyer's machine. The buyer retains and operates the source CSV, baseline, report directory and scheduled job. The seller provides:
- a buyer-run installation and handoff guide;
- OS-specific baseline/compare instructions;
- a schedule-ready PowerShell or cron command;
- explicit virtual-environment executable overrides for both runners;
- the synthetic drift and exit-code acceptance checklist.

The Windows runner accepts -ExecutablePath for the virtualenv CLI. The POSIX runner accepts CSV_SCHEMA_GUARD_BIN. This avoids depending on a shell session that was manually activated. Tests now cover the POSIX runner's explicit executable path, argument forwarding, drift exit code and invalid executable handling; these new test definitions remain unexecuted until CI allocates runners.

The buyer executes the baseline creation and scheduled task locally. No remote-desktop connection, admin credentials, raw customer CSV, CRM login or OTP is required for the first pilot.


The downloadable buyer kit assembled from the verified main artifact is named `csv-schema-guard-pilot-kit-0.1.0.zip`; its SHA-256 is `78a761b8ea8ce18e5e48fc183ebab3b3ccab3d7bca6f8842fda1e7536e350637`. It was shared separately in the conversation and is not committed to Git.
