# Stage 06B — Shared Database Foundation and Task-Store Pilot

**Status:** implementation milestone  
**Baseline:** Stage 06A merge `5ded6ea0237d401e1f2795fd33936fba8c1dd6d7`  
**Scope:** introduce a reusable SQLAlchemy Core engine boundary and migrate task/audit history as the first pilot.  
**Runtime backend:** SQLite only. PostgreSQL engine construction is available for future integration tests but is not enabled by application configuration.

## 1. What changed

Stage 06B introduces `src/ai_company/database.py`:

- A single engine wrapper with explicit `connect()`, `begin()`, and `dispose()` lifecycle methods.
- SQLAlchemy URL validation. Only SQLite and PostgreSQL are recognized; PostgreSQL URLs are normalized to the psycopg 3 driver.
- SQLite file paths retain the existing `DATABASE_PATH` semantics, including parent-directory creation.
- SQLite connections enable foreign-key checks and a bounded busy timeout.
- SQLite in-memory databases use a single-connection pool so test data remains visible across checkouts.
- PostgreSQL pool size, overflow and timeout settings are explicit and validated.
- Errors and object representations do not echo database credentials.

The first pilot is `src/ai_company/storage.py`. The `tasks` and `audit_events` tables now use SQLAlchemy Core table definitions and named statement parameters through the shared engine boundary. Task JSON shape, status transitions, audit content and truncation behavior remain unchanged.

The `Store` constructor remains backward-compatible with the existing SQLite path argument. It also accepts an injected `Database` instance so a later stage can give multiple stores one shared engine. Internally-created engines can be released with `Store.close()`; an injected shared engine remains owned by its caller.

## 2. What has not changed

- No application `DATABASE_URL` setting has been added; the running application continues to use `DATABASE_PATH` and SQLite.
- The other six persistence modules still use their existing direct SQLite connections. Do not configure this engine with PostgreSQL for the application yet.
- The task/audit schema is still initialized by the pilot store. Moving all schema changes into Alembic is Stage 06C.
- Queue claim, lease, scheduler, host-throttle, approval, budget, evidence, claim-ledger and semantic-review concurrency semantics have not been migrated.
- No PostgreSQL instance, Railway resource, credential, live provider, deployment or additional replica has been created.

## 3. Why PostgreSQL is not enabled yet

Only migrating the task/audit store is not enough to make the system multi-process safe. Six other store modules still issue SQLite-specific SQL and use SQLite connection/transaction behavior. The current worker and API paths must keep sharing the existing SQLite file on one instance until all stores have migrated and real PostgreSQL concurrency tests pass.

Constructing a PostgreSQL engine is not the same as proving database connectivity, schema readiness, lock behavior, failover, backups or data import.

## 4. Verification

Added tests cover:

- SQLite file-backed connection behavior and foreign-key enforcement.
- Rollback when a transaction raises.
- In-memory SQLite persistence across connection checkouts.
- PostgreSQL URL normalization to psycopg 3 without opening a network connection.
- Invalid dialects and invalid pool settings.
- Task creation, completion, failure truncation, and corresponding audit records.
- Ownership rules when a caller injects a shared database.

The complete test suite must pass on Python 3.11 and 3.12 in CI.

## 5. Next steps

- **06C:** formalize schema creation with Alembic and create a tested migration baseline for all 14 tables.
- **06D:** migrate the other stores in small groups and inject one shared database object into API and worker services.
- **06E:** add a real PostgreSQL CI service and concurrency regression tests before changing production backend selection.

Keep demo mode enabled, embedded worker disabled, and SQLite deployment single-instance until the 06E and later cutover gates pass.
