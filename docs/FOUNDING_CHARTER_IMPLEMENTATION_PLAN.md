# Founding charter implementation plan

**Prepared:** 29 November 2026 (Asia/Ho_Chi_Minh)  
**Source of intent:** [Latest exact user restatement, preserved verbatim](FOUNDING_VISION_USER_RESTATEMENT_2026-11-29.md). The earlier [original user statement](FOUNDING_VISION_USER_ORIGINAL.md) is retained as historical context; neither source may be silently rewritten.  
**Status:** active engineering plan on draft PR #101. It does not authorize account creation, publishing, contracts, payments, subscriptions, provider spend, or other external financial actions.

## 1. Mission translated into an executable system

The charter describes one integrated AI-operated business ecosystem, not a collection of unrelated demos. The target system will contain a common business operating layer and a portfolio of products/services that share identity, task, evidence, governance, evaluation, cost accounting, and revenue reporting.

The system is to be built in increments. The first increment is a verifiable paid service; the long-term federation comes after the revenue and governance foundations exist.

**Provider terminology:** OpenAI, Groq and DeepSeek are currently routed by the council code. Meta is a model publisher; Llama is a model family, not automatically a separately callable inference endpoint. The provider registry must keep `model_publisher`, `inference_provider`, `endpoint/region`, `model_id` and `adapter_version` as separate facts. A Llama model served by Groq or another host is billed and governed through that inference provider's account, not as a direct Meta API call. A Meta-hosted or self-hosted route is added only after its current availability, terms, usage fields, prices and data handling are verified.


### Core capabilities and their implementation tracks

| Charter requirement | Implementation track | Acceptance evidence |
|---|---|---|
| Integrate OpenAI, Groq, DeepSeek, Meta and other justified providers | Provider registry, exact-model adapters, capability matrix, normalized usage/pricing | Contract tests per provider/model; exact returned-model checks; no silent fallback |
| Cross-link and collaborate | Role-based council, shared task envelope, structured outputs, dissent/critic round, event log | Reproducible multi-role tasks with provenance and bounded calls |
| Operate autonomously on business and engineering tasks | Planner, task DAG, queue, scheduler, artifact builder and supervised action executor | Tasks have deadlines, idempotency, permission scopes, audit trail and recovery |
| Create specialized AIs | Evaluated role-specialists (research, strategy, finance, engineering, QA, marketing) routed to the best tested provider/model | Benchmarks by task quality, groundedness, safety, cost and latency |
| Build software and deploy it cross-platform | Shared product contracts; web/PWA/API and portable local CLIs; Windows/macOS/Linux CI | OS/Python matrix, installation smoke tests and release artifacts |
| Generate revenue, not just code | Product catalogue, service offers, listing/proposal drafts, CRM/pipeline, contracts and revenue ledger | Funded milestone, accepted delivery, cleared balance and bank credit tracked as separate events |
| Use multiple business models | Sequence services, downloadable software, SaaS, licensing, media/content and ecommerce only when evidence supports each | Measured demand, contribution margin and support burden per offer |
| Outperform existing standards | Versioned evaluation sets and external baselines; no self-awarded superiority claims | Reproducible benchmark results and buyer outcomes |
| Handle international operations | Cross-border customer acquisition plus lawful, verified payout routes | Owner-verified seller eligibility, supported payout method, fees/tax and actual received funds |

## 2. Current starting point

The default branch already contains real, local-first products: CSV Schema Guard, CSV Quality Starter, Finance Ops Audit, bank-ledger reconciliation and a short-video planning helper. It also contains a multi-provider council and owner-controlled governance primitives.

The immediate first-sale candidate is **CSV Schema Guard local setup** because the executable product is already on `main`, requires Python's standard library, keeps source data local, does not call an AI provider, and has a tightly bounded fulfilment workflow.

The current commercial documents are still drafts:
- PR #107 refines the listing and makes Windows scheduler claims conditional on explicit-path verification.
- PR #108 packages a customer starter kit and acceptance/privacy material.
- PR #101 contains the wider multi-agent, spend-control and ecosystem work.
- PR #98 contains the separate cross-platform creative workbench/renderer; it is not merged or visually release-verified.

