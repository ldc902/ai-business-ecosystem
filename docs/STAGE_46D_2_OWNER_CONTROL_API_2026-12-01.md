# Stage 46D.2 — owner operational-control API

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** API routes committed; local focused validation passed. Worker and provider execution gates are not yet connected.

## Scope

This substage exposes the durable Stage 46D.1 control ledger through the existing owner-authenticated API. It does not add a user interface or grant any new execution capability.

## Owner endpoints

All endpoints below require the separate owner-admin bearer credential through `require_owner_admin`. The existing security policy requires HTTPS except for loopback requests. A missing owner key fails closed. Audit actor identity comes only from the server-side `OWNER_APPROVER_ID`; clients cannot supply or override it.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/v1/owner/operational-controls/status` | Read durable control flags |
| GET | `/v1/owner/operational-controls/events` | Read append-only transition history |
| POST | `/v1/owner/operational-controls/worker/pause` | Set worker pause flag |
| POST | `/v1/owner/operational-controls/worker/resume` | Clear worker pause flag, subject to emergency latch |
| POST | `/v1/owner/operational-controls/spend/pause` | Set spend pause flag |
| POST | `/v1/owner/operational-controls/spend/resume` | Clear spend pause flag, subject to emergency latch |
| POST | `/v1/owner/operational-controls/autonomy/pause` | Set operational autonomy pause |
| POST | `/v1/owner/operational-controls/autonomy/resume` | Clear operational autonomy pause |
| POST | `/v1/owner/operational-controls/publishing/pause` | Explicitly keep publishing blocked |
| POST | `/v1/owner/operational-controls/emergency-stop` | Atomically latch all subsystem pauses |
| POST | `/v1/owner/operational-controls/emergency-stop/clear` | Clear only the emergency latch; subsystem pauses remain set |

There is deliberately **no publishing-resume endpoint**. Publishing remains blocked until an actual publishing capability is separately implemented and reviewed.

## Request and audit constraints

Transition bodies accept only a strict, enumerated `reason_code`. Extra fields are forbidden, so a client-supplied `actor` or control flag is rejected. The server resolves the audit actor from `OWNER_APPROVER_ID`.

The route layer maps a latched emergency stop to HTTP 409, invalid request values to HTTP 422, missing server-side owner identity to HTTP 503, and unavailable/corrupt SQLite control state to a sanitized HTTP 503. Raw database errors and paths are not returned to callers.

## Local validation

On the local Linux/Python 3.13.5 environment:

- `python -m compileall -q src/ai_company/api.py tests/test_operational_control_api.py`: **exit 0**.
- `python -m pytest -q tests/test_operational_controls.py tests/test_operational_control_api.py tests/test_api_security.py`: **48 passed**.

The local suite covers separate owner authentication, server-derived actor identity, rejection of actor spoofing and unknown body fields, audit snapshots, emergency-stop latch and explicit subsystem resume, publishing staying blocked, missing actor/invalid reason fail-closed behavior, and sanitized SQLite failures.

The exact API source blob committed to GitHub is `781f169f078e0708c0abe444e80b72d13a0acbb0`, matching the locally tested API module. The test file is committed separately and was read back from GitHub after correcting its request-key fixtures. No GitHub Actions workflow was triggered.

## Important execution boundary

This stage only persists and exposes the operator flags. It does **not** yet:

- stop schedule materialization or queue claims when `worker_paused` is true;
- prevent a provider-spend reservation or dispatch when `spend_paused` is true;
- stop tasks that are already running;
- publish content or enable a publishing adapter.

Those controls become effective only after Stage 46D.3 and 46D.4 add fail-closed checks at the actual worker and spend-ledger execution boundaries. Until then, do not describe the API flags as an active global kill switch.

## Next small stages

1. **46D.3:** make the worker and scheduler consult durable controls before schedule enqueue, queue claim, and every poll; keep health and graceful shutdown alive while paused.
2. **46D.4:** reject new provider spend reservations and dispatch claims atomically when spend is paused, while preserving settlement, unsent cancellation, evidence capture, and owner reconciliation.
3. Keep publishing blocked; no publishing route or adapter is authorized.
