# Draft listing — Finance Operations Exception Auditor

**Working title:** Finance Operations Exception Auditor — Local Invoice/Payment Review

**Buyer hypothesis:** Independent bookkeepers, outsourced finance teams, and small service businesses that receive invoice and payment exports from separate systems.

**Core promise:** Find duplicate invoices, unmatched payment references, supplier/currency mismatches, partial payments, overpayments, and overdue open balances before a human review.

**Included:** Standalone Python CLI, minimized CSV schemas, local JSON report or three-sheet XLSX workbook (Summary, Exceptions, Limitations), synthetic example files, and setup guide.

**Commercial status:** No public listing, paying customer, paid pilot, or validated price. Do not publish this listing until product testing, data-security review, market validation, and seller/payment authorization are complete.

**Required disclosure:** Python 3.11+; local-only; strict CSV schema; exact decimal arithmetic; one currency per invoice; no integrations; no accounting writes; all exceptions require human verification.

**Do not claim:** fraud detection, accounting compliance, tax correctness, guaranteed savings, or automated payment reconciliation across every platform.


**XLSX deliverable:** The workbook includes aggregate counts, source file SHA-256 fingerprints, row-number-based exceptions, exact amount strings, explicit limitations, and a pending human-review state. It contains no source invoice IDs, supplier IDs, payment IDs, invoice numbers, or formulas.

**Current technical scope:** exact invoice-ID matching, exact supplier/currency checks, and duplicate/partial/overpayment/overdue flags. It is not a fuzzy bank-statement/ledger matcher and does not connect to banks or accounting platforms.