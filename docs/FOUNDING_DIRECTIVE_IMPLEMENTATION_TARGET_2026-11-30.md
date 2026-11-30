# Founding directive — implementation target and acceptance roadmap

**Captured:** 30 November 2026  
**Repository:** `ldc902/ai-business-ecosystem`  
**Governing sources:** [Latest owner directive, verbatim (1 Dec 2026)](FOUNDING_DIRECTIVE_USER_VERBATIM_2026-12-01.md); [earlier owner directive, verbatim (30 Nov 2026)](FOUNDING_DIRECTIVE_USER_VERBATIM_2026-11-30.md)  
**Current integration branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** permanent target; phased implementation in progress.

This document converts the owner's founding directive into a durable engineering target. It is not a claim that the capabilities already exist. Each capability must be implemented, tested, observed, and marked complete separately.

## Current execution priority — activate the minimum ecosystem before product completion

**Effective:** 1 December 2026  
**Authority:** The owner's latest directive in [FOUNDING_DIRECTIVE_USER_VERBATIM_2026-12-01.md](FOUNDING_DIRECTIVE_USER_VERBATIM_2026-12-01.md). This priority supersedes any older queue that would continue individual product feature work before the minimum ecosystem is operational.

The immediate objective is not to finish every product manually in this development session. It is to build and activate a small, real, governed AI operating system, prove that it works, and then transfer responsibility for the existing product portfolio to that system.

### Required order

1. **Bootstrap and operate the core runtime.** Establish a repeatable owner command entry point, API, worker, persistent state store, agent/task registry, audit trail, health/readiness checks, controlled shutdown/restart, backup/restore, budget limits, and emergency pause. The owner must be able to give a goal in ordinary human language without rewriting the founding directive.
2. **Activate actual AI collaboration.** Use independently addressable agent roles (at minimum planner, builder/researcher, and reviewer) with typed messages, shared task state, independent critique, evidence-linked decisions, and bounded delegation. Provider connections must be real; a mock adapter or multiple labels pointing to the same model do not prove cross-provider collaboration. OpenAI is the preferred first integration. Connect a second vendor when its credentials/API access are available, and verify an actual cross-provider task trace before claiming federation.
3. **Enable controlled work.** The agents may research, plan, draft, create reviewable artifacts, and manage scoped internal tasks under audit. Source modification and test execution must use the proposal pipeline and a verified OS-enforced sandbox. Until real sandbox acceptance is complete, keep proposal execution disabled and do not fall back to host shell execution.
4. **Prove operational readiness.** Start the service using the documented procedure; verify API and worker health, persistent state across restart, task lifecycle, cost/data-sharing enforcement, logs, pause/resume, and recovery. Mark each environment state truthfully: local demo, provider-connected pilot, or operational MVP. A committed runbook or mocked test is not proof that a service is running.
5. **Hand over the product portfolio.** Once the ecosystem passes the handoff gate below, import/register every active product, repository, roadmap, backlog, test command, acceptance criteria, release state, and known blocker. Assign work to ecosystem agents, let them plan and complete product work through reviewable branches/artifacts, and retain owner approval only for gated external or irreversible actions. Do not continue product feature work outside the ecosystem before this handoff, except for blockers that prevent ecosystem operation or safe handoff.
6. **Run the first revenue experiment.** Once the minimum environment is genuinely activated, have the ecosystem select the most evidence-backed product/service and channel, prepare a compliant offer, measure responses and conversions, and report net owner-account receipts. The seven-day period starts at verified operational activation. A sale is not guaranteed, and outreach, listing, public posting, advertising, purchases, paid compute, or payouts remain subject to applicable owner authorization and platform controls.

### Minimum operational acceptance gate

The minimum ecosystem is considered operational only when all of the following are evidenced:

- A persistent owner-facing command interface accepts a plain-language goal and returns a durable task ID and status.
- At least two independently addressable AI agents collaborate through the typed protocol; their identities, inputs, outputs, roles, provenance, and review decisions are recorded. Cross-provider status is reported separately and requires successful calls to at least two distinct provider vendors.
- A task can move through intake, planning, assignment, execution or safe proposal creation, independent review, owner-visible result, and durable audit.
- API, worker, and database start and recover through a documented procedure; health/readiness and graceful shutdown work; persistent state survives restart and a backup/restore smoke test passes.
- Provider spending, data sharing, tool permissions, repository access, and external actions are governed by enforceable policies; emergency pause/stop is tested.
- The runtime has an explicit state and capability report. Disabled capabilities are shown as disabled, not implied to work.
- No secrets are committed; no unauthorised paid usage, public action, account operation, contract, or money movement occurs.

