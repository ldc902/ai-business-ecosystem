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
