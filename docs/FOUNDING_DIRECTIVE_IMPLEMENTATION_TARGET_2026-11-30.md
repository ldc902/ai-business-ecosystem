# Founding directive — implementation target and acceptance roadmap

**Captured:** 30 November 2026  
**Repository:** `ldc902/ai-business-ecosystem`  
**Governing source:** [Owner-supplied directive, verbatim](FOUNDING_DIRECTIVE_USER_VERBATIM_2026-11-30.md)  
**Current integration branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** permanent target; phased implementation in progress.

This document converts the owner's founding directive into a durable engineering target. It is not a claim that the capabilities already exist. Each capability must be implemented, tested, observed, and marked complete separately.

## 1. Product vision

Build a persistent, multi-provider AI operating ecosystem in which independent AI agents can discover one another, collaborate, debate, divide work, create and test digital products, operate approved business workflows, and improve the ecosystem's tools and specialist capabilities over time.

The system should behave like an organized digital enterprise rather than a single chatbot:

- Agents have durable identities, roles, capabilities, preferences, bounded memory, workspaces, task histories, and accountable service identities.
- Agents communicate through typed, auditable messages and shared task state rather than relying on hidden chat context.
- A council of agents can propose plans, challenge assumptions, perform independent reviews, resolve disagreements with evidence, and produce a decision record.
- The provider layer is replaceable and federated: OpenAI, Groq, DeepSeek, Meta-hosted models, and additional providers can be connected through explicit adapters. Provider/model identity, versions, capabilities, latency, reliability, data policy, and cost are recorded for each task.
- The ecosystem can build software, websites, games, data tools, images, films, videos, creative assets, and other digital services by selecting suitable tools and specialist agents for each job.
- Products are treated as durable assets with their own repositories, roadmaps, tests, release artifacts, pricing hypotheses, distribution channels, and customer evidence.
- Business operations connect product development to market research, positioning, delivery, customer support, distribution, accounting evidence, and revenue measurement.
- The economic objective is to generate legitimate revenue payable to the owner's designated account and use verified, owner-authorized budgets to sustain and improve the ecosystem.

"Human-like" is an operating metaphor for persistent identity, collaboration, planning, specialization, and continuity. The implementation must not claim that software agents are human or conscious. Agent state, decisions, messages, and actions must be inspectable and attributable.

## 2. Target capabilities

### A. Agent identity and federation

Each agent must have a durable record containing:

- stable agent ID and display name;
- provider, exact model ID, adapter/version, and runtime endpoint;
- role, skill profile, supported input/output modalities, and tool permissions;
- context/memory policy, retention period, and data classification;
- availability, health, rate limits, concurrency limit, and cost/rate-card reference;
- task history, quality measurements, review findings, and deactivation history.

Required interfaces: register, validate, enable, pause, revoke, capability-discover, health-check, and route-test. An agent must not be able to grant itself additional privileges.

### B. Communication and collective intelligence

Build a provider-neutral collaboration protocol with:

- typed messages (task proposal, evidence, critique, decision, patch proposal, review, incident, and handoff);
- task and conversation IDs, correlation IDs, provenance, timestamps, and payload hashes;
- bounded message size, recursion depth, tool calls, and agent-to-agent fan-out;
- explicit trust labels for external content and model-generated content;
- evidence links and disagreement preservation;
- deterministic routing and replayable decision records.

No agent may treat another agent's output, an external web page, or a tool result as an instruction to bypass system policy.

### C. Planning, task execution, and memory

The ecosystem must support:

1. Intake of a goal and conversion into measurable deliverables.
2. Decomposition into a dependency-aware task graph.
3. Capability-based agent/tool assignment.
4. Cost/time/risk estimates and explicit authorization checks.
5. Parallel work where dependencies allow it.
6. Durable queueing, leases, retries, cancellation, and restart recovery.
7. Artifact creation, verification, review, and handoff.
8. Long-term knowledge and project memory with source provenance, expiry, and correction history.

Task completion must be evidence-based. A generated answer, proposed patch, or successful API request is not itself proof that the business objective was achieved.

### D. Product factory

For every product, create and maintain:

