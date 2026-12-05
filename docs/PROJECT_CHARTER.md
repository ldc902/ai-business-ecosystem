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

## CURRENT VERIFIED BASELINE — 5 DECEMBER 2026

- Live `main` is `72729c87854bd7dc46f0cf41c712d9bb9ed18851`. Current exact-head CI passed six OS/Python jobs, CodeQL passed all three analyzers, and signed wheel build/attestation passed; exact run links are in `docs/PROJECT_STATE.md`.
- Stage 11A and the provider dispatch, pricing and billing foundations (including OpenAI, DeepSeek and Groq individual-agent adapters) are integrated. Do not recreate these paths.
- Stage 94's bounded local goal-to-queue-to-runtime/reviewer handoff is merged, with additional safeguards selectively recovered through PR #200. Stage 95 failure closure was selectively recovered and merged through PR #201. The historical owner-machine inference ended blocked; it was not accepted and its one-run authorization is consumed.
- Stage 109B.4/B trust-bundle parsing and caller-pinned signature verification were selectively recovered through PR #199; this is signature-level verification only, not an authenticated owner trust root or anti-rollback system.
- Stage 98's source-bound council protocol was merged through PR #205 as documentation only. Issue #204 remains the implementation blocker.
- The business-opportunity council still uses a demo-only legacy gateway. The separate GitHub source-review council is not operational. Issue #204 is the critical bootstrap dependency; do not treat CI or static inspection as an AI-council decision.
- PRs #202 and #203 remain Draft without genuine council decisions; documentation-only PR #206 is Draft pending exact-head CI/CodeQL. PR #186 and the stale #189–#198 stack were closed with individual recovery notes; branches and commits are preserved.
- The repository is public. Main branch protection is disabled and no rulesets were found in the last verified audit. Source, history, branches, workflow logs and artifacts must be treated as public.
- Railway has one API service and one 500 MB volume staged in an unapplied 25-change patch. No deployment, public domain or always-on worker is verified.
- `DEMO_MODE=true`, OpenAI/DeepSeek/Groq dispatch switches false, and live billing/data-sharing attestations false remain the defaults. No paid provider call, customer sale or payout is verified.

## NEXT WORK

1. Resolve Issue #204 with a genuine, independently authenticated initial source-review path that binds decisions to exact source and evidence. Until then, make no source-code changes requiring council approval.
2. After that gate exists, compare the preserved recovery branches with live `main`; selectively recover only demonstrably missing increments, in dependency order, with fresh exact-head tests and security evidence.
3. Keep deployment, provider execution, publishing, buyer contact, account/KYC, purchases and financial actions behind their separate action-specific approvals.
4. Keep the first commercial experiment as a hypothesis until the ecosystem can safely own the workflow and real demand/payment evidence exists.

## PER-RUN REPORT

For each manual run (and any future scheduled run only after a worker is actually deployed), continue safe work without requesting routine prompts. Report exact completed work and links/commit/PR; current repository and CI facts; what was actually built/tested/rendered; buyer and revenue evidence; costs; blockers; risks; and any specific owner-only action required. If nothing material changed, say so honestly and identify the next concrete step. Never fabricate progress, market demand, sales, income or capability.
