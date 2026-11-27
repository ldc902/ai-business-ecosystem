# Implementation Roadmap

The project advances through evidence gates. A later phase must not be started merely because the earlier software was built; it starts when the earlier phase passes its acceptance criteria.

## Phase 0 — Foundation (starter 0.3.0)

Status: implemented locally; compile check and 28 automated tests passed. GitHub Actions status has not yet been verified.

Deliverables: four agent roles; provider adapter; parallel specialist analysis followed by critique and synthesis; SQLite task and audit history; default-deny governance; strict demo mode; bearer-key protection; Docker and CI configuration.

Acceptance:
- Python compile check succeeds.
- Pytest passes.
- Demo workflow persists a completed task.
- The production API fails closed when the API key is missing.

## Phase 1 — First vertical workflow: marketplace settlement reconciliation

Prototype implemented in 0.3.0: offline XLSX/CSV analyzer, synthetic example file, strict column recognition, buyer-PII header rejection, decimal money totals, duplicate/missing-row checks, and an explicitly inferred settlement formula.

It has not yet been tested against an actual seller export. Follow docs/OPPORTUNITY_001.md for interviews, real-file validation, and kill criteria. Do not create a public upload endpoint until privacy and legal design have been reviewed.

Acceptance:
- Validate the parser against at least three appropriately sanitized real exports.
- Reconcile the file totals against Seller Center and the Fees Explanation tab.
- Document unsupported layouts and avoid false-positive payout claims.
- Obtain two paid pilot customers before building a hosted dashboard.

## Phase 2 — Reliable agent runtime

Implemented in 0.2.2: strict fail-safe demo-mode parsing, bounded input sizes, a per-process concurrency limit on reviews, bounded provider timeouts, disabled automatic provider retries, and sanitized task failure metadata.

Deliverables:
- Connect at least two real providers and test provider/model routing.
- Add structured outputs with JSON schema validation and retry limits.
- Add per-task correlation IDs, provider latency, token accounting, and error traces.
- Add PostgreSQL persistence and a durable task queue.
- Add task timeout, retry policy, idempotency keys, and cancellation.
- Add source-backed research tools; every factual market claim must retain its source URL and retrieval date.

Acceptance:
- A failed agent can be retried without duplicating an external side effect.
- Every model call is traceable to one task and one provider.
- The runtime stops when its configured task-call or budget cap is reached.
- Research claims can be audited back to sources.

## Phase 3 — Governed tool execution

Deliverables:
- A tool registry with typed schemas and narrow permissions.
- Separate read-only, reversible-write, and consequential-action capabilities.
- Human approval records for account creation, public publishing, code pushes, purchases, legal commitments, and money movement.
- Secret storage outside source code and ordinary agent memory.
- Audit records for every tool invocation, approval, rejection, and result.

Acceptance:
- Agents cannot obtain unrestricted shell, browser, account, or financial access.
- Tool permissions are checked by code, not by prompt instructions alone.
- Duplicate payment/publishing requests are protected by idempotency controls.
- Approval is explicit, scoped, and recorded.

## Phase 4 — Opportunity discovery and validation

Deliverables:
- Research several customer segments and recurring problems.
- Collect independent evidence from public sources and, where permitted, customer conversations.
- Compare direct competitors, substitute solutions, pricing, reachable channels, and switching costs.
- Score opportunities with a documented rubric and explicit uncertainty.
- Design low-cost experiments before building a full product.

Suggested decision rubric (weights sum to 100%):

| Criterion | Weight |
|---|---:|
| Severity and frequency of customer pain | 20% |
| Evidence of willingness to pay | 20% |
| Reachable customer acquisition channel | 15% |
| Competitive differentiation | 10% |
| Delivery feasibility | 10% |
| Gross-margin potential | 15% |
| Legal, privacy, security and operational risk | 10% |

Score each criterion from 1 (weak) to 5 (strong), with evidence and confidence levels. Risk is scored inversely: a higher score means lower, more manageable risk.

Do not accept a high score when the underlying evidence is weak. A weighted score helps rank hypotheses; it does not prove demand.

## Phase 5 — First revenue experiment

Default strategy: start with a narrow productized service or workflow automation that can be delivered with substantial AI assistance, then productize the repeatable parts.

Possible revenue models to compare, not pre-approve:
- Fixed-price setup or implementation.
- Monthly service retainer.
- Subscription software.
- Usage-based pricing.
- Digital templates, datasets, or specialized tools.
- Carefully selected affiliate or licensing revenue.

Acceptance:
- A real customer completes a paid transaction.
- Delivery cost, acquisition cost, support burden, refunds and gross margin are measured.
- There is a credible reason to believe that the transaction can be repeated profitably.

## Phase 6 — Controlled scaling

Scale only after repeatable unit economics exist. Keep a cash reserve, reinvest from realized profit, and avoid buying additional AI subscriptions or infrastructure merely to increase the number of agents.

## Budget policy

The 10,000,000 VND figure is a potential maximum capital ceiling, not authorization to spend. Start with local development, demo mode, free tiers and customer research. Paid infrastructure, subscriptions, advertising, purchases, refunds and money movement require explicit authorization. Keep a ledger of all costs.

## Core metrics

Business: qualified leads, lead-to-paid conversion, collected revenue, refunds/chargebacks, retention, gross and contribution margin, customer acquisition cost and payback period.

Operations: cost per task, task success/retry rate, approval rate, tool errors, evaluation score and budget variance.
