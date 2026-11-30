# Stage 18 — Persistent product portfolio registry

**Status:** implementation candidate on `feat/persistent-product-portfolio-registry`; not yet merged or validated by hosted CI. This stage establishes the product/backlog system of record. It does **not** complete autonomous product-development handover.

## What this stage adds

- A SQLite `PortfolioRegistry` sharing the application's configured `DATABASE_PATH`.
- Product records with repository URL, source branch, pull-request number, base/head commit SHAs, lifecycle status, supported platforms, release blockers, and timestamps.
- Work-item records with product association, objective, acceptance criteria, repository path allowlist, dependencies, priority, idempotency key, status, and timestamps.
- Append-only product/work-item events, including actor, timestamp, status transition, and reason.
- Atomic SQLite transactions, WAL mode, foreign-key enforcement, unique identities/idempotency keys, bounded JSON payloads, and explicit state-transition validation.
- Owner-admin-only API endpoints. The ordinary application bearer key cannot call these routes.

## Owner API

All routes below require the separate `OWNER_ADMIN_API_KEY` and the existing owner-admin transport rule (HTTPS or loopback outside production):

| Method | Route | Purpose |
|---|---|---|
| GET | `/v1/owner/portfolio/products` | List registered products |
| GET | `/v1/owner/portfolio/products/{product_id}` | Read one product |
| POST | `/v1/owner/portfolio/products` | Register a product (idempotent only for identical data) |
| POST | `/v1/owner/portfolio/products/{product_id}/transition` | Move product through the allowed lifecycle |
| GET | `/v1/owner/portfolio/work-items` | List/filter backlog items |
| GET | `/v1/owner/portfolio/work-items/{work_item_id}` | Read one work item |
| POST | `/v1/owner/portfolio/work-items` | Create an idempotent backlog item |
| POST | `/v1/owner/portfolio/work-items/{work_item_id}/transition` | Advance an item through its guarded state machine |
| GET | `/v1/owner/portfolio/events/{entity_type}/{entity_id}` | Read append-only audit history |

Work-item states are:

`backlog → queued → planning → proposal_ready → validation_running → validation_passed → owner_review → accepted → done`

Failure, blocked, rejected, and cancelled paths are explicit; illegal transitions fail closed. This registry never executes the work item.

## Initial portfolio seed

Preview the seven-product/four-task seed:

```bash
python scripts/seed_initial_portfolio.py
```

After reviewing the product references and database path, seed the local database:

```bash
python scripts/seed_initial_portfolio.py --apply
```

The script is idempotent for identical records and deliberately refuses to overwrite a record when a branch SHA, description, or blocker has changed. Review current GitHub branch and PR heads before changing the seed snapshot. The Stage 30 priority pivot also changes work-item criteria under the same seed idempotency keys; an existing local database seeded from an earlier snapshot will fail closed with an idempotency conflict rather than silently update or duplicate that item. Do not rerun `--apply` against an existing seeded database until its prior work items are reviewed and manually reconciled. This branch's updated seed script is preview-only unless the owner explicitly runs `--apply`; the script has not been applied by this work. It writes only the local SQLite database; it does not contact GitHub, call a model, start a worker, publish anything, or spend money. Keep the database and its backups private.

The initial product portfolio registers seven existing assets: AI-assisted short-form ads, CSV Schema Guard, CSV Quality Starter, Finance Ops Exception Auditor, Bank & Ledger Reconciliation Workbench, Creative Pack Workbench, and the Governed Multi-Agent Development Council.

The current commercial priority is governed by Stage 30 — First-revenue focus reset. The initial seed work items now rank:
- **Priority 100 — CSV Schema Guard local setup:** primary first-week revenue experiment. Existing CLI, baseline/compare workflow and local scheduled runners support a bounded one-export/one-baseline/one-machine pilot. The listing remains a draft, and no buyer demand or revenue is validated.
- **Priority 95 — Multi-agent product-development handover:** continue the safe proposal/validation/review lifecycle; PR #111, hosted CI and provider spend/receipt issues remain blockers.
- **Priority 85 — AI-assisted short-form product-ad pilot:** retain as a secondary offer. Current local tools do not generate video or produce the longer, audio-rich/editable deliverables requested by many live buyer leads; no client portfolio or paid pilot is recorded.
- **Priority 70 — Creative Pack Workbench:** reusable generative-media workflow/tooling is a later opportunity, only after demand and production costs are demonstrated. PR #98 remains a deterministic creative-workbench candidate, not a verified AI-video generator.

Bank & Ledger and Finance Ops are registered as portfolio assets, but further development and real financial-data pilots remain paused until a qualified buyer validates a specific scope and privacy controls are satisfied.

## Hard boundaries

- The product registry is metadata and workflow state, not an execution sandbox.
- `path_allowlist` is a declaration for future validation. It does not authorize filesystem writes today.
- No model-provider call is made by this stage. Provider live mode remains subject to the existing fail-closed controls and separate spend/privacy blockers.
- No GitHub branch creation, source write, commit, PR merge, deployment, marketplace listing, account creation, buyer message, transaction, or money movement is exposed.
- The application still requires an explicitly started local/deployed API and, separately, its opt-in single-instance worker. This code does not deploy or start either process.
- Revenue is not guaranteed. The first-sale offer and seller onboarding still require owner actions.

## Handover remains blocked

The ecosystem may not be called the product-development owner until all bootstrap acceptance criteria are demonstrated, including:
1. Registry and work-item state survive API restart with a persistent database.
2. A synthetic task can move through agent proposal, disposable offline validation, and owner review.
3. The validator has real OS-enforced filesystem/network/resource isolation and executes only predeclared test commands—not model-supplied commands.
4. Provider spend and usage reconciliation blockers (#103 and #109) are closed, and current-head Python 3.11/3.12 tests pass.
5. Any repository write is limited to a reviewed patch on an isolated branch; owner review and branch protection still govern merge/release.
6. The human-only boundary for accounts, KYC, listings, buyer messages, contracts, paid services, payout setup, and financial transactions remains enforced.

Until these checks pass, the registry is the first portfolio-management slice, not an autonomous software company.
