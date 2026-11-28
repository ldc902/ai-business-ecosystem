# Draft listing — Bank & Ledger Reconciliation Workbench

**Buyer hypothesis:** bookkeepers, outsourced finance teams, and small businesses that compare bank CSV exports against accounting-ledger exports.

**Core promise:** produce a consistent Excel review pack with unique reference-based matches, conservative amount/date-only candidates, duplicate and mismatch exceptions, unmatched rows, and control totals by currency and debit/credit direction.

**Included:** standalone Python CLI, exact minimized CSV schemas, synthetic sample files, JSON or eight-sheet XLSX report, matching-rule guide, and automated acceptance tests.

**Technical boundaries:** accepted matches require one-to-one reference, amount, currency, direction and date-window agreement. Amount/date-only pairs are never auto-accepted. No bank login, API connection, accounting write, payment, categorization, tax, audit, or fraud determination.

**Commercial status:** draft only. No public listing, paid customer, paid pilot, or validated price. Do not publish until test results, real sanitized-file validation, data-security review, business/legal requirements, and seller/payment authorization are complete.

**Do not claim:** automatic bank reconciliation in the accounting sense, fuzzy match accuracy, certified audit, fraud detection, accounting compliance, guaranteed savings, or automated journal posting.
