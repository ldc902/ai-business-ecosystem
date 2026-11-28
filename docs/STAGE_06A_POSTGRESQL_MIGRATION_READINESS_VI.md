# Stage 06A — PostgreSQL Migration Readiness and Persistence Inventory

**Status:** design and repository audit only  
**Baseline:** `main` at `5c18b436be74a67dddca523695ac00886f9d2478`  
**Scope:** persistence architecture, schema inventory, concurrency invariants, and migration gates.  
**Not included:** a PostgreSQL connection, database provisioning, runtime migration, deployment, live provider calls, or external actions.

## 1. Executive decision

Do not scale the current SQLite deployment to multiple API replicas or independent worker processes. First move every durable store onto one shared PostgreSQL database and prove the queue, scheduler, budget ledger, evidence ledger, and audit semantics under concurrent access.

The application currently uses SQLite directly in seven persistence modules. The stores share a database file when constructed with the same `DATABASE_PATH`, but each module owns its connection creation and initializes its tables in code. This is a single-node persistence design, not a distributed database abstraction.

The recommended target is:

- PostgreSQL as the shared production database; SQLite remains available for local development and fast unit tests.
- SQLAlchemy 2.x Core for a shared connection, transaction, and pooling layer; do not introduce ORM models merely for the sake of using an ORM.
- Alembic for ordered, versioned schema migrations. Application constructors must stop being responsible for creating or changing production schema.
- One common database/engine configuration passed to all stores. The API, worker, scheduler, governance ledgers, evidence store, and task history must not accidentally point at different databases.
- PostgreSQL row locks and unique constraints for concurrent work claiming and idempotency. Preserve the current all-or-nothing scheduler-to-queue transaction.

The implementation stages below are required before horizontal scaling. The recommendation does not mean PostgreSQL has been provisioned or connected.

## 2. Current persistence inventory

The current source code defines **14 tables** across seven modules:

| Module | Tables | Responsibility |
|---|---|---|
| `storage.py` | `tasks`, `audit_events` | Task history and application audit trail |
| `work_queue.py` | `work_items` | Durable work, idempotency, attempts, leases, results |
| `scheduler.py` | `scheduled_jobs` | Recurring schedules and next-run cursor |
| `source_evidence.py` | `research_evidence`, `research_host_fetch_slots` | Evidence snapshots and per-host request spacing |
| `approvals.py` | `approval_grants`, `budget_limits`, `budget_reservations`, `governance_events` | Exact-scope grants, spending limits/reservations, governance audit |
| `claim_ledger.py` | `research_claims`, `research_claim_evidence`, `research_claim_events` | Claims, verbatim evidence links, append-only claim events |
| `claim_review.py` | `research_claim_semantic_reviews` | Append-only human semantic reviews |

### Foreign-key relationships

The migration must preserve these relationships and their enforcement:

- `budget_reservations.approval_id` → `approval_grants.approval_id`.
- `research_claim_evidence.claim_id` → `research_claims.claim_id`.
- `research_claim_evidence.evidence_id` → `research_evidence.evidence_id`.
- `research_claim_events.claim_id` → `research_claims.claim_id`.
- `research_claim_semantic_reviews.claim_id` → `research_claims.claim_id`.

A PostgreSQL baseline migration should create referenced tables before dependent tables and validate the foreign keys after import. Do not disable referential integrity to make an import appear successful.

### Current implementation details that affect migration

The following SQLite-specific behaviors are present in the source:

1. Seven modules import and use `sqlite3` directly; configuration currently exposes `DATABASE_PATH`, not a PostgreSQL `DATABASE_URL`.
2. Store constructors create their own tables and indexes with `CREATE TABLE IF NOT EXISTS` / `CREATE INDEX IF NOT EXISTS`. There is no single, versioned application migration history in the current design.
3. Queries use SQLite qmark parameters (`?`) and rows are read through `sqlite3.Row`.
4. Several write paths use `BEGIN IMMEDIATE` to serialize competing writers. The queue, scheduler, evidence/host-slot, approvals/budget, claim-ledger, and claim-review paths must be reviewed individually.
5. SQLite connection pragmas include WAL mode and, in several stores, per-connection foreign-key enforcement.
6. SQLite-specific statements include `INSERT OR IGNORE`, integer `AUTOINCREMENT` identifiers, and `PRAGMA` statements. There is also an upsert using `ON CONFLICT ... DO UPDATE`.
7. JSON payloads and timestamps are currently stored in text columns. Preserve their meaning and canonical serialization during the first cutover; changing column types or JSON formats should be a separate migration, not bundled into a risky backend switch.

