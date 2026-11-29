# Implementation plan derived from the owner's directive

**Status date:** 2026-11-29  
**Source of truth:** [OWNER_DIRECTIVE_VERBATIM_2026-11-29.md](OWNER_DIRECTIVE_VERBATIM_2026-11-29.md)  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Implementation branch:** feat/multi-agent-openai-foundation  
**Target review window for the first revenue experiment:** 2026-11-29 through 2026-12-06

This plan converts the owner's requested outcomes into small, reviewable engineering and business stages. It is a plan, not a claim that the listed capabilities, revenue, provider relationships, or external permissions already exist.

## 1. Product and operating objective

Build a governed multi-provider AI business system that can research, plan, develop, evaluate, package, and operate commercial software and services. Agents may specialize by role and provider, exchange structured proposals, challenge one another, and produce decisions with evidence, confidence, assumptions, and recorded dissent.

The system should pursue:
1. A near-term, verifiable first paid customer and a repeatable delivery process.
2. Recurring-revenue products where ongoing customer value justifies a subscription or service fee.
3. A provider-neutral AI platform that can add and replace inference providers without creating separate privacy, spend, or safety boundaries.
4. Cross-platform delivery through documented APIs and portable web, CLI, and deployment packages where technically justified.

"Human-like" is interpreted as coordinated, role-specialized software agents. It is not a claim of consciousness, emotions, independent legal personhood, or unrestricted agency. Consensus is not a vote that makes an unsupported claim true: decisions must retain source provenance, uncertainty, conflicts, and minority objections.

## 2. Execution principles and non-negotiable boundaries

- **Evidence before claims:** distinguish source code, tests defined, tests actually executed, accepted releases, published offers, orders, cash received, and profit. Never report one as another.
- **One shared control plane:** all provider routes and agent roles must use the same privacy/data-sharing checks, exact request authorization, spend reservation, rate-card snapshot, usage reconciliation, audit trail, and kill switch.
- **Fail closed:** unknown provider identity, endpoint, model, price, usage, authorization, or settlement state blocks dispatch or leaves the reservation unresolved for reconciliation. No hidden provider fallback or automatic retry of ambiguous calls.
- **Least privilege:** coding agents can propose patches; tests run in an isolated environment; review and merge are separate permissions. Business agents cannot silently gain payment, account, publishing, or deployment authority.
- **Human approval gates:** account creation and KYC, accepting contracts, external buyer communications, publishing commercial claims or media, connecting financial accounts, paying for services, changing budgets, transferring funds, and production deployment require explicit owner action/approval. Do not request passwords, OTPs, full card data, or bank credentials in chat.
- **No assumed funding:** the owner's mention of up to 10 million VND is an offer to be requested, not a budget, payment method, or authorization to spend. Current spend remains zero unless an explicitly approved budget is configured.
- **Privacy and rights:** collect only the data needed for the task; obtain the required customer/data-sharing permission; track licenses and provenance for text, images, voices, music, video, code, and datasets.
- **No revenue guarantee:** a one-week first-revenue target is a time-boxed experiment, not a promise. A listing price, marketplace asking price, proposal, impression, or invoice is not revenue; revenue means cleared customer payment, and profit subtracts costs and fees.

## 3. Stage plan

Each stage should be delivered as a small, reviewable change. Do not start a later stage by assuming an earlier gate passed.

### Stage 0 — Preserve the owner's requirements
**Status: completed in this branch.**

- Store the owner directive verbatim, retaining paragraph order and wording.
- Keep interpretation and engineering decisions in a separate document so the source statement is never silently edited.
- Link both documents from the active development PR.

**Exit evidence:** verbatim source file exists on the feature branch and is readable from GitHub.

### Stage 1 — Restore trustworthy test and release evidence
**Priority: immediate.**

- Use the current-branch grouped procedure in [Stage 16 — current-branch offline validation](STAGE_16_CURRENT_BRANCH_VALIDATION_RUNBOOK.md), plus the Stage 12G local runbook for environment setup.
- Resolve why GitHub Actions jobs terminate before runner allocation. Inspect available no-cost validation options; do not bypass billing controls or change payment/budget settings.
- Run focused tests first, then the full suite when a runner is legitimately available.
- Record commit SHA, Python versions, exact command, exit code, test count, and logs. If nothing executed, record "not run".
- Check packaging, CLI installation, dependency locking, security scans, and release artifacts.

**Exit gate:** a human- or runner-executed, attributable test report for the exact reviewed commit. Merely defining tests is not a pass.

### Stage 2 — Complete the shared AI control plane
**Priority: before any live multi-provider benchmark or customer-data call.**

