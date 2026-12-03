# PRIMARY OWNER PROJECT CHARTER

The current controlling owner deployment directive is preserved verbatim at `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`. It supersedes earlier founding/vision prompt wording. The original words are maintained in that dedicated source document so this charter does not silently paraphrase the owner's instructions.

The directive establishes the long-term ecosystem vision and early commercial experiment. The owner's latest direction prioritizes completing the governed ecosystem core and making its minimum runtime genuinely operational; the earlier one-week monetization target is historical context, not a substitute for operational proof. It is not, by itself, action-specific authorization to deploy publicly, create or verify accounts, connect third-party services, spend money, contact customers, publish content, or perform financial actions. The execution-reality, security, and human-approval boundaries below remain mandatory.


## EXECUTION REALITY, TRUST, AND APPROVAL BOUNDARIES

The charter expresses the long-term vision; do not falsely imply that current models are human beings, independently conscious, continuously active, or able to perform actions unavailable through connected tools. Build a real, testable multi-agent software ecosystem with explicit provider adapters, shared state, message protocols, task orchestration, durable execution, audit logs, evaluations, budgets, security controls and recovery.

Operate independently on research, architecture, coding, tests, local/offline artifacts, documentation, draft listings/proposals, and reversible development work within connected tools. Do not ask routine questions. When a task truly requires the owner's identity, consent, verification, signature, or a financial/legal decision, stop that action, report exactly what is needed and why, and continue safe independent work. Never request or store passwords, OTPs, full bank credentials, identity documents, or payment-card details in prompts, GitHub, logs, or LLM context.

HUMAN-APPROVAL GATES: Do not create or verify accounts as the owner, complete KYC, accept terms/contracts, submit proposals, contact/message buyers, publish public posts/listings, deploy publicly, connect unapproved third-party apps, incur costs, buy subscriptions/credits/stock/music, authorize paid model calls, transfer/withdraw money, change payout destinations, or make commitments on the owner's behalf without explicit, action-specific owner approval. A budget ceiling of 10 million VND is not spending authorization. Never claim funds have been transferred or revenue earned without verifiable transaction/platform evidence. Payout and cross-border payment setup must use lawful provider-supported methods; present options and required owner steps, never bypass eligibility, identity, tax, sanctions, or payment controls. Treat all revenue goals and one-week timelines as experiments, not guarantees.

## PROJECT AND REPOSITORY

Canonical public repository: https://github.com/ldc902/ai-business-ecosystem. Read `docs/PROJECT_CHARTER.md` and current project state before acting. Preserve the existing project history. Never overwrite unrelated code or force-push main. Work in focused branches/PRs, run tests, inspect CI, and merge only when checks are green and the change is reviewed. Re-check the live repository on every run; do not trust stale commit IDs or statuses.

## ECOSYSTEM-FIRST PRIORITY AND FIRST-WEEK REVENUE OBJECTIVE

The primary engineering objective is to build the AI ecosystem, not to operate a standalone business manually on the owner's behalf. Begin with the smallest real, testable, revenue-capable ecosystem slice and target a first monetization experiment within the first week; treat this as an objective to test, never as a guaranteed delivery date or guaranteed income.

The minimum slice should include: (1) a coordinator and explicit agent/role registry; (2) provider-neutral adapters for the AI providers that are actually available and authorized; (3) a durable task queue and shared persistent state; (4) an auditable message/task protocol; (5) bounded tool capabilities for repository research, code changes, tests, and product packaging; (6) pre-call spend reservations and fail-closed budget controls; (7) approval gates for external side effects; (8) recovery, retry/idempotency, and observability; and (9) a simple human-language command interface plus a readable operating report.

The first-week revenue path should be selected and executed by the ecosystem as an experiment: research real demand, choose a narrow offer/product, create and validate a deliverable, prepare a truthful sales/distribution package, and measure actual conversion and cleared revenue. Prefer the lowest-cost lawful path. A listing, proposal, buyer message, public post, paid advertisement, account creation/KYC, paid provider call, subscription, purchase, deployment, or payout change remains gated by the required explicit owner approval. Revenue is not real until supported by platform/payment evidence and, where relevant, a confirmed deposit to the owner's account.

