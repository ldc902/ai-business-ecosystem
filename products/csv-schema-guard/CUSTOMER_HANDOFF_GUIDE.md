# CSV Schema Guard — customer pilot handoff guide

**Pilot scope:** one CSV schema, one buyer-approved baseline, one local machine, one daily or weekly check, one private report directory, and one handoff/revision round.

**Privacy model:** the buyer keeps the original CSV, baseline and reports on their own machine. The first pilot does not require the seller to receive raw data, access a CRM, log in to the buyer's computer, or receive passwords/OTPs. The buyer runs the baseline, verification and scheduled job locally. The seller can work from a synthetic sample or a redacted header/schema description.

## 1. Check the input and machine

The first pilot supports:
- Python 3.11 or later;
- UTF-8 or UTF-8-with-BOM CSV;
- at most 25 MiB, 250,000 nonblank data rows and 500 columns;
- one stable local file path or a buyer-controlled step that copies the latest export to a stable path.

Do not use this first pilot with personal, payroll, financial, health, identity, credential, or confidential customer data. Column names and filenames may themselves be sensitive; keep all local reports private.

## 2. Install in a local virtual environment

Obtain the approved CSV Schema Guard product folder from the seller. Open a terminal in that folder.

### Windows PowerShell

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install .
csv-schema-guard --help
~~~

The PowerShell runner can target the virtual-environment executable directly, so the scheduled task does not need to inherit an activated terminal session.

### macOS / Linux

~~~bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install .
csv-schema-guard --help
~~~

Keep the virtual environment and customer data in private local folders. Do not commit the environment, CSV, baseline, or reports to Git.

## 3. Create the baseline from a buyer-approved export

The buyer chooses a known-good export and approves that it represents the structure future exports should follow. Do not choose a baseline just because it is the newest file; it must be reviewed as the intended reference.

Example:

~~~text
csv-schema-guard baseline "D:\PrivateData\Exports\approved.csv" --out "D:\PrivateData\Config\baseline.schema.json"
~~~

The schema manifest records column names, positions, inferred types, row counts and aggregate missing-value rates. It does not store source cell values. Column names and filenames can still be sensitive, so keep the manifest private.

The tool refuses to overwrite an existing baseline. When the source system legitimately changes, the buyer must review the drift, approve the new structure, then create a new baseline at a new path. Do not silently replace the previous baseline after a drift alert.

## 4. Verify the three exit codes

Run the comparison against the buyer's latest export:

~~~text
csv-schema-guard compare "D:\PrivateData\Exports\latest.csv" --baseline "D:\PrivateData\Config\baseline.schema.json" --report "D:\PrivateData\Reports\first-check.json"
~~~

Expected exit codes:
- **0 — no material drift:** schema and tracked quality measures remain within the configured thresholds.
- **1 — drift detected:** at least one structural/quality change needs the buyer's data owner to review it. This is a valid finding, not an execution crash.
- **2 — invalid input/configuration/output:** the file, baseline, or report path could not be used.

The known-good sample should return 0 when compared to a baseline created from the same sample. The included sample_changed.csv is deliberately different: it adds currency, reorders fields and increases missing values. It should return 1. Invalid paths/manifests should return 2.

## 5. Configure one scheduled check

The runner creates a unique, non-overwriting JSON report on each run. The report parent directory is created when the CLI writes the report. The buyer controls the report directory and retention policy.

### Windows Task Scheduler

1. Create a private report directory, e.g. D:\PrivateData\Reports\schema-guard.
2. In Task Scheduler, create a task under the local account that can read the export and baseline and write the report directory.
3. Set the program to powershell.exe.
4. Use arguments like the following, adapting all paths:

~~~powershell
-NoProfile -File "C:\Tools\csv-schema-guard\run_csv_schema_guard.ps1" -InputCsv "D:\PrivateData\Exports\latest.csv" -BaselineJson "D:\PrivateData\Config\baseline.schema.json" -ReportDirectory "D:\PrivateData\Reports\schema-guard" -ExecutablePath "C:\Tools\csv-schema-guard\.venv\Scripts\csv-schema-guard.exe"
~~~

5. Choose the buyer-approved daily or weekly schedule.
6. Run the task manually once and inspect the new report before relying on the schedule.

Do not weaken the machine's PowerShell execution policy to make the task work. Follow the buyer's existing local policy.

### macOS / Linux cron

1. Keep the input, baseline and report directories private to the buyer's user.
2. Add a cron entry with an absolute path to the virtual-environment executable:

~~~cron
15 7 * * 1-5 CSV_SCHEMA_GUARD_BIN=/opt/csv-schema-guard/.venv/bin/csv-schema-guard /bin/bash /opt/csv-schema-guard/run_csv_schema_guard.sh /data/private/latest.csv /data/private/baseline.schema.json /data/private/reports/schema-guard
~~~

3. Adapt the schedule, executable, input, baseline and report paths. Run the same command manually once before enabling the schedule.

Cron and Task Scheduler receive exit code 1 when drift is detected. Configure any notification or monitoring only in the buyer's existing approved scheduler/monitoring environment; email, Slack, webhook alerts and automatic remediation are not included in this pilot.

## 6. Acceptance checklist

- [ ] Buyer approves the known-good baseline and its intended schema.
- [ ] Python 3.11+ and the local CLI installation work on the buyer's machine.
- [ ] Unchanged export returns exit code 0.
- [ ] Synthetic or buyer-approved drift example returns exit code 1.
- [ ] Invalid input/configuration returns exit code 2.
- [ ] Scheduled task/cron command runs using the intended local account and virtual environment.
- [ ] Every run creates a new report; prior reports and baseline are not overwritten.
- [ ] Original source CSV remains unchanged.
- [ ] Buyer can inspect the report and decide whether a detected change is expected.

## 7. Boundaries and exclusions

The pilot does not clean or repair data, infer business correctness, validate accounting totals, deduplicate fuzzy matches, discover new filenames, connect to a source system/API/CRM, send notifications, host a dashboard, or monitor multiple schemas/machines. A detected drift is a review signal, not proof of business impact. Type inference is heuristic.

The buyer retains responsibility for source-data permissions, local access controls, baseline approval, report retention, scheduled-job permissions and decisions about whether a change is expected.

**Seller access boundary:** the seller supplies the package, written instructions, a buyer-run acceptance checklist and one clarification/revision round. The pilot does not require remote desktop, admin credentials, passwords, OTPs, API keys, or copies of sensitive exports. Any request for additional data access or system integration requires a separate written scope and owner approval.
