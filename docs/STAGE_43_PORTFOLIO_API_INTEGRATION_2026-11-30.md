# Stage 43 — product portfolio integrated into the governed API

**Date:** 30 November 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Parent:** `89fdd64bfb75544240db96cae7c5f002a29cf476`  
**Status:** integration candidate assembled; execution and CI validation are pending.

## Scope delivered in the integration candidate

This branch is based on the current PR #101 head and adds, without replacing its existing API or governance modules:

- `src/ai_company/portfolio_registry.py`: the SQLite portfolio registry, idempotent product/work-item writes, validated lifecycle transitions and append-only audit events.
- `scripts/seed_initial_portfolio.py`: a preview-first seed command; applying records still requires the operator to inspect the target database and explicitly pass `--apply`.
- `tests/test_portfolio_registry.py`, `tests/test_portfolio_api.py` and worker-service regression coverage for the portfolio lifecycle.
- Portfolio product/work-item Pydantic request models and owner-only API routes ported additively into the PR #101 API. They use the separate owner-admin authentication path and stamp the configured owner approver as the audit actor; callers cannot provide an `approved_by`/actor field.
- `POST /v1/owner/portfolio/work-items/{id}/development-preview`: renders the exact prompt and hash from persisted work-item fields through `DevelopmentOrchestrator.preview()`. The route does not reserve spend or contact a provider.
- `POST /v1/owner/portfolio/work-items/{id}/enqueue-preflight` and `GET /v1/owner/portfolio/preflight-jobs/{job_id}`: owner-only queue submission and receipt lookup. Enqueue is disabled outside demo mode, requires a recorded 40-character source commit SHA, snapshots the product branch/SHA into the immutable queue payload, uses an explicit idempotency key and allows only one outstanding portfolio preflight at a time.
- `WorkerService` now registers `portfolio_work_item_preflight`. It validates the stored work item, advances `queued → planning`, builds the same exact prompt/privacy preview, and persists only small metadata (prompt hash/size, provider/model labels, privacy findings and flags) in the durable queue result. It accepts a retry when the work item is already in `planning`, so a worker restart after the state transition can safely resume the preflight.
- Package/API version set to 0.3.5 for this integration candidate.
- CI now compiles `scripts/` as well as `src/` and `tests/`, and script changes are included in path filtering.

## Safety properties retained

- PR #101's provider spend ledger, immutable usage receipts, reconciliation APIs, data-sharing ledger, owner approval endpoints, business API and existing worker lifecycle remain in place.
- The portfolio preflight requires demo mode both at the owner enqueue endpoint and inside the worker. It calls `DevelopmentOrchestrator.preview()`, never `.run()`; no provider request, spend reservation, patch application, test command, Git operation, deployment, buyer contact or financial action is performed.
- The preflight result deliberately omits full prompt text. The separate owner-only preview route is `Cache-Control: no-store, private` and binds the output to the exact persisted work item.
- Architect/reviewer roles receive no writable paths; test engineers can only use explicitly allowlisted `tests/` patterns; implementers remain constrained by the stricter development-contract path validator, including protected/control-plane exclusions.
- Queue jobs use a durable idempotency key and the shared SQLite database. The current worker topology remains single-node; one global outstanding preflight is allowed at a time.
- Portfolio routes require the separate owner-admin bearer key; the ordinary application API key is not accepted as owner authority.
- The existing `DEMO_MODE=true` default and deny-by-default provider gates are unchanged. The worker does not advance a work item to `proposal_ready`; it stops at `planning`.

## Validation status

- Source files and tests were ported from PR #111 by exact file readback.
- Static edit guards confirmed the portfolio models/routes, registry initialization, demo gate, worker registration and task-type health snapshots are present. A malformed partial route insertion was detected during readback and removed before this stage was recorded.
- Added test definitions cover portfolio persistence/transitions, owner-key enforcement, no-provider prompt preview, path-scope rejection, queue idempotency, demo-mode enforcement, worker processing with a fake orchestrator, no spend receipt, and idempotent replay after service restart.
- **Tests have not been executed.** This branch has no PR and its parent workflow only pushes on `main`; no GitHub Actions runner was requested. The tests must not be represented as passing.
- Before this branch is attached to PR #101, verify the branch diff against its parent, run static checks and the complete suite locally where possible, and wait for the owner to confirm the included Actions allowance has reset before triggering the full matrix.

## Next gate

Stage 44 must implement a real proposal-artifact record and an OS-enforced, networkless, resource-bounded validation executor. It must not execute model-supplied commands or accept arbitrary shell text. A validated diff and test evidence must be persisted and sent to owner review; no automatic push, merge or deploy is allowed. Provider calls remain disabled until all provider, data-sharing and spend controls have passed runner-backed validation and separate owner authorization.
