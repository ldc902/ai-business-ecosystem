# MVP-03B — typed agent message ledger and owner-controlled inbox

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Implementation commit:** `87210ccbb4e1407c8ae742ad5351a85a33075704` (follow-up to initial source commit `bb12003770b9eeee276b0326414dfce8cedbc454`)  
**Status:** implementation committed and owner-run Windows/Python validation passed: 53 tests passed, 0 failed, in 10.86 seconds on 1 December 2026; one non-failing Starlette/httpx TestClient deprecation warning.

## Purpose

Add a durable, typed envelope and audit foundation for future agent coordination without introducing a message broker, provider call, background delivery mechanism, or task execution path.

This is an offline protocol/ledger increment. It is not evidence that independent agent processes have authenticated or exchanged messages.

## Envelope contract (schema version 1)

Every recorded envelope contains:

- An immutable UUID `message_id`.
- A required UUID `correlation_id` to group related messages and an optional bounded `task_id`.
- A declared `sender_agent_id` and `recipient_agent_id`, selected from the current fixed role/agent registry: `research`, `strategy`, `critic`, `executive`, `secondary_researcher`, `architect`, `implementer`, `test_engineer`, and `reviewer`.
- A fixed message type, an exact type-specific JSON payload, schema version, unique idempotency key, lifecycle status, and timestamps.

Supported payload types and required fields:

| Message type | Required payload fields |
|---|---|
| `task_context` | `objective`, `acceptance_criteria` |
| `task_result` | `summary`, `artifact_refs` |
| `review_request` | `artifact_refs`, `review_scope` |
| `review_result` | `verdict`, `findings` |
| `status_update` | `status`, `summary` |
| `artifact_reference` | `artifact_id`, `artifact_kind` |
| `coordination_note` | `note` |

Payloads reject unknown or missing fields, invalid types, duplicate list entries, control characters, unknown identities, self-messaging, malformed correlation/task identifiers, and content larger than 12,000 UTF-8 bytes. Common secret/PII pattern screening runs before local persistence through the owner API. This screening is conservative and is not a complete sensitive-data classifier.

## Durable storage and lifecycle

- SQLite stores the immutable envelope and a separate append-only event history.
- Idempotent replay returns the original envelope without adding a duplicate event; key reuse for different content returns a conflict.
- Initial status is `recorded`.
- Owner-authorized lifecycle transitions are limited to `recorded → acknowledged` or `recorded → rejected`.
- Triggers reject updates/deletes to the event log and changes to immutable envelope fields.
- The actor recorded on create/transition is the server-resolved owner approver identity, never a client-supplied actor.

## Owner interface

All routes use the separate owner-admin bearer credential:

- `POST /v1/owner/agent-messages` — record a typed envelope; exact replay is idempotent.
- `GET /v1/owner/agent-messages` — list/filter messages, including recipient inbox, correlation ID, and status.
- `GET /v1/owner/agent-messages/{message_id}` — inspect one envelope.
- `GET /v1/owner/agent-messages/{message_id}/events` — read ordered audit history.
- `POST /v1/owner/agent-messages/{message_id}/transition` — record an owner-controlled acknowledgement or rejection.
- Console command `/messages` — inspect the most recent 50 owner-recorded envelopes.

Responses explicitly keep `delivery_enabled` and `execution_enabled` false.

## Critical trust limitation

The current write API is owner-admin-only. The owner supplies the declared sender and recipient IDs; those IDs are **not** cryptographic identities and do not prove which process produced a message. Likewise, an `acknowledged` status is an owner-recorded lifecycle event, not a signed acknowledgement from the recipient agent. No endpoint accepts unauthenticated agent traffic.

A later increment must implement per-agent authentication/authorization, replay-resistant delivery/acknowledgement, and integration with the durable worker/shared task state before the project can claim agent-to-agent communication.

## Safety boundary

This increment does not:
- call OpenAI, DeepSeek, Groq, Anthropic, or Gemini;
- open a network connection or introduce a broker;
- enqueue work, deliver messages, trigger an agent, or execute code;
- grant agent roles, permissions, budgets, provider-sharing consent, or owner authority;
- alter live-mode, worker, publishing, finance, or sandbox-execution gates.

## Owner-run validation — passed

Added eight direct ledger tests, six parameterized cases that verify the valid payload contract for every supported message type, and five API tests covering persistence/reopen, idempotency/conflict, identity validation, inbox/correlation filters, owner-only authentication, lifecycle audit, immutable storage, sensitive-content rejection, and authority-field rejection. The console regression test now checks the `/messages` command.

The owner ran the PowerShell validator directly from a GitHub ZIP-extracted Windows project folder. The corrected script accepted the source ZIP layout without requiring `.git`, downloaded all six pinned files from implementation commit `87210ccbb4e1407c8ae742ad5351a85a33075704`, and preserved prior copies under `C:\\Users\\ADMIN\\AppData\\Local\\Temp\\ai-ecosystem-mvp03b-backup-20261201-075439`. The test interpreter was the project `.venv` Python executable. The command completed with **53 passed, 1 warning in 10.86s**. The warning was a non-failing `StarletteDeprecationWarning` about using `httpx` with `starlette.testclient`; no dependency change was made.

The equivalent focused selection, for reproducibility, is:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests\test_agent_message_ledger.py tests\test_agent_message_api.py tests\test_console.py tests\test_owner_goal_ledger.py tests\test_owner_goal_api.py tests\test_provider_readiness.py
```

The recorded owner-run output is `53 passed, 1 warning in 10.86s`. This validates the focused MVP-03B, owner-goal, console, and provider-readiness regression selection on this Windows/Python environment. It does not prove authenticated agent-process delivery, provider connectivity, deployment, or execution.

## Exit criteria for MVP-03B

MVP-03B exit criteria are met for the focused owner-run regression selection. The next stage is MVP-03C: a separate authenticated agent-process boundary and deterministic local delivery/acknowledgement loop, still without external provider calls.
