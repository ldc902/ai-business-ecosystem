# MVP-03C.3 — authenticated recipient inbox and delivery-attempt audit

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** implementation and focused owner-run Windows/Python validation complete: **81 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 16.51 seconds** on 1 December 2026.  
**Predecessor evidence:** MVP-03C.1 credentials: **64 passed, 1 non-failing warning in 11.66 seconds**. MVP-03C.2 authenticated message submission: **74 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 16.14 seconds**.

## Scope delivered

This increment lets a registered agent retrieve pending messages addressed only to its authenticated identity. It deliberately does not acknowledge messages; until the separate acknowledgement increment is implemented, pending messages are redelivered on each pull.

### Agent inbox API

- `POST /v1/agent/inbox/receive` requires a valid per-agent bearer token and the same loopback-only peer restriction as message submission.
- Recipient identity is derived exclusively from the credential. The request body accepts only an optional bounded `limit` (1–100); extra fields such as a recipient ID are rejected.
- The ledger selects only messages where `recipient_agent_id` matches the authenticated identity and `status='recorded'`.
- Results are returned in stable oldest-first order by `created_at`, then `message_id`.
- Responses include a per-message `delivery_attempt` count and `redelivered` flag. Responses set `Cache-Control: no-store` and `Pragma: no-cache`.
- The inbox operation exposes `delivery_enabled=true` for this receive response, while `execution_enabled=false` remains enforced. Receiving a message never starts a worker or runs a task.

### Durable delivery-attempt audit

- Inbox selection and delivery-attempt event insertion run in one SQLite `BEGIN IMMEDIATE` transaction.
- Each delivered item appends a `message_delivery_attempted` event with recipient agent, monotonically increasing attempt number, redelivery flag, actor, and timestamp.
- The event log is append-only. The message envelope remains immutable.
- Messages remain in status `recorded` until an authorized acknowledgement or owner rejection transitions them to a terminal status.
- A lost response after commit causes safe at-least-once redelivery; consumers must deduplicate by stable `message_id`.

## Source changes

- Transactional ledger inbox: `src/ai_company/agent_message_ledger.py`, commit `ba2ee95bb56a2f862659506794fcc19dbf2cad97`.
- Authenticated receive endpoint: `src/ai_company/api.py`, commit `a91933a46a8096d343773f9daf536f4ddc07240f`.
- Six API tests: `tests/test_agent_transport_api.py`, including deterministic sort-key verification, commit `09ca329860b1c2df3251d51f5a846305bbbadd64`.
- Persistent redelivery unit test: `tests/test_agent_message_ledger.py`, commit `38be5f06ece290dda5a14267b86d74eddf806720`.
- Pinned Windows validator: `scripts/validate_mvp_03c_3.ps1`, commit `f9c8d6c0e29c6b09e94edfe3cee27bdbb55ed976`.

## Focused test coverage

Six new API tests cover recipient isolation and stable ordering, repeated redelivery with ordered audit events, missing/invalid/revoked credentials, non-loopback rejection, recipient-ID spoofing and invalid limits, and owner-rejected message exclusion. One ledger test verifies that delivery attempt counts and append-only audit survive reopening the SQLite ledger.

The pinned helper runs the prior MVP-03C.1/MVP-03C.2 regression selection plus these seven inbox tests. The owner ran it from the Windows ZIP-extracted project folder with the existing `.venv`: **81 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 16.51 seconds**. No provider calls, hosted Actions, or paid services were used. This closes MVP-03C.3 focused owner-run validation.

## Explicit limitations

MVP-03C.3 does **not**:
- acknowledge or mark a message as read;
- stop redelivery after a consumer processes a message;
- start agents/workers or execute task payloads;
- call an AI provider or enable provider-connected mode;
- expose a network listener beyond loopback.

The next increment adds recipient-only acknowledgement with an atomic ownership/status check and idempotent replay. Only after that focused selection passes can MVP-03C be considered functionally complete.
