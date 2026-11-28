# Stage 10E — CSV quality distribution and first-sale experiment

**Research checked:** 28 November 2026  
**Implementation:** merged via PR #84 in commit `305c0a6ce0349cb4fea742685de54d01b3f02b96`. PR CI run `46119693556` passed 547 tests on Python 3.11 and 547 on Python 3.12; standalone build and smoke run `46119693602` passed. Main-branch CI run `46119754773` passed 547 tests on Python 3.11 and 547 on Python 3.12. The latest main-branch distribution run `46119954240` (commit `df7fceaa0e2a0967dc5bd53aa4cba1973102cd32`) created artifact `csv-quality-starter-0.1.0` (artifact ID `15252844718`; created 28 November 2026 and expires 12 December 2026). The downloaded ZIP passed integrity checks; the wheel installed in a fresh local virtual environment and the CLI/synthetic report checks passed.  
**Commercial status:** no seller account, public listing, proposal, customer contact, paid order, or revenue is claimed.

## Decision

Prepare a low-cost, narrow service offer around the repository's existing CSV Quality utility. The tool is real, local, and non-destructive, but it is not a general Excel-cleaning system. The offer must accurately say **CSV only**, **exact duplicate rows only**, and **human review for every transformation**.

A second existing component, CSV Schema Guard, provides a potential recurring-export check by comparing file structure with a saved baseline. This is an optional follow-on, not a promise of a hosted monitoring service.

## Product capability

The CSV Quality utility (now standalone package 0.2.0 after Stage 10F) can:
- Report missing-value counts by column.
- Count exact duplicate rows after edge whitespace normalization.
- Count blank rows and rows whose field count differs from the header.
- Report distinct and numeric-value counts by column.
- Flag formula-like cells for review.
- Optionally create a new cleaned CSV copy using explicitly requested switches: trim whitespace, drop blank rows, drop exact duplicates, and escape detected formula-like text.

The original is never modified and existing output/report files are not overwritten. The aggregate JSON report contains source filename, column names and counts, but not source cell values. Header names and filenames may still be sensitive. The tool does not provide a row-by-row audit trail of deleted rows.

Stage 10F adds configurable required headers/values, exact single/composite duplicate keys, Decimal numeric ranges, allowed-value sets, and row-numbered privacy-minimized validation findings. It covers part of the direct-competitor feature gap; fuzzy matching and field-specific normalization remain unsupported.

The CSV Schema Guard utility can create a value-free structural baseline and flag added/removed/reordered columns, heuristic type changes, missing-rate increases, row-count shifts, delimiter changes, and malformed rows in a later export. Type inference is heuristic; alerts are review signals, not business correctness judgments.

## Commercial scope

Initial pilot:
- One UTF-8/UTF-8-BOM CSV, maximum 5,000 data rows and 30 columns.
- One aggregate JSON report.
- Optional new cleaned CSV copy using agreed switches.
- One short handoff note and one clarification/review round.
- Target delivery within two business days after the input format and exact transformations are agreed.

The 5,000-row/30-column limits are commercial pilot caps; the code's technical caps are 25 MiB, 250,000 nonblank rows, and 500 columns.

Exclude XLSX workbooks, PDFs, scanned files, multiple-file joins, fuzzy matching, near-duplicate linkage, phone/address/email normalization, email verification, enrichment, web scraping, custom business validation, missing-value imputation, dashboards, macros, APIs, and live CRM/database updates.

Do not process personal/contact lists, bank details, health data, credentials, identity documents, or confidential data through an unreviewed workflow. The tool is not a full PII detector. Any buyer-specific data-processing agreement, lawful basis, retention/deletion or access control needs separate review before acceptance.

## Market evidence and limits

A closer scan on 28 November 2026 found direct competitors, not just generic spreadsheet services:

- One Upwork service advertises a **US$35** package for one UTF-8 CSV up to 5,000 rows/20 columns, with up to three agreed rules and a readable quality report: https://www.upwork.com/services/product/development-it-a-cleaned-csv-file-with-duplicate-checks-and-a-clear-data-quality-report-2115435429815691905
- Another offers a Python validator for up to 50,000 records/20 columns, duplicate detection using one agreed key, up to five required-field checks, record-width validation, and JSON output with affected row numbers: https://www.upwork.com/services/product/development-it-a-python-script-to-validate-csv-files-and-report-duplicate-records-2123156077911001262
- Other visible service tiers include **US$10 / US$20 / US$35** for small exact-duplicate and missing-data cleanup, and a separate one-file validator/cleanup offer with a row-level issue report: https://www.upwork.com/services/product/admin-customer-support-a-cleaned-csv-file-with-duplicates-removed-and-a-validation-report-2117626092778573869 and https://www.upwork.com/services/product/development-it-a-cleaned-excel-or-csv-file-with-an-issue-report-2121187332067113619
- A job asking for about 2,000 customer records additionally requires fuzzy duplicate matching across email/phone/name, phone/address standardization, and external email verification: https://www.upwork.com/freelance-jobs/apply/Data-Cleanup-Duplicate-Removal-and-Data-Validation-for-Excel-Customer-List_~022120221523052771400/

