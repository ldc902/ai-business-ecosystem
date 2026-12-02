# Stage 54 — persistent product portfolio and work-item registry

**Date:** 2 December 2026  
**Branch:** `feat/persistent-product-portfolio-registry-2026-12-02`  
**Dependencies:** PR #113 (agent identity registry) and PR #114 (authenticated local messaging)  
**Implementation status:** Product/work-item storage, owner-only APIs and regression tests are committed. Exact-head GitHub Actions CI passed on code head `1077f735f9f41f401d147d171801db1e9d702ede`.

## Objective

Give the ecosystem durable, addressable product and work-item records before connecting an autonomous planner or worker. Work must be associated with a product, an exact repository and branch, a bounded path allowlist, explicit acceptance criteria, dependencies, priority, lifecycle state and an audit trail.

## Implemented

- SQLite-backed product registry with repository URL, branch, optional PR number/base/head SHA, platform metadata, release blockers and lifecycle state.
- Durable work-item registry with product reference, objective, acceptance criteria, one-or-more explicit relative repository paths, dependencies, priority, idempotency key and status.
- Idempotent product registration and work-item creation; a repeated key with different data raises a conflict.
- Audited product and work-item lifecycle transitions with explicit transition graphs.
- Owner-only API routes to create/list/read/transition products and work items, query audit events, and record release-blocker updates.
- Product creation starts only in `discovery` or `development`; promotion to `pilot_ready` or `live` must pass through the lifecycle graph.
- A product with unresolved release blockers cannot be created as pilot-ready/live or promoted to either state.
- Release blockers can be replaced through a dedicated owner-only operation. Each change records previous/new blockers, actor, reason and whether the owner asserted a resolution.
- SQLite triggers prevent update or deletion of portfolio audit events and prevent mutation of product/work-item identity fields.
- Work-item creation rejects an empty path allowlist, absolute paths, parent traversal and backslash-based path forms.

## Safety and operating boundaries

- Registry records and state transitions are metadata, not task execution.
- A release-blocker resolution is an owner assertion captured in the audit trail; it is **not independently verified evidence** that a commercial, security or operational requirement is actually satisfied.
- The registry does not read repositories, execute code, run tests, write to GitHub, invoke model providers, start a worker, publish content, contact customers or spend funds.
- A work-item path allowlist is a declared boundary for future workers, not an OS-level sandbox. It does not currently authorize or execute file access.
- The store uses the existing single-node SQLite topology; distributed/multi-replica operation is not claimed.

## Regression coverage

- `tests/test_portfolio_registry.py`: **17 test functions** covering durable/idempotent records, conflict handling, unsafe repository URLs/path allowlists, work-item transitions, product lifecycle, release-blocker gates and owner-attributed blocker resolution, deterministic event ordering when timestamps tie, and append-only database audit guards.
- `tests/test_portfolio_api.py`: **7 test functions** covering separate owner authentication, product/work-item creation and inspection, extra-field rejection, invalid transitions, release-blocker promotion gates, blocker clearing and non-empty work-item path scopes.

## Acceptance gates

1. Python 3.11 and 3.12 complete repository CI pass on the exact PR head.
2. Owner-only APIs reject ordinary app credentials and unauthenticated requests.
3. Product lifecycle bypass and unresolved release-blocker promotion are rejected.
4. Work items cannot be created without at least one explicit, traversal-free repository path.
5. Portfolio audit history is protected against SQL update/delete.

## Validation evidence

- GitHub Actions [CI run 46723302899](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46723302899) completed successfully on code head `1077f735f9f41f401d147d171801db1e9d702ede`.
- Python 3.11: **684 passed, 1 non-failing Starlette/httpx TestClient deprecation warning**.
- Python 3.12: **684 passed, 1 non-failing Starlette/httpx TestClient deprecation warning**.
- Both jobs completed dependency installation, source compilation and the full repository `pytest -q` suite.
- The initial validation exposed a timestamp tie in audit chronology and a test assertion that attempted to read a transition-only field from the creation event. The event query now uses insertion order, a fixed-timestamp regression test is present, and the assertion now excludes the creation event before reading transition details. The corrected exact head passed both Python versions.

## Explicit next dependency

The next increment can add durable owner goals and a deterministic goal-to-work-item planner. It must only assign enabled/capability-compatible agents, pin the product's full source SHA, honor dependencies and agent capacity, and leave ambiguous or unpinned work blocked. The planner must not execute model calls or code until a separate governed worker stage is validated.

**Current claim:** The product/work-item registry and owner API are implemented on this branch. The ecosystem still does not have an autonomous task planner, product-development worker, production deployment or verified revenue.
