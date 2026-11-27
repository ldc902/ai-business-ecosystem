# Stage 04C — Scoped approvals and budget ledger

**Date:** 28 November 2026  
**Status:** merged into `main` via PR #16 as commit `9136bd5b051216dcca3f38580ee770dfeb6f9d39`; PR and post-merge CI passed on Python 3.11 and 3.12. Not wired to any external tool or owner-facing approval interface.

## Why

The previous policy accepted `explicitly_approved=True` as a way to bypass every consequential-action gate. A boolean is not approval evidence: a model, queue handler, API caller, or internal bug could supply it.

Stage 04C removes that bypass and adds a durable record that scopes a grant to an exact action, destination, and request-content fingerprint. Monetary actions additionally require a per-action cap plus explicit daily and monthly limits.

## Approval scope

Every grant is bound to:
- action identifier (for example, `publish_post` or `purchase_service`),
- action class (`external_read`, `external_write`, or `financial`) that must exactly match the application's conservative `classify_action()` result,
- exact target/destination string,
- SHA-256 fingerprint of the canonical JSON request,
- expiration timestamp,
- maximum use count (1–10, default 1),
- approver label and an external approval reference.

A changed message, repository, URL, purchase plan, or payload produces a different fingerprint and therefore does not match the existing approval.

Only `external_read`, `external_write`, and `financial` grants are supported. `identity_or_legal` and `security_sensitive` grants are rejected by this worker-oriented ledger; those actions remain human-only. Internal analysis and local artifacts do not need grants.

## Spending guard

For `financial` grants:
- a positive maximum amount and currency are mandatory,
- only VND is enabled in this initial bootstrap version; other currencies are denied until currency-exponent/minor-unit rules are implemented and tested,
- each reservation must be positive and in the exact approved currency,
- both daily and monthly limits must be configured for the matching budget scope and currency,
- missing limits deny spending,
- outstanding reservations and committed spending both count toward the ceilings,
- amounts are whole VND dong in this bootstrap version; other currency exponents are not guessed or accepted,
- a reservation cannot exceed its per-action grant cap or the remaining daily/monthly allowance.

There is no default budget. The possible 10,000,000 VND bootstrap ceiling is not loaded as a spending limit or an approval.

## Reservation lifecycle

1. A trusted owner-side process records a grant.
2. A caller presents the exact grant, action, target, content fingerprint, idempotency key, and amount.
3. One SQLite `BEGIN IMMEDIATE` transaction checks the grant, increments its use count, checks/reserves daily and monthly budget, and writes an audit event.
4. The external executor (not implemented in this stage) may proceed only after receiving a `reserved` receipt.
5. After verified completion, the caller settles the actual amount at or below the reservation. The original reserved cap remains in `amount_minor`; the actual amount is stored separately and used for committed budget accounting.
6. A reservation may be released only when the caller knows no side effect occurred. The approval use remains consumed.

A repeated idempotency key never returns a fresh `reserved` receipt. It raises a conflict; the executor can use its read-only `get_reservation_by_key()` lookup to reconcile the original state. A committed reservation must never be executed again. Uncertain timeouts must not release and retry an external action automatically. Reconcile the destination first. External systems must also support idempotency or a human reconciliation path; a SQLite reservation cannot roll back an already-sent email, post, purchase, or API call.

## Critical authentication boundary

**This module does not authenticate the human approver.** The `approved_by` label and `approval_reference` are recorded evidence fields, not credentials or cryptographic proof.

- `ApprovalAdmin.grant()`, `ApprovalAdmin.revoke()`, and `ApprovalAdmin.set_budget_limit()` are privileged methods.
- `ApprovalExecutor` exposes only `reserve()`, `settle()`, `release()`, and read-only lookup by idempotency key; it does not expose grant creation, revocation, or budget configuration.
- The underlying ledger administration methods are private implementation methods.
- They are not exposed through FastAPI, the worker registry, or a public API route.
- They must not be callable by an agent or background task.
- A separate owner-authenticated approval interface with a distinct secret/capability and audit trail is required before any external action executor is connected.
- Worker code should receive only the narrow reservation/settlement capability it needs, never the grant/budget administration interface.

No external action is executed by `ApprovalLedger`; it only records and checks permissions and reserves a budget. The existing governance API remains an explanatory checker and still does not execute actions.

## Validation

Tests cover:
- canonical request fingerprints and payload bounds,
- exact action, target, and payload matching,
- expired and revoked grants,
- maximum grant use count,
- idempotency-key conflict detection and reservation reconciliation without replaying external side effects,
- separate storage of the reserved amount and actual settled amount so unused reserved budget is released after verified settlement,
- missing daily/monthly limits,
- daily and monthly spend ceilings,
- settlement not exceeding reserved amount,
- explicit release with no use refund,
- positive amount/currency requirements for financial grants,
- non-financial grants being unable to reserve spending,
- identity/legal/security-sensitive grants being rejected,
- credential-bearing, HTTP, query-string, and fragment URL targets being rejected,
- non-string JSON object keys and unsupported currency units being rejected,
- administrative and worker capabilities being separated,
- repeated reservations being blocked from triggering a duplicate external side effect,
- concurrent claims not exceeding approval use counts or spending limits.

## Not enabled

- No owner approval UI, CLI, or authenticated grant-ingestion endpoint; the ledger records approver assertions but does not authenticate the owner.
- No external tool executor or write-capable agent.
- No payment, publishing, messaging, advertising, repository mutation, cloud mutation, or personal-data processing.
- No budget limit or purchase authorization has been created. The possible 10,000,000 VND bootstrap ceiling is not configured as a spend cap.
- No always-on worker, scheduler, cloud resource, paid provider, or spend has been activated.

These are safety primitives, not production authorization to transact. Before any external action is enabled, add and security-review the owner-authenticated grant interface, separate admin and executor capabilities, destination idempotency, reconciliation, and a complete action audit trail.
