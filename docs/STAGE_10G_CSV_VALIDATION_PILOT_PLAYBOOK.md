# Stage 10G — Validation-only CSV pilot operations playbook

**Status (29 November 2026):** CSV Quality Starter 0.3.0 merged to `main` via PR #86. This playbook remains an unsent operating procedure; no seller account, public listing, buyer contact, funded contract, customer file, paid order, or revenue is verified. The merged product distribution is not proof that the service has been sold or delivered.  
**Product:** CSV Quality Starter 0.3.0.  
**Commercial status:** no account, listing, buyer contact, proposal submission, contract, customer file, paid order, or revenue is claimed.

## The offer

**Working service name:** Pre-import CSV Validation Report.

One local validation run for one UTF-8 or UTF-8-BOM CSV export:
- Up to 5,000 nonblank data rows and 30 columns for the first pilot.
- Up to five agreed rule declarations across required values, duplicate-key groups, numeric ranges, and allowed-value sets. Required headers may be included in the rule configuration.
- One aggregate quality summary.
- One JSON issue report with logical CSV record numbers, affected column names, stable rule codes, and generic messages.
- One static HTML report with the same validation summary and a readable, escaped issue table.
- One short written interpretation of counts and limitations.
- One correction/re-run if the output does not match the rules agreed before processing.

**Pilot price hypothesis:** US$15 fixed price. This is not a validated market rate or revenue prediction. Confirm the actual platform fees, taxes, and payout conditions before quoting net proceeds. Do not offer unpaid custom development as part of this fixed-scope pilot.

**Delivery target:** within two business days after the safe input file, rules, and acceptance criteria are complete. This is an operational target, not a guaranteed SLA.

## Market references checked 28 November 2026

The current Upwork Project Catalog crawl provides three useful comparison points:

- A dedicated **product CSV data-quality check** advertises **US$25** for one UTF-8 product CSV up to 500 rows/20 columns, with 10 explicit validation rules, row-level issue CSV (including the observed value), and a PDF checklist. It advertises two-day delivery: https://www.upwork.com/services/product/admin-customer-support-a-product-csv-data-quality-check-before-your-import-2125289862691591979
- A Python validator advertises up to 50,000 rows/20 columns, one agreed duplicate key, up to five required-field checks, record-width validation, and JSON output with affected record numbers; its price was not shown in the retrieved page excerpt: https://www.upwork.com/services/product/development-it-a-python-script-to-validate-csv-files-and-report-duplicate-records-2123156077911001262
- A separate cleanup offer advertises **US$15** for one CSV up to 2,000 rows/10 columns and two simple rules, including a cleaned output. Higher tiers advertise rejected-row output: https://www.upwork.com/services/product/development-it-a-cleaned-deduplicated-and-validated-utf-8-csv-file-2119382951229180461

These are asking prices and provider-described scopes, not verified purchases, completed sales, buyer conversion, or provider performance.

**Positioning decision:** our pilot caps one file at 5,000 rows/30 columns and five agreed rule declarations. It returns an aggregate summary and a row-numbered JSON issue report that omits offending values. The current product does not include a PDF checklist, observed cell values, rejected-row CSV, or cleaned-by-key output. Its value proposition is therefore privacy-minimized validation and rule coverage, not a claim to be a full data-cleaning service.

The US$15 pilot price is an experiment, not a validated tariff. It is at the same advertised entry price as one cleanup competitor but provides a different, narrower deliverable. Reassess after the first paid pilot, actual handling time, buyer feedback, and platform fees.

## Why validation-only

The validator reports missing required values, repeated single/composite keys, values outside configured Decimal ranges, values outside configured allowed sets, and rows with inconsistent field counts. It does not expose source cell values in its issue report.

The customer retains the source data and uses row numbers to inspect records in their own environment. The service does not automatically delete, repair, normalize, impute, merge, or certify records. It does not produce a rejected-rows CSV or a corrected dataset.

This is the honest deliverable today. Do not describe the service as Excel cleaning, fuzzy deduplication, contact enrichment, accounting, compliance certification, or automated data repair.

## Target-fit checklist

**Potential fit**
- Product catalogue or SKU export without personal data.
- Inventory, vendor item, or operational lookup CSV with explicit field definitions.
- Repeated import/export process where the buyer already knows required fields, duplicate identifiers, numeric limits, and allowed status values.
- One flat UTF-8 CSV with a stable header.

**Do not accept within this pilot**
- Customer/contact/personnel lists, bank or payment data, health data, identity documents, passwords, OTPs, credentials, or confidential data.
- Requests for fuzzy/near-duplicate matching, name/email/phone/address normalization, email verification, external enrichment, scraping, OCR/PDF extraction, XLSX input, multi-file joins, CRM/database writes, or hidden macros.
- A buyer who expects the system to decide which conflicting value is correct.
- A rule that cannot be stated unambiguously or tested on a synthetic example.
- A file above the pilot cap or a schema with unstable/missing headers.

The software is not a complete personal-data detector. The operator must review the agreed file type and header names before accepting the file. Do not rely on automation to detect every sensitive field.

## Intake and rule agreement

Before receiving a file, the seller confirms:
1. One UTF-8 CSV, delimiter, header row, approximate row/column counts.
2. The business purpose of the check and the destination import process.
3. Required header columns.
4. Required non-empty columns.
5. Single/composite duplicate keys, exact case-sensitivity expectations, and blank-key policy.
6. Numeric columns and finite minimum/maximum bounds. Store numeric bounds as strings in JSON to preserve decimal notation.
7. Allowed-value sets and exact case-sensitivity.
8. Acceptance examples using synthetic rows or a sanitized schema-only fixture.
9. The report format, delivery date, one-revision boundary, and agreed file retention/deletion terms.

