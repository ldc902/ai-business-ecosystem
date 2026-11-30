# Stage 36 — CSV Schema Guard source and market-fit recheck (2026-11-30)

## Purpose

Reconcile the buyer-facing 0.1.0 package with the current repository source and refresh the competitive positioning using marketplace pages observed on 30 November 2026. This is a provenance and positioning check, not a new product release or a claim of market validation.

## Source identity check

GitHub file-content reads returned the same Git blob SHA for:

- `main:src/ai_company/csv_schema_guard.py`
- `feat/persistent-product-portfolio-registry:products/csv-schema-guard/csv_schema_guard.py`

Both resolve to blob `52efd22ea836f91f048b84e93f63758be50581c4`. Equal Git blob SHAs establish that these two files have identical contents at the checked refs.

The product-specific package metadata at the feature branch still declares:

- Package: `csv-schema-guard`
- Version: `0.1.0`
- Python requirement: `>=3.11`
- Console entry point: `csv-schema-guard = csv_schema_guard:main`

The package metadata blob is `32f2a8cc50734e11394556b662ddd8e3f6c72a99`.

This confirms that the feature branch's standalone product source matches the core module on main at the checked source revision. It does not make the feature branch runner scripts part of the released 0.1.0 artifact. The 0.1.0 buyer evaluation kit remains based on the verified main-branch artifact and its PATH-based instructions, as recorded in Stages 31 and 35.

## Current release and validation boundary

The buyer evaluation bundle remains:

- ZIP: `csv-schema-guard-buyer-evaluation-kit-0.1.0.zip`
- Size: 35,210 bytes
- SHA-256: `763354890059645478bf465a841fc84dc79aa0d9a1fa0830f81bd1b5ad9c6408`

The provenance and independent local smoke tests for the embedded distribution remain those recorded in Stage 31. The 12-file bundle integrity check remains recorded in Stage 35.

PR #111 is open, Draft and unmerged. At the current recheck, its head was `251cc572579e56c896d92548cb8cf5ac3ada6e12`, based on `main` at `b89d7702d79a8d066581e72b67483c7e21ea3fb1`.

Workflow run [46424338573](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46424338573) completed with both matrix jobs marked failed. The GitHub job response returned `steps: null` for Python 3.11 and Python 3.12. Neither job executed a test step. This is another runner-allocation/Actions-account blocker tracked by issue [#102](https://github.com/ldc902/ai-business-ecosystem/issues/102), not a code-level test failure. No full-repository pytest pass is claimed.

## Marketplace evidence observed on 30 November 2026

The latest public Upwork catalog/job search found these adjacent offers:

1. [Python script to validate CSV files before replacing existing data](https://www.upwork.com/services/product/development-it-a-python-script-to-validate-csv-files-before-replacing-existing-data-2125222576178987440) — displayed at USD 59. The listing describes one UTF-8 CSV schema, checks headers and field values, duplicate IDs, row counts, amount totals in cents, counts by status and a SHA-256 hash against an approved manifest; it refuses to replace the destination file when checks fail. It advertises two-day delivery and one revision, but excludes scheduling and network/database integrations.
2. [Repeatable CSV quality check with an exception report and Python tool](https://www.upwork.com/services/product/development-it-a-repeatable-csv-quality-check-with-an-exception-report-and-python-tool-2108275311509536466) — displayed at USD 100. Its scope includes one schema plus required-value checks, composite duplicates, whitespace, strict ISO dates, decimal syntax/bounds, allowed values and formula-like strings, with accepted/review outputs and an audit report.
3. [Reusable Python workflow for CSV validation and reporting](https://www.upwork.com/services/product/development-it-a-reusable-python-workflow-for-csv-validation-and-reporting-2096135398270155188) — displayed at USD 149. It describes field mapping, validation rules, an exception list, audit trail, HTML report and reusable source for one CSV workflow.

These are marketplace catalog asking prices and stated scopes. They are not evidence of completed sales, realized seller earnings, conversion rates or buyer demand. They are not direct price comparables: the examples above include value-level business validation, exact totals, duplicate checks, accepted/review rows or content-level rules that CSV Schema Guard 0.1.0 does not implement.

The current search also surfaced Zoho-to-BigQuery roles that mention schema drift, but require existing production connectors, deep Zoho API/GCP experience and demonstrated prior client deployments. Examples: [Zoho API/BigQuery role](https://www.upwork.com/freelance-jobs/apply/Zoho-API-developer-CRM-Books-People-Social-full-data-export-Google-BigQuery-custom-modules-schema-drift_~022120815612544585744/) and [GCP Data Engineer / Zoho connector role](https://www.upwork.com/freelance-jobs/apply/GCP-Data-Engineer-SaaS-BigQuery-ELT-show-the-Zoho-connector-you-already-built-incremental-sync-deletes-schema-drift_~022120815506188703899/). These are explicitly no-apply for this offer.

## Positioning decision

Keep the first-pilot offer narrowly framed as:

> Buyer-operated local monitoring for structural changes in one recurring CSV export, compared with one buyer-approved baseline, producing private non-overwriting drift reports.

Emphasize the specific problem solved: detecting changes in columns, order, likely inferred types, null-rate aggregates, row counts, delimiter and malformed row widths between recurring exports.

Do not describe the product as a general CSV validator, data-quality platform, pre-import safeguard, file-repair tool or business-rule engine. It does not currently check duplicate IDs, exact values, financial totals, allowed values, formula-like strings, or prevent destination-file replacement.

The schedule-ready buyer-run command and local/private operation remain useful aspects of the offer, but do not imply hosted monitoring, automatic notifications or seller-operated access. The buyer retains the files and runs the baseline and scheduled comparison locally.

Keep USD 39 as an unvalidated pilot hypothesis for now. The adjacent USD 59 / 100 / 149 listings do not justify raising or lowering the quote because their scopes and risk differ. Before accepting any fixed-fee pilot, calculate the minimum viable quote from measured setup/support hours, direct costs and actual platform/payment fees.

## Decision and next gate

- No product feature expansion is authorized by this research.
- No competitor listing or buyer message was contacted.
- No application, proposal, listing or account change was submitted.
- No paid spend, funded contract, customer data processing or revenue occurred.
- Continue to keep PR #111 Draft and unmerged until hosted Python 3.11/3.12 tests actually execute and pass, in addition to owner-local checks.
- For commercial progress, qualify only prospects who explicitly need recurring structural-drift monitoring of one CSV and can operate the tool locally. Do not apply to data-warehouse connector or row-level validation work outside current capability.
