# Stage 10B — Finance Operations Exception Auditor v0.2.0 release

**Current integrated state:** standalone package version `0.2.0` and its build/smoke workflow are present in `main`. This document preserves the release contents and historical acceptance criteria; the old release-candidate branch status is not current.

## Release contents

Package `finance-ops-exception-auditor` advances from `0.1.0` to `0.2.0`.

The release includes:
- Local-only invoice/payment CSV matching with exact Decimal arithmetic.
- JSON review report and a three-sheet XLSX deliverable: Summary, Exceptions, Limitations.
- Source row numbers rather than raw invoice, payment, supplier, or invoice-number identifiers in the workbook.
- Source SHA-256 fingerprints, explicit limitations, and a human-review-pending marker.
- No spreadsheet formulas, no bank/accounting integration, no accounting decision, and no payment execution.
- `openpyxl>=3.1,<4.0` declared as an installation dependency for workbook generation.

## Release integrity

The GitHub Actions workflow:
1. Builds the standalone wheel from `products/finance-ops-exception-auditor/`.
2. Installs the wheel in an isolated virtual environment with its declared dependencies.
3. Asserts installed package metadata is exactly version `0.2.0`.
4. Runs the synthetic JSON report smoke test and checks exception counts/privacy markers.
5. Runs the synthetic XLSX report smoke test and checks sheet names, pending review state, omitted raw IDs, and absence of formulas.
6. Creates a standalone source ZIP.
7. On pushes to `main` only, uploads the wheel, source ZIP, synthetic JSON and synthetic XLSX as a 14-day workflow artifact. Because this repository is public, anyone with read access can download the artifact; include synthetic/public materials only. Pull-request runs never upload artifacts.

The workflow artifact is a temporary build output, not confidential storage, a public storefront or a customer-facing listing.

## Installation

```bash
python -m pip install finance_ops_exception_auditor-0.2.0-py3-none-any.whl
finance-ops-audit --help
```

Generate the client-readable workbook:

```bash
finance-ops-audit \
  --invoices invoices.csv \
  --payments payments.csv \
  --as-of 2026-11-28 \
  --format xlsx \
  --out review.xlsx
```

## Commercial boundary

Version 0.2.0 improves delivery format and product packaging; it does not expand reconciliation semantics beyond exact invoice-ID matching, supplier equality, and currency equality. It is not a fuzzy bank-statement/ledger matcher. Buyer demand, conversion, pricing, real-file accuracy, and revenue remain unvalidated. No seller account, customer message, proposal, or listing is created or sent by the release.
