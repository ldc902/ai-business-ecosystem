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
- Supported input: UTF-8/UTF-8-BOM, maximum 25 MiB, 250,000 nonblank data rows, and 500 columns. Type inference keeps per-column aggregate counters rather than retaining all source cell values.
- Type inference is heuristic. Dates and numbers in unusual formats may be classified as text or mixed.
- Drift is a review signal, not proof that an export is wrong.

See `PRODUCT_LISTING.md` for draft positioning and limitations. The separately packaged customer starter kit is under `customer-kit/` and includes buyer intake, privacy notes, acceptance checks and a delivery handoff template. It remains a draft until the wheel build and packaged smoke tests execute successfully.

## Run the included example

From this directory, after installation:

```bash
csv-schema-guard compare sample_changed.csv --baseline sample_baseline.schema.json
```

This example intentionally exits with code 1 because it contains known drift: an added `currency` column, reordered fields, and an increased missing-value ratio for `amount`. It is a test fixture, not a live customer export.

## Downloadable build artifacts

After a change to this product is merged into `main`, the GitHub Actions workflow **Build CSV Schema Guard distribution** builds a wheel, a recursively assembled source ZIP, and the customer starter ZIP. The source ZIP preserves nested product paths (including the customer-kit source files), excludes common repository, environment, virtual-environment, cache, build and distribution directories (case-insensitively), OS metadata files (`.DS_Store` and `Thumbs.db`, case-insensitively), local environment paths (`.env` and `.env.*`, case-insensitively), common credential files and private-key files, skips symbolic links, and includes a SHA-256 manifest. Because this repository is public, anyone with read access can download the workflow artifact from the run under **Artifacts**. It is retained for 14 days and is a temporary distribution bundle, not private storage or a public product listing.


## Run it on a schedule

After creating a baseline from a **known-good export that a human has approved**, the comparison can be scheduled locally. The runners create a new JSON report on each run; they never overwrite the prior report or the source CSV.

**Windows PowerShell — manual or explicitly configured environment**

    powershell.exe -NoProfile -File .\run_csv_schema_guard.ps1 -InputCsv "D:\Exports\latest.csv" -BaselineJson "D:\Config\baseline.json" -ReportDirectory "D:\Reports\csv-schema-guard"

The current PowerShell wrapper resolves `csv-schema-guard` from PATH. An interactive virtual-environment activation is not inherited by a fresh Task Scheduler process. Until the explicit-`CliPath` runner in PR #105 has passed on a Windows runner and is included in a released package, do not promise automated Windows Task Scheduler setup for a buyer whose CLI is only installed inside a local virtual environment. Windows manual CLI invocation remains supported; a globally installed CLI on the task's PATH may also work, subject to local verification.

**Linux / macOS**

    bash ./run_csv_schema_guard.sh /data/exports/latest.csv /data/config/baseline.json /data/reports/schema-guard

Example weekday cron entry (adapt paths and schedule to the buyer's environment):

    PATH=/opt/csv-schema-guard/.venv/bin:/usr/bin:/bin
    15 7 * * 1-5 /bin/bash /opt/csv-schema-guard/run_csv_schema_guard.sh /data/exports/latest.csv /data/config/baseline.json /data/reports/schema-guard

The POSIX runner is designed to use the explicit virtual-environment CLI path and can be configured in cron. Both runners preserve the CLI exit code: 0 means no material drift, 1 means drift was detected and needs human review, and 2 means the input/configuration or execution is invalid. A scheduler may show exit code 1 as a non-successful run; that is intentional. Configure any notification in the buyer's existing scheduler/CI system. Email, Slack, webhook alerts, automatic source retrieval, and automatic repair are not included.

The configured input path must point to the latest export (or a customer-controlled copy of it). If the upstream system produces a new filename every time, the buyer must configure their own safe copy/rotation step. Do not silently overwrite a baseline after a drift alert. A human must approve a new baseline only after confirming that the source-system change is expected.

Reports and manifests contain filenames and column names even though they omit cell values. Keep them in a private local directory; column names themselves may be sensitive. Do not use this first pilot with personal, payroll, financial, health, identity, credential, or confidential customer data.

See PRODUCT_LISTING.md for the first-week setup-service scope and the scheduled-runner scripts for local execution.