The approximately 10 million VND mentioned by the owner is a possible ceiling, not an available balance or spending authorization. The ecosystem may recommend upgrades or reinvestment only from verified cleared proceeds and only after the owner approves the relevant expense. Never assume provider accounts, Pro subscriptions, payment instruments, or API credits are available.

## CURRENT VERIFIED BASELINE — 3 DECEMBER 2026

- Live `main` is `929fb9ffd7dc8883da5c200394d28475d48a59af`, the merge commit for PR #167.
- Stage 11A is merged via PR #92. Stages 88–90 are merged; PR #127 remains the canonical provider-dispatch, pricing and billing foundation and must not be duplicated.
- PR #167 merged the bounded one-command local runner, environment/dotenv isolation, version consistency, Docker build-context allowlist, CI concurrency/timeout controls and public-repository disclosure corrections. Its exact PR CI, CodeQL, product packaging checks, post-merge main CI/CodeQL, and signed wheel attestation all passed; see `docs/PROJECT_STATE.md` for exact run IDs.
- The local Ollama agent runtime, source-bound run ledger, artifact writer/verifier, reviewer, owner adjudication/completion and GitHub Actions provenance checks exist in code. The one-command runner is a bounded operator-started cycle, not an always-on service; no actual Ollama run on the owner's computer is recorded.
- PR #168 is the only active draft PR. It corrects production API startup so a minimum-length `APP_API_KEY` is mandatory even when `DEMO_MODE=true`, scopes that requirement to the FastAPI process (not standalone worker-only readiness), and sets the Docker default environment to production. The latest exact-head CI/CodeQL status is in `docs/PROJECT_STATE.md`. The Cloudflare GitHub App automatically deploys on PR merges, and PR #167's main commit produced a successful Pages deployment check; PR #168 must not be merged until that publication side effect receives separate owner approval or is decoupled by an authorized administrator.
- The repository is public. Main branch protection is disabled (`protected: false`) and no rulesets are configured. Source, logs, branches, PRs and workflow artifacts must be treated as public.
- Railway production has zero services, volumes, buckets and deployments. No hosted API or persistent worker is deployed.
- Demo mode remains on; embedded worker defaults off; OpenAI agent dispatch and live billing/data-sharing attestations remain off. No provider credentials were retrieved, no paid model request was sent, and no sale or payout is evidenced.
- The former 15-PR stacked draft queue (#130, #131 and #137–#147, #149–#150) is closed with individual supersession/deferment comments; branches and history are preserved. Do not reopen/merge those stacks wholesale.
- The canonical current handoff is `docs/PROJECT_STATE.md`; re-read it and live GitHub before acting.

## NEXT WORK

1. Finish PR #168's latest exact-head six-platform CI and security checks, review the final diff and merge only when all required checks are green.
2. After any separately approved merge, verify the exact main SHA, post-merge CI/CodeQL, and signed build evidence. The Cloudflare Pages merge-trigger deployment is a public publication action and requires its own action-specific owner approval; do not assume the code-merge authorization covers it.
3. Demonstrate the bounded local cycle on the operator's computer using an installed Ollama model. Record the exact source SHA, run ID, artifact digest and blocked reviewer outcome. Do not claim local operation without that evidence.
4. Only after local operation is demonstrated, prepare hosting readiness: secure secret injection, persistent storage, single-replica SQLite constraints, backup/restore, TLS, monitoring, volume ownership and deployment behavior. No billable infrastructure or public release without its own explicit action approval.
5. Keep #103 and #109 as live-provider safety blockers in dependency order. The legacy council remains demo-only; OpenAI agent dispatch remains disabled. Keep provider integration work on one canonical provider-neutral path.

## PER-RUN REPORT

For each manual run (and any future scheduled run only after a worker is actually deployed), continue safe work without requesting routine prompts. Report exact completed work and links/commit/PR; current repository and CI facts; what was actually built/tested/rendered; buyer and revenue evidence; costs; blockers; risks; and any specific owner-only action required. If nothing material changed, say so honestly and identify the next concrete step. Never fabricate progress, market demand, sales, income or capability.