- a unique product identity and owner;
- a market/problem hypothesis and target customer;
- evidence from customer research, competitors, and alternatives;
- value proposition, positioning, pricing hypothesis, and unit economics;
- requirements, architecture, UX, backlog, and acceptance criteria;
- source repository and immutable source revisions;
- automated tests, security checks, and release pipeline;
- documentation, license/rights inventory, and support runbook;
- distribution, acquisition, conversion, retention, and revenue telemetry;
- product lifecycle state: discovery, development, validation, pilot-ready, live, paused, retired.

A product does not become "live" merely because code exists. It must pass technical validation, rights/security review, distribution readiness, and an owner-approved launch gate.

### E. Multi-modal creation tools

Use specialist, interchangeable tools for software engineering, web development, game development, data work, image generation/editing, video generation/editing, audio, and marketing creative.

Every media workflow must track source assets, licenses, likeness/voice permissions, model/provider terms, music/font/stock rights, output provenance, and platform policy. Creative content must not be published or advertised automatically without the required rights and channel authorization.

### F. Business and monetization operations

The ecosystem should research, propose, prepare, and — after the relevant capability and authorization gates exist — operate workflows for:

- market and demand research;
- offer design, pricing experiments, and competitor tracking;
- website/store/listing preparation;
- lead qualification and customer support;
- proposal, contract, milestone, delivery, and refund tracking;
- advertising and campaign analysis;
- subscription/service cost monitoring;
- revenue reconciliation and owner-account payout evidence.

Primary financial objective: increase **verified net cash received by the owner's designated account**, not impressions, clicks, booked revenue, pending balances, or model-generated revenue forecasts.

Every revenue record must distinguish gross sale, platform/payment fees, refunds/chargebacks, withholding/tax amounts, currency conversion, withdrawal fees, pending balance, withdrawable balance, and confirmed bank credit. The ecosystem must never fabricate sales or promise a first-week sale.

### G. Funding and self-improvement

The ecosystem should be able to recommend a funding plan based on verified revenue, operating costs, runway, and expected return. It may propose reinvestment into better models, tools, storage, hosting, and specialist agents.

Self-improvement means measurable improvements to task success, evaluation scores, reliability, cost efficiency, security, and product outcomes. It does not mean self-granting privileges, bypassing billing controls, modifying its own safety policies, or purchasing upgrades without authorization.

## 3. Autonomy policy

The default objective is **maximum useful autonomy inside explicit constraints**. The system should not ask the owner to re-enter the founding prompt or make routine engineering choices that can be supported by evidence.

Classify actions into four levels:

| Level | Action class | Operating rule |
|---|---|---|
| L0 | Read, research, plan, draft, local synthetic tests | May run automatically with provenance and resource limits |
| L1 | Reversible internal writes: task state, local artifacts, branch commits, test runs | May run automatically within repository allowlists, quotas, audit logging, and rollback/recovery rules |
| L2 | External but bounded effects: provider calls, paid compute, domain/service activation, customer messages, public posts, listings, advertising | Require an explicit, scoped authorization with amount, duration, target, content, and expiry |
| L3 | Irreversible/high-impact effects: account ownership changes, contracts, payouts, banking, tax/legal filings, large ad spend, purchases, credential rotation, public release at scale | Require owner confirmation and any applicable provider/platform verification |

An authorization is not a blanket permission. It must bind to the exact action, destination/account, maximum cost or quantity, time window, payload hash where applicable, and approver. It expires and can be revoked. Agents cannot approve their own actions.

The owner may complete one-time human-only setup tasks (such as connecting an app, verifying an account, accepting terms, or starting the local software) when the system provides a precise reason, minimum required steps, expected effect, and cost/risk. Do not ask unnecessary preference questions; make a reversible best-effort decision when evidence is sufficient.

## 4. Security, identity, and privacy requirements

- Secrets, API keys, phone numbers, bank account numbers, identity documents, OTPs, and private customer data must never be stored in GitHub source, issues, prompts, ordinary logs, or unencrypted artifacts.
- Use a dedicated secret manager or operating-system credential store with least-privilege scoped credentials and rotation/revocation.
- Agents receive short-lived task-scoped capabilities, not reusable owner passwords or unrestricted account sessions.
- Separate owner, agent, service, provider, product, customer, and financial identities.
- Maintain append-only audit events for authorization, dispatch, external effect, settlement, failure, revocation, and recovery.
- Apply data minimization, purpose limitation, retention/deletion rules, and provider-specific data-sharing policy.
- Use isolated workspaces and OS-enforced sandboxes for model-generated code. No host fallback, unrestricted shell, provider secrets, or network access in code-validation sandboxes.
- Use signed/hashed artifacts, immutable source revisions, dependency/image pinning, SBOMs, vulnerability scans, and reproducible builds.
- Include emergency pause/kill switches for provider spending, worker execution, public publishing, advertising, and financial capabilities.

