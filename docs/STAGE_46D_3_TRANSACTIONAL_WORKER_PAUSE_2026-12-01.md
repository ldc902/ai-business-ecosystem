# Stage 46D.3 — transactional worker and scheduler pause gates

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** committed; focused local regression set passed. Provider-spend execution gates remain pending.

## Scope

This substage connects the durable operational-control state to the actual `WorkerService` execution path. The gate is checked inside the same SQLite write transaction that would otherwise claim work or materialize a scheduled occurrence.

## Implementation

### Queue claim boundary

`WorkQueue` now accepts `enforce_operational_controls`. When enabled, `claim_next()` performs its gate check after `BEGIN IMMEDIATE` and before lease expiry mutation or job selection. If `worker_paused` or `emergency_stopped` is set, it commits a no-op and returns `None`; no item is claimed and attempts/leases are not changed.

### Scheduler materialization boundary

`DurableScheduler.enqueue_due()` uses the same transaction ordering. When its queue has operational controls enabled, it checks `worker_paused`, `emergency_stopped`, and `autonomy_paused` before selecting or advancing any schedule cursor. A pause returns an empty occurrence list and leaves due schedule rows unchanged.

The autonomy flag gates scheduled work only. It does not block a separately enqueued, otherwise-approved direct queue item. The worker pause and emergency-stop flags gate both direct queue claims and scheduled materialization.

### Runtime wiring and fail-closed behavior

`WorkerService` initializes the durable control ledger before constructing its queue and enables control enforcement on that queue. This is the repository's managed worker runtime. Generic `WorkQueue` instances remain unenforced by default for enqueue-only API uses and isolated queue-library callers; any future independent worker process must use `WorkerService` or explicitly enable `enforce_operational_controls=True`.

Missing or malformed control state raises a fail-closed runtime error rather than allowing work to proceed. Health/heartbeat supervision is not gated: `run_once()` continues to emit health, while `run_forever()` continues its independent heartbeat loop during a pause.

The transaction ordering is important. Both the owner control transition and an enforced queue claim/scheduler tick use `BEGIN IMMEDIATE` against the same SQLite database. A claim and an owner pause therefore serialize at the database write-lock boundary; a pause committed before a claim is observed by that claim.

## Local validation

On Linux/Python 3.13.5:

- `python -m compileall -q src tests`: **exit 0**.
- `python -m pytest -q tests/test_work_queue.py tests/test_scheduler.py tests/test_worker_service.py tests/test_operational_controls.py tests/test_operational_control_api.py tests/test_operational_control_execution_gates.py tests/test_api_security.py`: **118 passed**.

The four new execution-gate tests verify:
1. a paused worker cannot claim a pending queue item, and explicit resume allows that item to be claimed;
2. worker pause and autonomy pause prevent due schedule materialization without advancing schedule state;
3. autonomy pause does not block separately enqueued direct work, while emergency stop blocks claims;
4. missing operational-control state fails closed, and the managed `WorkerService` remains healthy while refusing a paused claim.

GitHub read-back verified all five changed source/test file blobs against the locally tested files:

- `operational_controls.py`: `302e9ff30cbfc2c9ff239d8ba8c34b0b5fab36d3`
- `work_queue.py`: `c069a3ab248b0890ae7f327bfffe0f2fc0d04d47`
- `scheduler.py`: `d90d3fcd10ce8b78b11a16e7956d2066a587fb76`
- `worker_service.py`: `cd7cf65cfe2ca5586ccc318055dd11c14f9cbe86`
- `test_operational_control_execution_gates.py`: `bde306bd57cf4ec142c03ddbd91645fbf71d6660`

## Remaining safety boundaries

- The new `spend_paused` state is **not yet connected** to spend reservations or provider dispatch. A subsequent stage must gate those operations transactionally and preserve settlement/reconciliation.
- Publishing remains blocked by default; no publishing adapter or resume endpoint exists.
- The worker pause stops new claims and schedule materialization. It does not forcibly cancel a handler already running. In-flight internal work completes under its existing timeout, and shutdown/restart lease recovery remains covered by earlier stages.
- The optional external Python 3.11/3.12 and Windows matrix is still pending. Ruff and the GitHub Actions allowance were not used in this stage.

No provider request, paid service, CI workflow, deployment, public post, outreach, or financial transaction was triggered.

## Next

**Stage 46D.4 — provider spend gate.** Enforce `spend_paused` at both spend reservation and dispatch-claim transaction boundaries. New reservations/dispatches must fail closed while paused; settlement, provably-unsent cancellation, provider evidence capture, and owner reconciliation must remain available.
