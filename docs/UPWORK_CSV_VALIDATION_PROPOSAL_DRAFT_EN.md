# Proposal draft — Pre-import CSV validation report

**Not submitted.** No buyer has been contacted. The seller must use this only after creating and verifying their own account and must make sure every statement accurately reflects their identity, experience, availability, and platform status.

Hello,

I can validate one UTF-8 CSV export against a set of rules agreed before processing, then provide a concise quality summary and a row-numbered JSON exception report.

The local Python tool supports:
- Required header and non-empty field checks.
- Exact duplicate detection using one or more agreed single/composite keys.
- Configurable finite numeric minimum/maximum bounds.
- Allowed-value checks with explicit case-sensitivity.
- Inconsistent row-width detection.

The issue report identifies the logical CSV record number, affected column names, and a generic rule message. It deliberately does not copy source cell values or duplicate-key values into the report. The original file is not modified. Findings are review signals, not automatic corrections.

For a first pilot, I suggest one UTF-8 CSV (up to 5,000 rows and 30 columns), up to five agreed validation rules, an aggregate JSON summary, a row-numbered JSON issue report, and a short handoff note. The pilot is validation-only: it does not include cleaned or rejected-row CSVs, fuzzy matching, phone/address/email normalization, XLSX/PDF input, database/CRM updates, or data enrichment.

Before the job starts, we would agree the exact headers, required fields, duplicate key(s), numeric bounds, allowed values, record-number convention, and a few synthetic acceptance examples. Please do not send personal/contact, financial, health, identity, credential, or confidential data. A safe, non-sensitive operations or catalogue export is the intended fit.

The source stays unchanged; the buyer reviews the flagged records in their own file. I can provide a synthetic example of the report format, not a prior client result.

Thank you.