- Verify that the business council, development agents, evaluation runner, and future product agents all pass through the same guarded provider path.
- Test per-provider, per-model, per-project, per-task, and global spend caps; reserve-before-send; rate-card version snapshots; cache pricing where relevant; settlement; ambiguous timeout handling; and manual reconciliation.
- Verify provider endpoint and returned-model identity, data-sharing grants tied to the exact payload/provider/model/task/role, expiry, one-use semantics, and prompt-size bounds.
- Preserve and test the two existing purpose-specific consent contracts rather than pretending they are one interchangeable grant: the business council uses a short-lived review grant scoped to public business information with approved role/provider/model routes, byte/use ceilings, and per-send payload hashing; development agents use a pre-authorized exact-prompt fingerprint bound to task/provider/model. Both are fail-closed, but their approval semantics differ. Stage 2 must either preserve both behind one typed policy interface or explicitly migrate them with compatibility and revocation tests; it must never broaden either grant to make integration easier.
- Add a global disable switch and a safe operator view of reservations, calls, usage, and unresolved states.
- Keep Meta/Llama attribution honest: distinguish the model family from the company actually hosting and serving inference. Add a direct Meta route only after official endpoint, terms, identity, pricing, and tests are verified.

**Exit gate:** offline adversarial tests prove all routes share the same privacy and spending boundary; no unknown-price or unapproved prompt can dispatch.

### Stage 3 — Build a compact synthetic benchmark
**Priority: after Stage 1 and the offline portion of Stage 2.**

Create a versioned, deterministic suite with small representative cases:
- factual extraction against supplied evidence;
- strict JSON/schema generation;
- instruction following and constraint retention;
- code patch proposal and regression reasoning;
- research synthesis with source attribution;
- safe refusal and secret/PII handling.

Score correctness against explicit assertions, not model popularity or majority vote. Report quality only for completed responses and dispatch reliability across all planned calls. Track latency and token usage separately. Estimate money cost only from exact provider/model rate-card and settled usage. Keep benchmark prompts synthetic until customer data authorization is in place.

**Exit gate:** repeated offline fake-provider runs are deterministic and reports are reproducible from suite and case fingerprints.

### Stage 4 — First-week revenue experiment: CSV Schema Guard
**Target window: 2026-11-29 to 2026-12-06. Not a revenue guarantee.**

The repository's current first-sale priority is the narrow CSV Schema Guard local setup service, not generic data cleaning:
- one customer-provided CSV feed and an agreed schema baseline;
- one local scheduled monitor on a supported machine;
- non-overwriting, private drift reports;
- documented exit codes, setup, troubleshooting, and handoff;
- clear scope, exclusions, data retention, and acceptance checks.

Tasks:
1. Re-verify the current product and packaged installation at the exact release commit.
2. Run baseline, unchanged-file, added/missing/renamed-column, type-drift, invalid-input, permissions, scheduler, and report-collision tests on supported operating systems.
3. Prepare a sample using synthetic data; never use a real customer feed without permission.
4. Finalize a plain-language offer, realistic setup requirements, support boundaries, and price hypothesis. Treat the current US$39 idea as unvalidated until a buyer pays.
5. Prepare an onboarding checklist, customer consent/data-handling statement, invoice/receipt workflow, and delivery acceptance record.
6. Evaluate no-cost acquisition routes first. Paid marketplace credits, ads, boosts, subscriptions, and API usage are excluded unless separately approved.
7. Stop at any account/KYC, contract, listing-publication, buyer-message, payout-configuration, or payment step that requires the owner. Provide the exact action needed and why; do not fabricate an account or payout route.

**Success evidence:** a real customer accepts the scope, receives the service, and cleared payment is verified. Report the amount, fees, direct costs, and net result separately. If no customer pays by 2026-12-06, publish the measured funnel blockers and revise the offer rather than claiming success.

### Stage 5 — Make the first offer repeatable
**Priority: only after the first delivery has passed acceptance.**

- Convert setup steps into a versioned onboarding flow and customer-specific configuration.
- Add safe schedule monitoring, alerting, backups, retention controls, diagnostics, and documented upgrade/rollback procedures.
- Explore recurring monthly pricing only where continued monitoring, reporting, support, or additional feeds create measurable ongoing value.
- Define service-level boundaries and cancellation/data-export behavior before calling it a SaaS.
- Keep local-first mode available so customers are not forced to upload sensitive files.

**Exit gate:** at least one end-to-end delivery is reproducible, supported, privacy-reviewed, and has measured delivery cost and support burden.

### Stage 6 — Add the creative/media business line
**Priority: after its separate capability and rights gates pass.**

