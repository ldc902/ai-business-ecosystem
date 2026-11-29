# Owner vision — implementation plan

**Source of intent:** `docs/OWNER_VISION_SOURCE_2026-11-29.md` (latest authoritative statement; verbatim)  
**Historical source:** `docs/OWNER_VISION_SOURCE_2026-11-28.md`  
**Related historical charter:** `docs/PROJECT_CHARTER.md`  
**Planning rule:** satisfy the short-term revenue objective with the smallest reliable product/service first; expand the ecosystem only after delivery and customer evidence. This plan translates the owner's vision into testable engineering and business work. It does not claim that unbuilt capabilities already exist.

## 1. Product objective

Build a real, governed, multi-provider, multi-agent business operating system that can research opportunities, plan work, build and evaluate products, operate approved business workflows, and pursue lawful domestic and international revenue. Product lines should be modular so that a useful product can be sold before the full ecosystem is complete.

The competitive aspiration is global superiority. It is a direction, not a verifiable current claim. Progress must be demonstrated against named alternatives, measurable evaluations, reliability, security, user outcomes, cost, and customer retention.

## 2. Reality model: software agents, not synthetic people

The owner's human-like analogy is implemented as software agents with distinct roles, persistent project context, bounded memory, tool permissions, and an auditable communication protocol. Models are not conscious people, do not literally live, and do not remain active between invocations unless an explicitly deployed runtime is operating.

Agents should exchange structured messages and artifacts through the orchestrator, task queue, event log, and shared state. Avoid uncontrolled infinite agent-to-agent chat. Use bounded rounds, deadlines, token/cost ceilings, cancellation, conflict resolution, evidence citations, and a red-team review before consequential decisions.

## 3. Operating model and specialist roles

Implement the following roles behind a common provider and tool interface:

1. **Executive/orchestrator:** prioritizes the portfolio, decomposes goals, assigns work, resolves conflicts, and records decisions.
2. **Market research:** evaluates customer pain, market size proxies, competitor pricing/features, platform terms, and evidence quality.
3. **Business strategy:** selects segments, value propositions, pricing experiments, unit economics, and go/no-go criteria.
4. **Product manager/designer:** turns validated problems into product specs, workflows, onboarding, and acceptance tests.
5. **Engineering:** builds reusable software, integrations, automation, and deployable products.
6. **Quality/red team/security:** tests outputs, attacks assumptions, checks licenses/privacy/security, and blocks unsafe releases.
7. **Marketing/content:** produces approved creative assets, content calendars, distribution plans, and analytics.
8. **Sales/customer operations:** drafts offers, qualifies inbound leads, maintains a CRM, tracks orders, and prepares customer support.
9. **Finance/commerce operations:** maintains cost and revenue ledgers, invoices, settlement reconciliation, payout evidence, and forecasts.
10. **Research/evaluation:** benchmarks model/provider performance, runs repeatable evaluations, and recommends model routing.

All roles should be replaceable, evaluated, and allowed to disagree. An executive decision must retain supporting evidence and dissent; consensus is not proof of correctness.

## 4. Multi-provider intelligence and interconnection

Build provider adapters for OpenAI, Groq, DeepSeek, and other justified providers using documented APIs and explicit model identifiers. Provider selection must be task-based and evaluated for quality, latency, reliability, privacy, context window, licensing, and total cost—not brand reputation alone.

Required capabilities:
- A shared model-independent message/task schema.
- Provider/model registry with capability and availability metadata.
- Role-based routing and explicit fallback rules.
- Structured outputs with schema validation.
- Tool-call allowlists and typed arguments.
- Timeouts, bounded retries, rate limits, cancellation, and circuit breakers.
- Prompt/model/version tracking and reproducible evaluations.
- Per-call usage and estimated/actual cost records, with hard application-side limits.
- Data classification and per-provider consent/eligibility rules.
- Regression evaluations before model/provider routing changes.

API concurrency limits and token ceilings are not monetary budget controls. Before live provider use, add a central cost reservation/ledger that calculates or conservatively estimates actual spend in provider currency, enforces per-call/day/month caps, prevents race-condition overspend across API and workers, and halts on unknown prices or missing limits. Demo mode must remain provably no-network/no-billing.

## 5. Shared memory, communication, planning, and execution

