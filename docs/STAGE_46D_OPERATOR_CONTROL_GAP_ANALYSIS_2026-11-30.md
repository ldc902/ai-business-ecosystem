# Stage 46D — operator control-plane gap analysis

**Date:** 30 November 2026  
**Reviewed branch:** `feat/ecosystem-bootstrap-integration`  
**Reviewed commit:** `7416423f501a1831823400408b57861482ceea05`  
**Status:** source-backed gap analysis only. No control behavior was changed in this stage, and no repository tests were executed.

## 1. Why this stage exists

A worker pause, provider-spend pause, publishing pause, and emergency stop are different safety controls. The existing autonomy pause must not be presented as a global stop. This note records the current boundaries and defines one durable control contract before implementation.

## 2. Current behavior observed in source

### Owner authentication

Owner-control routes use `require_owner_admin`. The dependency fails closed with HTTP 503 when the owner key is not configured, compares the supplied bearer key with the configured key using constant-time comparison, and requires HTTPS except for loopback requests. The actor identity for audit records is taken from the server-side `OWNER_APPROVER_ID`, not a client-supplied actor.

Source: [`api.py`](../src/ai_company/api.py), owner dependency and owner routes.

### Autonomy pause is not a worker pause

The API exposes owner-authenticated `POST /v1/owner/autonomy/pause` and `POST /v1/owner/autonomy/resume`. The route's own docstring says it pauses scheduled internal cycles and does not stop unrelated queue maintenance. `AutonomyController` persists a singleton control row and append-only pause/resume events in SQLite.

This control is valuable but narrow: it does not prevent normal queue workers from claiming other task types.

Sources: [`api.py`](../src/ai_company/api.py), [`autonomy.py`](../src/ai_company/autonomy.py).

### Worker execution has no durable global pause check

`WorkerService.run_forever()` owns the database process lock, then starts worker, scheduler, and health tasks. Each worker loop continues calling `QueueWorker.run_once()` until its stop event is set. `run_once()` materializes due schedules before polling the queue. In the reviewed loop there is no persistent operator-control lookup before schedule creation or queue claiming.

The OS lock prevents competing worker processes; it is not a pause switch. The existing FastAPI lifespan can request graceful stop on shutdown, but that is not a durable control-plane action an owner can invoke while the API remains running.

Source: [`worker_service.py`](../src/ai_company/worker_service.py).

### Provider spend has budgets, but no global spend-pause capability

The spend ledger already exposes rate cards, budget limits, reservations, one-time dispatch claims, settlement, unsent cancellation, and owner reconciliation. `ProviderSpendExecutor` is intentionally narrow and exposes `reserve`, `mark_dispatched`, `settle`, and `cancel_unsent`. The reviewed executor/admin interface has no global paused state or owner pause operation.

The future pause must block new reservations and dispatch claims at the ledger transaction boundary, not merely hide a UI button. It must continue to allow settlement, cancellation of provably unsent requests, and owner reconciliation for work already dispatched.

Source: [`llm/spend_ledger.py`](../src/ai_company/llm/spend_ledger.py).

### Publishing is not yet an executable capability

The reviewed API route inventory and worker handler registrations contain no publishing route or publishing task handler. Therefore there is currently no publishing switch to toggle. Publishing must remain unavailable by default; when a publishing adapter is introduced, every public-write boundary must consult the same durable pause state immediately before the irreversible action.

Sources: [`api.py`](../src/ai_company/api.py), [`worker_service.py`](../src/ai_company/worker_service.py).

## 3. Required durable control contract

Implement a dedicated `OperationalControlLedger` over the same SQLite database. Do not overload `AutonomyController` or the process-lock file.

The singleton state should include at least:

- `worker_paused`
- `spend_paused`
- `publishing_paused`
- `emergency_stopped`
- server-generated `updated_at`

Every state transition must append an audit event in the same SQLite transaction, recording a generated event ID, event type, server-side actor ID, validated reason code, timestamp, and before/after state. Never log credentials, provider prompts, task payloads, or private content. Missing, malformed, or unreadable control state must fail closed for new execution.

Initial state must preserve today's existing demo behavior while keeping publishing blocked because no publishing capability is approved or registered. Do not enable live providers or external actions as part of this stage.

## 4. Semantics that implementation and tests must enforce

1. **Worker pause:** stop materializing new scheduled occurrences and stop claiming new queue jobs. Keep health/heartbeat reporting alive. Let already-running reversible internal work complete under its existing timeout; do not silently abandon leases.
2. **Spend pause:** atomically reject new spend reservations and new provider-dispatch claims. Continue settlement, unsent cancellation, evidence recording, and reconciliation for already-created reservations so accounting can finish.
3. **Publishing pause:** default to blocked. Any future public-write adapter must check the control state at the final pre-write boundary and fail closed. A preview or queued intent is not permission to publish.
4. **Emergency stop:** in one transaction set worker, spend, publishing, and scheduled-autonomy controls to paused and append one emergency-stop event. Stop new work immediately. Request cooperative cancellation for in-flight internal work; retain ambiguous external outcomes for reconciliation rather than claiming they were reversed.
5. **Resume:** never clear the whole emergency stop implicitly when one subsystem is resumed. Each subsystem must be resumed explicitly. Clearing the emergency-stop latch is a separate owner-authenticated action and must leave publishing blocked until its own explicit resume and approval.
6. **Owner boundary:** every control read/write route is owner-authenticated. Actor IDs come from server configuration. Do not accept actor identity, flags, or a free-form reason as authority from the request body.
7. **Audit:** control state and event append must be transactionally consistent; event history is append-only through the public API.

## 5. Acceptance tests required before completion

- Unconfigured owner key returns 503; missing/invalid key returns 401; non-loopback HTTP returns 403; loopback or HTTPS succeeds.
- Pause state survives API and worker process restart.
- A paused worker does not enqueue scheduled occurrences or claim new queue work; health and heartbeat remain active.
- Work already running at pause time follows the documented graceful-drain behavior and its lease remains recoverable after interruption.
- Spend pause prevents new `reserve` and `mark_dispatched` operations under concurrency; settlement and reconciliation remain available.
- Publishing is blocked by default, and a future adapter cannot bypass the final pre-write gate.
- Emergency stop changes all required control flags atomically; a forced transaction failure changes neither state nor audit history.
- Resuming one subsystem does not resume another or clear the emergency-stop latch.
- Audit events record before/after state, actor, reason code, and ordering without secrets or payloads.
- SQLite migration/re-initialization is idempotent and existing autonomy/queue/spend records remain readable.

## 6. Implementation order

1. Complete the pending Stage 46A source patch and Stage 46C recovery-test patch on the branch; validate the exact resulting HEAD.
2. Add the standalone operational-control ledger and its focused persistence/authentication tests.
3. Integrate worker and scheduler gates; run the queue/worker/embedded-lifespan regression groups.
4. Integrate spend pause at reservation and dispatch transaction boundaries; preserve settlement/reconciliation.
5. Add owner API routes and emergency-stop orchestration; test atomicity and explicit resume semantics.
6. Keep publishing blocked until an actual publishing capability and its final-boundary checks are implemented and separately reviewed.

## 7. Explicit non-claims

This analysis does not implement an operator control, does not pause a running worker, does not disable provider spend beyond existing budgets/validation gates, and does not create a publishing subsystem. All implementation and test acceptance items remain pending. No CI job, provider request, payment, public post, deployment, or production service was triggered.