- Distinguish planning packs, deterministic motion graphics, and actual generative media. Never market one as another.
- Validate a production workflow with buyer-supplied or properly licensed assets, a rights register, disclosure requirements, platform format checks, human visual/audio QC, and revisions policy.
- Integrate a generative provider only through a verified API, exact customer grant, approved price card, cost cap, and usage reconciliation.
- Start with a narrowly scoped paid pilot; do not purchase credits, API top-ups, subscriptions, or publish unverified performance claims without approval.

**Exit gate:** output quality, asset rights, actual generation method, cost, and customer acceptance are all documented.

### Stage 7 — Evaluate additional business models
**Priority: research first; launch only after a small validation test.**

Compare, with current evidence and a written unit-economics model:
- CSV monitoring and data-quality subscriptions;
- vertical workflow automation and integration services;
- developer tools and small cross-platform SaaS;
- licensed content/media production;
- marketplace products and services, including Dropmax-like models only after seller eligibility, inventory/supplier reliability, returns, tax, and Vietnam/international payout rules are independently verified.

Use a common decision record: target buyer, painful problem, alternatives, evidence of willingness to pay, acquisition channel, price, gross margin, delivery/support hours, compliance/rights risk, and smallest reversible experiment. Do not launch multiple unvalidated offers merely to appear diversified.

### Stage 8 — Expand the AI federation and specialist agents
**Priority: long-term.**

- Add specialist agents for research, sales analysis, product management, coding, testing, security, finance operations, customer support, and media QC.
- Define typed inputs/outputs, narrow tools, task budgets, deadlines, provenance, escalation, and evaluation datasets for each agent.
- Use independent review and recorded dissent; a council recommendation does not itself authorize execution.
- Add providers/models only after endpoint, legal/terms, security, model identity, data residency, pricing, and failure behavior are tested.
- Keep cross-provider abstraction, but do not hide vendor-specific request/usage semantics.

**Exit gate:** measurable improvement over the current baseline on task-specific benchmark suites, with reproducible evidence and no weakened safety controls.

### Stage 9 — Production operations and international expansion
**Priority: only after a validated product and repeatable first sales.**

- Select hosting, monitoring, backups, incident response, access controls, and disaster recovery based on real demand and cost.
- Evaluate payment processors and payout paths available to a Vietnam-based business using official eligibility, KYC, fees, currencies, settlement and tax documentation.
- Require owner completion of any identity, bank, legal, tax, contractual, or financial-account action.
- Publish only after owner approval and after claims, pricing, privacy, support, refunds, and rights have been checked.
- Track gross receipts, refunds, payment fees, compute/API costs, taxes, contractor costs, and net cash separately.

**Exit gate:** production runbook, legal/financial setup, owner-approved external accounts, tested payouts, and a measured operating margin.

## 4. Immediate next actions

1. Verify the two Stage 0 documents on the branch and update PR #101 with their links.
2. Audit the exact current branch source against its documentation; reconcile stale PR text rather than assuming historical descriptions are still accurate.
3. Inspect the CI runner block and local validation runbook; do not alter account billing.
4. Inspect the shared provider gateway and tests for any path that bypasses privacy or spend guards.
5. Keep the benchmark and CSV product on synthetic/local data until Stage 1–2 evidence is complete.
6. Produce an owner-action notice only when a concrete account, publication, contract, payment, or deployment gate is reached.

## 5. Current verified state and limitations at plan creation

- Active work is on draft PR #101, branch feat/multi-agent-openai-foundation; base branch is main.
- At the time this plan was prepared, PR #101 reported head bbb585a471992b88ccfca4e926c14fda9da82c53 and base SHA de985523603b54c7a47bea64ee977550558ed422.
- The PR description reports a blocked Actions runner allocation: recent jobs ended before test steps ran. Test definitions and source inventories must not be described as passing tests.
- No live model request, provider API credential, customer-data dispatch, purchase, paid API usage, account/KYC action, commercial listing publication, deployment, or payment is claimed here.
- No revenue is verified. The first-week goal is an experiment with a deadline, not a guaranteed result.
- The owner's statement that the AI ecosystem belongs to the AI does not transfer legal ownership, financial authority, account access, or human approval rights. The repository remains under the owner's control.

## 6. Decision log format for future stages

Every substantive product or architecture decision should record:
- decision ID, date, owner/agent roles, and affected commit;
- problem and options considered;
- evidence and source URLs/data dates;
- assumptions, uncertainty, risks, dissent, and rejected alternatives;
- security/privacy/rights and spend implications;
- human approval required (yes/no), exact approver action, and state;
- acceptance criteria, tests executed, and rollback plan;
- outcome: proposed, approved, implemented, verified, released, or retired.

This keeps the long-term goal ambitious while making every implementation step testable and accountable.
