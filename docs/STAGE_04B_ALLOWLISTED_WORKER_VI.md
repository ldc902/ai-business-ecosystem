# Stage 04B — Allowlisted queue worker runtime

**Date:** 28 November 2026  
**Status:** worker library implemented; no worker process or scheduler is deployed or running.

## Purpose

Stage 04A added durable task records and lease-based claims. This stage adds a small execution runtime that can process only task types explicitly registered by application code.

It is deliberately a library, not a deployed daemon. No process starts automatically, and no external action handler is registered.

## Design

- `HandlerRegistry` stores an explicit mapping from a validated task type to an async Python handler.
- Duplicate handler registrations, invalid task names, and synchronous handlers are rejected.
- `QueueWorker.run_once()` claims one item, resolves only the registered task type, runs it with a maximum execution time, and stores its result through the queue's current lease.
- The worker renews its lease at a bounded heartbeat interval while the handler is still running.
- If the lease expires or is claimed by another worker, the stale handler is cancelled and cannot commit a result.
- If a handler times out or raises, only a short machine-readable error code is stored. Arbitrary exception text is not persisted.
- `run_forever(stop_event)` stops taking new work after a shutdown event. A running task is allowed to complete within its configured timeout; abrupt process cancellation leaves the lease to expire for recovery.

## Hard boundaries

The registry must contain only explicitly reviewed internal, reversible, idempotent handlers. Do not register:
- public publishing or outbound messages,
- email or social-network outreach,
- account creation or permission changes,
- code pushes or Cloudflare/Railway mutations,
- purchases, paid subscriptions, refunds, or money movement,
- seller file ingestion or private personal-data processing.

A lease prevents stale workers from overwriting queue state; it cannot roll back an external side effect. Therefore external-write handlers require the separate governed tool executor, a scoped approval record, an idempotency strategy at the destination, and a verified audit result. Those components are not present yet.

## Limits

- Single-node SQLite only; do not run multiple replicas against this database.
- No scheduler, cron integration, hosted worker, service manager, or Railway resource is provisioned.
- No worker credentials or paid model providers are configured.
- A task is not executed just because it exists in the queue. A process must be started by an operator or a future supervisor.
- Provider/network research is not available through this worker runtime yet.

## Verification

The tests cover:
- successful execution of a registered async handler,
- rejection of unknown task types,
- retry behavior and safe error storage,
- lease heartbeat during a long-running handler,
- timeout handling,
- duplicate/invalid handler registration,
- constructor bounds,
- lease extension and stale/expired worker fencing.

Run `python -m pytest -q` and `python -m compileall -q src tests`.

## Remaining Stage 04 work

Before treating this as an unattended runtime, add a process entry point with a controlled task registry, structured worker health, dead-letter reporting, task cancellation/recovery tests, a scheduler with explicit bounded schedules, and a budget governor. Before horizontal scale, migrate queue and audit state to PostgreSQL or another durable queue designed for multi-worker deployments.

Private account access, external publishing, legal identity tasks, and spending remain separate approval classes. No routine user prompt should be required for safe internal tasks once a properly supervised worker is deployed, but the system must stop rather than bypass an approval boundary.
