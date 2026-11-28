# Marketplace service draft — Pre-import CSV Validation Report

**Status:** unsent draft. Not published, not buyer-validated, and not evidence of prior client work.

## Project Catalog title

I will validate your UTF-8 CSV and deliver a clear data-quality report

## Short description

I will validate one operational CSV export against rules you define before processing. You receive a row-numbered JSON issue report, a readable offline HTML report, and a short summary. The work runs locally; the original CSV is not modified, and issue details do not expose source cell values.

## Basic package — US$15 pilot hypothesis

**Delivery:** 2 business days after the funded contract, scope agreement, and safe input are complete.

**Included**
- One UTF-8 or UTF-8-with-BOM CSV file.
- Up to 5,000 nonblank data rows and 30 columns.
- Up to five agreed rule declarations covering required values, duplicate-key groups, numeric ranges, allowed-value sets, and/or required headers.
- Aggregate quality summary.
- Row-numbered JSON issue report with stable rule codes, column names, and generic messages.
- Static offline HTML report.
- Short explanation of what was checked, what was found, and what the report does not establish.
- One correction/re-run if the delivered report does not match the rules agreed before processing.

**Not included**
- Automatic cleanup, rejected-row export, or corrected CSV.
- Fuzzy/near-duplicate matching, normalization, enrichment, or multi-file joins.
- Excel/XLSX, PDF, database, CRM, API, or cloud integrations.
- Accounting, compliance certification, security certification, or a guarantee that an import will succeed.
- Customer/contact, employee, bank/payment, health, identity, credential, or confidential data.

The US$15 amount is a starting price hypothesis only. Confirm current platform fees, taxes, and payout conditions before publishing or accepting an order. Do not treat it as a validated market price or guaranteed net proceeds.

## What I need from the buyer

1. The purpose of the import and the expected header names.
2. A description of the CSV format, encoding, delimiter, and approximate row/column counts.
3. The exact required columns and which fields must be non-empty.
4. The duplicate-key fields and whether comparisons are case-sensitive.
5. Numeric columns and minimum/maximum values, if applicable.
6. Allowed-value lists and case-sensitivity, if applicable.
7. A synthetic or header-only example that demonstrates the expected rules.
8. Confirmation that the buyer owns or is authorized to provide the file and that it contains no excluded data.

Do not upload a real file until the contract is funded, the exact scope has been agreed, and the file has passed the preflight privacy/scope check. If the file contains excluded information, stop and decline or agree a safe alternative through the marketplace.

## Delivery files

- `quality-summary.json` — aggregate row/column counts and issue totals.
- `validation-issues.json` — row numbers, rule codes, affected columns, and generic explanations; no source cell values.
- `validation-report.html` — standalone offline report with escaped content and no external scripts/assets.
- `handoff.md` — concise explanation of rules, findings, limitations, and how to review rows in the buyer's own source file.

## Buyer-facing workflow

1. Agree the exact file shape, rules, exclusions, and acceptance criteria.
2. Confirm the marketplace contract/milestone is funded.
3. Receive the authorized file using the platform's permitted channel.
4. Validate file type, encoding, dimensions, rule clarity, and excluded-data restrictions.
5. Freeze and run the agreed rules locally without modifying the original.
6. Check the report counts, record references, truncation state, and absence of source values.
7. Deliver the four files through the marketplace and answer questions about the agreed checks.
8. Complete one correction/re-run only when the output differs from the frozen rules or an implementation defect is confirmed.

## FAQ copy

**Will you clean or change my CSV?**

No. This pilot validates and reports. It does not modify the source file, decide which conflicting value is correct, or generate a cleaned/rejected-row file.

**Do you need access to my spreadsheet, CRM, or database?**

No. The pilot accepts one local CSV file. It does not connect to your CRM, database, or cloud account.

**Are my cell values shown in the issue report?**

No. The JSON and HTML issue reports contain logical record numbers, rule codes, column names, and generic messages—not source cell values or duplicate-key values.

**Can you process customer, employee, payment, or health records?**

No. This initial pilot excludes personal, financial/payment, health, identity, credential, and confidential records. It is designed for suitable operational/product CSVs only.

**Does a report with no findings guarantee the import will work?**

No. It means only that the file passed the specific rules agreed for this run. It does not prove business correctness, downstream compatibility, or regulatory compliance.

**Can you check an XLSX file or multiple files?**

Not in this pilot. Input is one UTF-8 or UTF-8-BOM CSV file. XLSX, PDFs, joins, and multi-file workflows are out of scope.

## Publication checklist (owner only)

- [ ] Verify the real marketplace account, eligibility, tax details, and KYC.
- [ ] Confirm the seller payout route is active and uses the same legal beneficiary name.
- [ ] Review the live service category, platform fee, proposal/lead cost, refund and dispute rules.
- [ ] Confirm the exact package price, currency, delivery time, one-revision rule, and exclusions.
- [ ] Preview every claim and description; remove any claim not supported by the merged product.
- [ ] Publish only after the real owner approves the final listing.

**No AI-generated video, AI media generation, compliance certification, perfect accuracy, or previous-client result is claimed by this offer.**
