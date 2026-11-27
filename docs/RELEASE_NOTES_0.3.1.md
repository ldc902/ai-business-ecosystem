# Release notes — 0.3.1

## Summary
This release hardens the offline TikTok Shop Vietnam settlement analyzer. It remains a local CLI, not a hosted upload service.

## Parser and privacy safeguards
- Refuse arbitrary numeric text such as `invoice 123` rather than stripping words and accidentally treating the remaining digits as money.
- Permit only recognized currency markers at the beginning or end of a numeric value; reject embedded markers and malformed accounting negatives.
- Handle repeated thousands separators consistently.
- Cap total spreadsheet cells in addition to the 25 MB input, 250 MB expanded XLSX, 200-column, and 200,000-row limits.
- Check all workbook sheets for common sensitive/account headers.
- Continue to reject mixed currencies, mismatched currency overrides, duplicate semantic headers, non-finite amounts, and attempts to overwrite the input file with the report.

## Validation
- `python -m compileall -q src tests` passed locally.
- `pytest -q`: 38 passed locally.
- Installed editable package and ran `ai-ecosystem-reconcile` against the synthetic CSV.
- Synthetic example totals: 315,000 VND settlement; 350,000 VND reported revenue; 35,000 VND reported fees; 0 VND variance under the example's positive-fee convention.
- Confirmed the JSON report does not contain synthetic raw order IDs.

These checks do not establish compatibility with every real Seller Center workbook. No real seller export or paying customer has yet validated the product. Remote GitHub Actions status must be checked separately.