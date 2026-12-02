# Stage 56 — source-bound durable agent runs

**Date:** 2 December 2026  
**Branch:** `feat/agent-run-ledger-and-no-provider-worker-2026-12-02`  
**Dependencies:** PR #113 (agent registry), PR #114 (local authenticated messaging), PR #115 (portfolio), PR #116 (owner goals)  
**Implementation status:** Durable run ledger, owner/assigned-agent API and regression tests are committed. Exact-head GitHub Actions CI passed on code head `eee9865f59f1df2f9ed43daf53089cecb7c26e55`.

## Objective

Bind one bounded portfolio task to an explicitly enabled agent and an exact Git revision. The run must preserve the task contract, the agent's configuration version, a unique correlation ID, authenticated message links and append-only lifecycle history. A run record is not itself execution.

## Implemented

- SQLite-backed `AgentRunLedger` joins an optional owner goal, product work item, agent registry identity, exact product branch and full commit SHA.
- Run creation requires:
  - existing queued/planning work item;
  - explicit non-empty repository path allowlist;
  - registered product in development/validation with no unresolved release blockers;
  - exact branch and full 40-character SHA match to the portfolio product;
  - enabled agent identity with a complete provider/model/adapter metadata tuple;
  - optional goal in planned/queued/in-progress state.
- Canonical task-contract snapshot contains product/work-item IDs, objective, acceptance criteria, allowed paths, dependencies, priority, source branch and SHA; SHA-256 fingerprint is retained.
- Agent configuration version, role, provider, model and adapter version are snapshotted at assignment time.
- Unique run and correlation UUIDs; idempotent creation/replay; conflicting reuse of an idempotency key is rejected.
- Immutable run identity columns, no-delete guard, immutable message links and append-only per-run event journal.
- Only the assigned authenticated agent can start its run. Starting fails closed if the agent is paused or its registry version/role/provider/model/adapter has changed since assignment; a stale planned run is moved to blocked with an audit event.
- Agent messages sharing a run correlation are linked to the run only when the assigned agent is sender or recipient. The API checks this before message persistence; the run ledger repeats the correlation and participation checks when creating a link.
- Owner-admin API to create/list/inspect/cancel/block runs; assigned-agent API to start only its own run. Responses explicitly report provider dispatch and code execution disabled.

## Run lifecycle boundary

Current statuses: `planned`, `running`, `awaiting_review`, `blocked`, `failed`, and `cancelled`.

The assigned agent cannot mark its own run `succeeded` or `rejected`. Those transitions are intentionally unavailable until a separate reviewer identity and independent review workflow are implemented. No self-certification is permitted.

## Regression coverage

- `tests/test_agent_run_ledger.py`: **9 service test functions** for source binding, task snapshots, idempotency/conflicts, goal/product/agent gates, lifecycle transitions, run-message correlation/participation and database immutability.
- `tests/test_agent_run_api.py`: **6 API test functions** for owner authentication, source-revision rejection, idempotent create/detail, assigned-agent-only start, stale agent snapshot rejection and message linkage/foreign-agent rejection.
- The existing authenticated message API tests also exercise the updated run-correlation preflight.

## Validation evidence

- GitHub Actions [CI run 46725946342](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46725946342) completed successfully on exact code head `eee9865f59f1df2f9ed43daf53089cecb7c26e55`.
- Python 3.11: **725 passed, 1 non-failing Starlette/httpx TestClient deprecation warning**.
- Python 3.12: **725 passed, 1 non-failing Starlette/httpx TestClient deprecation warning**.
- Both jobs completed dependency installation, source compilation and the full repository `pytest -q` suite.

## Explicit non-capabilities

- No queue task is created by the run API; the run is a durable assignment record only.
- The assigned agent's `start` request records a state transition; it does not invoke an LLM, execute a tool or run code.
- No persistent agent worker loop, automatic goal planner, proposal generation, independent reviewer, live provider dispatch or multi-vendor inference is enabled in this stage.
- No generated-code execution, repository write, public deployment, publishing, buyer contact, purchase, paid usage or payment action occurs.
- The SQLite database remains a single-node durability primitive, not a distributed multi-worker queue.

## Acceptance gates

1. Python 3.11 and 3.12 complete repository CI pass on the exact PR head.
2. A source SHA or branch differing from the registered product is rejected.
3. Only the assigned enabled agent with the unchanged registry snapshot can start the run.
4. Messages linked to the run match its correlation and include the assigned agent as sender/recipient.
5. Run identity and event/message-link history cannot be rewritten.
6. No inference or code execution can occur through these routes.

**Current claim:** Source-bound run records and owner/assigned-agent APIs are implemented on this branch. The system still lacks automatic planning, a persistent worker capable of performing product tasks, independent review and provider-backed reasoning. Those remain separate stages.