These PRs are not merged or published. Do not advertise any capability whose release gate has not passed.

## 3. First-week revenue objective (28 November–5 December 2026)

**Target:** secure and fulfil one genuinely funded, in-scope paid pilot by 5 December 2026. This is an aggressive target, not a promise of revenue. Buyer discovery, account eligibility, identity verification, customer response, contract funding, acceptance and payout timing are external dependencies.

### Primary offer

**Set Up a Local CSV Export Change Guard — US$39 price hypothesis**

One recurring CSV, one buyer-approved baseline, one local machine, one daily/weekly run, one private non-overwriting JSON drift-report directory, one synthetic acceptance run and one handoff. The tool identifies structural/aggregate drift; it does not clean or repair records, prove business correctness, access upstream systems, send alerts or upload buyer files.

The product's type inference is heuristic. The initial offer excludes personal, payroll, health, bank/payment, identity, credential and confidential customer data. A buyer must approve the baseline and decide how to investigate a drift report.

### Dated operating sequence

| Date | Work to complete | Success evidence / gate |
|---|---|---|
| 28–29 Nov | Preserve charter; finalize product scope, synthetic demo, acceptance test, listing/proposal and fee/tax model; review payout route and alternatives | Reproducible package and truthful offer; no unverified claims |
| 30 Nov | Owner-only seller profile/KYC/tax/payout setup; verify whether marketplace listing and no-cost acquisition options are available | Account eligibility and payout method visible in the real platform |
| 1 Dec | Owner publishes the reviewed listing; check eligible catalog discovery and inbound invitations | Public listing URL and current platform status |
| 2–3 Dec | Prepare only tightly matched proposals or respond to legitimate invitations; owner approves/submits; require funded fixed-price milestone | Funded contract, written scope and buyer-approved input/rules |
| 4 Dec | Fulfil locally from synthetic or buyer-approved non-sensitive files; run no-drift, drift and invalid-input cases; preserve source and reports | Acceptance evidence and buyer handoff |
| 5 Dec | Request acceptance/release; record marketplace balance and withdrawal eligibility separately | Accepted work and recorded payout status; actual bank receipt may occur later |

Do not buy Connects, ads, subscriptions, AI credits or a paid platform plan to chase the date. If a platform blocks all legitimate acquisition until a purchase, record the blocker and prioritize a zero-cost channel rather than spending automatically.

### Acquisition route and local payout

The current preferred marketplace route is Upwork, subject to owner account eligibility. Its current help pages list Direct to Local Bank for Vietnam in VND, with a US$0.99 withdrawal fee; it says a new method takes three days to activate and withdrawals should arrive within four business days after setup. The bank beneficiary must match the verified seller name. A domestic bank payout is distinct from an international card and can receive marketplace earnings without opening a foreign credit card, provided the owner qualifies and the bank accepts the transfer.

Upwork's published Vietnam tax guidance currently describes 5% marketplace-facilitator VAT on earnings and 2% PIT withholding for individual freelancers, and 10% VAT on purchases/service fees paid to Upwork. Business accounts with a qualifying VAT TIN may be treated differently. These are platform-reported rules, not personal tax advice; confirm the account's actual tax screen and local obligations before quoting.

For a US$39 gross contract, a planning-only calculation for an individual account is:
- Platform service fee: 0–15% of $39.
- VAT on the Upwork service fee: 10% of that fee.
- Marketplace VAT and PIT withholding: 5% + 2% of $39 under the current individual-freelancer guidance.
- Direct-to-Local-Bank withdrawal: $0.99, plus any receiving-bank/FX charge.

Estimated remainder before labour and other taxes/charges:
`39 - 39f - 3.9f - 1.95 - 0.78 - 0.99`, where `f` is the service-fee fraction. This gives approximately **US$35.28 at 0% fee** and **US$28.85 at 15% fee**. It is not a net-profit promise; actual contract fee, account tax status, FX and bank charges must be read from the account.

## 4. Evaluation of Dropmax

The charter's "dropmaxIO" reference appears to mean Dropmax (`dropmax.io`). The current review is recorded separately in [Dropmax due diligence](DROPMAX_DUE_DILIGENCE_2026-11-29.md).

