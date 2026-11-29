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

### Phase 1 — First-week revenue experiment (priority updated 2026-11-29)

**Current decision and supersession notice:** the earlier CSV Quality Starter / US$15 validation-only pilot described immediately below is retained as a portfolio fallback, not the active first-sale priority. The current primary offer is the already released **CSV Schema Guard local setup service**, as documented in [the 29 November revenue execution sequence in PR #101](https://github.com/ldc902/ai-business-ecosystem/pull/101) on PR #101. Its narrow scope is one recurring CSV export, one buyer-approved known-good baseline, one local daily or weekly scheduled check, private non-overwriting JSON drift reports, one synthetic drift acceptance test, and a handoff guide. US$39 is an unvalidated hypothesis, not a committed price or expected income. The current customer-ready kit (PR #108), offer wording (PR #107), and Windows scheduled-task fix (PR #105) remain open/unmerged; do not claim those PR deliverables are released. The POSIX local runner is the available documented path. Keep the first-week acquisition budget at US$0 unless an exact spend is separately authorized. Seller account/KYC, tax/terms, payout setup, publication, buyer contact, proposal submission, and contract acceptance remain owner-only.


**Primary experiment: a validation-only CSV Quality Starter service**, using the already merged local CLI in `main` rather than starting with an unmerged creative renderer or a new generative-media integration. The initial offer is the Pre-import CSV Validation Report described in `docs/STAGE_10G_CSV_VALIDATION_PILOT_PLAYBOOK.md`.

Exact pilot boundary:
- One UTF-8 or UTF-8-BOM CSV file, no more than 5,000 nonblank data rows and 30 columns.
- Up to five rules agreed before processing: required values, duplicate-key groups, numeric ranges, and/or allowed-value sets.
- One aggregate quality summary, a JSON issue report, a static offline HTML report, and a short interpretation.
- Local processing only. The source file is not uploaded to an AI provider, committed to GitHub, or altered by the validation-only workflow.
- Exclude personal data, financial/account information, health data, credentials, confidential records, and any file whose owner has not authorized this processing.
- Target delivery within two business days after the file, rules, and acceptance criteria are complete. This is a target, not a guaranteed SLA.
- **US$15 is an unvalidated pilot-price hypothesis**, not a market rate, forecast, or promise of net payout.

**Why this is the first experiment:** the CLI and offer are already integrated on `main`, the delivery can run locally without hosting or provider credits, and the scope can be tested without further feature development. This is an operational-risk decision, not a conclusion that CSV validation has an unmet market gap. The repository's Stage 10I/10J competitor review records free/local alternatives and competing paid offers; therefore the experiment must test whether a narrowly scoped, privacy-minimized validation report has a buyer who values its exact workflow. Do not claim superiority over Rowbench, OpenRefine, or any commercial service without comparative evidence.

**Seven-day experiment window:** 29 November–6 December 2026. The target is to complete the offer/sample, finish owner-approved seller setup, attract a qualified buyer, and seek a first funded pilot. A funded escrow/milestone is not the same as cleared earnings, and cleared platform earnings are not the same as a VND bank credit. Platform review, buyer acceptance, security holds, minimum payout thresholds, and transfer schedules can push bank settlement beyond 6 December. Do not promise or imply a bank deposit by that date.

**One-week execution target (not a guaranteed income date):**
1. Reproduce the merged CLI workflow from a clean environment and prepare a clearly synthetic sample package; verify every report and checksum before showing it as a sample.
2. Finalize the buyer-facing scope, exclusions, intake instructions, acceptance checklist, and payout-fee caveat. Keep the listing/proposal as drafts until the owner completes the relevant seller identity, terms, KYC, and account checks.
3. After owner-authorized publication/outreach, measure qualified views, replies, scoped requests, funded orders, completed delivery, buyer acceptance, platform-cleared funds, and VND bank credit as separate states.
4. Stop rather than adding features when qualified demand is absent. Record objections and competing substitutes; only change scope after a recurring problem and funded buying signal are evidenced.

**Secondary candidate: Creative Pack Workbench (PR #98).** Continue hardening its unmerged branch, but do not count it as an available production offer until the renderer changes pass executable CI on supported platforms, a clean install and manual visual QC pass, packaging is verified, and the PR is safely merged. Its current capability is deterministic, template-based creative planning and local motion graphics using buyer-supplied still images. It makes no LLM or generative-media calls and does not generate AI video footage, product photography, voice, or music. Do not advertise it as generative AI or AI-assisted production. Reassess it as a second product after the current test gate.

**Bank & Ledger Reconciliation Workbench:** keep it frozen as a conditional pilot candidate under the Stage 10J buyer-evidence gate. Do not resume matching-feature work merely because the code exists.

**Generative-media strategy:** a real generative-video/image/software offer is a strategic objective, but not the first-week revenue shortcut while provider spend reservation/settlement and live billing controls are not wired into the application. Do not send buyer assets to providers or make paid generation calls until provider/model price tables, provider-currency reservations, per-call/day/month hard limits, consent, licensing, and human approval are implemented and verified.

Commercial and owner-action gates:
1. Verify clean local install, sample integrity, format/size/rule limits, deterministic outputs, privacy behavior, and error handling.
2. Confirm the precise buyer data scope and obtain explicit authorization before receiving or processing any real file.
3. Compare the offer honestly with free/local and paid substitutes; disclose its limits and do not promise automated repair, accounting sign-off, compliance certification, or outcomes it does not provide.
4. Prepare (but do not automatically publish) accurate marketplace listing and proposal drafts; confirm country eligibility, platform fees, payout route, tax obligations, refund exposure, and net proceeds on current official/account screens.
5. Owner-only actions include seller account creation, identity/KYC, acceptance of marketplace terms, payout setup, publication, buyer communication, proposal submission, contracts, and any paid spend. No blanket authority is inferred from the owner's non-interference preference or proposed VND 10,000,000 ceiling.
6. Track the funnel separately: draft-ready, sample-ready, listing-published, qualified lead, buyer response, proposal submitted, funded order, work delivered, buyer accepted, platform funds cleared, withdrawal initiated, and VND bank credit verified.

The owner's one-week income objective is a target for this experiment, not a guarantee. A first paid order depends on marketplace approval, real buyer demand, trust, pricing, timing, and customer response. Never represent a listing, proposal, unpaid order, pending withdrawal, or unsettled platform balance as revenue.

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
