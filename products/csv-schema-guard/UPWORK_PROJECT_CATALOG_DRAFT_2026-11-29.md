# Upwork Project Catalog draft — CSV Schema Guard local setup

**Status:** internal draft only. Not submitted, reviewed, approved, visible, sold, or buyer-validated. The account holder must personally review platform choices and submit any public listing.

**Release gate:** the packaged customer starter kit is on open draft PR #108, not on main as a released customer download. Do not submit this listing or claim an attached customer ZIP until PR #108 passes its required distribution workflow, a Windows manual-install/smoke test is completed, and the exact release artifact is made available through an approved buyer channel. The core CLI source on main does not itself satisfy that packaged-delivery gate.

## Recommended listing concept

**Working title:** Set Up a Local CSV Schema Drift Monitor

**Short summary:** Set up one recurring local check for a CSV export. Compare new files with a buyer-approved baseline and create private, non-overwriting JSON drift reports. The buyer keeps real data on their own device.

**Primary customer:** a small operations team or analyst that receives the same UTF-8 CSV export repeatedly and needs to know when columns, types or aggregate quality signals have changed before a downstream import/report.

**Differentiation:** this is recurring structure-change monitoring and setup, not a one-time CSV cleaning, data repair, ETL build, or hosted data-quality platform. See `COMPETITIVE_POSITIONING_SNAPSHOT_2026-11-29.md`.

## Project Catalog field map

Upwork's published project-creation workflow asks for a title, category, up to five tags, package tiers, delivery time, revisions, a gallery, client requirements, project description, steps and FAQs. The live account UI controls the actual category/tags and any field validation. Do not invent categories or submit until the account holder reviews the exact screen.

| Platform field | Draft value | Release condition |
|---|---|---|
| Title | Set Up a Local CSV Schema Drift Monitor | Owner checks live title length and profile fit |
| Category | Choose the closest available data validation / data analytics category in the live UI | Do not guess a category name; owner selects from the actual menu |
| Search tags | CSV validation; Data quality; Python; CSV monitoring; Data validation | Confirm each tag exists in the live tag selector |
| Package count | One package only | Keep scope simple; no unsupported upgrades |
| Package name | One local CSV feed | Review label in live UI |
| Price | US$39 fixed price | Hypothesis only; owner checks displayed seller fee and net economics |
| Delivery days | **Not set** | Owner must time one complete synthetic customer journey and choose a truthful delivery promise |
| Revisions | One in-scope clarification/revision round | Explicitly exclude new feeds, features or integrations |
| Gallery | Synthetic CLI screenshots and a synthetic JSON drift-report example | Create and inspect only from synthetic sample data; no customer filenames/schema |
| Client requirements | See below | Configure in the platform's required-requirements fields |
| Description and steps | See below | Owner checks all claims against the exact kit version before submission |

## Package scope

The one US$39 package is proposed to include:

- CSV Schema Guard CLI 0.1.0 and the customer starter kit, conditional on the PR #108 release gate above. Until the kit is released, this package is not ready to submit as written.
- One buyer-approved known-good baseline, created by the buyer locally using the documented command.
- One recurring UTF-8 / UTF-8-BOM CSV feed, one local machine and one private report directory.
- One supported schedule/invocation guidance: cron instructions for macOS/Linux; manual CLI invocation for Windows in the current customer kit.
- Synthetic acceptance checks and one concise handoff.
- One clarification/revision round within the original scope.

**Windows restriction:** do not promise Windows Task Scheduler automation in this listing. The current customer kit supports direct/manual Windows CLI execution. A separately reviewed explicit-path runner must pass Windows verification before scheduler support can be offered.

## Draft project description

Get an early warning when a recurring CSV export changes.

CSV Schema Guard compares a new export with a known-good baseline and creates a private JSON report when it detects structural or selected aggregate changes, such as added/removed/reordered columns, likely type changes, missing-value changes, unusual row-count shifts, delimiter changes or malformed row widths.

The tool runs locally. Your real CSV, baseline and report remain on your device; no upload, seller remote access, external API or AI-provider request is required. The report is a review signal—not proof of corruption, a business-impact assessment or an automatic fix.

**Included:** one feed, one local machine, one buyer-approved baseline, one private report directory, supported local run/schedule guidance, synthetic acceptance checks, handoff and one in-scope revision.

**Platform support:** Python 3.11+. The current kit supports manual CLI execution on Windows and cron guidance/runner on macOS/Linux. Windows Task Scheduler automation is not included until its separate runner passes Windows validation.

**Not included:** CSV cleaning/repair, automatic baseline replacement, rotating-file discovery, notifications, hosted dashboards, APIs/database connections, Excel, multiple feeds, remote access, scraping, accounting/compliance advice or sensitive/confidential data processing.

