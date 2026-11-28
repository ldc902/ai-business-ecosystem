# Stage 10D — Bank/ledger reference uniqueness hardening

**Status:** merged via PR #83 in commit `812b4d7d9d3e7620f25c7b5606ea8ca0fd70d19d`. PR CI run `46119151919` passed with 546 tests on Python 3.11 and 546 tests on Python 3.12; standalone package build/install and JSON/XLSX smoke run `46119151924` passed. The standalone workbench package version is `0.1.1`; the main ecosystem application version is `0.3.2`.  
**Scope:** correctness hardening only. No new external service, account, publishing, payment, cloud deployment, or customer-data processing.

## Issue addressed

The previous matcher evaluated duplicate references after filtering candidate rows by currency, debit/credit direction, amount tolerance, and date window. That could make a duplicated reference appear unique when only one of the duplicate rows passed those other constraints. The tool could then accept a match even though the reference itself was not unique in the source exports.

A reference's uniqueness must be established before comparing the other fields.

## Rule after this change

For a non-empty reference r, let L_r be eligible ledger rows carrying r and B_r be eligible bank rows carrying r. Automatic reference matching is permitted only when `len(L_r) == 1 and len(B_r) == 1`.
The single pair must then also satisfy equal currency, equal direction, amount difference within the explicit tolerance, and date difference within the configured window.

If either group contains more than one eligible row, the complete reference group receives an `ambiguous_reference_match` exception. No row in that group is automatically accepted. The exception lists only source row numbers, not raw IDs or reference values.

Rows with no usable corresponding reference may still appear as amount/date review candidates. Those candidates are never auto-accepted.

## Regression coverage

- One ledger row and two bank rows share a reference; only one bank row satisfies the amount/date constraints. The matcher must still reject automatic matching and flag the full bank reference group.
- Two ledger rows and one bank row share a reference; only one ledger row satisfies the amount/date constraints. The matcher must reject automatic matching and flag the full ledger reference group.
- The existing standalone-module parity test ensures the distributable module exactly matches the application module.

## Commercial impact and limits

This closes a correctness gap in the meaning of “unique reference.” It does not expand supported matching rules. The tool still does not support fuzzy description matching, split/merged or many-to-many transactions, FX conversion, fees, reversals, statement balance roll-forward, ERP/bank connectivity, journal posting, payment actions, or accounting sign-off.

A passing test suite is software verification, not proof of accounting accuracy on customer files. Real sanitized export validation and a paid pilot are still required before making stronger commercial claims.
