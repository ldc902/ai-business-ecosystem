# Stage 43 — product portfolio integrated into the governed API

**Date:** 30 November 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Parent:** `89fdd64bfb75544240db96cae7c5f002a29cf476`  
**Status:** integration candidate assembled; execution and CI validation are pending.

## Scope delivered in this integration commit

This branch is based on the current PR #101 head and adds, without replacing its existing API or governance modules:

- `src/ai_company/portfolio_registry.py`: the SQLite portfolio registry, idempotent product/work-item writes, validated lifecycle transitions and append-only audit events.
- `scripts/seed_initial_portfolio.py`: a preview-first seed command; applying records still requires the operator to inspect the target database and explicitly pass `--apply`.
- `tests/test_portfolio_registry.py` and `tests/test_portfolio_api.py`: the registry persistence/transition tests and owner-control-plane route tests from the PR #111 candidate.
- Portfolio product/work-item Pydantic request models and owner-only API routes ported additively into the PR #101 API. They use the separate owner-admin authentication path and stamp the configured owner approver as the audit actor; callers cannot provide an `approved_by`/actor field.
- Package/API version set to 0.3.5 for this integration candidate.
- CI now compiles `scripts/` as well as `src/` and `tests/`, and script changes are included in path filtering.

## Safety properties retained

- PR #101's provider spend ledger, immutable usage receipts, reconciliation APIs, data-sharing ledger, owner approval endpoints, business API and existing worker lifecycle remain in place.
- The portfolio registry is state/audit storage only. It does not run model calls, write source files, launch a shell, contact buyers, publish, push Git refs or deploy.
- Portfolio routes require the separate owner-admin bearer key; the ordinary application API key is not accepted as owner authority.
- The existing `DEMO_MODE=true` default and deny-by-default provider gates are unchanged.
- The worker is not yet wired to consume portfolio work items. The development orchestrator remains proposal-only. No patch application or test execution is claimed by this stage.

## Validation status

- Source files and tests were ported from PR #111 by exact file readback.
- API integration was assembled by inserting the registry import/initialization, the portfolio request models and the owner-only route set into the PR #101 API; the rest of that API was preserved.
- Static edit guards verified that each insertion anchor was present exactly as expected and that no duplicate portfolio API import/routes were already present.
- **Tests have not been executed.** This branch has no PR and no source push workflow for non-main branches, so no GitHub Actions runner was requested. Do not describe test definitions as passing tests.
- Before this branch is attached to PR #101, verify the branch diff against its parent, run local checks if available, and wait for the owner to confirm the included Actions allowance has reset before triggering the full CI matrix.

## Next gate

Stage 44 must add a durable portfolio-work-item handler and an OS-enforced, networkless, bounded validation executor. It must not execute model-supplied commands. The work item must remain in owner review until a human accepts the validated diff and evidence.
