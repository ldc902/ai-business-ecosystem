# Stage 46D.4 — provider spend pause at reservation and dispatch

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** committed; seven dedicated local tests pass; all six changed GitHub blobs match the locally tested files.

## Scope

This substage makes the durable `spend_paused` and `emergency_stopped` flags effective at the two irreversible provider-spend boundaries: creating a reservation and claiming the one-time dispatch handoff. It deliberately preserves accounting operations for work that may already have reached a provider.

## Enforcement

A shared `spend_execution_allows()` helper reads the durable flags using the caller's existing SQLite connection. The helper is called only after `BEGIN IMMEDIATE` on the same database.

The managed API and WorkerService now construct `ProviderSpendLedger(enforce_operational_controls=True)`. With enforcement enabled:

1. **Reservation:** the ledger rejects a new reservation before inserting it when spend is paused, emergency stop is latched, or control state is missing/corrupt.
2. **Dispatch:** the ledger rechecks the same flags immediately before recording the one-time dispatch claim. This closes the pause-between-reservation-and-dispatch race.
3. **Gateway mapping:** `SpendGuardedProvider` maps this owner-control denial to the safe `provider_spend_paused` error code; it does not call the model provider.
4. **Unsent cleanup:** if a reservation exists but dispatch has not been claimed, the guard may release that provably-unsent hold. Cancellation is intentionally not blocked by the pause.
5. **Settlement and reconciliation:** once dispatch was claimed, settlement, usage-receipt capture, and owner reconciliation remain available. A pause must not erase or strand ambiguous provider outcomes.

The API's `/spend/pause`, `/spend/resume`, and emergency-stop routes already operate on the same control database. The worker runtime and API runtime both enable spend enforcement. The default constructor remains opt-in for isolated ledger-library uses and unit tests that do not run a managed provider execution path; every managed production entry point must explicitly enable enforcement.

## Local validation

The seven focused spend-pause cases passed locally. They cover:

- reservation rejection before any row is created;
- gateway rejection before data-sharing authorization or provider invocation;
- a pause after reservation but before dispatch, with safe unsent cancellation;
- settlement and receipt capture for an already-dispatched request while paused;
- emergency stop blocking new dispatch;
- missing control table failing closed;
- pause racing the final provider guard dispatch handoff.

The combined focused regression run for provider-spend ledger, spend guard, review/data-sharing, operational-control ledger/API, worker/scheduler and API security reported **330 passed**. The earlier worker integration group reported **118 passed**. Counts describe separate runs and must not be summed.

GitHub read-back verified all six changed file blobs against the local tested files:

| File | Git blob |
|---|---|
| `src/ai_company/operational_controls.py` | `278f8d3f54e5af234da305933448a81d5b2eb3ba` |
| `src/ai_company/llm/spend.py` | `2079194d5462344d48b3e6b74f8630be191b8a4d` |
| `src/ai_company/llm/spend_ledger.py` | `87a4c4ac1940e887808ad6af9fe8f253176c6146` |
| `src/ai_company/api.py` | `c0fdcec1bd576b9bb39565ebbd0b4f9dd154a4b6` |
| `src/ai_company/worker_service.py` | `bfb169a1c604d976202aa07edb776e3e3098895d` |
| `tests/test_operational_control_spend_gates.py` | `ab2d22707667a57d1a384b2296c8a0b04bbb6936` |

## Safety limits still in force

- The provider spend pause now blocks managed new reservations and dispatch. This is not a provider-side hard billing cap; pre-existing provider requests and actual provider billing remain external facts to reconcile.
- A pause does not reverse a request whose dispatch claim has already been recorded.
- The generic `ProviderSpendLedger` constructor retains an explicit default `enforce_operational_controls=False` for isolated library/test use. Managed production entry points must keep the flag true. Future entry points must be audited before provider execution is enabled.
- Publishing remains blocked by default and no publishing adapter or resume endpoint exists.
- The repository's broader Ruff, Python 3.11/3.12 and Windows validation gaps remain from Stage 46A. No CI workflow or paid service was used.

No provider request, deployment, public post, outreach, or financial transaction was triggered by this stage.

## Next

**Stage 46D.5 — in-flight work and control-transition hardening.** Add a safe cooperative drain/cancel policy for reversible work already running when worker pause or emergency stop is requested. Do not kill a process or abandon queue leases; retain ambiguous external side effects for reconciliation. Audit every managed provider-execution constructor to ensure spend enforcement cannot be accidentally omitted.