A text search/replace of SQL statements is not a migration strategy. The application needs a single connection/transaction API and explicit backend-aware SQL for concurrency-sensitive operations.

## 3. Concurrency and correctness invariants

These are behavioral requirements, not implementation details to discard when replacing SQLite:

### Work queue

- An idempotency key remains unique across all API and worker processes.
- Claiming a pending or expired-lease item is atomic. Two workers must never both own the same live lease.
- Lease owner and expiry checks continue to fence stale workers from renewing or completing work after ownership has moved.
- Attempt counts, max attempts, terminal statuses, and safe failure codes retain their present semantics.
- A failed council review must not be silently retried in a way that can create repeat provider charges.

**PostgreSQL direction:** use a short transaction that selects eligible rows with row-level locks (normally `FOR UPDATE SKIP LOCKED`), updates ownership/lease/attempt metadata, and commits before the handler runs. Keep the unique idempotency constraint in the database. Never hold a row lock while making an LLM or network call.

### Scheduler and queue

The current `DurableScheduler.enqueue_due()` deliberately reads due `scheduled_jobs`, checks or creates the corresponding `work_items` row, and advances `next_run_at` inside the same `BEGIN IMMEDIATE` transaction and database connection.

That atomicity is mandatory in PostgreSQL too: either the scheduled work item and cursor advance both commit, or neither commits. Retain deterministic occurrence idempotency keys and coalescing of missed intervals. Test concurrent scheduler instances for duplicate and skipped occurrences.

### Budget reservations and approvals

- Exact action, target, request fingerprint, currency, amount, and approval-use limits remain enforced.
- Reservation creation and usage accounting must be atomic under concurrent requests.
- A race must never allow two requests to spend the same remaining budget or exceed a grant's maximum uses.
- Unique idempotency keys and foreign keys remain database-enforced.

The PostgreSQL implementation must explicitly lock the relevant grant/limit rows (and handle the case where a limit row does not yet exist) inside the same transaction that records the reservation. Do not rely on an application-level read-then-write check without database locking.

### Evidence, claims, and host throttling

- Evidence identity remains unique for the same final URL and content digest.
- Host request spacing remains shared across all workers, not process-local.
- Claim-to-evidence foreign keys, uniqueness of claim/evidence/relationship/excerpt tuples, append-only events, and append-only semantic reviews remain enforced.
- Retrieved evidence remains untrusted data and is not promoted to instructions.

Use PostgreSQL uniqueness constraints and transactional upserts/row locks to implement the shared host-fetch slot. Keep append-only records append-only at the repository/API boundary.

## 4. Target architecture

```text
FastAPI replicas ─────┐
                      ├── shared Database / SQLAlchemy Engine + pool
Worker processes ─────┤                 │
                      │                 ├── PostgreSQL schema + Alembic versions
Scheduler processes ──┘                 ├── tasks + audit
                                        ├── work queue + schedules
                                        ├── approvals + budget ledger
                                        └── evidence + claims + reviews

Local development / unit tests ───────── SQLite backend (same repository contract)
```

All seven stores must receive the same configured database object or engine factory. A worker must not independently choose a different database URL. Connection pools need explicit size/overflow/timeouts; database credentials must never appear in logs or runtime-status responses.

Keep application data and schema migrations separate:

- Alembic owns schema creation and upgrades.
- Store constructors validate/use the schema; they do not silently change it.
- Every migration has a stable revision, an explicit upgrade, and a tested downgrade or documented irreversible-data rationale.
- PostgreSQL constraints—not only Python validation—enforce keys, uniqueness, foreign keys, and important status/range rules.
- Keep JSON payloads as text for the initial backend migration unless a documented compatibility review proves a JSONB conversion safe. Avoid changing data semantics while changing the database engine.

## 5. Ordered implementation plan

