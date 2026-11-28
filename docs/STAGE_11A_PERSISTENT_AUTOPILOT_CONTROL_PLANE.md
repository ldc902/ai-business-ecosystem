# Stage 11A — Persistent autopilot control plane

**Status:** merged via PR #92 into main as commit a005f50d74874d78af11038bcec9119a46e53e1e. Post-merge CI run 46130962531 completed successfully. The code is merged; the application-native worker is still not deployed or running.

## Objective

Reduce routine owner prompting by giving the application a durable, bounded daily operating cycle with an explicit pause control, persisted cycle history, and a status surface. This is an initial control-plane slice, not a claim that the ecosystem can independently run a business.

## Implemented in this branch

- `src/ai_company/autonomy.py` creates a durable SQLite control record and idempotent daily cycle ledger.
- `WorkerService` registers the allowlisted `autonomy_cycle` task and a 24-hour recurring schedule. The first occurrence is due one interval after the schedule is created; the durable scheduler coalesces missed occurrences rather than replaying a burst.
- A cycle inspects only aggregate counts and provenance/status metadata from the existing evidence store, claim ledger, work queue and schedule registry. Its result is bounded and persisted with a SHA-256 digest. It does not put source text into the cycle record.
- The deterministic recommendation distinguishes disputed claims, stale/unsubstantiated claims, missing public-source snapshots, recent evidence ready for triage, and normal source monitoring.
- The cycle does not call model providers, create or modify claims, contact customers, publish content, spend funds, or execute external writes.
- Owner-only endpoints use the separate `OWNER_ADMIN_API_KEY` boundary:
  - `GET /v1/owner/autonomy/status`
  - `GET /v1/owner/autonomy/cycles`
  - `GET /v1/owner/autonomy/events` (append-only pause/resume history)
  - `POST /v1/owner/autonomy/pause`
  - `POST /v1/owner/autonomy/resume`
- The ordinary authenticated `/v1/runtime/status` response includes aggregate autopilot status. The private console displays the state and the most recent cycle.

## Safety model

- The autopilot defaults to enabled only within the worker's existing allowlisted internal task boundary. The worker itself remains opt-in through the existing runtime configuration.
- Pause is durable across process restarts. Pause/resume events are append-only and attributable to the configured owner. Pause also prevents the cycle handler from loading evidence/claim metadata. Pause/resume is protected by the separate owner-admin authentication dependency; worker handlers do not receive owner approval credentials.
- Repeated execution for the same UTC date returns the existing cycle record. A queue retry or duplicate process poll cannot create a second cycle for that date.
- All model-provider calls remain at zero for this cycle. Demo mode and live-mode readiness checks are unchanged.
- Public-source snapshots remain labelled untrusted. A source-supported claim is not treated as truth-verified. Disputed, stale and unsubstantiated claims trigger human-review recommendations.
- This stage adds no external action executor, no autonomous outreach, no listing/publishing, no account access, no spending, and no financial operations.

## Tests expected

- Durable control default, pause/resume, skipped cycles while paused, same-date idempotency, date/queue validation, deterministic recommendation, and metadata aggregation.
- Worker integration confirms the recurring schedule is registered and a cycle completes without calling the provider gateway.
- API security confirms the ordinary application key cannot pause or resume autopilot; the separate owner key can.

## Runtime prerequisites and honest limitations

The merged implementation does not deploy the worker. A running single-instance worker with a persistent SQLite volume is required before any daily application-native cycle can execute. The existing worker is not safe to scale horizontally with SQLite. The owner must still review and configure hosting, secrets, TLS, backups and monitoring.

The daily ChatGPT repository-maintenance automation is a separate mechanism. It can continue preparing and reviewing repository changes, but it is not proof that this application-native worker is deployed.

This stage produces a deterministic operating snapshot, not an AI-generated strategic decision. It does not automatically interpret public-source prose, establish customer demand, replace buyer interviews, or autonomously choose product investments. Automated model synthesis requires a later design with explicit recurring provider-sharing consent, enforceable call/token budgets, data-minimization controls, and end-to-end tests; it remains disabled.

**No customer, buyer interview, sale, contract, revenue, live provider call, paid infrastructure deployment or unattended production operation is claimed.**
