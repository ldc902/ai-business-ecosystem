# Stage 04 — Durable work queue and autonomy bootstrap

**Date:** 28 November 2026  
**Status:** queue primitive implemented in the repository; worker/scheduler integration is not yet enabled.

## Why this stage exists

The existing orchestrator handles one API request at a time. Its in-process semaphore limits concurrent requests, but it does not persist queued work, recover after process restarts, fence stale workers, or retry an interrupted task. Those are foundational requirements before unattended operations can be considered.

This stage adds a standard-library SQLite queue primitive without provisioning cloud resources or enabling provider billing.

## Deliverables

- src/ai_company/work_queue.py: persistent work items with bounded payloads, unique idempotency keys, maximum attempts, delayed retry, atomic claiming, expiring leases, stale-worker fencing, terminal states, and safe cancellation of unclaimed items.
- tests/test_work_queue.py: deterministic tests for idempotency, completion, lease expiry, stale worker rejection, retries, max-attempt exhaustion, cancellation, payload validation, and bounds.
- docs/AUTONOMY_OPERATING_CHARTER.md: defines autonomous operating loops, permission classes, evidence integrity, privacy, budget policy, and escalation boundaries.

## State machine

pending -> running -> succeeded

running -> pending after a retryable failure and when attempts remain.

running -> failed after the final failed attempt or an expired final lease.

pending -> cancelled when cancelled before a worker claims it.

A worker may complete or fail a task only while it owns an unexpired lease. An expired worker cannot overwrite a newer worker's result.

## Queue invariants

1. One idempotency key refers to one immutable task type, payload, and retry policy.
2. Every task has a bounded JSON payload (128 KB) and 1–5 attempts.
3. Lease duration is 1–3,600 seconds.
4. Claims are serialized with SQLite BEGIN IMMEDIATE.
5. Retry errors are stored as short machine-readable codes, not arbitrary provider exception text.
6. Only pending work may be cancelled. Running work may have external side effects and cannot safely be assumed reversible.
7. The queue stores task metadata/results, not source seller workbooks, credentials, or raw buyer records.

## Explicit non-goals

- No scheduler or worker process is started by this module.
- No cloud database, paid service, API provider, or background automation is configured.
- No web research connector, publishing, outreach, email, purchase, or payment capability is added.
- SQLite is not a multi-replica queue. Before horizontal scaling, use PostgreSQL and a durable queue/worker architecture.

## Verification

Run:

    python -m pytest -q
    python -m compileall -q src tests

The queue is a tested building block, not proof of unattended operations. Stage 04 is complete only after worker registration, lease heartbeat, graceful shutdown, dead-letter visibility, scheduled task definitions, budget enforcement, and recovery tests are integrated.
