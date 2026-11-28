# Upwork proposal draft — Bank & Ledger CSV reconciliation review

**Status:** draft only; not submitted. Edit every personal/experience statement to match the real seller. Do not submit from an account the ecosystem does not own or operate with explicit seller authorization.

Hello,

I can help scope a repeatable bank-to-ledger review workflow using two normalized CSV exports.

I have an existing local Python workbench that accepts bank and ledger CSV files, checks unique reference matches against amount, currency, debit/credit direction and an agreed date window, and creates an eight-sheet Excel review workbook. It includes accepted matches, control totals, duplicate/mismatch exceptions, review-only candidate pairs, and unmatched records. The source files are left unchanged.

For an initial milestone, I suggest:
1. Review redacted column headers and agree a normalized CSV mapping.
2. Confirm the reference field, amount tolerance, date window, currency/direction handling, duplicate policy, and synthetic expected-match examples.
3. Run one agreed pair of UTF-8 CSV exports within a capped pilot scope and provide the Excel review pack plus run instructions.

A few limits to confirm before proceeding: the current workbench does not accept native XLSX input directly, does not auto-match on amount/date alone, and does not perform fuzzy description matching, split/merged or many-to-many matching, FX conversion, fee/reversal handling, or accounting sign-off. Ambiguous candidates remain for your human review; I will not present them as confirmed matches.

I do not need bank login credentials, account access, or OTPs. I would use only files you are authorized to share through the platform's permitted secure channel. We can confirm whether the supported reference-based scope fits before agreeing a larger monthly automation milestone.

Best regards,
[Seller name]

## Before submitting

- Confirm the current job is still open and review its latest scope/activity.
- Replace [Seller name] with the real account holder's name; do not claim experience or qualifications that the seller does not have.
- Do not submit if the client requires broader automated matching than the current software supports.
- Confirm contract funding and secure file handling before receiving real exports.