These are public asking prices and offer descriptions, not verified orders, sales volume, conversion rates, or proof that the providers have completed the advertised work. Some competing services are materially more capable than this repository's current package.

**Capability comparison:** the current CSV Quality tool produces aggregate counts and can optionally remove exact duplicate rows or blank rows; it does not support duplicate detection by a user-selected key, required-field rules, row-numbered exception/change reports, XLSX files, field-specific normalization, or fuzzy matching. The Python-validator listing above is therefore a direct feature gap, not a feature match. The customer-record job above is not a fit at all.

**Commercial conclusion:** local processing and non-destructive behavior are useful properties, but they are not unique in this market. The present package is a lightweight utility and a price-discovery candidate, not yet a defensible differentiated service. A stronger offer should wait until row-level review outputs and configurable validation rules are implemented and tested. Do not imply those capabilities are already available.

## Price experiment

Proposed first pilot: **US$15** for one CSV up to 5,000 rows/30 columns, an aggregate quality report, and an optional agreed cleaned copy. This is a narrow introductory hypothesis relative to the observed US$35 five-thousand-row offer, but cheaper competitors exist and some provide richer row-level output. It is not a validated price or revenue forecast. Do not publish the offer as a full validation/cleanup service until the row-level report and configurable rule gaps are addressed.

## Distribution implementation

Stage 10E adds a self-contained `csv-quality-starter` package with no runtime dependency beyond Python 3.11+, a `csv-quality` executable, installation instructions, and synthetic sample. The private GitHub Actions build will:
- Build a wheel and source ZIP.
- Install the wheel in a clean environment.
- Run CLI help and a synthetic audit/cleanup smoke test.
- Verify exact aggregate counts, cleaned output, formula escaping, and no synthetic source-value leakage into the JSON report.
- Check byte-for-byte parity with the application module.
- Upload a private artifact on main only, retained for 14 days.

This is a technical distribution mechanism, not a public store listing or marketplace publication.

## Seven-day first-sale experiment

1. **Technical asset:** merge the standalone package after CI and artifact checks pass.
2. **Seller readiness:** the real seller prepares an accurate Upwork profile and completes identity/KYC and VND payout setup in their own account.
3. **Buyer targeting:** review only jobs asking for exact duplicate removal, blank/malformed row checks, whitespace cleanup, or a repeatable CSV validation script. Skip requests for fuzzy matching, XLSX formulas/macros, PII enrichment, address/phone/email normalization, or accounting decisions.
4. **Pilot acceptance:** agree the sample schema, exact cleaning switches, output format, row cap, delivery time, and deletion/retention terms before any buyer data is received.
5. **Revenue tracking:** record separately proposal submitted, interview, funded milestone, delivered work, buyer approval, platform-cleared funds, and VND bank settlement.

A one-week paid order is uncertain. Seller identity/KYC, buyer response, proposal competition, contract funding, review time, and payout security periods can exceed seven days. Do not report a sale until money is actually cleared, and do not report bank settlement until it reaches the seller's bank.

## Human-only tasks

The ecosystem can prepare code, documentation, synthetic examples, and draft offer text. The real seller must personally:
- Open or use an account in their true identity.
- Complete any identity verification and platform agreements.
- Add a bank payout method whose beneficiary name matches that verified identity.
- Approve any proposal, contract, or consequential external action.

Upwork's current help page lists Vietnam (VND) as supported for Direct to Local Bank, charges US$0.99 per withdrawal, and says a newly added withdrawal method activates after three days. It states withdrawals should arrive within four days after the method is active, and requires the beneficiary name to match the verified Upwork name. Confirm payout availability and exact account details in the actual seller account and with the bank. An internationally enabled card is not needed merely to receive a supported local-bank payout. Sources:
- https://support.upwork.com/hc/en-us/articles/211063888-How-to-withdraw-earnings-with-Direct-to-Local-Bank
- https://support.upwork.com/hc/en-us/articles/211060918-How-to-get-paid-on-Upwork

Never share passwords, OTPs, full bank details, or identity documents in this chat.

## Current status

- CSV Quality implementation: already exists in the main application.
- Standalone package: being added in Stage 10E.
- Synthetic sample: present; not a client result.
- Public listing/proposal/outreach: none.
- Customer files: none received or processed.
- Paid orders and settled revenue: zero verified.
