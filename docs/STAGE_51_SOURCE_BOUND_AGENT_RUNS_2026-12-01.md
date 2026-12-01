# Stage 51 — source-bound agent runs and governed review API

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Validated source head:** `aaffb39453f5c99db4749f406fe0d3d185433e4b`  
**Status:** Agent-run ledger, owner APIs, assigned-agent endpoints, authenticated run-linked messaging and independent reviewer endpoint passed exact-head full-suite and cross-platform validation.

## Objective

Stages 49–50 established durable agent identities and a read-only capability report. The next missing link was a durable, auditable work record joining an owner goal, product work item, assigned agent identity, authenticated messages, source-bound proposals and an independent review. Stage 51 implements that record and exposes a limited control path.

## Implementation

Added `src/ai_company/agent_run_ledger.py` with a persistent run lifecycle:

- Binds a run to a portfolio work item and product; optionally binds an owner goal.
- Requires an enabled agent identity, snapshots its role, registry version, provider, model and adapter version.
- Requires the registered product branch and a pinned full Git `head_sha`; rejects a stale or mismatched source revision.
- Builds and persists a canonical task-contract snapshot and SHA-256 fingerprint from the work-item objective, acceptance criteria, path allowlist, dependencies, priority and optional goal constraints.
- Gives each run a unique correlation ID and an idempotency key.
- Supports `planned`, `running`, `awaiting_review`, `succeeded`, `rejected`, `blocked`, `failed` and `cancelled` states with explicit transitions.
- Links authenticated messages only when their correlation ID matches and the assigned agent participates in the message.
- Attaches proposals only when work-item ID, source SHA, assigned role and provider/model/adapter provenance all match the run snapshot.
- Preserves immutable proposal revision history. A `changes_requested` decision clears only the current-proposal pointer; the old artifact remains in revision history and cannot be re-used as a new revision.
- Accepts reviews only from a different, enabled identity whose registered role is exactly `reviewer`. Each review snapshots reviewer registry version, provider, model and adapter, and stores the evidence SHA-256 and reason.
- Uses append-only event, message-link, proposal-history and review records, plus SQLite guards that protect immutable run identity and prevent unaudited deletion or proposal-pointer changes.

## API integration

Owner-admin endpoints:

- `POST /v1/owner/agent-runs` — create a source-bound run against an existing product work item and enabled agent.
- `GET /v1/owner/agent-runs` — list/filter run records.
- `GET /v1/owner/agent-runs/{run_id}` — inspect the run with message, proposal-revision, review and event metadata.
- `POST /v1/owner/agent-runs/{run_id}/transition` — apply allowed administrative status transitions.

Authenticated agent endpoints:

- `POST /v1/agent/runs/{run_id}/start` — only the assigned agent may start its run.
- `POST /v1/agent/messages` accepts an optional `run_id`; the API requires matching assigned-agent identity and correlation before linking the persisted message.
- `POST /v1/agent/runs/{run_id}/proposal` — only the assigned agent may attach its source/provenance-matched proposal.
- `POST /v1/agent/runs/{run_id}/review` — the authenticated agent identity must be the separate dedicated reviewer role.

No API endpoint in this stage calls a provider, executes code, writes to GitHub, publishes content, or spends money.

## Regression evidence

Added `tests/test_agent_run_ledger.py` and `tests/test_agent_run_api.py`.

Coverage includes run creation and idempotency, goal/work-item binding, pinned-source enforcement, enabled-agent assignment, state transitions, task-contract hashing, message correlation, proposal work/source/role/provider provenance, immutable proposal revisions, reviewer independence and model snapshots, owner access, assigned-agent access, message auto-linking and rejection of unauthorized agents/reviewers.

Exact-head evidence on `aaffb39453f5c99db4749f406fe0d3d185433e4b`:

- [CI run #46699335996](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46699335996): **1,798 passed** on Python 3.11 and **1,798 passed** on Python 3.12.
- [Cross-platform/security run #46699336250](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46699336250): Ubuntu security regression **221 passed**; Windows Ollama adapter **37 passed**; Stage 48E focused tests **20 passed**; broader Windows proposal/security regression **225 passed**.
- Each pytest selection emitted one non-failing Starlette/httpx TestClient deprecation warning. GitHub runner actions also emitted Node.js runtime deprecation notices; these did not affect the successful jobs.

## Explicit limitations

This stage makes the work lifecycle durable and exposes a governed API; it does **not** yet create a continuously running autonomous agent workforce:

- Run creation is currently owner-initiated; no planner/worker automatically selects and creates agent runs from every goal.
- The `start` endpoint records a run start. It does not itself invoke an LLM or start a background process.
- The message API persists and correlates messages, but a scheduled/worker-driven agent loop that autonomously receives, reasons, replies and acknowledges is not yet enabled.
- Proposal attachment requires an artifact already produced by the existing proposal pipeline; it does not generate one.
- The reviewer endpoint records an authenticated, role-separated review, but no automatic AI reviewer is invoked by this stage.
- Provider dispatch remains behind the existing live-mode, spend, rate-card, data-sharing, credential and owner authorization gates.
- The proposal sandbox remains unavailable for production generated-code execution until owner target-host acceptance.
- No multi-vendor model collaboration, production deployment, product-portfolio handoff, customer outreach, sale, payout or verified revenue is claimed.

## Next engineering actions

1. Add a durable agent process/worker loop that claims a planned run, retrieves correlated inbox messages, executes only permitted agent capabilities, records results and acknowledges messages. First validate the full loop with deterministic no-provider handlers.
2. Connect the goal planner and portfolio work queue to create and assign runs automatically, while respecting enabled/paused/retired registry states.
3. Add run health/lease/recovery and agent heartbeat, then expose those states in the capability report.
4. Only after the no-provider runtime path is stable, connect a provider-backed specialist run through exact rate-card and data-sharing checks, then complete a two-vendor synthetic/public collaboration acceptance.

**Completion claim:** Stage 51 provides a validated durable work/run/review record and APIs. It is a major runtime integration building block, not proof of continuous autonomous agents, live model federation or completion of the founding directive.
