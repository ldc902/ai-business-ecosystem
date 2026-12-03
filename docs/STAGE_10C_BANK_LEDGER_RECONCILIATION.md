# Stage 10C — Conservative bank and ledger CSV reconciliation

**Status:** merged via PR #82 as commit `1ba1e6fddd648553763bc675faf1ec237f8f364d`. Post-merge run `46110951046` passed on Python 3.11 (544 tests), Python 3.12 (544 tests), and Cloudflare Pages; the standalone wheel/XLSX smoke test and workflow artifact upload passed in run `46110950979` (artifact `bank-ledger-reconciliation-0.1.0`, expires 12 December 2026).  
**Research date:** 28 November 2026.

## Executive decision

Create a separate local-first bank/ledger reconciliation tool to extend the existing invoice/payment exception product into the broader transaction-matching category requested by international buyers. The module is deliberately conservative: exact, unique references may be accepted when amount, currency, direction and date-window constraints also pass. Amount/date-only candidates remain visible for a human; no fuzzy guess is auto-accepted.

This is not a replacement for an accounting platform, bookkeeping service, certified audit, or forensic investigation.

## Market signal

An Upwork listing titled **Account Reconciliation Automation with Python**, observed 28 November 2026, requests bank-statement and ledger CSV/Excel imports, transaction matching by amount/date/reference, an Excel workbook with matched/exception/summary tabs, and a reusable tool/user guide. It advertised US$10–15/hour and displayed 20–50 proposals and one interview at the time indexed. This demonstrates at least one buyer request; it does not prove conversion, and competition is already significant.\n\nListing: https://www.upwork.com/freelance-jobs/apply/Account-Reconciliation-Automation-with-Python_~022125968759711647689/

Additional indexed Upwork listings show small fixed-price reconciliation work at US$10–45 and larger period-close work at US$400–800. These are job-posting budgets, not a reliable service-price benchmark and not evidence we can meet their accounting-professional requirements.

## Competitor and substitute comparison

| Alternative | Existing capability | Implication for this product |
|---|---|---|
| **Odoo Accounting** | Its official docs describe automated matching with exact matches, early-payment discounted matches, and amount-in-label/partner-based rules, plus reconciliation models and manual review. It operates inside a full ERP/accounting platform. | We must not claim feature parity. Our potential niche is a one-off export-only review without ERP administrator access or system writes. |
| **GnuCash** | Its official import guide shows confidence-ranked candidate matches using details such as date, amount and description, with the user selecting/confirming a match. | GnuCash already solves much of the import-matching use case for desktop accounting. Our distinction is a small reproducible CSV-to-XLSX review package for a client who is not moving their accounting system. |
| Spreadsheets/manual bookkeeper | Flexible and familiar, but matching rules and review schedules are often bespoke. | The product must demonstrate saved operator time and repeatability; a spreadsheet expert can reproduce many rules manually. |
| Generic reconciliation freelancers | Can combine custom Python/Excel automation with domain knowledge and manual review. | Technical tooling alone is not sufficient differentiation. Delivery reliability, truthful accounting scope, sample output and client communication matter. |

Official competitor references:
- Odoo bank reconciliation: https://www.odoo.com/documentation/master/applications/finance/accounting/bank/reconciliation.html
- GnuCash import matching: https://gnucash.org/docs/v5/C/gnucash-manual/trans-import.html

## Product behavior

### Exact input schemas

Ledger export:

```csv
entry_id,reference,transaction_date,amount,currency,direction
LEDGER-001,INV-2026-001,2026-11-01,100.00,USD,DEBIT
```

Bank export:

```csv
transaction_id,reference,transaction_date,amount,currency,direction
BANK-001,INV-2026-001,2026-11-02,100.00,USD,DEBIT
```

Dates are ISO `YYYY-MM-DD`; amounts are positive decimals; currency is a three-letter uppercase code; direction is `DEBIT` or `CREDIT`. The two inputs must be different files. Each file is bounded to 25 MiB and 100,000 data rows.

