# Bank & Ledger Reconciliation Workbench

**Package version:** 0.1.1  
**Status:** local pilot candidate; no real customer export has been validated and no revenue is claimed.

A local-only Python tool for comparing minimized bank transaction and accounting-ledger CSV exports. It produces a review workbook with conservative matching rules and explicit exception handling.

## Inputs

Ledger CSV — exactly these columns:

```csv
entry_id,reference,transaction_date,amount,currency,direction
LEDGER-001,INV-2026-001,2026-11-01,100.00,USD,DEBIT
LEDGER-002,INV-2026-002,2026-11-02,50.00,USD,CREDIT
```

Bank CSV — exactly these columns:

```csv
transaction_id,reference,transaction_date,amount,currency,direction
BANK-001,INV-2026-001,2026-11-02,100.00,USD,DEBIT
BANK-002,,2026-11-03,50.00,USD,CREDIT
```

Dates must use ISO `YYYY-MM-DD`. Amounts must be positive decimal values with no separators. Currency is a three-letter uppercase code. Direction is `DEBIT` or `CREDIT`. Reference may be blank. Each input is limited to 25 MiB and 100,000 rows.

The exact schema rejects descriptions, account numbers, names, addresses, and all unrelated columns. The operator must still inspect files before processing; a strict schema is not complete PII detection.

## Install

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
bank-ledger-reconcile \
  --ledger ledger.csv \
  --bank bank.csv \
  --date-window-days 3 \
  --amount-tolerance 0.01 \
  --format xlsx \
  --out reconciliation-review.xlsx
```

Use `--format json` for a machine-readable JSON report. Existing output files are never overwritten.

## Matching policy

1. **Accepted match:** the non-empty reference must occur exactly once among eligible rows in each input file. The pair must then agree on currency and direction, stay within amount tolerance and the date window, and be unique one-to-one.
2. **Review candidate:** exact amount, currency, direction and date-window candidates without a matching reference are shown for human review. They are never auto-accepted.
3. **Ambiguous:** repeated references on either side, or multiple candidates, remain unmatched and are listed as an exception; no row in that reference group is automatically accepted.
4. **Mismatch:** same reference with a different amount, currency, direction or out-of-window date is flagged; no match is forced.
5. **Control totals:** ledger and bank totals are compared separately by currency and debit/credit direction. Different currencies or directions are never netted.

The default date window is three days and the default amount tolerance is zero. The optional amount tolerance is capped at 1.00 in the file currency. It is a matching configuration, not an accounting materiality decision.

## Workbook sheets

- **Summary:** file fingerprints, matching policy, counts and pending-review status.
- **Control Totals:** ledger total, bank total and arithmetic difference by currency/direction.
- **Matched:** accepted unique reference-based row pairs.
- **Review Candidates:** amount/date-only candidate pairs that a person must inspect.
- **Exceptions:** duplicate IDs, mismatches and ambiguous candidate groups.
- **Unmatched Ledger:** source rows without an accepted match.
- **Unmatched Bank:** source rows without an accepted match.
- **Limitations:** scope and human-review boundary.

Reports contain source row numbers, amounts, dates, currencies and directions. They omit raw ledger IDs, bank transaction IDs, references, descriptions, account numbers and names. XLSX reports contain no formulas; exact amount strings are stored as text. The report always remains pending human review.

## Safety and limitations

- Local-only: no bank API, accounting-system connection, cloud upload, LLM call or external network call.
- No payments, journal entries, categorization, account reconciliation sign-off, fraud finding, tax advice or accounting decision.
- No fuzzy text matching, split/merged payments, many-to-many matching, multi-currency conversion, fee netting, reversal/refund handling, or statement opening/closing balance verification.
- Amount/date-only matches are never automatically accepted.
- All outputs are review aids. They do not prove completeness or correctness of either export.
- Use sanitized synthetic or minimized exports. Never provide passwords, OTPs, bank login details, full account numbers, customer names, addresses or identity documents.

This is not a substitute for a qualified bookkeeper/accountant and is not proof of financial error.