| Stage | Deliverable | Exit condition |
|---|---|---|
| **06A — Audit and design** | This inventory, invariant list, and architecture decision | Current tables and SQLite-specific behavior are documented |
| **06B — Shared database foundation** | SQLAlchemy Core engine boundary, SQLite connection pragmas, PostgreSQL/psycopg URL construction, and task/audit store pilot | Database and task-store tests pass on SQLite; PostgreSQL URL construction does not enable PostgreSQL in application configuration |
| **06C — Versioned schema** | Alembic baseline and upgrade path for all 14 tables, indexes, constraints, and foreign keys | Fresh SQLite and PostgreSQL schemas can be created from migrations; constructors no longer create schema |
| **06D — Store migration** | Move the seven store modules to the shared connection layer in small groups | Existing behavioral tests pass; transaction boundaries are preserved |
| **06E — PostgreSQL concurrency tests** | Real PostgreSQL CI service and multi-connection tests for queue claims, lease fencing, scheduler races, host slots, idempotency, approvals, and budgets | Tests demonstrate no double claims, duplicate schedules, or budget overrun under concurrent load |
| **06F — Data import and cutover tooling** | Offline SQLite-to-PostgreSQL importer, verification report, backup/restore and rollback runbook | Counts, canonical row digests, foreign keys, unique constraints, IDs, and status invariants reconcile |
| **06G — Deployment readiness review** | Costed database plan, secret management, backups/restore, monitoring, operator runbook, and explicit cutover approval | A human owner approves the service and deployment changes before any paid resource or production data migration is activated |

Do not combine all seven stores into one large rewrite. Migrate in groups while keeping the full behavioral test suite green.

## 6. Data migration and cutover requirements

Before a real cutover:

1. Stop API writes, workers, and scheduler processes. Do not attempt an uncontrolled live dual-write period.
2. Take a verified SQLite backup and run SQLite integrity checks against the source file.
3. Create the target schema only through the versioned migration runner.
4. Import in dependency order: core task/audit, queue/scheduler, approvals before reservations, evidence before claim-evidence links, claims before events/reviews.
5. Preserve text IDs, idempotency keys, audit identifiers, occurrence keys, statuses, attempt counts, lease metadata, timestamps, and budget values. Explicitly reset PostgreSQL identity sequences for imported integer IDs.
6. Compare per-table row counts and deterministic canonical row digests; verify all foreign keys, unique constraints, and domain invariants after import.
7. Produce a read-only reconciliation result. Do not delete or overwrite the SQLite source as part of the importer.
8. Switch the application to PostgreSQL only after verification and owner approval. Keep a documented rollback path that restores the pre-cutover SQLite snapshot in single-instance mode.

No seller files, customer personal data, provider credentials, or secrets belong in migration fixtures or GitHub. Test fixtures must be synthetic.

## 7. Required test matrix

At minimum, the PostgreSQL integration suite must cover:

- Two or more workers competing for the same pending item.
- Expired lease reclaim while the old worker attempts to heartbeat or complete.
- Repeated enqueue with the same idempotency key and conflicting payloads.
- Two schedulers materializing the same due schedule at the same time.
- Schedule cursor update rollback when queue insertion fails.
- Concurrent host-slot reservations for one host.
- Concurrent reservation attempts at the exact remaining budget boundary.
- Concurrent use of a grant with a bounded `max_uses`.
- Claim/evidence/review foreign-key and append-only behavior.
- Restart/reconnect behavior and pool exhaustion/timeouts.

Run these tests against a real PostgreSQL service in CI. A SQLite-only green test suite does not establish PostgreSQL correctness.

## 8. Explicit non-goals and current operating boundary

This stage does not:

- Provision a PostgreSQL database or change Railway resources.
- Add a production `DATABASE_URL` or database credentials.
- Change `DEMO_MODE`, enable the embedded worker, or add replicas.
- Perform a live database migration or import real business/customer data.
- Enable public writes, email/outreach, account creation, payments, purchases, banking, or money movement.
- Prove market demand, seller validation, customer commitments, or revenue.

Until Stage 06E passes and the data cutover is approved, keep the application on one SQLite-backed instance with durable storage. The existing Stage 05E single-instance deployment rule remains in force.

## 9. Source files audited

- `src/ai_company/storage.py`
- `src/ai_company/work_queue.py`
- `src/ai_company/scheduler.py`
- `src/ai_company/source_evidence.py`
- `src/ai_company/approvals.py`
- `src/ai_company/claim_ledger.py`
- `src/ai_company/claim_review.py`
- `src/ai_company/config.py`
- `src/ai_company/worker_service.py`
- `docs/DEPLOYMENT.md`
- `pyproject.toml`
