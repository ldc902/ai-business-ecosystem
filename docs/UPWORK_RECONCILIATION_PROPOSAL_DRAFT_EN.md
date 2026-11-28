# Upwork proposal draft — conservative CSV bank/ledger reconciliation

**Not submitted.** Before using this draft, the real seller must ensure that every skill, experience statement, delivery commitment, and identity detail matches their actual profile. Do not invent bookkeeping years, accounting credentials, client results, or software certifications.

Hello,

I can help build a repeatable bank/ledger CSV comparison and a review-ready Excel workbook.

The current local prototype accepts minimized ledger and bank CSV exports with strict columns for reference, transaction date, amount, currency, direction, and source ID. It can:
- Accept only unique one-to-one reference matches where currency, debit/credit direction, amount tolerance, and date window all pass.
- Flag same-reference amount/currency/direction/date mismatches.
- Identify duplicate source IDs.
- Surface amount/date-only candidates for human review; these are never automatically accepted.
- Produce an Excel workbook with Summary, Control Totals, Matched, Review Candidates, Exceptions, Unmatched Ledger, Unmatched Bank, and Limitations sheets.

The tool does not yet do fuzzy payee-description matching, PDF extraction, split/merged payments, many-to-many matching, FX conversion, transaction categorization, journal posting, or an accounting-system/bank integration. It does not make accounting, tax, audit, or fraud decisions. Any requested behavior outside the listed scope should be agreed and tested as a separate milestone before being promised.

A sensible first milestone is to inspect sanitized column headers, confirm how the client defines a match, agree the date window and amount tolerance, and run synthetic acceptance cases before processing any real file. The output keeps raw bank and ledger IDs and references out of the report. I do not need bank credentials, administrator access, passwords, or OTPs.

I can provide a reproducible local CLI and a short user guide. The client retains responsibility for reviewing every candidate/exception and approving any accounting action.

Thank you.
