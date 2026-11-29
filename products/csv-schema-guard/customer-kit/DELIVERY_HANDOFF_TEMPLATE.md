# Delivery handoff — CSV Schema Guard local setup

Use this template for one agreed feed. Fill only information that is safe to share through the approved marketplace channel. Never attach the real CSV, row values, baseline manifest or detailed production report unless a separately reviewed agreement explicitly permits it; the initial pilot is designed so none of those files need to leave the buyer's device.

## 1. Delivery record

- Contract / milestone reference:
- Delivery date:
- Package version: CSV Schema Guard 0.1.0
- Operating system:
- Python version (3.11+):
- Export frequency:
- Local input placeholder: `<EXPORT_DIR>/latest.csv`
- Local baseline placeholder: `<CONFIG_DIR>/baseline.json`
- Local private report directory placeholder: `<PRIVATE_REPORT_DIR>`
- Buyer-approved baseline confirmation: Yes / No
- Buyer acceptance contact/role (not personal contact data):

## 2. Install and smoke-test

The buyer installs the kit locally and runs the bundled synthetic smoke test.

**Windows PowerShell**
```powershell
.\.\scripts\install_windows.ps1
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
```

**macOS / Linux**
```bash
bash scripts/install_posix.sh
.venv/bin/python scripts/smoke_test.py
```

Expected synthetic results: no drift = 0, drift = 1, invalid input = 2, existing report path = 2 with no overwrite. This validates the bundled tool against synthetic fixtures; it does not validate the buyer's business rules or source-system semantics.

## 3. Create the baseline locally

The buyer selects a known-good export and runs the command on their own machine:

**Windows**
```powershell
.\.venv\Scripts\csv-schema-guard.exe baseline "<EXPORT_DIR>\known-good.csv" --out "<CONFIG_DIR>\baseline.json"
```

**macOS / Linux**
```bash
.venv/bin/csv-schema-guard baseline "<EXPORT_DIR>/known-good.csv" --out "<CONFIG_DIR>/baseline.json"
```

The buyer inspects and approves the baseline. The baseline includes file metadata, header names and aggregate structure; it contains no row values by design, but filenames and column names may still be sensitive. Keep it private.

Never automatically replace the baseline after a drift event.

## 4. Compare the latest export

**Windows**
```powershell
.\.venv\Scripts\csv-schema-guard.exe compare "<EXPORT_DIR>\latest.csv" --baseline "<CONFIG_DIR>\baseline.json" --report "<PRIVATE_REPORT_DIR>\drift-report-001.json"
```

**macOS / Linux**
```bash
.venv/bin/csv-schema-guard compare "<EXPORT_DIR>/latest.csv" --baseline "<CONFIG_DIR>/baseline.json" --report "<PRIVATE_REPORT_DIR>/drift-report-001.json"
```

Choose a new report filename for each run. An existing report path is rejected rather than overwritten.

## 5. Scheduler configuration

- macOS/Linux: the buyer may configure the included POSIX runner in cron after adapting absolute paths and the run schedule.
- Windows: this kit supports direct/manual CLI invocation only. Do not promise Windows Task Scheduler automation from this kit. A separate runner is being validated and must pass Windows verification before it is included in a commercial delivery.
- If the upstream export filename changes, the buyer owns any safe local copy/rotation step.
- The buyer must configure a human review process for exit code 1.

## 6. Exit-code interpretation

| Code | Meaning | Action |
|---:|---|---|
| 0 | No material drift detected against this baseline | Continue the normal workflow; do not infer complete data correctness |
| 1 | Material structural/aggregate drift detected | Human inspects the report and asks the source-system owner whether the change is expected |
| 2 | Input, baseline, path or configuration error | Correct the invocation/configuration; do not treat this as a clean run |

No automatic repair, baseline refresh, notification, import block or source-system write is performed by the tool.

## 7. Acceptance record

- [ ] Synthetic no-drift case returned 0.
- [ ] Synthetic drift case returned 1.
- [ ] Invalid-input case returned 2.
- [ ] Existing report was not overwritten.
- [ ] Buyer created and approved the baseline locally.
- [ ] Buyer completed one comparison locally.
- [ ] Source CSV and baseline remained unchanged during comparison.
- [ ] Reports are stored in a private buyer-controlled directory.
- [ ] Buyer knows who reviews exit code 1.
- [ ] Buyer has accepted the exact limitations and one-revision scope.

Record the acceptance status and marketplace message reference; do not copy the customer's CSV, baseline or report into the repository or this handoff.

## 8. Support boundary

Included: clarification of the documented commands, one agreed feed, one local machine, one check schedule within supported platform scope, synthetic acceptance and one correction/revision within the funded scope.

Excluded: accessing the buyer's machine, remote desktop, receiving real CSV files, source-system credentials, automatic retrieval, data repair, multiple feeds, notifications, integrations, dashboard hosting, tax/accounting judgements or sensitive-data processing.