A first local demo may be activated before all providers are connected, but it must be labelled **local demo** rather than the operational multi-provider ecosystem. The ecosystem may not claim its full minimum operating target is met until real collaboration and the relevant gates above are demonstrated.

### Product handoff acceptance gate

Before transferring product completion to the ecosystem, register each product with its repository URL, current source revision, owner, intended user, current lifecycle state, backlog, tests, build/release procedure, documentation, commercial hypothesis, and blockers. Then demonstrate that the ecosystem can select a product task, assign it to an agent, produce a source-bound proposal, run only the permitted validation path, preserve the review evidence, and prepare a reviewable change without overwriting protected history. Real code execution stays blocked until sandbox security acceptance. Product completion is not considered handed over merely because the portfolio was copied into a registry.

### Time and revenue rule

The owner's requested first-week revenue attempt is measured from the first verified activation of the minimum operating environment, not from this document's commit time. The goal is to attempt a real, evidence-based market experiment within that period; it is not a promise of sales or cash receipts. Distinguish outreach, replies, qualified demand, accepted/funded order, delivery, platform balance, payout, fees/taxes/refunds, and confirmed bank credit. Never treat views, clicks, pending balance, or model forecasts as revenue.

### Human-action rule

Do not ask routine preference questions or ask the owner to repeat known project context. Make reversible engineering decisions independently and record the rationale. When a human-only action is genuinely required (for example, placing a provider key in a secret manager, connecting an integration, starting the local service, accepting provider terms, or approving a precise paid/public/financial action), give one concise instruction with its purpose, scope, risk, and expected cost. Never request bank details, phone numbers, OTPs, passwords, or identity documents in chat or GitHub.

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

The first-week objective begins only after the minimum ecosystem has passed its operational acceptance gate and the actual runtime activation time is recorded. Within the next seven calendar days, the ecosystem should independently select the most evidence-backed product or service, research a reachable market, choose a compliant channel, prepare a narrowly scoped offer, and measure a real market experiment.

The earlier CSV Schema Guard-first assumption is no longer a mandatory choice. CSV Schema Guard and the other existing products are candidates; the ecosystem must compare their current readiness, buyer evidence, delivery risk, time-to-cash, channel eligibility, and cost before selecting one.

The objective is to attempt a genuine transaction and, if the market accepts the offer, receive legitimate payment to the owner's designated account. It is **not a guarantee of revenue**. Report separately:

- offer prepared, approved, published, or proposal sent;
- qualified prospects reached and the lawful channel used;
- responses, objections, and qualified demand;
- accepted/funded order and delivery acceptance;
- platform gross balance, fees, refunds, taxes/withholding, and withdrawable amount;
- payout initiated, payout completed, and confirmed owner-account credit;
- operating costs and verified net proceeds.

No public post, listing, customer message, advertising spend, paid service, contract, purchase, or payout may occur without the required exact-scope authorization. Do not claim automatic monetization is operational until the full authorized funnel has been exercised and the receipt reconciled.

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

- Bring up the existing API, worker, persistent database, portfolio/task registry, owner controls, and operational audit path through one repeatable local startup procedure.
- Provide a plain-language owner command path that records each goal as a durable task with a status, plan, dependencies, assigned agents, artifact links, and final evidence.
- Connect the agent registry, typed task/message protocol, shared state, provider budget/data-sharing checks, and emergency pause into one vertical slice.
- Add health/readiness, graceful shutdown, restart recovery, backup/restore smoke tests, structured logs, and a capability/status report.
- Start in local demo mode first; then enable real provider-backed work only with owner-installed credentials, scoped permissions, and bounded spend authorization. Do not call a demo operational multi-provider AI.

**Acceptance:** the owner can start the service, submit a plain-language synthetic task, see a durable task ID move through intake, plan, assignment, work/proposal, review, and audit, pause it, restart the service without losing state, and restore a backup. Health and status must distinguish demo from provider-connected operation.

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

## 8. Immediate implementation queue — minimum ecosystem first

The following queue is the active execution order from 1 December 2026. It takes precedence over earlier product-first or sandbox-only queue entries while preserving their security requirements.

