# Proposal draft — CSV export quality audit and safe cleanup

**Not submitted.** No seller account is connected and no buyer has been contacted. Before using this draft, the real seller must ensure that identity, availability, experience, and every statement match their actual profile.

Hello,

I can help audit one CSV export before it is used in a spreadsheet, import, or reporting workflow.

For a narrowly scoped first pass, I use a local Python utility to report:
- Missing values by column.
- Exact duplicate rows (not fuzzy or near-duplicate records).
- Blank rows and inconsistent row widths.
- Distinct/numeric-value counts and formula-like cells that need review.

When requested, I can create a separate cleaned CSV copy using only agreed operations such as trimming edge whitespace, removing blank rows, removing exact duplicate rows, or escaping detected formula-like text. The original file is not modified, existing outputs are not overwritten, and I explain the selected operations before processing.

The current tool is CSV-only. It does not clean XLSX workbooks or PDFs, match near-duplicates by name/email/phone, standardize addresses or phone numbers, verify email addresses, infer missing values, or connect to a CRM. Ambiguous or business-specific corrections remain for a human to decide.

For a first milestone, I suggest one minimized CSV export (up to 5,000 rows and 30 columns), an aggregate JSON quality report, and an optional cleaned copy with agreed switches. Please do not send personal/contact, bank, health, credential, identity, or confidential data. I do not need passwords, account access, or OTPs.

I can share a synthetic sample of the report format; it is illustrative test data, not a previous client result.

Thank you.
