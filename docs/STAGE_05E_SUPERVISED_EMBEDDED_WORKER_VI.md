# Stage 05E — Supervised embedded worker runtime

**Status:** implementation on branch `stage-05e-supervised-embedded-worker`; CI is the merge gate. Embedded mode remains disabled by default and has not been deployed.

## Why this stage exists

Stage 05D connected council review jobs to the durable SQLite queue, but Railway's current IaC defines a single API service. A separate worker service would not safely share the local SQLite database by default. This stage allows the API process to supervise one worker in-process so both use the same database file.

## Operator control

- `EMBEDDED_WORKER_ENABLED=false` is the default in `.env.example` and Railway IaC.
- The flag accepts only `true/false`, `1/0`, or `yes/no`; invalid values fail startup.
- When set to true, FastAPI lifespan starts exactly one `WorkerService` with one worker.
- On shutdown, the API signals the worker, waits up to 15 seconds, then cancels it if needed and closes provider clients.
- If the worker fails its initial readiness check, API startup fails instead of advertising readiness.
- Protected `GET /v1/runtime/status` reports demo mode, safe provider route readiness, queue counters, worker state and registered task types. It does not return secrets, task inputs or customer data.

## Single-instance storage boundary

Embedded mode is supported only as one API replica with persistent local storage. On Railway, attach a durable volume at `/app/data`, set `DATABASE_PATH=/app/data/ai_company.sqlite3`, and keep replicas at one before enabling the worker. Multiple replicas would each start a scheduler/worker and would not be a supported SQLite topology.

For multiple API replicas or separately scaled workers, first migrate all task, queue, evidence, approval and scheduling ledgers to a shared PostgreSQL store with appropriate migration, locking and operational tests. Do not attach one SQLite file across multiple services or replicas.

## Provider timeout alignment

A council job can perform three sequential provider phases after its parallel specialist calls: primary/secondary research plus strategy, then critic, then executive. The derived worker task timeout is:

```text
task_timeout = max(120 seconds, 3 × LLM_TIMEOUT_SECONDS + 15 seconds)
```

An explicit `--task-timeout-seconds` CLI override is preserved. This is a conservative envelope, not a promise that provider calls will succeed. Queued council jobs still have one attempt to avoid unplanned repeat charges.

## Safe initial launch sequence

1. Deploy only after CI passes and a durable volume is attached.
2. Keep `APP_ENV=production`, `DEMO_MODE=true`, `EMBEDDED_WORKER_ENABLED=false`, and a strong secret `APP_API_KEY`.
3. Verify `/health`, then authenticate to `/v1/runtime/status`.
4. Only after confirming single-replica storage and the queue status, enable the embedded worker while keeping demo mode true.
5. Verify the worker is running and processes only synthetic/demo council requests and fixed catalogued read-only public-source tasks.
6. Do not set `DEMO_MODE=false` until real provider credentials, exact model IDs, provider-account spend limits/alerts, and data-sharing approvals have been configured and tested.

No Railway project, deployment, volume, secret, provider account, or paid service is created or changed by this code stage. The external-write and financial capability flags remain false; there are no publishing, account-creation, purchasing, messaging, payment or bank-transfer handlers.

