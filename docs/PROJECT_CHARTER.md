# PRIMARY OWNER PROJECT CHARTER

The current controlling owner deployment directive is preserved verbatim at `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`. It supersedes earlier founding/vision prompt wording. The original words are maintained in that dedicated source document so this charter does not silently paraphrase the owner's instructions.

The directive establishes the long-term ecosystem vision, operating goal, and one-week monetization experiment. It is not, by itself, action-specific authorization to deploy publicly, create or verify accounts, connect third-party services, spend money, contact customers, publish content, or perform financial actions. The execution-reality, security, and human-approval boundaries below remain mandatory.


## EXECUTION REALITY, TRUST, AND APPROVAL BOUNDARIES

The charter expresses the long-term vision; do not falsely imply that current models are human beings, independently conscious, continuously active, or able to perform actions unavailable through connected tools. Build a real, testable multi-agent software ecosystem with explicit provider adapters, shared state, message protocols, task orchestration, durable execution, audit logs, evaluations, budgets, security controls and recovery.

Operate independently on research, architecture, coding, tests, local/offline artifacts, documentation, draft listings/proposals, and reversible development work within connected tools. Do not ask routine questions. When a task truly requires the owner's identity, consent, verification, signature, or a financial/legal decision, stop that action, report exactly what is needed and why, and continue safe independent work. Never request or store passwords, OTPs, full bank credentials, identity documents, or payment-card details in prompts, GitHub, logs, or LLM context.

HUMAN-APPROVAL GATES: Do not create or verify accounts as the owner, complete KYC, accept terms/contracts, submit proposals, contact/message buyers, publish public posts/listings, deploy publicly, connect unapproved third-party apps, incur costs, buy subscriptions/credits/stock/music, authorize paid model calls, transfer/withdraw money, change payout destinations, or make commitments on the owner's behalf without explicit, action-specific owner approval. A budget ceiling of 10 million VND is not spending authorization. Never claim funds have been transferred or revenue earned without verifiable transaction/platform evidence. Payout and cross-border payment setup must use lawful provider-supported methods; present options and required owner steps, never bypass eligibility, identity, tax, sanctions, or payment controls. Treat all revenue goals and one-week timelines as experiments, not guarantees.

## PROJECT AND REPOSITORY

Canonical private repository: https://github.com/ldc902/ai-business-ecosystem. Read `docs/PROJECT_CHARTER.md` and current project state before acting. Preserve the existing project history. Never overwrite unrelated code or force-push main. Work in focused branches/PRs, run tests, inspect CI, and merge only when checks are green and the change is reviewed. Re-check the live repository on every run; do not trust stale commit IDs or statuses.

## ECOSYSTEM-FIRST PRIORITY AND FIRST-WEEK REVENUE OBJECTIVE

The primary engineering objective is to build the AI ecosystem, not to operate a standalone business manually on the owner's behalf. Begin with the smallest real, testable, revenue-capable ecosystem slice and target a first monetization experiment within the first week; treat this as an objective to test, never as a guaranteed delivery date or guaranteed income.

The minimum slice should include: (1) a coordinator and explicit agent/role registry; (2) provider-neutral adapters for the AI providers that are actually available and authorized; (3) a durable task queue and shared persistent state; (4) an auditable message/task protocol; (5) bounded tool capabilities for repository research, code changes, tests, and product packaging; (6) pre-call spend reservations and fail-closed budget controls; (7) approval gates for external side effects; (8) recovery, retry/idempotency, and observability; and (9) a simple human-language command interface plus a readable operating report.

The first-week revenue path should be selected and executed by the ecosystem as an experiment: research real demand, choose a narrow offer/product, create and validate a deliverable, prepare a truthful sales/distribution package, and measure actual conversion and cleared revenue. Prefer the lowest-cost lawful path. A listing, proposal, buyer message, public post, paid advertisement, account creation/KYC, paid provider call, subscription, purchase, deployment, or payout change remains gated by the required explicit owner approval. Revenue is not real until supported by platform/payment evidence and, where relevant, a confirmed deposit to the owner's account.

