# Draft listing — Bank & Ledger CSV Reconciliation Review Pack

**Status:** draft only. Not published. No paid customer or real customer export has been processed.

**Buyer hypothesis:** bookkeepers, outsourced finance operators, and small businesses that compare two structured bank and ledger CSV exports with a stable shared transaction reference.

**One-line promise:** receive a conservative Excel review workbook showing unique reference matches, control totals, ambiguous candidates, mismatches, and unmatched rows—without silently forcing uncertain pairs into accepted matches.

## First pilot scope (hypothesis)

- One UTF-8 / UTF-8-BOM bank CSV plus one ledger CSV.
- Exact normalized six-column schemas as documented in the README.
- One reporting period and one currency.
- Up to 1,000 data records per file for the first service pilot.
- Written agreement on unique reference, date-window and amount-tolerance rules.
- One eight-sheet XLSX report and a short handoff note.
- Target delivery: two business days after funded contract, accepted files and matching rules; not an SLA.
- Proposed first-pilot price hypothesis: **US$29 fixed price**, based only on comparison with a currently advertised $29 one-pair order/payment reconciliation service. Not a validated price or revenue forecast.

## What the software currently does

Automatic accepted matches require a non-empty reference that appears exactly once on both sides, plus matching currency and debit/credit direction, amount within the configured tolerance, date within the configured window, and a unique one-to-one pairing. Amount/date-only candidates remain review-only. Duplicate references and ambiguous candidate groups are not automatically matched.

The workbook includes Summary, Control Totals, Matched, Review Candidates, Exceptions, Unmatched Ledger, Unmatched Bank, and Limitations.

## Exclusions

No native XLSX input, fuzzy payee/description matching, split or merged payments, many-to-many matching, foreign-exchange conversion, fees, reversals/refunds/chargebacks, opening/closing balance roll-forward, ERP/bank API, journal posting, payment action, tax advice, audit, fraud assessment, or accounting sign-off.

Buyer data may contain sensitive financial information. Accept real files only with permission, a lawful basis, secure platform file transfer, local access controls and agreed retention/deletion. Do not request logins, passwords, OTPs, or full bank account details.

## Required validation before publication

- Verify the package build and eight-sheet output.
- Review every deliverable for source identifiers and sensitive fields.
- Complete one independent synthetic fixture and record actual manual review time.
- The seller personally completes account/KYC/payout setup and confirms the platform's current rules.
- Do not publish until the seller approves the wording and scope.


## Commercial caution — revised 28 November 2026

Do not publish this draft yet. Free/local tools now observed include OpenRecon, Shard Tools Local Reconciliation Suite and Vexyn; these offer overlapping transaction-matching capabilities. The only candidate distinction to test is conservative acceptance of unique-reference one-to-one matches plus an eight-sheet review workbook. It is not a proven competitive advantage. The US$29 price is a hypothesis only. See \`docs/STAGE_10J_BUYER_VALIDATION_KIT.md\`; do not build further matching features until qualified buyers show a willingness to fund the exact scope.
