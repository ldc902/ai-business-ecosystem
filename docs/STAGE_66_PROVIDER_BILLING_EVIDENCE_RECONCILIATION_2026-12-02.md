# Stage 66 — Provider billing evidence reconciliation ledger (2026-12-02)

## Objective

Add a durable, owner-reviewed record that compares a provider's exported API-usage cost total with the API-usage subtotal on the corresponding provider invoice. This closes the gap between per-response token estimates and account-level billing evidence.

## Implemented

- Added \`src/ai_company/provider_billing_reconciliation.py\`.
- The SQLite ledger records the provider, owner-chosen organization/project aliases, exact UTC reporting interval, USD export total, USD invoice API-usage subtotal, signed variance, reconciliation classification, SHA-256 hashes of the two source files, owner review marker, audit actor and a bounded reason code.
- Billing intervals use a half-open UTC range: \`[period_start_utc, period_end_utc_exclusive)\`. Input timestamps must include an explicit timezone and are normalized to UTC before duplicate detection.
- Amounts accept exact decimal strings, integers or \`Decimal\`; binary floats, booleans, negative values, non-finite values and unsupported precision are rejected.
- The service classifies results as:
  - \`exact_match\`: exact decimal totals are equal;
  - \`cent_rounding_match\`: exact totals differ, but both round to the same USD cent using half-up rounding;
  - \`discrepancy\`: totals still differ after cent rounding.
- A cent-rounding match is not mislabeled as an exact match. A discrepancy remains visible for owner investigation.
- Reconciliation scope is unique by provider, organization alias, project-scope alias and UTC period. Identical repeated submissions are idempotent; a changed export/invoice for the same scope is rejected rather than overwriting history.
- Reconciliation rows and audit events are protected by SQLite append-only triggers.
- Raw invoice/export documents are not stored. Only their SHA-256 hashes are recorded. The API is not yet wired to this service.

## Financial interpretation and safety

This ledger compares **API usage cost** with the provider's **invoice API-usage subtotal**. It does not treat a card transaction, prepaid-credit purchase, credit balance, invoice amount due, tax, refund, promotional grant or amount paid as equivalent to API usage cost.

For OpenAI, the documented Usage Dashboard can export Activity data or Cost data as CSV. The monthly cost-export instructions recommend grouping by Line item, selecting all billed projects, using the invoice service dates in UTC and a daily interval. The provider separately documents that invoice reconciliation can require accounting for organization scope, UTC service dates, all billed projects and organization-level charges.

Official references:
- https://help.openai.com/en/articles/20001072-exporting-monthly-usage-details-from-the-api-usage-dashboard
- https://help.openai.com/en/articles/10478918-reviewing-api-usage-and-costs
- https://help.openai.com/en/articles/6640792

The first implementation deliberately accepts already-normalized totals rather than guessing undocumented CSV column names. A future import adapter must be built against a real, sanitized sample export and reject unsupported schemas. It must never infer that a missing column means zero cost.

## Card and prepaid-billing note for the owner

A newly obtained Visa card does not prove it is linked to an API organization and does not grant the ecosystem permission to charge it.

OpenAI states that ChatGPT and API billing are separate. Its current prepaid API setup instructions say the initial credit purchase has a $5 minimum, automatic reload is on by default during setup, and the optional monthly reload limit constrains automatic purchases rather than total API usage. The same guidance warns that API usage may continue briefly after prepaid credits are exhausted and a negative balance can result.

Before adding a payment method or purchasing API credits, the owner should review the API organization's billing overview and explicitly choose whether automatic reload is disabled. Do not enter card numbers, CVV, OTPs, bank credentials or billing identity data in ChatGPT, repository files, environment examples, issue comments or logs. This stage does not open a billing page, add a card, buy credits, change auto-reload settings or initiate a provider request. The `owner_reviewed=True` value is a caller-supplied attestation, not proof of identity or independent verification; this library must only be exposed behind the existing owner-authenticated control plane when integrated. A SHA-256 digest identifies the reviewed file bytes but does not by itself prove who issued the document.

Official reference:
- https://help.openai.com/en/articles/8264644-setting-up-prepaid-api-billing
- https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform

## Deliberate non-capabilities

- No raw invoice, raw cost export, card details, bank details, API credential or secret is persisted.
- No direct CSV parser or undocumented export-column assumption is included.
- No billing portal is opened and no payment method or automatic-reload setting is changed.
- No credit purchase, API call, charge, public deployment or external action occurred.
- No invoice is considered reconciled merely because the provider SDK returned a usage receipt.
- This service does not yet reconcile taxes, credits, refunds, prepaid purchases, actual card settlement, foreign-exchange charges or multiple currencies.
- The ledger is not wired to a public or owner API route and does not enable live provider execution.

## Validation status

Focused unit tests cover exact matches, cent-rounding classification, material discrepancies, idempotency, conflicting evidence, project scoping, timezone normalization, strict Decimal inputs, period validation, unsupported local providers, SHA-256 evidence, owner review, append-only history and list filtering.

GitHub Actions run [46856718952](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46856718952) completed successfully for source/test commit `408c55600705080917526c01fdce8a2b5884fd41`:\n\n- Python 3.11: **878 passed, 1 non-failing warning**.\n- Python 3.12: **878 passed, 1 non-failing warning**.\n- Both jobs completed dependency installation, source compilation and the full `pytest -q` suite.\n- The warning is the existing Starlette/httpx TestClient deprecation notice; it does not fail validation.\n- The report-only follow-up commit does not change source or tests.

## Next stage

Build a strict, versioned OpenAI Cost CSV import adapter after inspecting a sanitized export sample. Preserve the original file outside the application; ingest only parsed, validated line-item totals and the source-file hash. Then compare the aggregate with the matching invoice usage subtotal and report unresolved scope, date or line-item differences. Continue to keep automatic reload and live provider execution disabled until explicitly approved by the owner.