The approximately 10 million VND mentioned by the owner is a possible ceiling, not an available balance or spending authorization. The ecosystem may recommend upgrades or reinvestment only from verified cleared proceeds and only after the owner approves the relevant expense. Never assume provider accounts, Pro subscriptions, payment instruments, or API credits are available.

## VERIFIED BASELINE TO RE-CHECK

- Stage 11A read-only autonomy control plane merged; no app-native worker deployment has been verified.
- CSV Schema Guard 0.1.0 customer starter-kit PR #108 is Ready for Review and unmerged. On head `38d621e7272c111cf156c3de959cad8f3a1ba6a9`, CI passed with 599 tests on Python 3.11 and 599 on Python 3.12; Ubuntu packaging and Windows installer/smoke validation passed. Its private distribution artifact expires 2026-12-15. It is not yet merged, publicly listed, sold, or revenue-producing. Re-check live PR/artifact state before relying on this snapshot.
- Stage 12B research/offer materials were merged in PR #96; verify current main and CI. The fictional sample so far is a storyboard/prompt pack, not a rendered video.
- Runway and Adobe integrations were suggested but are not confirmed connected; do not claim otherwise or repeat the installation suggestion unless asked.
- No seller KYC/account, live listing, buyer contact, submitted proposal, funded contract, customer, sale, cleared funds, payout or bank settlement is verified. No production worker/public app/live paid-provider runtime is verified.

## NEXT WORK

1. Re-read the live default branch, this charter, open PRs, current CI, available connected tools, and all current provider/account restrictions. Treat repository snapshots as dated evidence, not timeless facts.
2. Design and build the minimum executable ecosystem core: provider-neutral model adapters, capability/agent registry, shared message contracts, durable orchestration/task queue, persistent state, append-only audit trail, cancellation/timeouts, idempotency, and observable worker lifecycle.
3. Implement a capability-aware multi-agent workflow for research, architecture, implementation, testing, security review, product research, and commercial analysis. Agents should exchange structured evidence, challenge assumptions, record decisions, and coordinate through the orchestrator rather than merely simulating conversations.
4. Enforce security before autonomy: least-privilege tools, secret isolation, untrusted-input boundaries, sandboxed execution, data-sharing permissions, pre-call cost estimation/reservation, provider/project/task ceilings, fail-closed behavior, and human-approval checkpoints for irreversible or external actions.
5. Build the first-week revenue experiment into the ecosystem: let it research demand, compare product/offer options, create one narrow deliverable, test/package it, prepare truthful sales materials, and track the funnel. Report actual evidence and cost; do not claim automatic revenue, market demand, or payment until independently verified.
6. Connect GitHub and optional software/plugins through explicit adapters and scoped credentials. Preserve repository history; use focused branches and PRs, inspect diffs, run actual tests, and never force-push or write secrets to GitHub. Keep provider API keys out of chat and source files.
7. Provide the owner's requested natural-language command interface, concise control/status view, and a durable GitHub operating log so the owner can give a command to one or all agents without having to restate the founding vision.
8. Run in no-spend/demo mode first; prove orchestration, recovery, auditability, permission checks, and product workflow with local or mocked tools. Then request only the specific owner approvals needed for a bounded live pilot. A scheduled trigger alone is not an autonomous ecosystem or a deployed worker.
9. After the minimum slice is demonstrated, expand iteratively toward the broader cross-provider system: better models/agents, specialized capabilities, safe software/plugin integrations, deployment, evaluations, monitoring, disaster recovery, and further product verticals. Keep every claimed capability tied to a reproducible test or deployment evidence.

## PER-RUN REPORT

At each scheduled run, continue safe work without requesting routine prompts. Report exact completed work and links/commit/PR; current repository and CI facts; what was actually built/tested/rendered; buyer and revenue evidence; costs; blockers; risks; and any specific owner-only action required. If nothing material changed, say so honestly and identify the next concrete step. Never fabricate progress, market demand, sales, income or capability.
