# PRIMARY OWNER PROJECT CHARTER

The latest owner-supplied project instruction is preserved at `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`. Although its historical filename contains 2 December, its content was revised and merged on 6 December 2026 through PR #210. Do not edit that directive again unless the owner supplies a new revision.

`docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md` preserves the earlier 2 December owner wording and operational interpretation. It is supplementary and must be read consistently with the later owner instruction. This charter defines the mission and enduring execution, security and authorization boundaries; `docs/PROJECT_STATE.md` is the sole current operational status.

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

## CURRENT VERIFIED BASELINE — 6 DECEMBER 2026

- Verified `main`: `1e614b9339c021c40894f60b0d65096fcbb1da2c`; main CI passed six OS/Python jobs and CodeQL passed all three analyzers. Exact run links are in `docs/PROJECT_STATE.md`.
- PR #210 merged the 6 December owner-instruction revision. It was documentation-only and did not enable providers, deploy infrastructure or add runtime behavior.
- Existing queue, scheduler, agent/task/message ledgers, provider execution controls, credential broker, evidence/review primitives and product packages are already present. Reuse them; do not rebuild completed work.
- PR #208 contains the unmerged Stage 98 source-bound AI-Council bootstrap. It remains Draft on current main, head `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`; exact-head CI [47590937791](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47590937791) passed 6/6 and CodeQL [47590933369](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47590933369) passed 3/3. No role workflows, cryptographically verified inference receipts, authenticated votes or independent human security review exist yet. The live main ruleset `28840062` now reports `dismiss_stale_reviews_on_push=true`; it also requires one approving review, latest-push approval, review-thread resolution and all nine CI/CodeQL contexts. The stale-approval policy mismatch is resolved, but the external human review and Council runtime gaps remain.
- PRs #202 and #203 remain Draft, based on older main, and are deferred selective-recovery candidates. PR #207 was closed as stale with its branch preserved.
- The business-opportunity council remains demo-only; individual-agent OpenAI/DeepSeek/Groq dispatch is default-off. Anthropic and Gemini adapters are not implemented.
- Railway's API service and 500 MB volume are staged-create only in a 25-change production patch; live inventory shows zero deployments, no live service and no always-on worker.
- No live provider call, paid usage, customer sale, payout or revenue is verified. The historical owner-machine inference ended blocked and its authorization is consumed.

## PER-RUN REPORT

For each manual run (and any future scheduled run only after a worker is actually deployed), continue safe work without requesting routine prompts. Report exact completed work and links/commit/PR; current repository and CI facts; what was actually built/tested/rendered; buyer and revenue evidence; costs; blockers; risks; and any specific owner-only action required. If nothing material changed, say so honestly and identify the next concrete step. Never fabricate progress, market demand, sales, income or capability.
