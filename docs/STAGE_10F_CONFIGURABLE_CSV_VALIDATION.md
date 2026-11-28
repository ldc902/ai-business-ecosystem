# Stage 10F — Configurable CSV validation and row-level exception reporting

**Status:** merged via PR #85 in commit `c66aa09256bd318aef9682be4d1f8d7a91330d3c`. Main CI run `46120875725` passed 563 tests on Python 3.11 and 563 on Python 3.12. Main distribution run `46120875691` built artifact `csv-quality-starter-0.2.0` (artifact ID `15253227437`; created 28 November 2026 and expires 12 December 2026). The downloaded archive passed ZIP integrity checks; the wheel installed in a fresh local virtual environment and the sample CLI validation produced the expected three findings without exposing sample cell values.  
**Package:** `csv-quality-starter 0.2.0`; main ecosystem version planned as `0.3.3`.  
**Scope:** local CSV validation only. No upload, provider API, external integration, customer data, marketplace publication, or financial action.

## Objective

Upgrade CSV Quality from aggregate profiling and exact-row cleanup into an explicitly configured validator that reports which logical CSV records violate which rules. It addresses part of the direct-competitor gap recorded in Stage 10E: required-field rules, user-selected duplicate keys, numeric ranges, allowed-value lists, and row-numbered issue output.

It is not a fuzzy deduplication or general-purpose data-repair system.

## Rules format

The JSON document must use the versioned format `csv-quality-rules/v1`. Example:

```json
{
  "format": "csv-quality-rules/v1",
  "required_columns": ["record_id", "amount"],
  "required_values": ["record_id", "amount"],
  "duplicate_keys": [
    ["record_id"],
    ["tenant_id", "external_id"]
  ],
  "numeric_ranges": [
    {"column": "amount", "min": "0", "max": "100000"}
  ],
  "allowed_values": [
    {"column": "status", "values": ["open", "closed"], "case_sensitive": false}
  ]
}
```

Supported rules:
- **required_columns:** each named header must exist exactly after trimming header-edge whitespace.
- **required_values:** each nonblank data record must contain a non-empty value in each named column.
- **duplicate_keys:** up to 10 key groups. Each group may contain one or more columns. Keys are compared case-sensitively after trimming cell-edge whitespace. An incomplete key is skipped; add those fields to `required_values` to flag missing components. The first occurrence is retained as the related row number; each later occurrence produces a duplicate issue.
- **numeric_ranges:** up to 100 per-column rules, each with a finite `min`, `max`, or both. Values are parsed with Python `Decimal`; use strings in JSON bounds to avoid binary floating-point representation.
- **allowed_values:** up to 100 per-column rules with 1–1,000 strings each. Comparison is case-sensitive by default; `case_sensitive: false` performs Unicode case-folded comparison.

The rules document has a 64 KiB limit. Unsupported keys, duplicate rule declarations for the same numeric/allowed-value column, invalid bounds, duplicate allowed values after normalization, and references to absent CSV headers fail closed with exit code 2.

## Run

```bash
csv-quality input.csv \
  --rules-file rules.json \
  --issues-json validation-issues.json \
  --json-report quality-summary.json
```

Exit codes:
- `0`: no validation findings.
- `1`: one or more validation findings.
- `2`: invalid CSV, rules document, missing configured header, or output-path conflict.

The standalone package includes `sample_rules.json` and CI runs the same validation over `sample_input.csv`.

## Exception report

`validation-issues.json` contains:
- `row_number`: logical CSV record ordinal, with header record 1 and first data record 2. Blank records count toward later record numbers.
- `code`: stable machine-readable rule code.
- `columns`: affected header names; row-width mismatch uses an empty list.
- `message`: generic explanation that does not echo cell values.
- `related_rows`: first occurrence row number for duplicate-key findings.

The report never includes the offending value, complete source row, key values, or allowed-value configuration. It includes full `issue_count` and `issue_counts` plus up to 10,000 issue details. When further issues exist, `issues_truncated=true`. This bounds report size without hiding that the report is incomplete.

Validation is read-only. It does not alter, remove, normalize, impute, or repair source values. The existing cleaner remains separate and opt-in. Findings are review signals, not proof that a record is invalid for the buyer's business.

## Regression and package checks

- Required header and non-empty value checks.
- Single-column and composite duplicate keys, including incomplete key behavior.
- Decimal numeric bounds, invalid numeric values, and allowed-value comparison.
- Malformed row widths.
- Missing header references and invalid rule documents.
- No source cell values in issues output.
- Full issue counts with bounded issue detail/truncation behavior.
- Exit-code behavior and collision protection for the rules file and report outputs.
- Application/standalone source byte parity.
- Standalone 0.2.0 wheel build/install and sample validation smoke test.
- Main CI on Python 3.11 and 3.12.

Passing tests confirm deterministic software behavior on fixtures; they do not establish the business correctness of a customer's rules or data.

## Commercial impact

The tool now covers several specific capabilities advertised by some competing CSV validator services: configurable required values, key-based duplicate detection, numeric bounds, allowed-value rules, and row-numbered exceptions. It still does **not** support fuzzy matching, name/email/phone normalization, external email verification, Excel workbook input, multi-file joins, domain-specific business semantics, or row-level transformation/deletion audit logs.

The Stage 10E US$15 pilot price remains an unvalidated hypothesis. Do not publish or submit a proposal until the rules and issue report are reviewed on a second independent synthetic fixture, delivery time is measured, and the seller's account/KYC/payout setup is complete.

## Safety boundaries

- The process remains local-only and has no network or model-provider calls.
- Do not use customer, personal/contact, bank, health, identity, credential, or confidential data without a separately reviewed lawful basis, access-control, retention, and deletion process.
- Header names and filenames are still present in the aggregate quality summary and can themselves disclose sensitive context.
- No customer file is included in CI; all fixtures are synthetic.