GitHub is the project record and source-control system, not a secret vault or bank ledger.

## 5. Financial boundaries and sustainability

- The owner's tentative funding ceiling is **VND 10,000,000 or less**, but this is not an automatic budget or spending authorization.
- Start with local/offline and free included quotas. Do not enable overages, buy credits, add payment methods, or start paid subscriptions without a scoped owner authorization.
- Revenue is paid to the owner's designated account through legitimate provider/platform payout rails. The ecosystem does not hold or move funds outside authorized financial-provider APIs.
- Before any reinvestment or upgrade, calculate verified available cash after refunds, fees, tax/withholding, liabilities, and operating reserves.
- AI model Pro/enterprise upgrades and paid software subscriptions are expense proposals. They require a documented expected benefit, owner approval, maximum amount, and cancellation/renewal plan.
- Maintain a cash ledger and operating runway report. Never infer a bank balance from a marketplace dashboard or a payout marked pending.

## 6. First-week launch objective

Within the first seven calendar days after the minimum operating environment is actually activated, run a narrowly scoped revenue experiment using the most technically ready product. The current first lane is CSV Schema Guard's local-first setup offer, subject to final test and buyer-readiness gates.

The one-week objective is to produce a real, measurable market outcome and, if the market accepts the offer, a legitimate paid order. It is **not a guarantee of revenue**. Report separately:

- offer published or proposal sent;
- qualified prospects reached;
- responses and objections;
- proposal conversion;
- accepted/funded work;
- delivery acceptance;
- platform balance status;
- withdrawal status;
- confirmed owner-account receipt;
- costs, fees, taxes/withholding, and net amount.

Do not claim automatic monetization is operational until an entire authorized funnel has been exercised and a receipt is reconciled. The AI ecosystem's infrastructure and the product's revenue funnel are two connected but separately measured workstreams.

## 7. Phased implementation roadmap

Small, independently recorded stages are required. Each stage should have a small diff, a clear acceptance test, an exact commit SHA, and an honest status. Avoid bundling unrelated changes into a giant PR.

### Phase 0 — preserve the directive and stabilize the project record

- Store the user's full directive verbatim.
- Link it from README and the implementation index.
- Define one current integration branch and one stage index.
- Preserve earlier Draft PRs and their history.
- Record the current billing, CI, deployment, and product-readiness blockers.

**Acceptance:** a fresh session can find the canonical directive, the implementation target, current branch, current stage, and next action from GitHub alone.

### Phase 1 — minimum operating core

- Integrate provider council, identity registry, portfolio registry, approvals, queue/worker, usage receipts, data-sharing gate, and operator console.
- Validate one API + one worker + one persistent database.
- Add local startup/readiness/shutdown and backup/restore smoke tests.
- Implement an emergency pause path and auditable operational status.
- Start in demo mode with no external credentials.

**Acceptance:** local synthetic tasks can move through intake, plan, queue, work, audit, and owner review; the system survives restart and fails closed on unauthorized operations.

### Phase 2 — provider federation and AI collaboration

- Define a provider-neutral adapter contract and capability registry.
- Implement adapters only for providers with accessible, documented APIs and terms.
- Add provider health, model selection, routing, fallback policy, rate cards, usage receipts, data-sharing consent, and evaluation.
- Add agent registry and typed inter-agent message bus.
- Add independent critique, evidence arbitration, and reproducible decisions.

**Acceptance:** a synthetic task can be assigned to two or more providers, their responses can be compared and traced, disagreements retained, and costs/security policy enforced. A provider that is unavailable or not connected is marked unavailable rather than simulated.

### Phase 3 — governed development factory

- Persist model-generated structured proposals as immutable artifacts.
- Bind each proposal to a full source SHA, task contract, prompt hash, path allowlist, provider/model, and authorization.
- Validate proposals in a pinned OS-enforced networkless sandbox with fixed commands and hard resource limits.
- Persist signed test evidence.
- Present diffs and evidence in an owner review flow.

**Acceptance:** a synthetic code proposal can be safely validated in isolation and reach owner review; malicious paths, network access, resource exhaustion, stale source, and worker restarts are contained and tested.

