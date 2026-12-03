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

- Live `main` was verified at `04cca9e1a167a18d81080d21df6ec5b347a7f7a2`.
- Stage 11A is merged via PR #92. Stages 88–90 are merged; the canonical provider-dispatch, pricing and billing stack remains PR #127 and is not to be duplicated.
- Recovery integrations #153 (creative-pack fulfillment), #154 (CSV Schema Guard customer kit), #156 (CSV Quality hardening), #158 (short-form unit economics), #160 (selective local runtime integration), and #161–#166 (provider handoff, workflow provenance tests, action compatibility, archive and consolidation work) are merged. Re-check live history before relying on any individual historical check.
- The local Ollama agent runtime, source-bound run ledger, artifact writer/verifier, reviewer, owner adjudication and owner completion/provenance gates exist in the integrated source. That is code integration, not proof of an actual Ollama run or an unattended hosted runtime.
- The current recovery work is in draft PR #167 from `feat/bounded-local-ecosystem-runner-2026-12-03`. It adds a one-command operator-started local cycle and repository-wide corrections. Exact-head CI and review are in progress; do not label it a completed stage or production deployment.
- The repository is public. Main branch protection is disabled (`protected: false`), and the repository rulesets list is empty. Treat source, logs, branches, PRs and workflow artifacts as public.
- Railway's `AI Business Ecosystem` project currently has zero services. No hosted API, persistent volume or always-on worker is deployed.
- Demo mode remains on; embedded worker defaults off; OpenAI agent dispatch and live billing/data-sharing attestations remain off. No provider credentials have been retrieved, no paid model request has been sent, and no sale or payout is evidenced.
- The former 15-PR stacked draft queue (#130, #131 and #137–#147, #149–#150) has been audited and closed with individual supersession/deferment comments; branch refs and commit history are preserved. PR #167 is now the single active draft review. Do not merge old stacked branches wholesale.
- The current live main is newer than the old checkpoint at the beginning of this charter. The canonical checkpoint is `docs/PROJECT_STATE.md`.

## NEXT WORK

1. Complete the repository-wide correction pass: version consistency, public-repository wording, workflow-artifact privacy statements, dependency/runtime documentation, Docker build-context boundaries, CI concurrency, and one authoritative checkpoint.
2. Complete exact-head validation for the local-runner recovery branch and review its complete diff against current `main`; keep only changes that are unique, secure and necessary.
3. Complete exact-head checks and review on the existing draft PR #167. The PR is already the single focused review surface; update its body with current evidence and mark it ready only after checks finish. Follow the owner's standing merge approval for eligible in-scope repository changes, while keeping any separately unapproved production deployment or billable hosting action gated.
4. Perform the actual local Ollama end-to-end test on the operator's machine using one installed model and record the exact commit, run ID, artifact digest and blocked reviewer outcome. Do not claim it ran until an operator result is recorded.
5. Only after local operation is demonstrated, prepare a separate hosting-readiness review covering authentication, secrets, persistence, single-replica SQLite constraints, backups, TLS, monitoring, restore testing and Cloudflare/Railway deployment effects. Public hosting and paid provider dispatch remain separate action-specific approval gates.
6. Integrate additional providers only through one canonical provider-neutral adapter path. The current live governed execution path is not a complete OpenAI/Anthropic/Gemini/DeepSeek/Groq multi-provider implementation; do not imply that all five can currently execute live tasks.

## PER-RUN REPORT

For each manual run (and any future scheduled run only after a worker is actually deployed), continue safe work without requesting routine prompts. Report exact completed work and links/commit/PR; current repository and CI facts; what was actually built/tested/rendered; buyer and revenue evidence; costs; blockers; risks; and any specific owner-only action required. If nothing material changed, say so honestly and identify the next concrete step. Never fabricate progress, market demand, sales, income or capability.
