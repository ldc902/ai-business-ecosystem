# Stage 08B — Finance operations invoice/payment exception auditor

**Status:** implementation candidate; local-only; no customer financial files, account integrations, hosted processing, public listing, or revenue are claimed.

## Objective

Build one narrow, source-agnostic workflow from the Stage 08A market review: compare a minimized invoice export with a minimized payment export and surface records for a bookkeeper/operator to inspect.

## Functionality

- Strictly validate two documented CSV schemas.
- Use Python Decimal for exact amount arithmetic.
- Match on invoice ID, then validate supplier and currency consistency.
- Flag duplicate invoice IDs, duplicate supplier/invoice-number keys, duplicate payment IDs, unmatched payment references, ambiguous invoice references, supplier/currency mismatches, partial payments, overpayments, and overdue open balances.
- Report source row numbers and exact amount strings, never raw invoice IDs, payment IDs, supplier IDs, or invoice numbers.
- Require an explicit `as_of_date` so due-date classification is deterministic.
- Provide a local CLI with bounded inputs and exclusive output creation.

## Safety boundaries

- No network access, model-provider calls, bank connections, accounting writes, payment approvals, payment scheduling, or money movement.
- No tax, legal, accounting, or fraud conclusions.
- Exact schemas reject additional columns. Operators must produce minimized exports without names, emails, phone numbers, addresses, bank details, tax identifiers, or buyer/customer data.
- The report is a human-review queue; exceptions are not proof of error or fraud.

## Product/commercial hypothesis

The initial buyer hypothesis is bookkeeping/accounting service providers or small service firms that reconcile separate invoice/payment exports. The Datos Insights survey cited in Stage 08A is sponsor-funded and records self-reported pain and willingness-to-pay preferences, not sales of this product. No price is set.

## Acceptance criteria

- All arithmetic uses Decimal and refuses cross-currency matching.
- Duplicate payment IDs are excluded from match totals.
- Duplicate invoice IDs make references ambiguous.
- Source identifiers are absent from reports.
- Existing source/report files are never overwritten.
- Python 3.11 and 3.12 CI pass.
- Synthetic examples exercise the main exception types.

## Next gates

Before any customer use, validate the exact workflow with a consenting bookkeeper/business using a locally minimized sample, obtain domain/accounting review, and confirm whether existing AP/AR software already solves the problem. No hosted service or real financial-data processing until privacy/security review passes.
