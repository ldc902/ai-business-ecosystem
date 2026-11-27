# Stage 04D — Supervised worker service lifecycle

**Date:** 28 November 2026  
**Status:** merged into main via PR #17 as commit 15a6be8a981d6dee67ebd80399fe153c0163978c. PR CI and post-merge CI passed on Python 3.11 and 3.12. Cloudflare Pages main build succeeded. The service is not deployed or running.

## Purpose

Stage 04A added the durable SQLite queue, Stage 04B added the explicit async worker runtime, and Stage 04C added scoped approval/budget primitives. Stage 04D adds a supervised process entrypoint that can run the worker library as a bounded local process and report aggregate health.

This is still a single-node bootstrap service. The change does not provision Railway, a cloud database, a scheduler, or a paid service.

## Deliverables

- src/ai_company/worker_service.py: local worker-service process lifecycle, bounded worker count (1–4), graceful SIGINT/SIGTERM shutdown, structured JSON health events, one-shot mode for smoke tests, and a built-in system_health_report task.
- WorkQueue.claim_next(task_types=...): a worker claims only task types it explicitly registers. Empty allowlists claim nothing. Expired-lease cleanup is scoped to the same allowlist.
- WorkQueue.status_counts() and last_updated_at(): aggregate queue health without loading task payloads or results.
- CLI entry point: ai-ecosystem-worker.
- Tests for allowlist isolation, unsupported task preservation, aggregate health metrics, one-shot execution, and graceful shutdown.

## Runtime behavior

The service:
1. Opens the existing SQLite database and performs an aggregate read check before declaring itself ready.
2. Creates a fixed built-in registry containing only system_health_report.
3. Starts 1–4 async worker loops (1 by default), each with bounded lease/heartbeat/task timeout settings.
4. Emits periodic JSON health metadata (state, heartbeat, worker count, registered task types, aggregate queue counts, last poll/completion time, safe error metadata) to stdout.
5. On SIGINT/SIGTERM, stops claiming new work, permits a running handler to finish within its configured timeout, and emits a stopped event.
6. Returns a non-zero exit code on an unexpected process-level error so an external process supervisor can restart or alert.

No HTTP health port is exposed by this process. A future supervisor can collect stdout and observe process exit status. Do not mistake an in-memory heartbeat or a successful CLI invocation for an always-on service.

## Task allowlist safety

A worker only claims tasks whose task type is present in its HandlerRegistry. Unknown task types remain pending and are not marked failed by unrelated workers. The current service registers only system_health_report, which:
- accepts an empty payload only,
- reads aggregate queue counts and service metadata,
- does not read task payloads or results,
- does not contact model providers or public websites,
- does not perform external writes or financial actions.

Future business task handlers must be registered individually after input validation, idempotency design, privacy review, and explicit permission review.

## Commands

Install locally:

    python -m pip install -e ".[dev]"

Run a single poll and exit:

    ai-ecosystem-worker --database ./data/ai_company.sqlite3 --once

Run the long-lived process in the foreground:

    ai-ecosystem-worker --database ./data/ai_company.sqlite3

The process must be launched by a deliberate operator or a future approved supervisor. This repository change does not start it automatically.

## Operating limits and non-goals

- SQLite is single-node. Do not mount the same database on multiple hosts or use this service as a multi-region queue.
- No scheduler, cron rules, systemd unit, Railway worker service, Docker Compose orchestration, or health endpoint is activated.
- No API provider, browser/research connector, publishing, outreach, account mutation, financial handler, or personal-data ingestion is registered.
- The scoped approval ledger remains disconnected; no owner-authenticated approval interface exists, and no budget has been configured.
- The public screening page remains separate and unchanged.
- Do not put secrets, source seller workbooks, buyer data, or raw provider exception messages into task payloads/results.

## Verification

Run:

    python -m compileall -q src tests
    python -m pytest -q

The CI matrix runs Python 3.11 and 3.12. Stage 04D is a process-ready local runtime, not yet unattended production operation. Next gates are a reviewed supervisor deployment plan, durable database/backup strategy, structured monitoring and alert delivery, authenticated owner grant interface, and approved source-backed read-only research handlers.
