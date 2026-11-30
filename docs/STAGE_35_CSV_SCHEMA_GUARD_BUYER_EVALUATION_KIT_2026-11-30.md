# Stage 35 — consolidated CSV Schema Guard buyer evaluation kit (2026-11-30)

## Deliverable

Created a consolidated buyer evaluation bundle in the conversation:

- Filename: `csv-schema-guard-buyer-evaluation-kit-0.1.0.zip`
- Size: 35,210 bytes
- SHA-256: `763354890059645478bf465a841fc84dc79aa0d9a1fa0830f81bd1b5ad9c6408`
- Local generated path: `/mnt/data/csv-schema-guard-buyer-evaluation-kit-0.1.0.zip`
- Status: shared separately; binary not committed to Git.

The archive combines:
1. The verified 0.1.0 package distribution and original release manifest.
2. The 0.1.0 `START_HERE.md` guide, whose PATH instructions match the released runner.
3. A buyer readiness/scope checklist.
4. Synthetic baseline and changed CSV fixtures.
5. The baseline schema manifest and unchanged/drift JSON reports.
6. A top-level README and SHA-256 package manifest.

It contains 12 hashed files in the package manifest; the manifest itself lists each relative path, byte count and SHA-256.

## Integrity verification

After building the archive, it was extracted into a fresh temporary directory. The verification check confirmed:

- all 12 manifest-listed files exist;
- every file's byte count matches its manifest entry;
- every file's SHA-256 matches its manifest entry;
- the embedded original release ZIP digest matches the recorded GitHub artifact digest;
- the embedded distribution ZIP passes CRC/integrity testing;
- the package manifest marks the examples as synthetic-only.

Observed result: **all 12 file hashes/sizes, embedded release digest, ZIP integrity and synthetic-only assertions passed**.

The ZIP hash is for this exact evaluation-kit artifact. Repacking or changing any file will produce a different digest.

## Product-release provenance

The embedded distribution is the existing main-branch CSV Schema Guard 0.1.0 package:
- Source commit: `0c004fd40cdcfc44e1fc873086dc82c555b5a1db`
- GitHub Actions run: `46134552929`
- Original distribution artifact SHA-256: `5e8f68a9f20ca86e3e55d75afe0d91cb0efde09183ec1c76b7528ca94e773652`

The evaluation kit does not bundle PR #111's unmerged executable-override changes. It uses the released PATH-based 0.1.0 runner instructions. Do not mix the branch-only scripts with this package without a new versioned build and retest.

## Updated competitive context from 30 November 2026

A fresh marketplace search returned several relevant adjacent catalog offers:

- A repeatable CSV quality-check service for recurring exports advertises one agreed schema, up to 10,000 rows / 10 MiB, explicit quality rules (required values, composite duplicates, whitespace, ISO dates, decimal syntax/bounds, allowed values and formula-like strings), a Python command, schema configuration, review files and an audit report. The returned preview did not expose a price. It is a close problem-space competitor, but offers row-level quality rules that CSV Schema Guard does not implement. (https://www.upwork.com/services/product/development-it-a-repeatable-csv-quality-check-with-an-exception-report-and-python-tool-2108275311509536466)
- A local CSV-cleaning and validation service with an auditable change report lists USD 60 / 120 / 180 tiers; its scope includes trimming, Unicode normalization, header renaming, exact-row deduplication and rule-based checks. (https://www.upwork.com/services/product/development-it-a-clean-validated-csv-with-an-auditable-change-report-2113740952289171078)
- A CSV export report service checking duplicate IDs, formatting and conflicts lists USD 49; its stated coverage is up to two CSV files, 1,000 rows combined and 16 columns. (https://www.upwork.com/services/product/development-it-a-professional-csv-export-report-with-duplicate-id-and-format-checks-2119040538064915396)
- A repeatable CSV report with validation and exception tracking lists USD 99 for one file up to 10,000 rows, one revision, reusable script and guide. (https://www.upwork.com/services/product/development-it-a-repeatable-csv-report-with-validation-and-exception-tracking-2113640063952854040)
- Another CSV cleanup offer lists USD 25 for one file up to 1,000 rows / 15 columns and up to five agreed cleaning rules. Its gallery explicitly labels the demonstration as fictional rather than client work. (https://www.upwork.com/services/product/development-it-a-cleaned-csv-file-with-a-change-log-and-flagged-data-issues-2113251160452340760)

These are catalog asking prices and scope descriptions, not completed sales, conversion data, or proof of demand. They are not direct price comparables: they provide row-level cleaning/validation or diagnostics, while this product's narrow differentiator is a buyer-operated recurring check against a known-good structural baseline.

The current search surfaced broad DataOps / BigQuery schema-drift roles, but not a qualified first-pilot job for a one-export local monitor. The broad DataOps role requires ingestion, deduplication, incremental pipelines, quality/lineage, schema changes, freshness/failure alerts and DevOps coordination (https://www.upwork.com/freelance-jobs/apply/Data-Engineer-DataOps_~022120462452739162582/). This is not a fit for the released product.

## Positioning and price guardrail

Keep the offer narrowly positioned as:

> Schedule a local check against one buyer-approved CSV baseline and receive a private report when its structure or tracked aggregate measures change.

Do not claim cleaning, row repair, deduplication, business-rule validation, accounting reconciliation, API integrations, alerts, hosted monitoring or guaranteed downstream correctness.

The draft USD 39 pilot price remains an unvalidated hypothesis. Adjacent catalog prices do not validate it. Before accepting work, calculate the minimum quote from measured labor, actual direct cost and the exact platform fee using the documented unit-economics model. Reduce scope or quote above the floor instead of accepting an uneconomic fixed fee.

## Buyer data and operation boundary

The readiness checklist asks only for high-level facts. The exact input path, baseline path, report directory, raw CSV, sensitive column names, credentials and scheduler account remain with the buyer. The buyer approves the baseline, substitutes private local paths, executes the command and owns report retention.

The first pilot should use synthetic or non-sensitive data only. Do not request remote desktop, administrator credentials, CRM access, passwords, OTPs or raw customer exports.

## Status and validation boundary

- The evaluation kit is a reproducible product demonstration, not client work, a testimonial or a published catalog listing.
- The product listing and proposal remain drafts.
- No buyer was contacted, no proposal submitted, no contract funded and no revenue claimed.
- No paid tools or infrastructure were purchased.
- This packaging/integrity verification does not run the full repository pytest suite.
- Hosted PR #111 CI remains blocked before runner allocation as documented in issue #102. Windows PowerShell/Task Scheduler remains untested.
- PR #111 remains Draft and unmerged; main remains unchanged.