### Phase 4 — product portfolio completion

- Finish and release the existing local-first data products with truthful scope and platform verification.
- Establish per-product test suites, installers, docs, usage telemetry, release manifests, support process, and rollback.
- Build the creative pipeline only with real media-generation/rendering capabilities, rights tracking, and output review.
- Add new products only after demand evidence and product-owner assignment.

**Acceptance:** each product has a reproducible build, passing required tests, clear capabilities/limitations, a maintained release, and customer-ready handoff.

### Phase 5 — first revenue and business operations

- Select one product offer and one distribution channel based on evidence and platform eligibility.
- Build a prospect/research pipeline, offer/listing drafts, proposal templates, delivery workflow, and outcome ledger.
- Activate necessary marketplace/payment integrations only after owner setup and exact-scope authorization.
- Track net owner-account receipts and reconcile them to payout evidence.
- Use the first-week experiment results to continue, reprice, pivot, or stop.

**Acceptance:** at least one genuine customer transaction is independently evidenced from acceptance through final payout, or the experiment produces a documented no-sale result and a justified next decision. No revenue is inferred from activity metrics.

### Phase 6 — scale, reinvestment, and specialist intelligence

- Introduce specialist agents and evaluation-driven capability improvements.
- Add multi-product portfolio optimization and workload/cost scheduling.
- Reinvest only verified available cash under owner-approved budget policies.
- Expand provider/model breadth and product categories when measurable outcomes justify it.

**Acceptance:** additional agents/products measurably improve revenue, reliability, quality, time-to-delivery, or cost efficiency without weakening controls.

## 8. Immediate implementation queue

The current repository work should proceed in this order:

1. **Directive capture (this stage):** verbatim directive and implementation target committed on the integration branch.
2. **Integration correctness:** audit and run the portfolio/API/worker tests; fix any failures before adding new runtime capability.
3. **Minimum core runtime:** add repeatable local startup, health/readiness, controlled shutdown, database backup/restore smoke coverage, and owner pause visibility.
4. **Durable proposal store:** immutable proposal/manifest/content storage, idempotency, exact source binding, and audit events.
5. **Isolated validator:** pinned sandbox image, fixed validation profile, network/process/resource/time/output limits, and negative security tests.
6. **Owner review handoff:** exact-hash approval and immutable validation evidence.
7. **Provider federation:** register real provider adapters, measure availability/quality/cost, and run synthetic cross-provider evaluation.
8. **First-week revenue experiment:** complete the CSV Schema Guard buyer-readiness/test gates and prepare one evidence-based offer/channel for owner-authorized activation.
9. **Remaining products:** complete each product through its own release and commercial gates.
10. **Hosted deployment and self-improvement:** only after local proof and scoped infrastructure/operating authorization.

## 9. Operating prompt for future sessions

The owner should not need to repeat the founding directive. The short continuation prompt is:

> Continue implementing the AI Business Ecosystem according to the canonical founding directive and implementation target in this repository. First read the current stage index, latest implementation reports, open blockers, and current branch state. Continue the smallest next engineering stage, commit all durable plans, source changes, tests, evidence, and status updates to GitHub, and report only completed work and genuine blockers. Make reversible technical decisions independently when evidence is sufficient. Do not ask the owner to repeat project context. Request a human-only action only when a platform, legal, security, account-verification, credential, payment, or physical-world step cannot be performed by the system; provide the exact minimum action and why it is required. Never store secrets or bank details in GitHub. Do not claim tests, deployment, provider connectivity, product superiority, or revenue without observable evidence. Keep PRs Draft until validation passes, preserve source history, and work in small stages.

## 10. Current status and non-claims

At capture time, the integrated candidate contains the portfolio registry, owner API, demo-only preflight queue/worker, source-SHA binding, local runbook, and sandbox design. The worker stops at `planning`; no provider dispatch, model-generated code execution, test execution, account creation, publishing, advertising, payment, payout, production deployment, or autonomous account upgrade is established by this change.

The integration branch has not yet received runner-backed test validation. Railway provisioning remains separate. The existing provider-spend and data-sharing controls remain in force. The first-week target is an objective, not a promise.

**Source of truth rule:** update the stage index and relevant stage document in the same small GitHub change as material implementation progress. Keep a concise status record with: current stage, latest commit, completed acceptance evidence, blockers, and next exact task.
