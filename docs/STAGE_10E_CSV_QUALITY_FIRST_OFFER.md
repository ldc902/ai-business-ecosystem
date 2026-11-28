# Stage 10E — CSV quality distribution and first-sale experiment

**Research checked:** 28 November 2026  
**Implementation:** merged via PR #84 in commit `305c0a6ce0349cb4fea742685de54d01b3f02b96`. PR CI run `46119693556` passed 547 tests on Python 3.11 and 547 on Python 3.12; standalone build and smoke run `46119693602` passed. Main-branch CI run `46119754773` passed 547 tests on Python 3.11 and 547 on Python 3.12. Main-branch distribution run `46119754787` created artifact `csv-quality-starter-0.1.0` (artifact ID `15252884086`; created 28 November 2026 and expires 12 December 2026). The downloaded ZIP passed integrity checks; the wheel installed locally and the CLI/synthetic report checks passed.  
**Commercial status:** no seller account, public listing, proposal, customer contact, paid order, or revenue is claimed.

## Decision

Prepare a low-cost, narrow service offer around the repository's existing CSV Quality utility. The tool is real, local, and non-destructive, but it is not a general Excel-cleaning system. The offer must accurately say **CSV only**, **exact duplicate rows only**, and **human review for every transformation**.

A second existing component, CSV Schema Guard, provides a potential recurring-export check by comparing file structure with a saved baseline. This is an optional follow-on, not a promise of a hosted monitoring service.

## Product capability

The CSV Quality utility can:
- Report missing-value counts by column.
- Count exact duplicate rows after edge whitespace normalization.
- Count blank rows and rows whose field count differs from the header.
- Report distinct and numeric-value counts by column.
- Flag formula-like cells for review.
- Optionally create a new cleaned CSV copy using explicitly requested switches: trim whitespace, drop blank rows, drop exact duplicates, and escape detected formula-like text.

The original is never modified and existing output/report files are not overwritten. The aggregate JSON report contains source filename, column names and counts, but not source cell values. Header names and filenames may still be sensitive. The tool does not provide a row-by-row audit trail of deleted rows.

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

As checked on 28 November 2026, visible Upwork Project Catalog offers included:
- A Python/pandas CSV/Excel cleanup offer with US$20, US$45 and US$90 tiers.
- A CSV quality/cleanup offer with US$20, US$40 and US$80 tiers.
- Other visible offers with starter pricing around US$25–US$50 and higher standard/advanced tiers.

These are advertised asking prices, not completed sales, transaction volume, buyer conversion, or proof that the same scope is profitable. Several competing offers promise more than this tool can do. Use them only to set an initial comparison range.

A visible job asked for cleaning about 2,000 customer rows, fuzzy duplicate matching across email/phone/name, phone and address standardization, and external email verification. That job is not a capability fit: our tool cannot do fuzzy matching, normalization, or email validation. Do not bid for such a scope as though those features exist.

Sources:
- https://www.upwork.com/services/product/development-it-clean-validated-csv-excel-data-using-python-pandas-2114942253292702929
- https://www.upwork.com/services/product/development-it-clean-and-validated-csv-files-ready-for-excel-and-reporting-2117030093543153552
- https://www.upwork.com/services/product/development-it-clean-and-validate-and-organize-your-excel-or-csv-data-with-python-2114743955615929990
- https://www.upwork.com/freelance-jobs/apply/Data-Cleanup-Duplicate-Removal-and-Data-Validation-for-Excel-Customer-List_~022120221523052771400/

## Price experiment

Proposed first pilot: **US$15** for one CSV up to 5,000 rows/30 columns, an aggregate quality report, and an optional agreed cleaned copy. This is a deliberate introductory hypothesis below some public entry-tier offers because the current tool lacks fuzzy matching, XLSX input, row-level transformation logs, and field-specific normalization. It is not a validated price or revenue forecast. Revisit after measuring actual delivery time and buyer feedback.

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
