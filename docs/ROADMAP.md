# Implementation Roadmap

The project advances through evidence gates. A phase starts only after the prior phase meets its acceptance criteria.

## Phase 0 — Foundation (starter 0.2)
Status: implemented; local compile check and 12 automated tests passed.

Deliverables: four agent roles; provider adapter; parallel specialist analysis followed by critique and synthesis; SQLite task and audit history; default-deny governance; demo mode; bearer-key API protection; container and CI configuration.

## Phase 1 — Reliable agent runtime

Implemented in starter 0.2.2: strict fail-safe demo-mode parsing, bounded input sizes, a per-process concurrency limit on reviews, bounded provider timeouts, disabled automatic provider retries, and sanitized task failure metadata.
- Connect at least two real providers and verify role routing.
- Add structured outputs, schema validation, bounded retries, deadlines, and cancellation.
- Add provider latency, token accounting, correlation IDs, and traceable errors.
- Migrate task storage to PostgreSQL and add a durable task queue.
- Add source-backed research tools; factual claims must retain their source URLs and retrieval dates.
Acceptance: every model call is traceable; failures are retryable without duplicated side effects; configured budgets halt work.

## Phase 2 — Governed tool execution
- Add typed tool contracts with narrowly scoped permissions.
- Separate read-only, reversible-write, and consequential-action capabilities.
- Record approvals and outcomes for account creation, publishing, code pushes, purchases, legal commitments, and financial operations.
- Store secrets outside source code and ordinary agent memory.
Acceptance: tool permissions are enforced in code; no unrestricted shell, browser, account, or financial access is available to agents.

## Phase 3 — Opportunity discovery and validation
Research specific segments and recurring problems; compare competitors, substitutes, pricing, channels, and switching costs. Record evidence and uncertainty separately. Score opportunities from 1 (weak) to 5 (strong) using these weights:

| Criterion | Weight |
|---|---:|
| Severity and frequency of customer pain | 20% |
| Willingness-to-pay evidence | 20% |
| Reachable acquisition channel | 15% |
| Competitive differentiation | 10% |
| Delivery feasibility | 10% |
| Gross-margin potential | 15% |
| Manageable legal, privacy, security and operational risk | 10% |

A weighted score ranks hypotheses; it does not prove demand. Before a substantial build, identify a narrow segment, gather independent buyer evidence, obtain a concrete buying signal (preferably a paid pilot), and test realistic unit economics.

## Phase 4 — First revenue experiment
Prefer a narrow productized service or workflow automation that can be delivered with AI assistance, then productize repeatable parts. Compare fixed-price setup, monthly retainer, subscription, usage-based, digital products, licensing, and carefully selected affiliate models. Acceptance requires actual collected revenue and measurement of delivery cost, acquisition cost, support burden, refunds, and gross margin.

## Phase 5 — Controlled scaling
Scale acquisition and automation only after repeatable unit economics exist. Reinvest only from realized profit, preserve a cash reserve, and expand products only when the first business has an operating baseline.

## Budget policy
The 10,000,000 VND figure is a potential maximum capital ceiling, not an instruction to spend. Start with local development, demo mode, free tiers, and customer research. Require explicit authorization for paid infrastructure, subscriptions, advertising, purchases, refunds, and money movement. Keep a ledger of costs and preserve a cash reserve.

## Core metrics
Business: qualified leads, lead-to-paid conversion, collected revenue, refunds/chargebacks, retention, gross and contribution margin, CAC and payback period.
Operations: cost per task, task success/retry rate, approval rate, tool errors, evaluation score, and budget variance.