The ecosystem should have:
- Persistent project, product, customer-consented, and decision memory with provenance and retention controls.
- Append-only action and decision audit records.
- Typed agent messages with sender, recipient, task ID, status, dependencies, evidence, artifact references, and expiry.
- A durable task graph with idempotency, leases/fencing, retries, deadlines, and dead-letter handling.
- A scheduler/worker runtime with health checks and recovery.
- Explicit separation of proposed, approved, executing, completed, failed, and verified actions.
- Human-readable explanations of decisions, costs, and unresolved disagreements.
- Exportable backups, restore drills, data deletion/retention workflows, and disaster recovery.

The runtime must clearly distinguish source code, a local process, a running worker, a deployed service, and an independently verified business operation. No component may claim to be continuously operating unless health and heartbeat evidence verifies it.

## 6. Business and commerce operating system

Build reusable internal software for:
- Opportunity discovery and competitor/product research.
- Product portfolio, feature gap, version, and release management.
- Lead capture and CRM with consent and source tracking.
- Offer configuration, pricing experiments, proposals, and contracts.
- Order intake, brief validation, rights/asset checks, and fulfilment workflows.
- Customer support, revisions, acceptance, refunds, and dispute evidence.
- Invoicing, expenses, provider cost allocation, margin, and tax-ready exports.
- Payment-provider reconciliation and lawful payout tracking.
- Sales funnels, campaign analytics, retention, and product feedback.
- Marketplace listing drafts, channel policies, and performance measurement.

Initially these are internal tools and draft workflows. Public listings, customer contact, contract acceptance, ad spend, purchases, and financial transactions remain gated until the owner explicitly authorizes the specific action.

## 7. Revenue-first sequence

### Phase 0 — Establish one trustworthy source of truth

- Preserve the owner's verbatim vision in this repository.
- Keep the implementation plan and roadmap linked to that source.
- Reconcile project documentation with the actual main/PR state.
- Publish a status report that separates implemented, merged, tested, deployed, commercially offered, and revenue-verified capabilities.
- Keep one prioritized first-revenue experiment; do not proliferate candidate packages without integrating them.

**Acceptance:** the source prompt is present verbatim; documentation links resolve; every capability statement is backed by repository or runtime evidence.

### Phase 1 — First-week revenue experiment (current priority, 29 November 2026)

**Primary offer: CSV Schema Guard local setup service.** The released CLI on main is the first-sale product because its core workflow is already implemented and can run locally without customer-data uploads or paid model calls. The offer is a bounded setup for one recurring CSV export:

- One buyer-approved known-good schema baseline.
- One local machine and one daily or weekly scheduled comparison.
- Private, uniquely named, non-overwriting JSON drift reports.
- One synthetic test demonstrating unchanged (exit 0), drift detected (exit 1), and invalid/error (exit 2) outcomes.
- One short setup/handoff guide.

The current pilot-price hypothesis is **US$39**, unvalidated and subject to owner review of the platform's actual fees, tax treatment, and payout screen. This is a setup/monitoring service, not generic CSV cleaning. It does not repair data, interpret business semantics, fetch exports from remote systems, send alerts, provide a hosted dashboard, or certify data quality.