The seller records the final rules in the intake template before processing. Do not infer missing rules from sample data. Ask the buyer through the marketplace to clarify rules before accepting the milestone.

## Resource limits and output integrity

The runtime enforces aggregate working-set ceilings in addition to the input byte/row/column limits:
- Profiling retains at most 500,000 distinct (column, value) entries across all columns.
- Configurable validation retains at most 100,000 unique duplicate-key entries across all duplicate-key groups.
- Exceeding either ceiling stops the operation with an error; the tool does not return a partial profile or validation summary.

When the CLI is asked to create multiple artifacts (for example, a cleaned copy plus JSON and HTML reports), it computes and writes every artifact into temporary sibling directories first. It then publishes completed files using exclusive same-filesystem hard links; existing paths are never overwritten. If publication fails partway through, files successfully published by that invocation are removed on a best-effort basis. Treat all requested outputs as one delivery set and do not use any file unless the CLI exits with its documented success/findings code (0 or 1).

## Delivery procedure

1. **Scope gate:** mark the lead `scope_fit=pass` only when the request matches the pilot and contains no restricted data requirement.
2. **Funded contract:** do not start paid work until the marketplace contract/milestone is actually funded and all platform requirements are satisfied.
3. **Receive file:** use the marketplace's permitted file channel; store it only in an access-controlled local work directory. Do not upload buyer files to ChatGPT, another model provider, a public repository, a public issue, or an unapproved cloud drive.
4. **Preflight:** confirm file type, encoding, size, row/column caps, delimiter, and header names. If the input exceeds agreed scope or contains restricted/sensitive data, stop and use the marketplace channel to agree a safe alternative or decline.
5. **Freeze rules:** write the accepted rules as a versioned JSON file. Keep a copy of the agreed rule document with the job record; do not silently change rules after seeing results.
6. **Run locally:**

```bash
csv-quality input.csv \
  --rules-file rules.json \
  --issues-json validation-issues.json \
  --html-report validation-report.html \
  --json-report quality-summary.json
```

Exit code `0` means no configured findings, `1` means findings were reported, and `2` means the input, rules, or paths were invalid. Exit code `1` is not a failed delivery; it means the report found configured exceptions.

7. **Verify:** inspect the summary, exact issue counts, issue truncation flag, record numbers, referenced columns, and generic messages. Confirm no source cell values or duplicate keys appear in the issue JSON. Confirm the original file's SHA-256 is unchanged before/after processing. Never edit the source.
8. **Handoff:** deliver the summary, issue JSON, and written note that explains the configured rules, counts, row numbering convention, truncation state, and review limitations.
9. **Buyer review:** ask the buyer to confirm whether the report matches the agreed schema/rules. A revision is limited to correcting an implementation defect or rerunning the agreed rules; new schemas or new rule sets require a new scope.
10. **Retention:** follow the written retention/deletion terms agreed before transfer and applicable platform requirements. Do not claim deletion until the working copies, temporary files, and backups covered by the agreement have actually been handled.
11. **Close ledger:** track delivery, buyer acceptance, platform-cleared funds, and VND bank settlement as separate states.

## Acceptance criteria for a completed pilot

- The CLI completed with exit code 0 or 1; exit code 2 is a processing failure.
- The rule configuration matches the written buyer agreement.
- The summary and issue reports use the expected schema and contain the expected counts.
- The HTML report displays the full count-by-rule summary, row numbers and truncation state; it contains no source cell values and opens without an internet connection.
- Each issue refers to a valid logical CSV record number; record 1 is the header and the first data record is record 2.
- The issue report contains no source cell values, full source rows, or duplicate-key values.
- If more than 10,000 details are found, total counts remain accurate and `issues_truncated=true` is disclosed.
- The buyer receives all agreed deliverables and understands that findings require their own review.
- The original source is unchanged.

## Commercial recordkeeping

Use the empty template `docs/templates/csv_validation_pilot_pipeline.csv`. Assign a pseudonymous lead ID. Do not put personal names, phone numbers, email addresses, customer data, or bank details in the repository. Record:
- Lead found / scope fit.
- Proposal draft approved by the real account owner / proposal submitted.
- Interview / contract / funded milestone.
- File received / validation complete / delivery / buyer acceptance.
- Platform-cleared amount / payout initiated / VND bank settlement.
- Fees, refunds, and costs.

Do not count a message, proposal, interview, funded milestone, invoice, or pending withdrawal as revenue. Record revenue only when the platform reports funds cleared; record bank settlement only when the funds arrive in the bank account.

## Human-only actions and current blockers

The real seller must operate an account in their true identity, accept marketplace terms, complete any KYC, approve and submit proposals, agree contracts, and configure a supported payout method whose beneficiary matches the verified seller identity. These actions must not be delegated to an AI under the seller's identity.

No account, listing, outreach, proposal, or buyer contact has been performed by this project. The seller account and the payout account are not connected to the repository. Do not put account credentials, OTPs, identity documents, or full bank details into repository files or this chat.

## Stop conditions

Stop and do not process the file when:
- The input contains restricted personal/financial/health/identity/credential data.
- The buyer requests an unsupported feature or an ambiguous rule.
- The file schema differs from the agreed header or violates the limits.
- The output exposes source values or fails the acceptance checks.
- The contract is not funded or the platform's terms do not permit the activity.
- The buyer requires a guarantee that the data is legally or commercially correct.

A declined or paused request is preferable to claiming a capability the product does not have.
