# Privacy, scope, and limitations

## Data flow

CSV Schema Guard reads the source CSV and a baseline manifest from the local filesystem. It computes header/column structure and aggregate quality signals, then writes a JSON report to a local path selected by the operator. It makes no HTTP requests and does not send data to a model provider.

The source file is read-only from the tool's perspective. A report path that already exists is rejected; the tool does not overwrite an earlier report.

The initial setup service is designed so the buyer does not send the real CSV, raw rows, baseline manifest or detailed report to the seller. The buyer installs, creates the approved baseline and runs comparisons on their own device. No remote desktop or source-system credentials are required. If the buyer requires the seller to receive the real file or access a production environment, stop and obtain a separate data-handling review; that work is outside the initial pilot.

## Data minimization

The baseline and reports do not contain customer row values by design. Type inference retains aggregate per-column category counters, not the full set of source cell values. The tool still reads each current CSV record and enforces the documented file, row, and column limits. Baselines and reports can contain filenames, column names, aggregate counts, and structural metadata. Column names themselves may disclose business context. Store them with the same access controls as the source export.

## Out-of-scope data for the initial pilot

Do not use this kit with personal data, payroll, health information, bank/payment records, identity information, credentials, or confidential customer files. A future broader data-handling scope requires a separate review and explicit agreement.

## Interpretation

Drift flags do not prove that an export is wrong. A changed schema may be expected. A human must inspect the report and decide whether a new baseline is appropriate. Never automatically replace the baseline after a drift event.

## Not included

No source-system connectors, automatic retrieval, data cleaning, repair, reconciliation of business meaning, alert delivery, hosted dashboard, compliance certification, or guarantee of zero false positives.
