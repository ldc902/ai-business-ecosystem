# CSV Schema Guard

A lightweight local tool for checking whether recurring CSV exports still match a known-good structure.

## Install

Requires Python 3.11+. This tool uses only the Python standard library.

From this folder:

```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate
python -m pip install .
```

## Create a baseline

```bash
csv-schema-guard baseline sample_baseline.csv --out baseline.json
```

## Compare a later export

```bash
csv-schema-guard compare sample_changed.csv --baseline baseline.json --report drift.json
```

Exit codes: 0 = no material drift; 1 = drift detected; 2 = invalid input/manifest or output-path error. This makes it usable in a scheduled script or CI pipeline.

## What it detects

Added or removed fields, reordering, likely type changes, increased missing-value ratio, a large row-count shift, delimiter changes, and rows with inconsistent column counts.

## Privacy and limits

- Everything runs on your machine; no upload or network connection is made.
- A baseline stores header names and aggregate structure only, not customer row values.
- Column names and filenames can still be sensitive; do not publish real manifests.
- Supported input: UTF-8/UTF-8-BOM, maximum 25 MiB, 250,000 nonblank data rows, and 500 columns.
- Type inference is heuristic. Dates and numbers in unusual formats may be classified as text or mixed.
- Drift is a review signal, not proof that an export is wrong.

See `PRODUCT_LISTING.md` for draft positioning and limitations.

## Run the included example

From this directory, after installation:

```bash
csv-schema-guard compare sample_changed.csv --baseline sample_baseline.schema.json
```

This example intentionally exits with code 1 because it contains known drift: an added `currency` column, reordered fields, and an increased missing-value ratio for `amount`. It is a test fixture, not a live customer export.

## Downloadable build artifacts

After a change to this product is merged into `main`, the private workflow **Build CSV Schema Guard distribution** builds a wheel and a source ZIP. Repository users with Actions access can download the artifact from the workflow run under **Artifacts**. The artifact is retained for 14 days; it is not a public product listing.