**Decision: defer; do not subscribe or launch a store in the first-week sprint.** The product has recurring subscription costs and an order fee; its terms state sales are not guaranteed and payments are non-refundable. Dropmax uses Stripe Connect for store-owner payouts, while Stripe's public supported-country list does not currently include Vietnam. Dropmax's own shipping destinations list does not include Vietnam for customer delivery, which does not by itself prove seller-country eligibility. Seller onboarding and payout support for a Vietnam-resident operator therefore need direct written confirmation before any money or store setup is committed.

This is a due-diligence blocker, not a blanket judgement that dropshipping cannot work. Reconsider only after a verified seller-payout route, supplier/fulfilment economics, return and dispute workflow, product compliance, delivery times and cash-flow reserve are demonstrated.

## 5. Parallel product lanes after the first-sale path is ready

1. **CSV Schema Guard service/download:** finish packaging and truthful listing; prioritize buyer discovery.
2. **Creative production:** Stage 13B creates a planning pack, not media. PR #98 is the path to a deterministic motion-graphics deliverable from buyer-supplied licensed stills; require Windows/macOS/Linux CI and fresh visual QC before selling it.
3. **Generative-media add-on:** implement only after a licensed provider adapter, quote-before-submit, per-job spend reservation, exact customer data-transfer consent, rights register and human QC are ready.
4. **Finance/reconciliation tools:** package only the narrowest validated local-first workflow with a defined data scope and non-destructive outputs.
5. **SaaS and ecommerce:** proceed when recurring usage and unit economics justify hosting, payments, fulfilment and support.

## 6. Federation architecture and specialist agents

The council should be a governed federation, not unrestricted model chatter. Every role receives a bounded task contract, approved evidence IDs, output schema, provider/model allowlist, deadline, budget ceiling and data-sharing permission. Results include provenance, uncertainty, evidence gaps, disagreements and deterministic validation.

Start with role-specialized prompts/models and compare them against simple baselines. Do not train or host custom model weights until evaluation demonstrates a durable capability gap that justifies the data, compute, licensing and maintenance cost.

A critic must challenge claims and search for failure modes; an executive synthesizer must preserve unresolved disagreements rather than converting a majority vote into truth. Consensus should be evidence-weighted and auditable.

## 7. Autonomy and human intervention boundary

The system can autonomously research, draft, code within authorized repositories, create tests, build local artifacts, inspect public information, maintain project plans and propose reversible changes. It must not pretend to possess legal identity, financial authority, personal consent, or guaranteed access to external accounts.

The owner must complete or explicitly authorize identity/KYC, account creation, platform terms, tax declarations, payment/payout methods, purchases, contracts, public publishing, proposal approval/submission, buyer communication from an owner account, refunds, and money movement. The current plugin search returned no dedicated Upwork connector; do not claim automated Upwork account access, listing publication, proposal submission or payout setup unless a supported connection becomes available and is verified. Do not request or store passwords, OTPs, card numbers, bank credentials or identity documents in GitHub or chat.

Every human checkpoint must be presented as a concrete action with the reason, exact screen/workflow and data needed. Do not ask the owner to re-enter information already documented. If an action is not available through the connected tools, prepare the artifact and report the blocker.

## 8. Zero-spend and safety defaults

- No purchase, paid upgrade, paid proposal, credit top-up, ad spend or financial transaction without a transaction-specific owner authorization.
- The earlier offer of up to 10 million VND is a possible future funding ceiling, **not** spending authorization.
- No live model calls or provider credentials until exact rate cards, atomic global/provider/model/task/project budgets, provider-side limits, data-sharing controls, tests and owner review are complete.
- `DEMO_MODE=true` remains the no-network/no-billing default.
- Customer files stay on the buyer's device or an explicitly approved secure environment; no customer data in public GitHub, chat or an unapproved provider.
- No fake reviews, fabricated portfolio work, unsupported claims, scraping or mass unsolicited outreach.

## 9. Measurable operating scorecard

