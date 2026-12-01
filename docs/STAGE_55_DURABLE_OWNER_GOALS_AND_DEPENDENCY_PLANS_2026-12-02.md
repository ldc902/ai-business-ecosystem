# Stage 55 — durable owner goals and dependency plans

**Date:** 2 December 2026  
**Branch:** `feat/owner-goal-ledger-2026-12-02`  
**Dependencies:** PR #113 (agent registry), PR #114 (authenticated local messaging), PR #115 (product/work-item portfolio)  
**Implementation status:** Goal ledger, owner-only API, and regression tests are committed. Exact-head GitHub Actions CI passed on code head `8bc74b441f60322ea4524ac19cf3098413b2587c`.

## Objective

Provide a durable, owner-authenticated goal-intake and plan record before introducing automatic goal-to-product task assignment. Each goal must have a stable identity, explicit objective and constraints, bounded priority, idempotency key, lifecycle, auditable owner-authored dependency plan and immutable history.

## Implemented

- SQLite-backed goal intake with objective, up to 20 constraints, priority 1-100, stable UUID, actor and idempotency key.
- Idempotent replay returns the same record without duplicate history; reuse of a key for different goal content returns a conflict.
- Explicit state machine: `received`, `planning`, `planned`, `queued`, `in_progress`, `owner_review`, `accepted`, `rejected`, `blocked`, `done`, and `cancelled`; transitions are checked against the allowed graph.
- Owner-authored dependency plans with 1-20 tasks, exact fields, bounded titles/objectives/acceptance criteria, and role allowlists (`architect`, `implementer`, `test_engineer`, `reviewer`).
- Dependency validation rejects unknown task IDs, duplicate dependencies and cycles.
- A plan may be recorded only once while the goal is in `planning`; successful recording advances it to `planned`.
- Append-only, per-goal sequenced audit events; DB triggers prohibit event update/delete and immutable identity columns prevent rewriting the original goal objective, constraints, priority, idempotency key or creator.
- Owner-admin-only API endpoints to create, list, inspect, transition, record a plan and inspect goal history. Responses use `Cache-Control: no-store`; request models reject extra/client-authority fields; text is screened before persistence.

## Regression coverage

- `tests/test_owner_goal_ledger.py`: **10 test functions** (with parametrized invalid-input cases) cover persistence, idempotency, conflicts, lifecycle transitions, immutable history, invalid fields, role assignment, plan dependencies, cycle rejection and one-time plan recording.
- `tests/test_owner_goal_api.py`: **7 test functions** cover separate owner authentication, create/replay/list/detail/transition/audit, client authority rejection, sensitive-content screening, invalid transitions, owner-authored plans and cycle/role rejection.

## Safety and operating boundaries

- Plan creation in this stage is **owner-authored**, not AI-generated. The API persists the plan; it does not invoke a model or autonomously negotiate or approve strategy.
- A saved plan is not a task assignment, queue claim, proposal, code change or successful outcome.
- `execution_enabled` is explicitly false in the plan audit event.
- No provider inference, cross-vendor dispatch, message-triggered reasoning, worker process, shell command, generated-code execution, repository write, deployment, publishing, buyer contact, spending or payment is performed.
- The next stage should connect a plan to exact queued portfolio work items and pinned source SHAs, assign only enabled capability-compatible agents, respect dependencies and capacity, and produce auditable run/message/queue records. It should initially remain provider-free and non-executing.

## Validation evidence

- GitHub Actions [CI run 46724096923](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46724096923) completed successfully on code head `8bc74b441f60322ea4524ac19cf3098413b2587c`.
- Python 3.11: **710 passed, 1 non-failing Starlette/httpx TestClient deprecation warning**.
- Python 3.12: **710 passed, 1 non-failing Starlette/httpx TestClient deprecation warning**.
- Both jobs completed dependency installation, source compilation and the full repository `pytest -q` suite.

## Acceptance gates

1. Python 3.11 and 3.12 complete repository CI pass on the exact PR head.
2. Owner-admin authentication is required for every goal read/write route.
3. Idempotency, source-independent identity, immutable audit and valid transition rules are covered by tests.
4. Dependency plan rejects missing dependencies, cycles, duplicate IDs and unsupported roles.
5. Goal and plan records do not trigger model calls or code execution.

**Current claim:** The goal ledger and owner-only goal-plan API are implemented on this branch. The autonomous planner, agent-run execution, provider-backed reasoning and production deployment remain separate unvalidated stages.
