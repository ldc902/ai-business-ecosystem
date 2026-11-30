# Stage 46B — database-scoped single-instance worker lock

**Date:** 30 November 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** implementation and regression tests committed; integrated test execution and Windows verification pending.

## Implemented

Added `src/ai_company/runtime_lock.py` with a database-scoped OS advisory lock:

- The lock path is derived from the resolved SQLite database path and uses a persistent `.worker.lock` file.
- POSIX systems use non-blocking exclusive `flock`; Windows uses non-blocking byte-range locking through `msvcrt`.
- A competing process receives `RuntimeAlreadyRunningError` and does not start its worker loop.
- The lock file is deliberately not unlinked on shutdown. Unlinking a file while it is locked can split future processes across different inodes. The OS releases ownership when the descriptor closes or the process exits.
- The lock contains no credentials, task payloads, or database content.

Integrated the lock in `WorkerService`:

- `run_forever()` holds the lock for the full worker/scheduler/heartbeat lifetime and releases it in a `finally` block.
- `run_once()` holds the lock for the complete one-shot poll and releases it on success or exception.
- Both the FastAPI embedded worker and the standalone CLI share this enforcement because both use `WorkerService`.

Added `tests/test_runtime_lock.py` covering:

1. A child process is rejected while another process owns the database lock; acquisition succeeds after release.
2. Context-manager cleanup releases the lock after an exception.
3. A second `WorkerService` cannot start against the same database while the first is running, and can start after clean shutdown.

## Validation evidence and limitations

A standalone Linux smoke test reproducing the lock implementation passed: a second process was denied while the first held the lock, and succeeded after release. An isolated `compileall` check also completed successfully for the temporary lock-module copy used by that smoke test.

This is **not** a checkout-based repository validation. The private repository connector provides file reads but no executable checkout in the current environment. Therefore:

- `tests/test_runtime_lock.py` has not been executed.
- The integrated portfolio/worker test suite has not been executed.
- Ruff checks and package-wheel verification have not been executed.
- The Windows `msvcrt` path has not been executed.
- No GitHub Actions run was triggered while the included compute hard stop remains active.

Do not interpret source presence or the isolated Linux smoke as a passed project test suite.

## Operational boundaries

- Keep one API process and one embedded worker for the current SQLite topology.
- Do not delete the persistent `.worker.lock` file while a process may hold it.
- All processes that access the same queue must use the same resolved database path and the shared lock implementation.
- Advisory file locks depend on the underlying filesystem honoring OS lock semantics. A future multi-host deployment must use a distributed lock or transactional database coordination; this file lock is not a distributed lease.
- `DEMO_MODE=true` remains required for the portfolio preflight path. No provider calls, patch writes, test execution, Git pushes, publishing, deployment, customer outreach, or spending were enabled.

## Next

Complete Stage 46A against the exact current branch head: obtain a checkout, run compileall, Ruff check/format, focused portfolio/runtime tests, the complete pytest suite, and package build. Then validate the integrated API lifespan, readiness, shutdown timeout, lock contention, and restart behavior on Linux and Windows. Record actual command exit codes before marking either stage complete.
