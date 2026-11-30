# Stage 46D.1 — durable operational-control ledger

**Date:** 30 November 2026  
**Branch target:** `feat/ecosystem-bootstrap-integration`  
**Status:** implemented, locally tested (12 passed), committed, and read back from the integration branch.

## Scope

This substage adds a dedicated SQLite store for operator control flags and transition audit records. It deliberately does not connect controls to queue execution, provider dispatch, public publishing, or API routes. Those are separate integration steps and must not be implied by the existence of this ledger.

## Persisted controls

- `worker_paused`
- `spend_paused`
- `publishing_paused`
- `emergency_stopped`
- `autonomy_paused`

Initial state preserves existing demo worker and spend behavior (`false`), but publishing is blocked by default (`true`).

## Transition semantics

- Each transition is performed under SQLite `BEGIN IMMEDIATE` and persists the updated singleton state and its audit event in the same transaction.
- Audit events include generated event ID, approved event type, validated server-supplied actor identifier, fixed reason code, before/after state snapshots, and UTC timestamp.
- SQLite triggers reject audit-event update and delete operations.
- The emergency-stop transition atomically pauses worker, spend, publishing and autonomy, and latches `emergency_stopped`.
- Ordinary subsystem resumes are rejected while the emergency latch is set.
- Clearing the emergency latch changes only the latch; subsystem pauses remain set and each subsystem must be resumed separately.
- Re-initializing the ledger does not reset persisted state or audit history.
- Missing or corrupt persisted state raises a hard error so a future execution adapter can fail closed.

## Local validation

`python -m compileall -q src/ai_company/operational_controls.py tests/test_operational_controls.py` exited 0.

`python -m pytest -q tests/test_operational_controls.py` — **12 passed**.

The tests cover defaults, persistence/re-initialization, emergency-stop latching and explicit resume, publishing remaining paused, actor/reason validation, append-only audit behavior, transaction rollback when audit insertion fails, missing/corrupt state, and concurrent updates from independent ledger instances.

## Remaining gaps

1. No worker, scheduler, provider-spend, or publishing call site consults the new ledger yet.
2. There are no owner API routes for these controls yet; owner authentication must be reused, and actor identity must come from server configuration rather than request data.
3. No control-plane UI exists yet.
4. This stage has not verified Windows or Python 3.11/3.12. Ruff is unavailable in the current environment.
5. The current table is append-only through SQLite triggers, but this is not a cryptographic tamper-evident ledger. Database owners with direct file access can still replace a DB or drop triggers; stronger external anchoring is a later security design decision.

## Next substage

Stage 46D.2 adds read-only operational-control status and owner-authenticated pause/resume/emergency-stop API routes. Only after route tests pass should Stage 46D.3 integrate a worker pause check immediately before schedule enqueue and queue claim. Stage 46D.4 gates provider spend reservation and dispatch at the ledger transaction boundary while preserving settlement/reconciliation. Publishing stays blocked and unavailable until a real publishing adapter is separately designed and reviewed.

No CI workflow, external model provider, billing action, deployment, public post, outreach, or financial transaction was triggered.


## GitHub integration addendum

The ledger module, its 12 focused tests, and this report were committed together in commit `1d8bd2089007653f34d0660a9a2967e29954c6de`. GitHub read-back confirms the exact file contents. The canonical Git blob IDs are:

- `src/ai_company/operational_controls.py`: `490f6df5774ba46dcb94d187b283dbb12b3198b1`
- `tests/test_operational_controls.py`: `496cdcdc3dae4f9e12630800e5165ace49f6fdea`
- This report: `67abaf6bb6686d0005fb3d4a3546d22c9c4eb32d`

The integration branch compared identical to the implementation commit immediately after writing it. The local 12-test pass is against the exact contents now committed. No execution call site or API route has been integrated yet.
