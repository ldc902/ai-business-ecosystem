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

## Run from the repository root

Install the project and its command:

```bash
python -m pip install -e .
csv-quality path/to/input.csv
```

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

Cleaning switches are opt-in. Existing output/report files are never overwritten. `--escape-formulas` prefixes formula-like text with an apostrophe in the output copy; inspect those values before using the file in a downstream system. The tool never decides how ambiguous records should be corrected.

## Sample

`sample_input.csv` contains synthetic names and amounts. It is only a functional example, not customer data or evidence of sales.

## Limitations

This is a first version, not a full data-governance or schema-validation platform. It does not infer business meaning, validate country-specific dates, identify all malformed encodings, or guarantee spreadsheet safety. Review the report and output before relying on them.
