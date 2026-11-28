# Upwork proposal draft — invoice/payment CSV reconciliation

**Not submitted.** This is a technical proposal draft. The real seller must verify that every claim matches their actual skills and profile before sending.

Hello,

I can help build a repeatable CSV/Excel invoice-to-payment reconciliation workflow and a review-ready workbook.

My current local tool supports exact invoice-ID matching, supplier and currency checks, duplicate-reference detection, missing invoice references, partial payments, overpayments, and overdue balances. It can produce an Excel workbook with Summary, Exceptions, and Limitations sheets, while omitting raw invoice, payment, supplier IDs and invoice numbers from the report.

One important scope distinction: the existing tool does not yet perform fuzzy bank-statement/ledger matching by amount/date/reference, nor does it parse PDFs. I would first review sanitized column headers and agree the reference/date/amount matching rules and tolerances. I would then build and test that additional matching layer as a separate milestone rather than claim it is already implemented.

I do not need bank logins, accounting-system credentials, OTPs, or direct account access. We can use synthetic or minimized samples for schema validation and keep the agreed processing local.

A first milestone can cover schema mapping, matching rules, acceptance fixtures, and a sample output workbook. A later milestone can implement the approved matching rules and a reusable runbook.

Thank you.
