# Owner vision — implementation plan

**Source of intent:** `docs/OWNER_VISION_SOURCE_2026-11-28.md`  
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

### Phase 1 — First revenue experiment (shortest credible path)

Primary experiment: a narrowly scoped short-form product-ad production service, using a local/template-based Workbench while it is the verified implementation. The initial scope is one 10–20 second, 9:16 deliverable assembled from buyer-authorized static assets, with a concept, two hook options, storyboard, captions, CTA, cover, rights checklist, and one bounded revision.

Important capability truth:
- The current candidate renderer is deterministic/template-based and uses locally supplied still images for motion graphics.
- It is **not** generative video, AI product photography, AI voice, or proof of an LLM-generated creative workflow.
- Do not market it as generative-AI video until a real provider generation or other genuinely generative step has been integrated, tested, licensed for commercial use, and disclosed accurately.
- Do not call the deliverable "AI-assisted" solely because an AI model helped write internal code or documentation.
- If a real generative step is added later, isolate it behind a provider adapter, require buyer authorization before transmitting assets, record model/provider/plan/rights/cost, and run human QC.

Fallback/parallel low-cost experiment: use an already implemented local data-quality or finance-operations CLI to offer a narrowly defined file validation/reporting service, if competitor and buyer evidence suggests a shorter sales cycle. Do not add product features before a buyer problem or funded pilot validates the need.

Commercial gates:
1. Create a rights-cleared, clearly fictional sample with no invented client or performance claims.
2. Verify end-to-end local intake -> processing -> preview -> deliverable -> QC -> revision -> handoff.
3. Confirm exact supported file formats, size limits, failure behavior, and repeatability.
4. Validate pricing, delivery time, platform fees, taxes, payment eligibility, and refund exposure.
5. Prepare (but do not publish) accurate listing/proposal drafts and a lead-research process.
6. Owner approves account/KYC, terms, publication, buyer communication, funded work, and any data transfer or spend.
7. Track funnel states separately: draft-ready, sample-ready, listing-published, lead, buyer response, proposal submitted, funded order, work delivered, buyer accepted, platform funds cleared, withdrawal initiated, and VND bank credit verified.

The one-week revenue objective in the owner's prompt is a target for an experiment, not a guarantee. A first paid order depends on external marketplace approval, real buyer demand, trust, pricing, timing, and customer response. Never represent listing readiness, a proposal, or an unpaid order as revenue.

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

As of the repository inspection on 2026-11-28:
- Main contains a multi-provider orchestration foundation, specialist council roles, SQLite-backed task/audit structures, queue/worker/scheduler code, a control plane, and deterministic read-only autonomy components.
- The Creative Pack Workbench implementation is on PR #98 and is not yet merged into main; candidate hardening packages are not substitutes for repository integration and passing CI.
- The Railway project has a production environment but no services, volumes, buckets, or deployments.
- Demo mode is the safe default; live provider credentials, provider spend controls, customer-data review, and production deployment are not verified.
- No live seller account, listing, submitted proposal, funded order, accepted delivery, cleared platform funds, withdrawal, or bank credit is verified.
- This is a snapshot, not permanent truth. Re-check live repository, workflow, infrastructure, and business records at every run.

## 10. Definition of operational

**Local service operational:** clean install works; an actual customer-equivalent brief can be processed end-to-end; supported assets are validated; deliverables can be previewed and exported; tests and manual QC pass; logs and costs are recorded; known limitations are documented.

**Production service operational:** deployed endpoint/worker has verified health and persistent storage; backups and restore are tested; monitoring and alerting work; secrets and provider spend controls are configured; privacy/retention/terms have been reviewed; an owner-approved customer workflow can be completed.

**Revenue operational:** at least one real funded order is fulfilled and accepted, platform-cleared proceeds are visible, withdrawal eligibility is confirmed, and bank credit is verified separately. A stable revenue stream additionally requires repeat orders and positive contribution margin across a defined observation period.

**Full ecosystem operational:** all enabled roles, providers, memory, task execution, product/business workflows, budgets, audits, security, deployment, recovery, and evaluations meet documented acceptance criteria under real workload—not merely in demo mode.

## 11. Immediate next actions

1. Finish and validate PR #98 without assuming candidate ZIPs are already integrated.
2. Reconcile main-branch Stage 12B/12C/12D language with the actual unmerged Workbench implementation and current first-revenue choice.
3. Establish a CI path that can actually allocate runners; do not mistake pre-runner quota failures for failed tests.
4. Complete end-to-end product packaging, manual visual QC, installation documentation, and one complete sample.
5. Complete current platform, payout, tax, competitor, and commercial licensing research before committing to a market/channel or price.
6. Prepare a precise owner-only action checklist for seller onboarding, any account verification, listing publication, buyer communication, payment setup, and any expenditure.
7. After one paid pilot or repeated buyer evidence, decide which generation providers and commerce capabilities merit investment.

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
