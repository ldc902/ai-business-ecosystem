# AI Ecosystem bootstrap and product handover — 30 November 2026

Status: active implementation directive. This replaces the earlier product-first pause. The immediate goal is a minimum governed ecosystem that can take ownership of the existing product backlog, then continue its development. It is not a claim that the system is already deployed or earning revenue.

## Current repository assets to reuse

The repository already contains substantial pieces; do not rebuild them:
- Durable SQLite work queue, allowlisted worker service, scheduler, health/heartbeat reporting, and a read-only autopilot control plane on main.
- Exact-scope approvals, owner-admin authentication, privacy/data-sharing ledgers, spend reservations, rate cards, usage reconciliation, and default-deny paid provider controls.
- On PR #101: four-role development contracts (architect, implementer, test engineer, reviewer), bounded dependency DAG, provider-neutral development orchestrator, OpenAI Responses adapter, OpenAI-compatible DeepSeek/Groq routes, proposal validation, and owner-only exact-prompt preview.
- Existing products and work branches: CSV Schema Guard (#108), CSV Quality (#100), Creative Pack (#98), Windows runner follow-up (#105), and seller/offer documentation (#107).

## Important gap before product handover

The current development orchestrator is explicitly a proposal engine:
- It can produce bounded code-change proposals.
- It has no filesystem writer, isolated test executor, GitHub branch/commit client, or deployment capability.
- The owner-only API exposes prompt preview, not a durable autonomous product-development run/execute cycle.
- The runtime worker is not proven deployed or running.
Therefore do not claim product development has already been transferred. The bootstrap must implement and validate the missing development lifecycle before marking handover complete.

## Minimum bootstrapped ecosystem

### 1. Persistent portfolio and product backlog
Create a durable registry for products and work items. Each product record must include product ID, repository, PR number, branch, base commit SHA, owner, lifecycle status, supported platforms, and release blockers. Each work item must include task ID, product ID, objective, acceptance criteria, path allowlist, dependencies, priority, idempotency key, state, and append-only event history.

Seed the initial backlog from existing branches:
- CSV Schema Guard: PR #108; verify exact current head before acting.
- CSV Quality: PR #100; current Patch 02 is the candidate in its latest PR comments; verify hash and head before applying.
- Creative Pack: PR #98; preserve the distinction between deterministic/template-based media and model-generated footage.
- Supporting offer/Windows runner tasks: PR #107 and #105, each independently gated by verified product scope.

### 2. Development-agent execution lifecycle
Reuse the existing four-role orchestrator. Add a durable lifecycle:
queued → planning → proposal_ready → validation_running → validation_passed or validation_failed → owner_review → accepted or rejected.
Keep failed/blocked/rejected transitions explicit and auditable. Never silently retry an ambiguous provider call.

The missing execution layer must:
- Apply model-proposed text changes only inside a temporary, isolated worktree and only within the task's path allowlist.
- Reject symlinks, path traversal, reserved/control-plane files, oversized patches, binary files, and case/Unicode path collisions.
- Run only predeclared test commands and paths; never run model-provided shell commands.
- Capture test output with strict byte/time limits and sanitize secrets before persistence.
- Keep the original branch and working tree unchanged during proposal/validation.
- Generate a reviewable patch/diff with source head, task ID, content hashes, acceptance criteria, and test evidence.
- Require owner review before pushing or merging; the system may prepare a commit/PR proposal but may not bypass review or branch protections.

A production sandbox is not yet present. Do not label a temporary directory as a secure OS sandbox unless network, filesystem, CPU, memory, and process isolation are actually enforced. Until then, keep execution to offline tests in a separate disposable worktree with no provider credential environment variables.

### 3. Provider federation and AI council
Current working provider routes in the development factory are OpenAI, DeepSeek, and Groq. Meta/Llama is not a direct provider route merely because Meta publishes the model. Add it only after an actual official or verified inference endpoint, adapter, usage normalization, pricing, terms, and data-sharing boundary are implemented. Record model publisher separately from inference provider.

Each provider invocation must pass through:
- Exact task/provider/model/prompt hash/byte-bound data-sharing grant.
- Common-pattern secret/PII screening.
- Exact provider/model active rate card.
- Per-call, daily, monthly, provider, project, and task spending limits.
- Reservation, durable usage receipt, settlement/reconciliation, and no automatic retry after ambiguous dispatch.

Default state remains demo mode and deny-all provider spend. No live call may be enabled by merely adding an API key.

### 4. Minimum business operations
The first business experiment should use already-developed products, not invent a new platform:
- Offer the locally executed CSV validation/quality setup service as a fixed, bounded paid pilot only after the exact deliverable build is verified.
- Use Creative Pack for synthetic/sample content and a truthful listing only after a reproducible cross-platform build and human visual/rights review.
- Run research and proposal drafting internally. The owner must create/verify marketplace accounts, complete KYC/tax, approve listings and buyer messages, accept contracts, and confirm payout setup.
- International payment routes require an owner-held, legally supported payout method. Do not open accounts, provide false residency, bypass KYC, or move funds on the owner's behalf.

A first paid receipt within roughly one week is a goal, not a guarantee. Revenue is counted only when platform funds clear; profit subtracts fees, refunds, taxes, and operating costs.

## Human-action boundary

Require owner action for provider/account creation, API key entry, marketplace KYC/tax/terms, listing publication, buyer communications, accepting contracts, bank/payout setup, changing limits, paid subscriptions, purchases, external deployment, public release, and any transfer of money. Never request passwords, OTPs, full payment-card data, or full bank credentials in GitHub or chat.

## Current bootstrap phases

1. **Record and govern:** preserve the two exact current owner prompts; remove superseded reminder documents from active branches; publish this plan.
2. **Run locally in demo mode:** verify API health, readiness, durable queue, single-instance worker, database persistence, pause/resume, and backup/restore. No provider or external side effects.
3. **Own the product backlog:** create the durable product/work-item registry, seed PR #108/#100/#98, and expose owner-only status/transition APIs.
4. **Delegate development:** connect queued work to the four-role orchestrator. Generate proposals only after exact grants and spend authorization; default deny.
5. **Validate proposals:** add disposable worktree execution and predeclared offline tests with bounded resources. Return patch + test report for owner review.
6. **GitHub handover:** after local validation, prepare branch/PR updates using least-privilege GitHub integration. Require owner review before push/merge if authenticated actions or branch protection require it.
7. **Revenue trial:** let the ecosystem prepare offer assets, content, and pipeline research; request human approvals for all external business actions.
8. **Expand only after evidence:** add Meta or other providers, hosted multi-instance services, subscriptions, and new products only after adapter, pricing, security, and demand validation.

## Acceptance criteria for ecosystem product handover

The ecosystem may take responsibility for ongoing product development only after:
- The local application and one persistent worker start from documented commands and survive restart with queue state intact.
- The registry contains the existing product portfolio and records source branch/head SHAs.
- A synthetic task completes the full queue → agent proposal → isolated validation → human review cycle with no live provider call and no network access in the test executor.
- A malformed or unauthorized proposal is rejected; protected files and paths remain unchanged.
- Spend and privacy gates deny by default and correctly enforce exact-grant authorization when configured with test ledgers.
- Every task and state transition is auditable and recoverable after restart.
- Human-only actions remain unexecutable by agents without explicit scoped authorization.

Until those gates pass, this is a bootstrap in progress—not an operating autonomous business and not evidence of revenue.


## 2026-11-30 revenue and payout route correction

**Experiment window:** 30 November–7 December 2026. The objective is to secure a legitimate paid pilot or funded milestone by 7 December where feasible. A cleared bank deposit within seven calendar days is not guaranteed; platform review, customer approval, KYC, payout activation, and bank settlement can extend beyond the experiment window.

### Primary short-term route: Upwork fixed-scope service

Upwork's official Direct to Local Bank page lists **Vietnam (VND)** as a supported country/currency. Upwork states that the withdrawal method takes **three days to activate**, Direct to Local Bank costs **US$0.99 per withdrawal**, and a withdrawal should arrive within **four days** once configured. The beneficiary name must match the freelancer's verified name. Vietnam's listed withdrawal limit is US$11,000. Sources: [Direct to Local Bank setup and country list](https://support.upwork.com/hc/en-us/articles/211063888-How-to-withdraw-earnings-with-Direct-to-Local-Bank) and [fees, limits and timing](https://support.upwork.com/hc/en-us/articles/211060578-What-are-the-fees-limits-and-timing-of-Direct-to-Local-Bank-payments).

Upwork's fixed-price/project-catalog earnings generally clear **five days after the client approves the milestone**, while hourly earnings follow a different weekly schedule. Upwork's freelancer service fee is **0%–15% per contract** and is shown before proposal submission/offer acceptance. Sources: [Getting paid](https://support.upwork.com/hc/en-us/articles/211060918-How-to-get-paid-on-Upwork) and [Freelancer Service Fee](https://support.upwork.com/hc/en-us/articles/211062538-Learn-about-the-Freelancer-Service-Fee). Therefore the first-week metric is a funded contract/milestone or a client-approved paid pilot—not a promised bank settlement by 7 December.

**Offer hypothesis (not validated market pricing):** “CSV Health Check & Schema Drift Diagnostic” as a fixed-scope pilot. Deliver a schema/profile report, malformed-row and null-rate summary, reproducible validation configuration, and a short handover. Keep customer data local by default; do not send customer CSVs, samples, credentials, or personally identifying data to a model provider without a separate exact-scope grant. Offer scope, limits, and price must be confirmed against the actual tested build before listing. A possible introductory price can be A/B tested; do not claim demand or earnings in advance.

**Revenue models to test in sequence:** (1) one-time paid diagnostic/setup; (2) a recurring customer-run monthly schema-drift review/support plan only after the repeatable workflow is validated; (3) a downloadable schema/rules/template kit for self-serve buyers; and (4) Creative Pack short-form content as an organic lead funnel after visual and rights review. Do not create four unfinished products at once. The first week focuses on one sellable service and one measurable paid milestone.

### Secondary self-serve route: Gumroad

Gumroad's current payout table includes **Vietnam with VND local-bank payout**. Standard payouts require at least **US$100**, sales on weekly/monthly/quarterly schedules have a **seven-day holding period**, and bank processing can take **2–7 business days**. Gumroad requires a government-issued photo ID and proof of residence (or business registration) for prompt payout. Sources: [Getting paid](https://gumroad.com/help/article/13-getting-paid) and [Payout settings/KYC](https://gumroad.com/help/article/260-your-payout-settings-page). This makes Gumroad useful for a downloadable product after the service offer is ready, but it is not the primary route for cash reaching a bank within the first week.

Fiverr may route withdrawals through Payoneer, but availability is country-dependent; Vietnam eligibility must be verified in the seller's own account before relying on it. Source: [Fiverr withdrawal methods](https://help.fiverr.com/hc/en-us/articles/360010530058-Withdrawing-your-earnings-managing-payout-methods). Do not use Dropmax or another intermediary until official payout eligibility, merchant-of-record responsibilities, fees, refund rules, and Vietnam bank settlement are verified.

### No international card

An international credit card is **not required for the Upwork Direct to Local Bank payout rail** or for Gumroad's listed Vietnam local-bank payout. These rails require a real bank account in the seller's own legal name, bank details/codes, and any requested KYC/tax verification. A domestic card number is not a bank account number: enter only the bank account information in the platform's secure payout settings. Never place bank details, card data, passwords, or OTPs in chat, GitHub, logs, or source code.

### Human action gates and no-spend limits

The owner must personally complete any marketplace account creation, identity/tax/KYC checks, terms acceptance, verified profile, bank payout entry, proposal submission where the platform requires human attestation, listing publication, client messages, contract acceptance, milestone acceptance, and all payment confirmations. Agents may prepare draft copy, code, analysis, and checklist materials, but may not impersonate the owner or bypass platform controls. No paid Connects, subscription, ad spend, API overage, marketplace fee, or other purchase is authorized by this plan. Use free/organic channels until a specific spend is separately approved.

### Readiness and success measures

- By 2 December: verify the offer can be delivered end-to-end using synthetic data and a clean customer-safe build; prepare listing copy and one sample report.
- By 4 December: prepare a profile/offer package and an outreach shortlist; any account, KYC, bank, or publication step is reported to the owner for human completion.
- By 7 December: target one funded pilot/milestone or clearly record zero conversions and evidence explaining why. Record views, qualified inquiries, proposal responses, conversion, gross amount, platform fee, refund/chargeback risk, and cleared payout separately.
- Never describe a proposal, order awaiting approval, platform balance, or pending withdrawal as money already received.

This is a time-boxed experiment, not a revenue forecast or guarantee. The product must pass its own release gates before being sold as production-ready.