## Draft project steps

1. **Confirm the local setup fits the scope.** Review the buyer's operating system, Python version, export cadence, stable path and data-eligibility confirmations. Decline or re-scope before work if requirements exceed one feed or require sensitive data or remote access.
2. **Prepare the local install and comparison instructions.** Deliver the customer kit, installation commands, baseline command and comparison command using placeholder paths only. The buyer retains the source file and creates/approves the baseline locally.
3. **Complete synthetic acceptance and handoff.** Guide the buyer through the included synthetic no-drift/drift/invalid-input cases, explain exit codes, and deliver the local report/review instructions. Do not request the real CSV, baseline manifest or detailed report.

## Buyer requirements

Configure requirements to ask for:

- Operating system and version; Python version (3.11+ required).
- Export cadence (daily/weekly) and whether the input path stays stable.
- Local path expressed with placeholders only (never request a real username, private directory, server path or credentials).
- Approximate size, row count and column count; encoding and delimiter if known.
- Whether the buyer wants cron guidance on macOS/Linux or manual CLI instructions on Windows.
- Confirmation that the initial feed contains no personal, payroll, health, financial/bank, identity, credential or confidential customer data.
- Confirmation that the buyer is authorized to create/use the baseline and will keep the source, baseline and reports locally.
- Confirmation that a human reviewer will inspect exit code 1 and will not automatically replace the baseline.

Do not request the CSV, rows, screenshots of records, manifest, report, login, password, access token, OTP or remote desktop. If the buyer is unsure whether data is sensitive, do not accept the file or begin.

## Draft FAQs

**Do I need to upload my CSV?**  
No. The initial setup is designed so the buyer keeps the real CSV, baseline and report on the buyer's device. Only non-sensitive environment details and placeholders are needed for setup guidance.

**Does it clean or repair the data?**  
No. It detects selected structural and aggregate changes and creates a report. A human decides whether a change is expected and whether to update the baseline.

**Can you monitor multiple feeds or connect to my CRM/database?**  
No. The pilot covers one local CSV feed. Additional feeds, API/database connections, rotating-file discovery and hosted dashboards are outside scope.

**Can you automate this on Windows Task Scheduler?**  
Not in the current customer kit. Windows is manual CLI only until the separate explicit-path scheduler runner passes Windows verification. macOS/Linux cron guidance is included.

**Does the tool send data to an AI service or cloud?**  
No. The CLI does not make provider or external API calls. Filenames and column names may still reveal business context, so the buyer should keep baseline and reports private.

**What happens when drift is detected?**  
The tool returns exit code 1 and creates a local report for human review. It does not prove the source is wrong or repair anything automatically.

**What is included in the revision?**  
One correction/clarification within the agreed one-feed setup and original acceptance criteria. New requirements, feeds, rules, integrations or unsupported environments require a separate scope.

## Gallery asset plan

Use only synthetic material from the repository's sample data:
1. Screenshot of the CLI showing a no-drift run (exit code 0).
2. Screenshot showing a known synthetic drift result (exit code 1).
3. Redacted-looking but actually synthetic JSON report view with no real path, customer name or business header.

Do not create a gallery asset until the images have been inspected for accidental real paths, usernames, secrets, customer-like content or inaccurate Windows scheduling claims.

## Owner-only submission checklist

- [ ] Confirm account identity, seller eligibility, and accurate profile claims.
- [ ] Verify the current Project Catalog fields, category, tags, package limits, delivery options and platform terms.
- [ ] Confirm the exact seller fee shown for the offer and recheck the net calculation.
- [ ] Confirm a VND Direct to Local Bank route is visible in the authenticated account, exact minimum, bank eligibility and matching legal beneficiary name.
- [ ] Time a full synthetic delivery journey and set a realistic delivery duration.
- [ ] Generate and inspect gallery samples using synthetic inputs only.
- [ ] Reconfirm the customer starter kit build and platform support claims.
- [ ] Review the final listing text personally and submit only after explicit owner approval.

No public action is authorized by this draft. Do not purchase Connects, Freelancer Plus, ads, paid API calls or external services for this first listing.


## Release gates before submission

1. PR #108 is merged only after the distribution workflow builds and validates the customer ZIP and wheel on a runner.
2. The Windows PowerShell installer and smoke test are run on a real supported Windows environment; a Linux-only package check is not Windows validation.
3. The exact customer ZIP, wheel filename and manifest digest are available and checked. Do not use an expiring private CI artifact as though it were a permanent public download.
4. The listing text, OS support, package contents, delivery time and price are checked against that exact artifact.
5. The account holder reviews the live Project Catalog form and submits it personally.

Until all applicable release gates pass, keep this file as a draft and do not claim the customer starter kit is released.