Track separately:
1. Leads found and qualified.
2. Proposals/invitations and response rate.
3. Funded contracts and gross contract value.
4. Delivered/accepted orders and rework.
5. Platform service fee, taxes/withholding, withdrawal/FX/bank fees.
6. Cleared marketplace balance.
7. Local-bank amount actually received and date.
8. Fulfilment hours and contribution margin.
9. Product defects, support load, privacy/safety incidents.
10. AI/provider spend, model quality and value produced per dollar.

**Revenue is not "made" merely because a listing is published, a proposal is sent, a buyer says yes, or a marketplace balance is pending.** Record each stage explicitly.

## 10. Long-term sequence

After the first service is validated: complete the governed provider federation; add persistent shared business memory with provenance and retention rules; build role-evaluated specialists; develop a safe isolated software agent; connect CRM, product catalogue, billing and fulfilment systems behind explicit permission scopes; then deploy multiple cross-platform products and business models when supported by buyer evidence and positive contribution margins.

The charter remains the source of direction. This implementation plan is a living engineering translation; deviations must be logged with the reason and evidence, not silently substituted.

## 11. Autonomous operating protocol derived from the founding vision

This section turns the user's request to avoid routine prompting into an operating rule. It does not imply that the current software can already execute every external action.

### Default decision rule

- Continue the highest-priority safe task without asking the owner to choose between routine engineering, research, testing, documentation, or product decisions.
- Use the current repository, recorded decisions, available integrations, and public evidence as the working context. Do not repeatedly ask for facts already present in the project records.
- When information is uncertain, choose a reversible, low-cost path; record the assumption, evidence, and next verification step.
- Use multi-provider review only where the required providers and permissions are actually configured. A council vote is evidence for a decision, not proof of correctness; preserve dissent and source citations.
- Keep short-term revenue experiments and long-term platform engineering as separate workstreams with explicit resource allocation. A first-week target is a deadline for an experiment, never a promise that a buyer or payout will materialize.
- Prefer reusable services and recurring revenue where buyer demand, ongoing value, support capacity, and positive contribution margin are demonstrated. Do not create artificial lock-in or misrepresent product capabilities.

### Action authority levels

| Level | Examples | Default handling |
|---|---|---|
| A — autonomous, reversible | Public research, market comparisons, code, tests, local synthetic fixtures, documentation, draft listings, internal architecture and issue tracking | Proceed and record evidence |
| B — connected but bounded | Read-only repository/account inspection, approved integrations, local builds, sandbox workflows | Proceed only within the connected permission scope; never infer broader access |
| C — owner approval required | Purchases, subscriptions, paid API calls, marketplace Connects/ads, production deployment, public publication, customer outreach, accepting platform terms, contracts, refunds, financial transfers, account creation/KYC, payout setup | Prepare the exact action, cost/risk and expected result; stop before committing and request the specific owner action |
| D — prohibited workaround | False identity/residence, borrowed or nominee accounts, bypassing KYC, evading platform restrictions, storing passwords/OTP/bank secrets in chat or GitHub | Do not attempt; identify a lawful alternative |

The user's offer of up to 10 million VND is a potential funding source, not a standing instruction to spend it. The default acquisition and provider-spend budget remains zero until the owner approves a specific transaction and the project has a verified cost ceiling, expected return, and stop condition. Never request bank-card numbers, passwords, OTPs, identity documents, or other secrets in chat or repository files.

### Human-intervention notification format

When a Level C action becomes the next real blocker, provide one concise request containing:
1. The exact platform and action that must be performed by the account owner.
2. Why the action is required and what has already been prepared.
3. The exact displayed price, fee, tax, renewal, or financial exposure, if any; if unknown, say so.
4. The expected outcome, reversibility, and failure/stop condition.
5. A safe path to complete it in the platform's own secure interface.

Do not ask the owner for general project direction when the next safe step is already clear. Ask only for the specific approval or manual action that cannot lawfully or technically be completed by the connected tools.

### Execution record and truthfulness

For every meaningful milestone, record the branch/commit or artifact, validation command and actual result, external dependencies, owner-only blocker, and next action. Distinguish code written from code executed, a workflow queued from a runner-assigned job, a listing drafted from a published listing, a proposal from a funded contract, and pending marketplace balance from cleared funds received by the bank. Never report an external action or revenue as complete without evidence.
