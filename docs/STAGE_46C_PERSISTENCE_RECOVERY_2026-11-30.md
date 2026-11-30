# Stage 46C — integrated SQLite persistence recovery tests

**Date:** 30 November 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Base source snapshot:** `3c2521d2979de06a8a1dad88ccd6191a68156818` plus the separate Stage 46A local-fix patch  
**Status:** two focused recovery tests implemented locally and passing; patch and report committed for review. Tests are not yet part of branch source.

## Existing guarantees reviewed

- `database_backup.create_backup()` uses SQLite's online backup API, verifies SQLite integrity, records a SHA-256 in the archive manifest, and commits the archive atomically without overwriting by default.
- `restore_backup()` verifies the archive and restores only to a new, non-existing path. It never replaces a live DB.
- `WorkQueue.claim_next()` reclaims expired leases, increments attempts, and fences old workers from completing a task after ownership changes. Existing queue tests already cover expiry/reclaim and stale-worker fencing within one process.
- `PortfolioRegistry` writes state changes and audit events in the same SQLite transaction. Events are append-only through the public registry API, but they are **not a cryptographic hash chain** and are not tamper-evident against direct database modification.

## New recovery tests

The local Stage 46C patch adds two tests:

1. `test_expired_lease_is_recovered_after_queue_process_restart`:
   - enqueue and claim under worker A;
   - construct a fresh `WorkQueue` against the same DB, modelling process restart;
   - reclaim after lease expiry under worker B;
   - verify attempts increase, lease ownership changes, worker A is fenced, and worker B can complete.

2. `test_application_database_backup_restores_portfolio_queue_and_audit_state`:
   - create a product, work item, append-audited status transition, queue job, and active lease in one SQLite database;
   - hold an open WAL connection with auto-checkpoint disabled so committed application rows remain in the WAL when backup runs;
   - create and verify the online backup, then restore to a separate path;
   - reinitialize both stores twice and compare the full non-internal SQLite schema object set before/after;
   - confirm product/work-item state, ordered audit events, unique event IDs, queue payload/lease owner/expiry survive;
   - reclaim the expired restored lease with worker B and verify stale worker A cannot complete it.

These tests verify the existing append-only audit log's transactional continuity and restore fidelity. They do not add cryptographic tamper evidence.

## Executed validation

On Linux x86_64 / Python 3.13.5 / pytest 9.0.2:

- `python -m pytest -q tests/test_work_queue.py tests/test_database_backup.py tests/test_portfolio_registry.py tests/test_worker.py tests/test_worker_service.py`: **96 passed**.
- `python -m compileall -q src tests scripts`: **exit 0**.
- `python -m pytest --collect-only -q`: **1,412 tests collected**.
- Package wheel build: **exit 0**, `ai_business_ecosystem-0.3.5-py3-none-any.whl`, 325,427 bytes, SHA-256 `5e5fe88eb7bee856c0124b3e01849cfc78985ee77d26d8256b31a1407dcabe99`.

The test and runtime environment limitations from Stage 46A still apply: pytest 9.0.2 is installed although the project pins pytest<9; psycopg is absent; Ruff is unavailable; Python 3.11/3.12 and Windows have not been run. GitHub Actions remains untriggered due the account-level compute hard stop.

## Patch handoff

**Patch:** [`STAGE_46C_PERSISTENCE_RECOVERY.patch.gz`](STAGE_46C_PERSISTENCE_RECOVERY.patch.gz)  
**Patch scope:** only `tests/test_database_backup.py` and `tests/test_work_queue.py`  
**Uncompressed patch SHA-256:** `a2912b68977cb7777e74466df89579159aa496be0ba0b3308b3166cae0b3eb6f`  
**Compressed patch SHA-256:** `389c0aecfcc5e7a42a965d5ae9c761da09966bf9a7adb42134f8426c06de64ac`

The patch passed `patch --dry-run -p1` and was applied successfully to a clean extraction of the original archive. Apply Stage 46A's source/test-fix patch first (it touches a different file set), then this Stage 46C patch. Re-run the focused suite on the resulting branch head before marking the stage complete.

No production services, provider dispatch, database migration, paid API, CI workflow, customer contact, publication, deployment, or financial transaction was activated.
