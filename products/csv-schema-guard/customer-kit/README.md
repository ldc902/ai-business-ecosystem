# CSV Schema Guard 0.1.0 — Customer Starter Kit

A local command-line tool for monitoring structural changes in recurring CSV exports. It compares a new export with a human-approved baseline and writes a private JSON drift report.

## What is included

- The verified `csv-schema-guard` 0.1.0 Python wheel.
- Synthetic baseline and changed-CSV examples with an expected drift report.
- Windows PowerShell and POSIX installation scripts.
- Cross-platform smoke tests for no-drift, drift, and invalid-input outcomes; non-overwriting reports; and unchanged bundled sample inputs/baseline.
- Scope, privacy, and limitations notes.
- Buyer intake and a reusable delivery handoff template; the buyer keeps the real CSV, baseline and reports locally.

## Requirements

- Python 3.11 or newer.
- Windows 10/11, macOS, or a Linux distribution with a supported Python interpreter.
- No third-party Python runtime dependencies; the package uses the Python standard library.

## Install — Windows PowerShell

Open PowerShell in this folder and run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\scripts\install_windows.ps1
```

The script creates a project-local `.venv` and installs the bundled wheel. It does not install the CLI globally.

Both the Windows PowerShell and POSIX installation scripts check the wheel filename and SHA-256 digest against `BUILD_MANIFEST.txt` before creating the virtual environment or installing the wheel. This detects accidental corruption or a mismatch between the bundled wheel and manifest. The ZIP is not digitally signed, so this check does not independently authenticate who published the bundle or protect against an attacker replacing both files.

Run the sample acceptance checks:

```powershell
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
```

Run a check against your own file:

```powershell
.\.venv\Scripts\csv-schema-guard.exe baseline "D:\Exports\known-good.csv" --out "D:\Config\baseline.json"
.\.venv\Scripts\csv-schema-guard.exe compare "D:\Exports\latest.csv" --baseline "D:\Config\baseline.json" --report "D:\Reports\drift-report.json"
```

For every comparison, choose a new report path. The program will not overwrite an existing report or the source CSV.

**Windows scheduling status:** this kit supports direct/manual CLI execution. The Windows Task Scheduler wrapper with an explicit virtual-environment executable path is being validated separately and is not included as a supported automated setup in this release. Do not assume an interactive virtual-environment activation is inherited by Task Scheduler.

## Install — MacOS / Linux

From this folder:

```bash
bash scripts/install_posix.sh
```

Run the sample acceptance checks:

```bash
.venv/bin/python scripts/smoke_test.py
```

Run a check against your own file:

```bash
.venv/bin/csv-schema-guard baseline /data/exports/known-good.csv --out /data/config/baseline.json
.venv/bin/csv-schema-guard compare /data/exports/latest.csv --baseline /data/config/baseline.json --report /data/reports/drift-report.json
```

## Exit codes

| Exit code | Meaning | Recommended response |
|---:|---|---|
| `0` | No material drift detected | Continue the normal review/workflow. |
| `1` | Drift detected | Ask a responsible person to inspect the report and source-system change. |
| `2` | Input, manifest, path, or configuration error | Correct the invocation or input; do not treat this as a clean result. |

A scheduled process may show exit code `1` as a non-successful run. That is intentional: it is a signal for human review, not a claim that the tool repaired the data.

## Local scheduling — macOS / Linux

The included POSIX runner can be called from cron after installation. Update the paths to your own environment:

```cron
PATH=/absolute/path/to/csv-schema-guard-customer-kit/.venv/bin:/usr/bin:/bin
15 7 * * 1-5 /bin/bash /absolute/path/to/csv-schema-guard-customer-kit/scripts/run_csv_schema_guard.sh /data/exports/latest.csv /data/config/baseline.json /data/reports/schema-guard
```

The report directory must be private and writable by the scheduled user. The input path must resolve to the latest export. If your upstream system generates a changing filename, configure a safe copy/rotation step in your own environment.

## Privacy and data handling

- The tool processes CSV files locally. It does not upload files or call an AI/model provider.
- The baseline records column names and aggregate structural information, not customer row values.
- Reports and manifests can still contain filenames and column names. Treat those as potentially sensitive and keep them private.
- Do not use this initial pilot for personal, payroll, health, bank/payment, identity, credential, or confidential customer data.
- Never send real customer CSVs, manifests, or reports to GitHub issues, public chats, or unapproved cloud services.

## Limitations

- UTF-8 / UTF-8-BOM CSV input only.
- Maximum input size: 25 MiB.
- Maximum nonblank data rows: 250,000.
- Maximum columns: 500.
- Type inference is heuristic. Unusual date/number formats can be classified as text or mixed.
- A drift report is a review signal, not proof of data corruption, a business-impact assessment, or a compliance certificate.
- It does not repair data, fetch exports from external accounts, discover rotating filenames, send email/Slack/webhook alerts, or interpret business meaning.

## Support and acceptance

The initial setup service, if purchased separately, is limited to one CSV feed, one approved baseline, one local machine, one daily/weekly check (where the operating-system runner is supported), one synthetic drift test, and one handoff. Custom integrations, repairs, alerts, multiple feeds, hosted dashboards, and sensitive data are excluded.
