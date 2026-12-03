# Finance Operations Exception Auditor

**Package version:** 0.2.0

A local-only invoice-to-payment matching tool for bookkeepers and small operations teams. It compares two narrowly scoped CSV exports and produces either a machine-readable JSON report or a three-sheet Excel workbook for human review.

## Requirements

- Python 3.11 or later.
- `openpyxl>=3.1,<4.0` for XLSX workbook output.
- UTF-8 or UTF-8-with-BOM CSV.
- Up to 25 MiB and 100,000 nonblank rows per input.

## Input schemas

Create a minimized invoice CSV with exactly these headers:

```csv
invoice_id,supplier_id,invoice_number,invoice_date,due_date,amount,currency
INV-001,SUP-01,A-001,2026-10-01,2026-10-30,100.00,USD
```

Create a minimized payment CSV with exactly these headers:

```csv
payment_id,invoice_id,supplier_id,payment_date,amount,currency
PAY-001,INV-001,SUP-01,2026-10-12,100.00,USD
```

The schema is intentionally strict. Extra columns are rejected to avoid accidentally processing contact details, bank details, or unrelated customer/vendor information. IDs and invoice numbers are used only in memory for matching and are omitted from the output report.

## Install from this folder

```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate
python -m pip install .
```

## Run

```bash
finance-ops-audit --invoices invoices.csv --payments payments.csv --as-of 2026-10-31 --out review.json
```

Create a client-readable Excel workbook (summary, exceptions, and limitations):

```bash
finance-ops-audit --invoices invoices.csv --payments payments.csv --as-of 2026-10-31 --format xlsx --out review.xlsx
```

The XLSX file uses source row numbers, not raw invoice/payment/supplier IDs. Exact amount values are stored as text to avoid spreadsheet floating-point changes. The workbook contains no formulas and keeps human review marked as pending.

Exit codes: 0 = no exceptions detected; 1 = one or more review exceptions; 2 = invalid input or output path.

## What it flags

- Duplicate invoice IDs and duplicate supplier/invoice-number combinations.
- Duplicate payment IDs.
- Payments that refer to no invoice or an ambiguous invoice ID.
- Supplier and currency mismatches.
- Partial payments, overpayments, and overdue open balances.

## Privacy and safety

- Runs locally and makes no network calls.
- Reports contain source row numbers, codes, currencies, and amounts; they omit invoice IDs, supplier IDs, payment IDs, and invoice numbers.
- Inputs must be minimized to the exact schema above. Do not include names, emails, phone numbers, addresses, bank account details, tax IDs, or buyer/customer records.
- The tool never contacts a bank, accounting system, supplier, or customer.
- It does not post journal entries, approve invoices, schedule payments, move money, calculate tax, or decide that fraud occurred.
- Every flagged item requires human review against source documents.

This is an early product candidate, not an accounting system, legal/tax advice, or proof of financial error. Customer demand and pricing have not been validated.

## Downloadable workflow builds

A change merged into `main` triggers the **Build Finance Operations Exception Auditor** workflow. It builds a standalone wheel and source ZIP, installs the wheel in a clean virtual environment, and checks the included synthetic exception report. Because this GitHub repository is public, anyone with repository read access can download workflow artifacts from the run's **Artifacts** section; the artifact is retained for 14 days. This is not a public marketplace listing or a confidential delivery channel.
