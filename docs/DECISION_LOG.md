# Architecture Decision Log

## ADR-001 — Bounded orchestration, not an uncontrolled swarm

A central orchestrator assigns bounded work to specialist agents. Independent work can run in parallel; a critic challenges proposals before an executive synthesizes a decision. This improves observability and limits coordination loops and token costs.

## ADR-002 — Provider adapter

Agent roles use a common provider interface with configurable base URLs and model IDs. OpenAI-compatible APIs reduce integration friction but do not guarantee identical feature semantics; each provider/model pairing must be tested.

## ADR-003 — SQLite and demo mode first

SQLite and deterministic demo responses permit workflow testing without API credits or cloud infrastructure. PostgreSQL and durable workers are prerequisites for multi-user production operations.

## ADR-004 — Default-deny consequential actions

The starter permits internal analysis and local artifacts. Publishing, repository writes, account creation, purchases, legal commitments, and financial transactions are not enabled. Prompt instructions alone are not a security boundary.

## ADR-005 — Revenue evidence before expansion

The first commercial objective is one validated, narrow offer, not a broad all-purpose AI platform. Product scope and spending must follow evidence of customer demand.

## ADR-006 — Deterministic money arithmetic before LLM explanations

The first commercial vertical begins as a local settlement reconciliation tool. Monetary parsing uses Decimal; the fee convention is inferred only when all required rows are complete and the sign convention is consistent. Variances are review flags, not proof of an error. LLMs are not used to calculate, infer, or modify financial totals.

## ADR-007 — Local-only processing until data and legal review

The first prototype reads seller-export files locally, refuses common buyer contact/delivery headers, does not persist source files or raw order IDs, and does not call provider APIs. Header checks are not a full privacy classifier. A hosted upload service or cross-border personal-data processing requires a separate security, privacy, contractual, and Vietnam legal review.
