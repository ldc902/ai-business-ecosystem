# CSV Quality Starter

A small offline utility for checking CSV files before importing them into a spreadsheet, CRM, reporting workflow, or data pipeline.

## What it checks

- Missing values by column.
- Exact duplicate records after whitespace normalization.
- Blank rows and inconsistent row widths.
- Distinct and numeric-value counts per column.
- Formula-like cells that may need review before a file is opened in spreadsheet software.

The report contains column names and aggregate counts, not source cell values. Files stay on the local machine; the utility makes no network requests.

## Requirements

- Python 3.11 or later.
- UTF-8 or UTF-8-with-BOM CSV input.
- Maximum input size: 25 MiB; maximum data rows: 250,000; maximum columns: 500.
- Aggregate profile tracking is capped at 500,000 distinct (column, value) entries; configurable duplicate-key validation is capped at 100,000 unique key entries across all groups. Exceeding a cap stops the operation with an error instead of retaining unbounded tracking state.

## Install from this product folder

```bash
python -m venv .venv
# Windows PowerShell
.venv\\Scripts\\Activate.ps1
# macOS / Linux
source .venv/bin/activate
python -m pip install .
csv-quality path/to/input.csv
```

The same CLI is also available from the repository root with `python -m pip install -e ".[dev]"`.

Audit and save an aggregate JSON report:

```bash
csv-quality path/to/input.csv --json-report report.json
```

Create a separate cleaned copy (the input is never modified):

```bash
csv-quality path/to/input.csv \\
  --output cleaned.csv \\
  --trim-whitespace \\
  --drop-blank-rows \\
  --drop-duplicates \\
  --escape-formulas \\
  --json-report report.json
```

Cleaning switches are opt-in. Existing output/report files are never overwritten. When the CLI is asked to create multiple outputs, it stages every requested artifact first and publishes the files only after all artifacts are ready. Publication uses exclusive hard links on the destination filesystem; that filesystem must support hard links. If publication fails, the command returns exit code 2 and removes files it created during that invocation on a best-effort basis. `--escape-formulas` prefixes formula-like text with an apostrophe in the output copy; inspect those values before using the file in a downstream system. The tool never decides how ambiguous records should be corrected.

## Configurable validation (0.2.0)

Create a JSON rules file using the exact format `csv-quality-rules/v1`:

```json
{
  "format": "csv-quality-rules/v1",
  "required_columns": ["record_id", "amount"],
  "required_values": ["record_id", "amount"],
  "duplicate_keys": [["record_id"], ["tenant_id", "external_id"]],
  "numeric_ranges": [
    {"column": "amount", "min": "0", "max": "100000"}
  ],
  "allowed_values": [
    {"column": "status", "values": ["open", "closed"], "case_sensitive": false}
  ]
}
```

Run the validation and write a separate row-numbered exception report:

```bash
csv-quality input.csv --rules-file rules.json \\
  --issues-json validation-issues.json \\
  --json-report quality-summary.json
```

The command returns exit code **0** when there are no findings, **1** when validation issues are found, and **2** for invalid inputs/rules/output paths. Issue records contain the logical CSV record number (header is record 1), rule code, column names, and a generic message. Duplicate findings include the first matching record number. Source cell values are never included. Detailed issues are capped at 10,000; total issue counts and an explicit truncation flag remain available.

Rules support required header columns, required non-empty values, up to 10 single/composite duplicate-key groups, decimal numeric minimum/maximum ranges, and allowed-value sets. Numeric bounds are best supplied as strings to preserve decimal precision. Incomplete duplicate keys are skipped; list those key fields in `required_values` when blanks should also be reported. Every finding is a review signal, not an automatic correction or proof of a business error.

## Human-readable HTML report (0.3.0)

Add --html-report validation-report.html alongside --rules-file rules.json to create a standalone HTML view of the configured validation result. It shows the pass/findings status, row counts, full issue counts by rule code, logical CSV record numbers, affected column names, generic explanations, and whether the detailed list was truncated. It does not include source cell values, full rows, duplicate-key values, or the configured allowed-value sets.

All untrusted filenames, column names, rule codes, and messages are HTML-escaped before rendering. The file contains inline static CSS only: no JavaScript, external fonts, scripts, images, network requests, or browser storage. The JSON output remains available and machine-readable.

Example command:

    csv-quality input.csv --rules-file rules.json --issues-json validation-issues.json --html-report validation-report.html

## Standalone distribution

Package version 0.3.0. The folder includes its own CLI module and build metadata. The GitHub Actions workflow builds and smoke-tests a wheel and source ZIP after a matching change is merged into `main`. Because this repository is public, anyone with read access can download the resulting 14-day workflow artifacts. They are temporary distribution bundles, not private storage or public product listings.

## Sample

`sample_input.csv` contains synthetic names and amounts. It is only a functional example, not customer data or evidence of sales.

## Limitations

This is a first version, not a full data-governance or schema-validation platform. It does not infer business meaning, validate country-specific dates, identify all malformed encodings, or guarantee spreadsheet safety. Review the report and output before relying on them.