Extra columns—including free-text descriptions, account numbers, names, addresses, bank details, tax IDs and customer/vendor fields—are rejected. This minimizes handling but does not prove the absence of every sensitive value; the operator must inspect source files before processing.

### Matching rules

For ledger row (L) and bank row (B), an automatic accepted match requires:

[
reference_L = reference_B
]

[
currency_L = currency_B,quad direction_L = direction_B
]

[
|amount_L - amount_B| leq epsilon
]

[
|date_L - date_B| leq d
]

where (epsilon) is an explicit non-negative amount tolerance (default 0, maximum 1.00 in the file currency) and (d) is the date window (default 3 days, range 0–31). The accepted relationship must also be unique and reciprocal: one ledger row to one bank row, and vice versa.

If references are absent or do not correspond, exact amount/currency/direction/date-window combinations may be listed as **review candidates**, but they are never auto-accepted. If several candidates exist, the report flags ambiguity. If the same reference exists but amount, currency, direction or date constraints fail, the report explains the mismatch rather than forcing a match.

Control totals are calculated separately by currency and debit/credit direction:

[
difference_{c,d} = bankTotal_{c,d} - ledgerTotal_{c,d}
]

The control totals include all supplied rows, including duplicates that are separately flagged. They are arithmetic controls, not opening/closing bank-balance certification.

### Deliverable workbook

Eight sheets:
1. Summary
2. Control Totals
3. Matched
4. Review Candidates
5. Exceptions
6. Unmatched Ledger
7. Unmatched Bank
8. Limitations

The workbook shows source row numbers, exact amounts as text, currencies, directions, dates and aggregate file hashes. It omits raw entry IDs, transaction IDs, references and descriptions. It contains no formulas. Human review remains pending.

## What is not implemented

- Fuzzy text or payee-description matching.
- Split payments, one-to-many, many-to-one, or many-to-many matching.
- FX conversion, fee netting, chargebacks, reversals, refunds, interest or bank transaction categorization.
- Opening/closing balance roll-forward or accounting-system tie-out.
- Direct bank/ERP integration, journal posting, payment approval, payment initiation, tax, audit, fraud or legal conclusion.

Do not call this a fully automated bank reconciliation or claim that it finds fraud. It produces a local review schedule from two supplied exports.

## First commercial experiment

The initial buyer hypothesis is a bookkeeper or small-business finance operator who needs one monthly bank/ledger export review, not a new accounting system. A one-off pilot could be offered for a small, sanitized two-file sample, with an XLSX review schedule and a short walkthrough. Test a fixed fee only after validating file formats and confirming the actual delivery time; no price or willingness to pay is validated at this stage.

The Upwork listing observed on 28 November 2026 asks for the broader function and shows 20–50 proposals. A truthful proposal should say that the prototype accepts unambiguous reference-based matches and marks amount/date-only candidates for review. It should not claim a proven accounting/bookkeeping track record, professional certification, bank integration, or fuzzy matching.

## International payout

Upwork documents Direct to Local Bank for Vietnam with VND payout, a US$0.99 withdrawal fee, a three-day security activation for a newly added withdrawal method, and typical arrival within four business days after withdrawal is sent. This is a possible receiving route that does not require an internationally enabled card, but it requires a real seller account, KYC, a beneficiary name matching the verified seller, and the normal contract clearance process. A proposal or funded milestone is not the same as cleared bank revenue.

Official payout reference: https://support.upwork.com/hc/en-us/articles/211063888-How-to-withdraw-earnings-with-Direct-to-Local-Bank

## Seven-day experiment gates

- Days 1–2: verify package build, fixtures, XLSX privacy and exception behavior.
- Days 3–4: prepare honest profile/service materials and inspect live buyer requests; do not submit from an account the ecosystem does not control with explicit permission.
- Days 5–7: the real seller may choose to complete marketplace KYC and publish/send an offer under their own identity. If no approved seller account and buyer channel exist, the experiment stops at asset readiness and cannot claim a paid order.

A guaranteed sale within seven days is not supportable. No marketplace account, customer contact, proposal, purchase, cloud infrastructure or financial transaction is performed by this code change.
