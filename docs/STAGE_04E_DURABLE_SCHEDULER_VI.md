# Stage 04E — Durable recurring scheduler

**Date:** 28 November 2026  
**Status:** implemented on branch `stage-04e-durable-scheduler`; pull-request CI is the acceptance gate. It is not deployed or running.

## Purpose

The queue and worker service can process work without a chat request, but until now nothing can create recurring work. Stage 04E adds a durable scheduler tied to the same SQLite database as the work queue.

## Design

- `src/ai_company/scheduler.py` stores immutable recurring schedule definitions in `scheduled_jobs`.
- Schedules use fixed UTC intervals (60 seconds to 31 days), not cron expressions or local-time rules.
- A schedule can only target a task type in the worker registry allowlist. Payloads are bounded JSON objects and retry counts remain bounded by the queue's 1–5 limit.
- Schedule creation is idempotent by schedule ID. A repeated identical definition returns the existing schedule; a changed definition under the same ID is rejected.
- Due work insertion and advancement of `next_run_at` happen in one SQLite `BEGIN IMMEDIATE` transaction. Occurrence keys are deterministic, and the unique work-queue idempotency constraint prevents duplicate queue entries across concurrent scheduler processes.
- When the scheduler wakes late, it coalesces missed intervals into the latest due occurrence. It never floods the worker queue with a backlog of historical jobs.
- Schedules can be disabled. Re-enabling starts one full interval from the resume time; disabled occurrences are not replayed.

## Worker-service integration

The local `ai-ecosystem-worker` service now runs three bounded loops: registered workers, the scheduler poller, and aggregate health reporting. The default scheduler poll interval is five seconds.

The only built-in recurring schedule is `service_health_report`, which enqueues `system_health_report` every 15 minutes. Its handler reads aggregate queue/service metadata only. It does not read task payloads/results, contact providers, browse public sites, send messages, publish content, or perform financial actions.

`--once` materializes currently due work, polls each registered worker once, and exits. The long-running CLI still requires an explicitly started local process or a future approved supervisor.

## Validation

The added tests cover:
- default start time and durable schedule reads,
- idempotent creation and immutable definitions,
- due occurrence insertion and cursor advancement,
- coalescing late/missed intervals without a backlog burst,
- disable/resume behavior,
- task-type allowlisting and timezone validation,
- payload, identifier, interval, and retry bounds,
- concurrent scheduler instances producing only one occurrence,
- worker-service persistence and processing of the internal health schedule.

CI runs on Python 3.11 and 3.12.

## Limits and guardrails

- The scheduler is implemented but no scheduler/worker process is currently running.
- SQLite remains a single-node bootstrap database. Do not run this service across replicas or hosts; use PostgreSQL and a durable worker platform before multi-node operation.
- Only the internal health task is registered. No source-backed research connector, provider call, external write, seller outreach, publishing, account change, purchase, or payment is enabled.
- No cloud worker, process supervisor, scheduler host, paid API, or new infrastructure was provisioned.
- No customer-validation gate is bypassed. Ten interviews, three sanitized real-export validations, and two concrete paid-pilot commitments remain required before hosted settlement-product work.

## Run locally

```bash
python -m pip install -e ".[dev]"
ai-ecosystem-worker --database ./data/ai_company.sqlite3
```

The scheduler persists definitions in the same database as queued work. Keep `DEMO_MODE=true`; this worker's built-in schedule does not require model-provider credentials.
