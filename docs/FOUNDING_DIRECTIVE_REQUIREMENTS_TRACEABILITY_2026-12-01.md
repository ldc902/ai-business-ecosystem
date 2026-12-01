# Founding directive compliance matrix

**Recorded:** 1 December 2026  
**Governing directive:** [Owner's latest directive, preserved verbatim](FOUNDING_DIRECTIVE_USER_VERBATIM_2026-12-01.md)  
**Permanent target:** [Founding directive implementation target](FOUNDING_DIRECTIVE_IMPLEMENTATION_TARGET_2026-11-30.md)  
**Contributor rules:** [AGENTS.md](../AGENTS.md)  
**Integration baseline reviewed:** b1ef50f6e4846fbd89da25d44a0b4329cd00f0d5 on feat/ecosystem-bootstrap-integration.

This matrix preserves the full scope of the owner's request. It does not replace, shorten, or redefine the founding directive. A first operational pilot is an intermediate milestone, not completion of the ecosystem vision.

## 1. Status vocabulary

- **Verified in bounded scope:** the exact test or owner-run procedure passed; this does not imply broader capability.
- **Implemented; acceptance pending:** source exists but required runtime, CI, security, host, or external evidence is missing.
- **Partially implemented:** some components exist but the end-to-end path is incomplete.
- **Blocked by owner-only prerequisite:** a human action or authorization is necessary; it must not be simulated.
- **Not implemented / long-term target:** no working implementation is evidenced yet.

A planned adapter, mock transport, provider label, local model, authored test, successful compile, prompt preview, PR or draft listing is not proof of a live capability.

## 2. Full-scope requirements matrix

| ID | Founding requirement | Existing implementation/evidence | Current status | Remaining acceptance |
|---|---|---|---|---|
| GOV-01 | Preserve the complete founding statement and long-term vision | Verbatim 30 Nov and 1 Dec directive records; permanent implementation target; AGENTS instructions | **Verified in bounded scope** | Keep records intact. Engineering documents may refine implementation but may not supersede the owner's directive. |
| GOV-02 | Maximum useful autonomy without routine prompting | Owner goal intake, goal lifecycle, plan/assignment lifecycle, console commands, owner controls and durable task records on integration branch | **Partially implemented** | Demonstrate plain-language goal → AI planning → capability routing → work → review → final evidence without repeated manual prompts. External/high-impact actions remain separately authorized. |
| GOV-03 | Exact permissions, least privilege, pause/stop and review | Owner/admin auth separation; enabled-state credentials and messages; source-bound runs/reviewer role; Stage 52 queue claims use operational worker-pause/emergency-stop gates; run handler rechecks assigned agent enabled state and registry-version snapshot before inbox processing; spend/data-sharing gates remain separate | **Verified for queue claim and bounded local message-processing boundaries; active-work cancellation and external action enforcement pending** | Prove cooperative cancellation for long-running provider/tool actions; apply permissions and revocation to every connector, product, publishing and finance operation. |
| AG-01 | Durable identities and specialized agents | Per-agent credentials; Stage 49 registry for nine identities; Stage 51 run snapshots role/registry version/provider/model/adapter/source; Stage 52 deterministic handler checks enabled identity and exact registry-version snapshot before processing correlated inbox messages; full suite **1,808 passed** on Python 3.11/3.12 | **Partially implemented; bounded worker identity enforcement verified, persistent specialist processes pending** | Implement an independently supervised process per specialist or a proven isolated worker identity, heartbeat, capability evaluation, health/recovery, resource limits and provider identity provenance. |
| AG-02 | Agents communicate and collaborate | Typed envelopes and durable ledger; authenticated enabled-state send/inbox/ack; Stage 51 source-run linking; Stage 52 queue-backed deterministic no-provider loop filters by exact run correlation/type, validates task context, acknowledges coordination notes, emits idempotent status replies and records immutable handling outcomes | **Verified in bounded deterministic no-provider worker scope; model-agent collaboration pending** | Run two independently reasoning model agents under separate runtime identities; exchange task results and critiques, preserve disagreement and provenance, and reach an auditable joint decision without relying on deterministic receipts as AI reasoning. |
| AG-03 | Plan, strategize, decompose and assign work | Owner goals/plans, dependency-aware development DAG, portfolio work items, source-bound run ledger, and Stage 52 queue-backed no-provider worker; enqueue still requires an owner API request | **Partially implemented; run/message worker path verified, automatic planning and assignment pending** | Connect goal planner and portfolio queue to select suitable enabled agents, build plans, create runs/messages and enqueue batches automatically; persist dependency scheduling, retries and final goal status without repeated owner prompts. |
| AG-04 | Durable shared memory and continuity | SQLite goal, message, proposal, spend, data-sharing, local-inference and audit ledgers | **Partially implemented** | Add provenance-aware memory retrieval, source links, retention/expiry, correction history, product boundaries and recovery/consistency tests. Separate ledgers alone are not collective memory. |
| FED-01 | Connect different AI vendors and route agents across them | Cloud adapters for OpenAI, DeepSeek and Groq; role-specific routing and common spend/data gates on development branches | **Implemented; live federation unverified** | Complete a synthetic/public task across at least two distinct vendors with verified provider/model identity, usage, rate-card settlement, latency, data-policy evidence, independent critique and evaluation. |
| FED-02 | Add Meta and future models as genuine integrations | Replaceable adapter architecture; no verified direct Meta API route in this MVP | **Long-term target; Meta direct integration not implemented** | Integrate only when an accessible, documented API and terms are verified. Attribute hosted Llama inference to the actual serving provider unless a direct Meta endpoint is proven. |
| FED-03 | Provider health, capability discovery, model selection and reliability | Read-only provider readiness inventory and route configuration; no-probe readiness snapshots | **Partially implemented** | Add explicitly authorized health checks, capability metadata, model versioning, circuit breaking/recovery, bounded fallback, quality/latency/reliability metrics and honest unavailable states. |
| FIN-01 | Budgets, rate cards, cost enforcement and usage accounting | Persistent spend ledger, reservations, settlement, time-aware DeepSeek pricing, owner APIs and shared council spend/data-sharing gates in candidate implementation | **Partially implemented; live controls not provisioned** | Configure exact current rate cards and all provider/model/project/task scopes; verify provider-side hard caps; test reserve-before-dispatch and crash-safe reconciliation with permitted receipts. No live spend is currently authorized. |
| FIN-02 | Provider privacy and data-sharing governance | Exact-payload grant ledger, scanner, provider/model/task/payload binding, owner review, deny-by-default routing | **Implemented in source; full live acceptance pending** | Prove policy on each provider/role/dispatch path; establish provider terms and retention; keep unapproved payloads local. |
| FIN-03 | Sustain the ecosystem through legitimate revenue and approved reinvestment | Product offer research, spend controls, business and revenue documentation | **Not operational** | Verify sale, fees/refunds/taxes, payout and bank credit; calculate net cash/runway; require scoped approval for reinvestment/upgrades. No income or self-funding is claimed. |
| RUN-01 | Persistent API, worker, database, health and lifecycle | One-process local API/worker/SQLite demo activation smoke passed; task/message/audit ledgers; shutdown checks | **Verified in local demo scope** | Prove restart persistence, queue/lease recovery, backup/restore, database recovery, readiness, clean shutdown and sustained runtime on the intended host. No hosted production service is established. |
| RUN-02 | Owner-facing natural-language command interface | Console supports goal create/list/status/events and owner lock/disconnect; durable goal intake | **Verified for goal intake only** | Connect ordinary-language commands to actual planners/agents and return task progress, artifacts, blockers and final evidence. Do not require re-entry of the founding prompt. |
| DEV-01 | Agents create software and repository changes | Proposal-only development orchestrator; strict manifests/path allowlists; immutable proposal artifacts; Stage 51 attaches proposals only when work item, pinned source SHA, assigned role and provider/model/adapter all match; immutable revision history and separate reviewer decision are recorded | **Partially implemented; provenance/review record verified, model-backed run and safe execution pending** | Connect a live but separately gated provider-backed agent proposal to the run lifecycle, then validate through the accepted target-host sandbox and owner review. Proposals remain inert; no unrestricted write or shell access. |
| DEV-02 | Safely execute and test generated code | Fixed-profile networkless OCI validator; hosted Docker smoke #31 and regression run #59; target-host harness/runbook | **Hosted acceptance verified; owner target host not accepted** | Select an owner-approved dedicated Linux host and pass target-host security acceptance. Test malicious path, stale source, network, resource exhaustion, cleanup and recovery. Production sandbox flags stay false. |
| DEV-03 | Source control, review, CI, provenance, reproducibility | GitHub PR workflow, immutable revisions, clean-source harness, artifact hashes and CI | **Partially implemented** | Obtain green required checks on current heads; establish protected integration/release policy, attributable evidence, SBOM/dependency controls, release manifests and rollback. A PR is not a release. |
| PROD-01 | Discover, build and maintain multiple products | Persistent product/work-item registry; Stage 51 run records bind product work items to exact registered source revisions and specialist agent/reviewer identities | **Partially implemented; work can be tracked but portfolio handoff not accepted** | Complete registration for every active product and prove the ecosystem worker autonomously selects, executes, reviews and completes a real product task under the accepted sandbox and owner gates. |
| PROD-02 | Build software, websites, games, data tools and services | Existing product code and development proposal engine | **Long-term product-factory target** | Establish specialist workflows, reproducible builds, UX/security/release checks, documentation, support and customer evidence per product. |
| MEDIA-01 | Create images, films, video, audio and marketing assets | Deterministic short-video planner; separate still-image renderer in PR #98; rights and offer docs | **Partially implemented; no general generative-media factory** | Integrate authorized generation/editing providers, modality-specific evaluation, asset/likeness/voice/music/font licensing, provenance, QC and export. Never describe templates or mockups as generative footage. |
| BIZ-01 | Research demand, competitors, pricing and opportunities | Research/claim ledger, evidence-linked review, offer research and product-readiness notes | **Partially implemented** | Agent-run source-grounded research with freshness, source quality, contradictions, customer interviews and willingness-to-pay. Category signals are not proof of demand for a specific offer. |
| BIZ-02 | Prepare and run sales, listings, outreach and support | Product listings/proposal drafts, sales playbooks and approval controls | **Prepared; not operational** | Build channel-eligible lead/reply/delivery workflows. Public posting, buyer messages, listing publication, contracts and advertising require exact-scope authorization. |
| BIZ-03 | Manage money and reconcile owner revenue | Spend/usage ledgers and revenue/payout documentation | **Not operational for owner revenue** | Reconcile gross receipts, fees, refunds, withholding/tax, FX, payout status and confirmed owner-account credit. No bank or identity data in chat/repo. |
| TOOL-01 | Integrate useful apps, plugins and external tools | Application/provider adapters and separately authorized workspace capabilities | **Partial; no general governed tool registry** | Add tool identity, scopes, data policy, health, cost, audit, revocation and approval class. No assumed access. |
| TOOL-02 | Execute non-code actions (accounts, publishing, ads, commerce) | Governance action classifications and owner approval ledger | **Policy/control foundation only** | Implement least-privilege connectors, exact target/payload/limit/expiry authorization, receipts and compensation. Account/KYC/contracts/payouts/banking remain human-confirmed. |
| IMP-01 | Build specialist agents and improve intelligence | Synthetic evaluation contracts, benchmark fingerprints, role prompts and evidence review | **Evaluation foundation only** | Run repeated/held-out benchmarks with quality, cost, latency, reliability and security metrics; prove measurable improvement before claiming a smarter agent. |
| IMP-02 | Self-maintenance, funding and upgrades | No autonomous account-upgrade or reinvestment authority | **Long-term target; not implemented** | Propose upgrades from verified net cash and measured benefit; owner approval, hard budget, renewal/cancellation and rollback required. Agents may not grant themselves privileges or modify safety policy. |
| SCALE-01 | Reliable operation and expansion | Local runtime, queue/ledger foundations, hosted CI and hosted sandbox smoke | **Prototype foundations only** | Prove production hosting, multi-instance coordination, observability, disaster recovery, incident response, capacity and unit economics before scaling. |

## 2A. Exact-head verification update — 1 December 2026

Stages 49 and 50 were validated on integration head `5a86e2d420aa557de70035f149ffffbe95aa5e4f`:

- Full repository suite: **1,779 passed** on Python 3.11 and **1,779 passed** on Python 3.12 ([CI #46693747519](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46693747519)).
- Ubuntu security regression: **221 passed**; Windows Ollama adapter: **37 passed**; Stage 48E focused: **20 passed**; broader Windows proposal/security regression: **225 passed** ([cross-platform #46693747715](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46693747715)).
- One non-failing Starlette/httpx TestClient deprecation warning appeared in each pytest group; GitHub runner actions also emitted Node.js runtime deprecation notices.
- These runs verify the tested code and its regression cases. They do **not** establish independent model agents, live vendor calls, end-to-end autonomy, production operation, product handoff, revenue, or full vision completion.

## 2C. Stage 52 no-provider worker verification update — 1 December 2026

The deterministic queue-backed agent-run worker was validated on exact source head `68e88c8a19d4af6a77dd2a1c6eb6d6148ba37848`:

- Full repository suite: **1,808 passed** on Python 3.11 and **1,808 passed** on Python 3.12 ([CI #46708359371](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46708359371)).
- Ubuntu security regression: **221 passed**; Windows Ollama adapter: **37 passed**; Stage 48E focused: **20 passed**; broader Windows proposal/security: **225 passed** ([cross-platform #46708359473](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46708359473)).
- Coverage includes deterministic task-context validation/mismatch blocking, coordination-note acknowledgement, idempotent queue batches, retry after the handling/ack transaction, supported message-type filtering, paused-identity rejection, and worker pause/emergency-stop claim gates.
- This does not prove continuous autonomous agents, model reasoning, model-to-model collaboration, automatic goal planning/assignment, production code execution, product handoff or revenue. The handler does not call a provider and does not execute code. A running managed worker service is still required to claim queued items.

## 2B. Stage 51 source-bound run/API verification update — 1 December 2026

The source-bound agent run ledger, owner control APIs, assigned-agent start/proposal/message APIs and dedicated reviewer API were validated on integration head `aaffb39453f5c99db4749f406fe0d3d185433e4b`:

- Full repository suite: **1,798 passed** on Python 3.11 and **1,798 passed** on Python 3.12 ([CI #46699335996](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46699335996)).
- Ubuntu security regression: **221 passed**; Windows Ollama adapter: **37 passed**; Stage 48E focused: **20 passed**; broader Windows proposal/security: **225 passed** ([cross-platform #46699336250](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46699336250)).
- These tests verify persistent records, HTTP authorization, source/proposal provenance checks, message correlation, reviewer-role separation and lifecycle behavior. They do **not** prove a continuously running agent worker, automatic goal-to-run assignment, actual model-driven review, multi-vendor federation, production code execution, product handoff or revenue.

## 3. Critical distinctions that must remain visible

1. **A local demo is not a provider-connected pilot.** The Ollama qwen3:1.7b adapter and owner-only endpoint were verified on the owner host, but remain isolated from the business gateway and worker. This does not prove OpenAI, DeepSeek, Groq, Meta or multi-provider collaboration.
2. **Configurable routing is not successful federation.** Adapter and role-routing source exists; no actual multi-vendor task trace with verified identities, costs, privacy grants and independent outcomes is evidenced.
3. **A typed message is not intelligent agent collaboration.** Authenticated messaging has focused owner-run tests; acceptance requires actual model agents using those identities and messages for a task.
4. **A proposal is not validated code.** The proposal engine returns inert files. Hosted OCI smoke validates a fixed repository-controlled profile; it does not authorize production execution or prove the owner-selected host safe.
5. **A product registry is not product handoff.** Product records must be demonstrated through actual delegation, source-bound artifacts, review and permitted validation.
6. **A listing or forecast is not revenue.** Only accepted orders, completed delivery, cleared payout and confirmed owner-account bank credit count at their respective stages.
7. **Self-improvement is measured, not asserted.** New agents, larger models, prompt changes or upgrades do not count without controlled evaluation and verified net benefit.

## 4. Milestone gates

### Gate A — Minimum local operating core
Requires persistent owner command intake; goal/task/plan; agent identity and authenticated messaging; API/worker/database lifecycle; status/health; audit; emergency pause; restart/backup/restore evidence; and a truthful capability report. Label it **local demo** until provider-backed agent collaboration is demonstrated.

### Gate B — Provider-connected collaboration
Requires at least two distinct vendor providers to complete one synthetic/public task through independently identified agents, with durable messages, exact provider/model identity, usage receipts, spend/data-sharing gates, independent critique, disagreement preservation, decision provenance and evaluation. Local Ollama alone cannot satisfy this gate.

### Gate C — Governed development operations
Requires an immutable source-bound proposal, path validation, owner target-host OS-enforced networkless validation, attributable test evidence, owner review, merge/publish boundaries, emergency stop and recovery. Host-shell fallback is prohibited.

### Gate D — Product portfolio handoff
Requires all active products to be registered and one end-to-end task selected, assigned, proposed, validated through the permitted path, reviewed and handed off by ecosystem agents. Routine product-completion responsibility moves to the ecosystem only after this gate.

### Gate E — Business and monetization pilot
Requires source-grounded opportunity selection, authorized channel activation, measured customer experiment, delivery and payout evidence, net-cash reconciliation and cost/runway reporting. The seven-day experiment starts only after the operational activation timestamp. Sales are not guaranteed.

### Gate F — Full ecosystem target
Requires evidence across all applicable rows: multi-vendor federation, specialist agents/tools, multimodal creation, product factory, governed business operations, verified net revenue, sustainable resource governance, measured self-improvement, availability and recovery. Completion is assessed against this matrix, not against Gate A or one successful pilot.

## 5. Immediate engineering sequence

This order accelerates useful activation without deleting later requirements:

1. Complete current-head full test validation of the provider-neutral development foundation and fix every actual regression.
2. Integrate durable agent identities, authenticated messages and bounded orchestration into one no-provider synthetic task flow; persist each transition and audit record.
3. Add a read-only capability/health report that separately identifies local model, cloud providers, tools, worker, sandbox, repository, publishing and finance states.
4. Prove API/worker restart, task recovery, pause/stop, backup/restore and owner review in one integrated runtime.
5. Configure exact provider spend/data-sharing controls, then prove a two-vendor synthetic/public task only when legitimate credentials and owner authorization are available. See [ADR-053](DECISION_LOG.md#adr-053--treat-groq-free-as-a-conditional-second-provider-pilot-path) for the conditional Groq Free candidate and its strict owner/setup gates; no provider is yet connected.
6. Complete dedicated target-host sandbox acceptance before executing generated code.
7. Pass product portfolio handoff, then let the ecosystem own routine product completion and subsequent market/revenue work.

No paid service, recurring infrastructure, public action, account creation/KYC, customer outreach, transaction, payout or account upgrade is authorized by this sequence. Such actions require the exact approval described in the permanent implementation target.

## 6. Change-control rule

Every material requirement change must identify the affected directive/acceptance row, explain whether it narrows scope or changes sequencing, record evidence and any required owner authorization, and update this matrix and stage index. Faster sequencing is allowed; deleting target capabilities, treating an unavailable provider as connected, weakening a safety gate, or declaring full completion from an intermediate milestone is not.