1. **MVP-01 — current-state audit and boot path.** Inspect the actual integration branch, source, runbooks, tests, PRs, CI, provider configuration, and deployment state. Identify the shortest safe path to start API + worker + persistent DB locally. Reconcile all claims against source and run only affordable/local tests.
2. **MVP-02 — repeatable runtime activation.** Implement/fix the one-command local startup, health/readiness, controlled shutdown, restart recovery, database backup/restore, structured status, and emergency pause visibility. Record exact commands, outputs, environment requirements, and unresolved host-specific steps.
3. **MVP-03 — owner command and durable task flow.** Provide the ordinary-language command interface and a durable task lifecycle from intake to plan, agent assignment, work/proposal, independent review, and owner-visible completion. Keep the interface small and usable.
4. **MVP-04 — actual multi-agent/provider collaboration.** Audit and finish provider adapters and agent identities. OpenAI is the preferred first live provider; add the second available vendor through an explicit adapter and owner-managed secret configuration. Prove actual cross-provider calls and record model/version, cost, latency, privacy route, provenance, and evaluation. Never fabricate a connected provider.
5. **MVP-05 — safe development and operations gates.** Complete the Stage 48E validation journal and real-host OCI acceptance before enabling code execution. Preserve owner review, branch protections, immutable artifacts, source hashes, rollback, budget limits, data-sharing gates, and kill switches.
6. **MVP-06 — operational pilot.** Run synthetic and then narrowly scoped real tasks; verify persistence, restart, routing, cost limits, pause/stop, failure handling, and review. Publish an honest capability matrix and declare whether the result is local demo, provider-connected pilot, or operational MVP.
7. **MVP-07 — product portfolio handoff.** Register all existing products and transfer backlog triage, research, implementation proposals, tests, documentation, and release preparation to ecosystem agents. Demonstrate one end-to-end product task under the approved execution boundary before marking the handoff complete.
8. **MVP-08 — seven-day revenue experiment.** Start the seven-day clock only after the operational activation evidence is recorded. Have the ecosystem choose the strongest product/service opportunity, prepare and measure one bounded channel experiment, and report actual net receipts separately from activity or pending balances.
9. **Long-term — expand and improve.** Extend provider/model coverage, agent specializations, multimodal tools, hosted availability, product breadth, and measurable self-improvement only when reliability, security, cost, and customer outcomes justify it.

Each stage must be small, independently testable, and recorded in GitHub with commit SHA, evidence, blockers, cost, and next task. Do not continue unrelated product feature work outside the ecosystem before MVP-07, unless that work is necessary to make the ecosystem or its safe product handoff possible. Do not activate paid services or external effects without scoped approval.

## 9. Operating prompt for future sessions

The owner should not need to repeat the founding directive. The short continuation prompt is:

> Follow the latest owner directive in `docs/FOUNDING_DIRECTIVE_USER_VERBATIM_2026-12-01.md` and this implementation target. Build and activate the minimum governed AI ecosystem first; do not resume unrelated product feature work until the ecosystem passes the operational and product-handoff gates. Read `AGENTS.md`, both founding-directive records, this target, the stage index, latest stage reports, and actual GitHub state. Continue the smallest MVP step, commit plans/source/tests/evidence/status to GitHub, and report only verified outcomes. Make reversible engineering decisions without preference questions. Connect and test real providers rather than simulating federation. Request a human action only when a provider credential, plugin connection, local startup, account verification, legal/platform acceptance, or exact-scope paid/public/financial approval is genuinely required; provide the minimum steps and rationale, never ask for secrets or bank details in chat/GitHub. Keep unsafe execution and external effects disabled until their gates pass. Do not claim the ecosystem is live, autonomous, cross-provider, profitable, or production-ready without observable evidence. Work in short, independent stages.

## 10. Current status and non-claims

At capture time, the integrated candidate contains the portfolio registry, owner API, demo-only preflight queue/worker, source-SHA binding, local runbook, and sandbox design. The worker stops at `planning`; no provider dispatch, model-generated code execution, test execution, account creation, publishing, advertising, payment, payout, production deployment, or autonomous account upgrade is established by this change.

The integration branch has not yet received runner-backed test validation. Railway provisioning remains separate. The existing provider-spend and data-sharing controls remain in force. The first-week target is an objective, not a promise.

**Source of truth rule:** update the stage index and relevant stage document in the same small GitHub change as material implementation progress. Keep a concise status record with: current stage, latest commit, completed acceptance evidence, blockers, and next exact task.
