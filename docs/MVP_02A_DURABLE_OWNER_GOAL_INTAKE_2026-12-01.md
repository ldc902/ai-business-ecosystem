# MVP-02A — durable owner-goal intake ledger

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** implementation and owner-run focused Windows validation complete: **19 passed, 1 non-failing dependency warning, in 2.84 seconds** against integration commit `4e6bc728e4ae1a58a5807a4e5ea46349f4c51ac3`.

## Scope

MVP-01B owner-run local smoke has passed. MVP-02 begins by separating a general owner goal from a product-specific work item. A goal may concern research, infrastructure, an existing product, or another approved objective; it should not require a product registry row before it can be captured.

This increment adds:

- `src/ai_company/owner_goal_ledger.py`: a SQLite-backed goal record with stable UUID, original objective, explicit constraints, priority, status, idempotency key, owner actor, timestamps and placeholders for later plan/assignment/artifact/review metadata.
- Append-only, per-goal sequenced audit events with SQLite triggers preventing event UPDATE/DELETE and goal-identity rewrites.
- Transactional idempotent creation. Replaying the same key and exact request returns the existing goal; reusing that key with different content is a conflict.
- Explicit lifecycle transition rules. Invalid jumps are rejected before state mutation.
- Owner-admin-only API routes to create, list, read, transition and inspect goal events.
- Common sensitive-data pattern screening before local persistence. The screening is not full DLP and does not guarantee all secrets or personal data will be detected.

## Safety boundary

This is storage and workflow intake only. The endpoint does not call an AI provider, reserve spend, enqueue a worker task, create a model-generated plan, access a repository, execute code, write to GitHub, publish, contact a customer or perform a financial action. Initial state is `received`; assignment and dependency planning are intentionally not fabricated.

The separate owner-admin bearer key is required. The server-configured `OWNER_APPROVER_ID` is written as the audit actor; callers cannot select their own actor or approval identity. Requests are restricted to HTTPS or loopback by the existing owner-admin dependency.

## API

- `POST /v1/owner/goals`
- `GET /v1/owner/goals?status=received&limit=100`
- `GET /v1/owner/goals/{goal_id}`
- `GET /v1/owner/goals/{goal_id}/events`
- `POST /v1/owner/goals/{goal_id}/transition`

Creation is idempotent: first creation returns HTTP 201; an identical replay returns HTTP 200 and the same goal ID. A conflicting replay returns HTTP 409.

## Tests and validation

Authored focused coverage for persistence across ledger instances, idempotency, conflicting reuse, lifecycle transition rules, append-only audit/immutable identity triggers, field validation, separate owner authentication, route list/detail/history, client-authority rejection and sensitive-content screening.

**Owner-run validation evidence — exact updated source at commit `4e6bc728e4ae1a58a5807a4e5ea46349f4c51ac3`:**

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests\test_owner_goal_ledger.py tests\test_owner_goal_api.py
```

Result: **19 passed, 1 warning, in 2.84 seconds** on Windows/Python 3.12. The tests cover ledger persistence across instances, idempotent replay/conflict, valid and invalid state transitions, identity/audit immutability, input validation, owner-key authorization, create/list/detail/transition/history routes, rejection of client-supplied authority, and sensitive-content screening.

The earlier Pydantic warning is no longer present after the `reason` field was changed to `Annotated[str, StringConstraints(...)]`. The only remaining warning is from the installed Starlette/FastAPI TestClient dependency combination: Starlette deprecates using `httpx` with `starlette.testclient` and recommends `httpx2`. It did not fail the tests. No dependency upgrade was made because compatibility must be assessed separately.

**Still not verified:** full repository suite, GitHub Actions, provider connectivity, multi-agent collaboration, worker task assignment, console integration, hosted deployment, or code execution. The current assistant environment has no mounted repository checkout; Actions remain behind the owner's cost gate.

## Next increment

MVP-02B should add an explicit plan/assignment record and auditable reviewable plan preview. It should not enqueue code-execution work. MVP-02C should add an owner-key entry path in the web console, kept in page memory only, so natural-language commands can use these owner-admin routes without weakening the existing ordinary API-key boundary.
