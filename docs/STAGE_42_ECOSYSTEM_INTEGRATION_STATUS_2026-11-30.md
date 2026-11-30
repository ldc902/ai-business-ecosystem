# Stage 42 — Ecosystem integration audit and operating sequence

**Date:** 30 November 2026 (Asia/Ho_Chi_Minh)  
**Status:** architecture audit recorded; source integration and local runtime validation remain pending. This stage does not claim that the ecosystem is live or autonomous.

## 1. Executive finding

The repository has most of the *building blocks*, but they are split across two unmerged feature branches. They must be integrated and tested as one application before the ecosystem can take ownership of its product backlog.

- [PR #101 — governed multi-agent foundation](https://github.com/ldc902/ai-business-ecosystem/pull/101) contains the multi-provider routes, development task contracts/DAG, proposal-only development orchestrator, durable provider spend ledger, privacy/data-sharing gates, approvals, usage receipts and owner reconciliation endpoints.
- [PR #111 — persistent product portfolio registry](https://github.com/ldc902/ai-business-ecosystem/pull/111) contains the SQLite product/work-item registry, append-only portfolio events, owner-only portfolio APIs, bootstrap seed script and the product deliverables.
- These are separate branches. PR #101 is based on `de985523603b54c7a47bea64ee977550558ed422`; current `main` is `b89d7702d79a8d066581e72b67483c7e21ea3fb1`. PR #111 is based on current `main`. They have not yet been merged into one tested application.

## 2. What exists in source, and what is not yet proven

| Capability | Current evidence | Remaining gate |
|---|---|---|
| Multi-provider council | OpenAI Responses and OpenAI-compatible DeepSeek/Groq routes exist in PR #101 | Exact model/provider configuration, account-side rate/limits and contract tests |
| Development agents | Architect, implementer, test-engineer and reviewer task roles; validated DAG and structured patch proposals | This remains a proposal engine; no safe patch-application/test-execution lifecycle is wired |
| Durable queue and worker | SQLite queue, allowlisted handlers, leases, scheduler and health reporting on PR #101 | The worker has no product-development work-item handler; runtime is not deployed or restart-verified |
| Spend and data-sharing controls | Default-deny gates, rate cards, reservations, privacy checks, exact-payload grants, immutable usage receipts and owner reconciliation logic/tests in PR #101 | No runner-backed tests on the current branch and no live account-side receipt reconciliation evidence; keep live calls disabled |
| Portfolio registry | SQLite product/work-item records, idempotency, validated state transitions and audit events in PR #111 | Not yet integrated with PR #101 API/worker |
| Owner control plane | Separate owner-admin bearer control and approval primitives in PR #101; portfolio routes in PR #111 | One integrated API and console must be exercised with authentication and negative tests |
| Isolated code validation | Contracts constrain proposal paths and content | No OS-enforced disposable execution sandbox or safe validation runner is integrated |
| Hosted runtime | Railway project exists | Production environment has zero services, volumes, buckets, deployments or pending changes |

Important distinction: durable usage-receipt recovery is **implemented in PR #101 source and tests**. It is not accurate to call the data model absent. The unresolved question is test execution and operational reconciliation, not basic receipt implementation.

## 3. Non-negotiable operating defaults

1. Keep `DEMO_MODE=true`; do not configure provider credentials for unattended work.
2. Spend and data-sharing remain deny-by-default. No paid provider request, credit purchase, subscription, advertising or marketplace spend is authorized by this engineering plan.
3. Keep one SQLite writer topology until a supported multi-instance database is deliberately designed and tested. Use one API instance and one worker against the same persistent database.
4. Models may produce structured proposals only. They do not supply shell commands, arbitrary executable steps, branch names, credentials, network destinations or approval decisions.
5. A proposal must be bound to the source commit, declared path allowlist, payload hash, acceptance criteria and bounded output size.
6. Validation must run in an OS-enforced disposable environment with no network, no provider secrets, bounded CPU/memory/process/time, read-only source inputs and a fixed command allowlist. A plain temporary directory is not an adequate security sandbox.
7. A human must review the diff and validation evidence before GitHub push, merge, deployment, publication, customer communication or financial action.

## 4. Required integration sequence

### Stage 43 — merge the architecture without replacing either side

- Bring current `main` ancestry into the PR #101 development line without rewriting history.
- Port `portfolio_registry.py`, its schema/tests and the idempotent portfolio seed script from PR #111 into the PR #101 codebase.
- Port the owner-only portfolio models/routes into the PR #101 API **additively**. Do not replace the larger PR #101 API with PR #111's smaller API; the latter does not contain PR #101's provider-spend and data-sharing control plane.
- Add the product registry to the same configured database used by the API and worker.
- Verify imports, package discovery, API schema and SQLite migration behaviour.

### Stage 44 — connect the product work queue to a safe development lifecycle

- Add a durable product-development handler that claims only explicitly queued work items and is idempotent across retries/restarts.
- Persist proposal metadata and outputs, including source SHA, exact task/prompt hash, role/provider/model, proposed file hashes, path allowlist, acceptance criteria and failure codes.
- Apply proposals only inside a disposable workspace after strict path/symlink/binary/size checks.
- Run only fixed, repository-maintained validation commands through the OS-enforced sandbox. Never execute model-generated shell text.
- Record pass/fail evidence and move the work item into owner review; never push or merge automatically.

### Stage 45 — prove the no-cost local operating loop

- Start the API in demo mode with a fresh isolated SQLite database and no provider credentials.
- Start exactly one worker against the same database.
- Verify health/readiness, owner authentication, product/work-item creation, idempotent enqueue, restart recovery, audit history and pause/resume behaviour.
- Run a fully synthetic task through queue → proposal fixture → offline sandbox validation → owner review.
- Prove unauthorized requests and malformed/out-of-scope proposals are rejected.
- Seed the portfolio only after inspecting the existing local database. The seed script defaults to preview; do not apply it over an existing registry whose state has not been inspected.

### Stage 46 — runner-backed release gate

- After the owner verifies the GitHub Free Actions allowance has reset, run the full Python 3.11/3.12 matrix against the exact integrated head.
- Require compileall, complete pytest suite, lint, package build/install smoke test and Windows/macOS/Linux-specific validation where claimed.
- No test is considered passed merely because a workflow was created or a job failed before runner allocation.
- Keep all pull requests Draft until the integrated branch is green and independently reviewed.

## 5. Product work after the ecosystem gate

Once the ecosystem can take a queued task through a validated, auditable owner-review handoff, develop the portfolio in this order:

1. **CSV Schema Guard** — first commercial lane; local-first, no AI provider required; finish buyer handoff and Windows runner verification before claiming cross-platform scheduling.
2. **CSV Quality Starter** — merge and validate its hardening candidate, then define a bounded, privacy-preserving pilot scope.
3. **Finance Ops / Bank & Ledger tools** — continue only against a buyer-validated, non-sensitive workflow; current evidence is synthetic.
4. **Creative Pack Workbench** — validate cross-platform rendering and visual quality; describe it as deterministic creative tooling, not AI-generated video.
5. **AI Short-Form Ad Studio** — only after generation provider, rights, data consent, per-job spend and human quality gates exist. Current rendering/planning utilities are not a commercial AI-video generator.

SaaS hosting, public listings, marketplace accounts, customer data ingestion, payment/payout setup, contracts and production deployment remain separate owner-authorized actions.

## 6. CI and deployment constraints at this stage

- Do not trigger additional source/test CI runs while the account's Actions usage is blocked. Verify the included allowance in GitHub Billing first after the next billing-cycle reset.
- PR #111 currently uses push-scoped, path-filtered CI; docs-only updates do not match its source/test path list. PR #101 still has pull-request path filtering over a source-bearing PR, so even docs commits on that PR may trigger a workflow.
- Railway's `AI Business Ecosystem` project is currently empty in production. No service or persistent volume was created in this stage. Deployment remains a separately approved cost/security decision.

## 7. Completion definition

The ecosystem is not considered operational until all of these are evidenced on one integrated commit:

- one API and one persistent worker start successfully in demo mode;
- portfolio and operational ledgers share the same durable database;
- synthetic product work passes through the complete offline validation and owner-review lifecycle;
- the worker survives restart without duplicate execution or lost audit evidence;
- provider spend and data-sharing default-deny controls are tested;
- the complete CI matrix passes on the exact head;
- the owner console and pause control are verified;
- deployment is performed only after an explicit infrastructure approval.

Until then, status remains **integration in progress — not yet live, not yet autonomous, and no revenue claimed**.