**Release state on 29 November 2026:**
- The CLI and POSIX runner are already on main; the POSIX scheduled-runner workflow has local functional evidence.
- [PR #108](https://github.com/ldc902/ai-business-ecosystem/pull/108) packages a buyer-oriented customer kit but remains open/draft; its newly added GitHub packaging workflow has not completed because Actions cannot allocate a runner.
- [PR #107](https://github.com/ldc902/ai-business-ecosystem/pull/107) refines the first-sale copy and remains open/draft.
- [PR #105](https://github.com/ldc902/ai-business-ecosystem/pull/105) adds an explicit Windows virtual-environment CLI path, but its Windows-only test has not run. Do not promise automated Windows Task Scheduler setup until a Windows runner verifies it.
- The earlier CSV Quality Starter / US$15 validation-only pilot remains a separate portfolio fallback. It is not the active primary offer; do not mix its limits, deliverables, or price into the Schema Guard offer.

**Seven-day commercial target (29 November–6 December 2026; not a guarantee):**
1. Reproduce the released Schema Guard path from a clean offline environment; verify the synthetic sample, baseline, exit codes, and report non-overwrite behavior.
2. Finish the customer handoff pack and keep all buyer-facing claims within the verified platform/runner support.
3. Owner verifies true-identity seller onboarding, KYC/tax requirements, marketplace eligibility, and a VND Direct-to-Local-Bank payout route through secure account settings.
4. Owner reviews and publishes the listing. The system may prepare drafts and public opportunity research but must not publish, message, or submit proposals.
5. Owner personally approves/submits any proposal or buyer communication. Do not buy Connects, boosts, subscriptions, ads, or provider credits without action-specific spend approval; acquisition spend defaults to US$0.
6. Begin work only after an in-scope funded milestone and approved acceptance criteria. Keep real buyer data local and exclude sensitive/confidential records from the initial pilot.
7. Record listing, lead, buyer interest, submitted proposal, funded order, delivery, acceptance, platform-cleared funds, withdrawal, and actual VND bank credit as separate states. A one-week sale is a stretch objective; a bank credit may occur later than the experiment window.

**Secondary lane: Creative Pack Workbench (PR #98).** Continue to preserve and review it, but do not treat it as released or sell it until current-head tests, cross-platform packaging, and manual visual QC are verified. Its current design is deterministic creative planning and still-image motion graphics; it is not a text-to-video generator and must not be marketed as AI-generated footage.

**Dropmax (dropmax.io): defer.** Its subscription, order fees, Stripe Connect payout path, seller eligibility, refunds, and Vietnam payout capability require written confirmation. No account, store, payment method, subscription, or product purchase is authorized. Keep the existing due-diligence record as research, not a go decision.

**Provider federation:** continue safe, reviewable engineering in PR #101, including provider-neutral cost reservations and exact-payload sharing controls. Keep live model calls default-deny until the spend guard is integrated and verified across API and worker paths, exact model price cards and all budgets are present, provider-side hard caps are independently confirmed, and tests pass. Do not spend paid API credits or send customer data to models during the first-sale sprint.

**Human-only actions:** seller account creation/verification, KYC and tax declarations, acceptance of marketplace/platform terms, payout setup, publication, buyer contact, proposals, contracts, purchases, paid API calls, subscriptions, deployment, and all money movement. The proposed VND 1–2 million (or previous VND 10 million ceiling) is not spending authorization. Never request credentials, OTPs, full bank details, payment-card information, or identity documents in chat or GitHub.

**Commercial evidence gate:** stop feature expansion in the absence of qualified demand. Record objections and the buyer's recurring operational pain; revise the offer only when independent buyer evidence or funded-pilot results justify it. No sale, revenue, cleared funds, or bank credit is currently verified.
### Phase 2 — Actual generative media capability

Only after the first service workflow and provider-cost controls are reliable:
- Compare current generative video/image products and commercial terms using current primary sources.
- Select providers based on output quality, controllability, rights, confidentiality, geography, pricing, and usage limits.
- Add provider adapters for text-to-image, image-to-video, video generation, and optional audio/voice only as distinct permissioned capabilities.
- Use synthetic/non-sensitive test assets before buyer assets.
- Add provider-specific spend reservations and owner-authorized caps before any paid call.
- Track provenance, disclosures, watermarking/content credentials where available, input/output rights, deletion, and model terms.
- Evaluate subject consistency, product fidelity, text rendering, temporal stability, aspect ratios, and revision cost.
- Provide a human approval checkpoint before a generated asset is used for a customer or published.

### Phase 3 — Multi-product and multi-channel commerce

- Productize repeatable workflows only after recurring user demand.
- Maintain a portfolio with competitor comparisons and evidence-based feature gap prioritization.
- Add marketplace channel adapters and listing packages, initially as drafts.
- Add order, CRM, fulfilment, support, finance, reconciliation, tax-export, and payout modules.
- Measure per-product gross margin, contribution margin, refund/dispute rate, customer acquisition cost, repeat purchase, and support burden.
- Expand domestic and international channels according to lawful supported payment/payout availability; do not assume an international card is necessary for receiving all cross-border marketplace payouts. Verify each specific channel and country.

### Phase 4 — Governed ecosystem autonomy

- Automate internal research, coding, tests, evaluation, documentation, portfolio analysis, and local artifact generation.
- Permit low-risk reversible actions only inside explicit scopes and technical allowlists.
- Require action-specific owner authorization for account creation/KYC, contract/legal acceptance, public publishing, customer messages, paid providers/subscriptions/ads/assets, public deployment, funds movement, payout changes, or tax/legal commitments.
- Support batch approvals with bounded scope, expiry, and maximum spend only if the owner explicitly configures them; do not infer blanket approval from a no-interference preference or a proposed 10,000,000 VND ceiling.
- Every tool call must be attributable, logged, idempotent where possible, and independently verifiable.

## 8. Security, privacy, legal, and financial guardrails

- Never store passwords, OTPs, complete bank credentials, payment-card details, identity documents, or private customer files in GitHub, prompts, logs, or LLM context.
- Use secret managers and least-privilege, revocable tokens. Never expose secrets in diagnostic output.
- Apply data minimization, explicit customer transfer consent, encryption in transit/at rest, retention limits, deletion procedures, and jurisdiction-specific review.
- Respect platform terms, intellectual-property rights, model/provider licenses, sanctions, KYC, consumer protection, advertising rules, and applicable tax law.
- Never fabricate endorsements, reviews, testimonials, product claims, scarcity, results, or customer evidence.
- The suggested 10 million VND is a possible upper funding ceiling, not permission to spend. No paid resource, subscription, provider call, stock asset, ad campaign, or transaction without the relevant explicit approval.
- Revenue is recorded only when supported by marketplace/payment records; bank receipt only when the credit is verifiably visible through an owner-provided confirmation or authorized financial connector.

## 9. Current known implementation baseline (revalidate before each execution)

As of the repository inspection on 2026-11-29:
- Main contains the multi-provider orchestration foundation and the merged local-only CSV Quality Starter 0.3.0; the validation-only pilot playbook is an unsent offer, not a sale.
- The Creative Pack Workbench remains on open PR #98 and is not merged into main. Its latest hardening is committed at `269f7fae9b3197308d84e186412044a5317d473b`, including renderer input/image/frame guards and regression tests; the latest Actions jobs were blocked before runner assignment and no tests are claimed to have run or passed.
- PR #99 keeps this owner's implementation plan and current first-week pilot priority on a documentation branch; it is not merged into main.
- The Railway project has a production environment but no services, volumes, buckets, or deployments.
- Demo mode is the safe default; live provider credentials, enforceable provider-spend controls, customer-data review, and production deployment are not verified. The application approval ledger is not yet wired into provider-call execution.
- No live seller account, published listing, submitted proposal, buyer, funded order, accepted delivery, cleared platform funds, withdrawal, or bank credit is verified.
- This is a snapshot, not permanent truth. Re-check live repository, workflow, infrastructure, and business records at every run.

## 10. Definition of operational

**Local service operational:** clean install works; an actual customer-equivalent brief can be processed end-to-end; supported assets are validated; deliverables can be previewed and exported; tests and manual QC pass; logs and costs are recorded; known limitations are documented.

**Production service operational:** deployed endpoint/worker has verified health and persistent storage; backups and restore are tested; monitoring and alerting work; secrets and provider spend controls are configured; privacy/retention/terms have been reviewed; an owner-approved customer workflow can be completed.

**Revenue operational:** at least one real funded order is fulfilled and accepted, platform-cleared proceeds are visible, withdrawal eligibility is confirmed, and bank credit is verified separately. A stable revenue stream additionally requires repeat orders and positive contribution margin across a defined observation period.

**Full ecosystem operational:** all enabled roles, providers, memory, task execution, product/business workflows, budgets, audits, security, deployment, recovery, and evaluations meet documented acceptance criteria under real workload—not merely in demo mode.

## 11. Immediate next actions

1. Run the first-week CSV Schema Guard setup experiment using the released CLI in `main`: one export, one known-good baseline, one local scheduled monitor, a non-overwriting JSON drift report and a synthetic acceptance test; keep scope and price as an unvalidated pilot hypothesis.
2. Verify the current POSIX local setup path and prepare a synthetic customer handoff pack. Treat PR #108's customer kit, PR #107's revised listing and PR #105's Windows Task Scheduler fix as unreleased until each is merged after its own validation.
3. Keep marketplace publication, seller identity/KYC, terms, buyer contact, proposals, contracts, payout setup, and any spend on the owner-only checklist; no account or message is created automatically.
4. Recheck GitHub Actions budget/runner availability after the billing-period boundary; then execute PR #98's tests on a real runner. Keep the PR unmerged until all required checks and manual visual review pass.
5. Keep Bank & Ledger feature work frozen until the Stage 10J buyer-evidence gate is satisfied; keep Vietnam order-to-cash as research-only.
6. Compare current generative providers and commercial terms, but implement paid generation only after provider-currency cost reservation/settlement, hard limits, data consent, licensing, and human review are enforceable.
7. Expand to additional products/channels only after funded-pilot evidence and measured contribution margin.

## 12. Reporting standard

Every progress report must distinguish:
- planned vs implemented;
- candidate package vs repository commit;
- branch vs merged main;
- unit-tested vs full-suite tested;
- source code vs running process vs deployed service;
- draft listing vs published offer;
- lead vs buyer interest vs funded order;
- gross order value vs cleared payout vs verified bank credit.

Report exact blockers, dates, links, commit SHAs, test commands/results, actual spending, and confidence. Never promise a guaranteed sale date or claim a system is autonomous/production-ready without evidence.

