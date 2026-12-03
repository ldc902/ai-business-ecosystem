# Stage 91 — persistent Railway volume handoff and non-root application runtime

**Date:** 3 December 2026  
**Status:** merged through PR #172 as main commit `0d7a135714986f81205ae746cc3cf231627db1b0`; exact-head CI, CodeQL and container smoke validation passed  
**Scope:** Docker runtime, Railway source configuration, fixed SQLite volume ownership, container integration checks

## Problem

The Railway topology uses one persistent volume mounted at `/app/data`, with SQLite as the authoritative store. Railway mounts volumes as root-owned. A Docker image that simply declares `USER 10001` can therefore start without permission to create or write the SQLite database. Conversely, running the application permanently as root expands the impact of an application compromise.

The deployment must reconcile those constraints without recursively changing the volume's contents or weakening the single-instance SQLite topology.

## Implementation

- The production image creates the fixed `ai-ecosystem` group and `ai-ecosystem` user with UID/GID 10001.
- `RAILWAY_RUN_UID=0` is set only in the Railway IaC source configuration so the platform starts a small root bootstrap.
- `ai_company.container_entrypoint` accepts only `/app/data/ai_company.sqlite3` as the database path. It rejects symlinked data directories, symlink/non-regular database files and unsupported identities.
- The root bootstrap changes ownership only for `/app/data` and the exact SQLite database and known `-journal`, `-wal`, and `-shm` sidecars. It does not recursively traverse or chown unrelated backups or files in the volume.
- Directory/database permissions are narrowed to 0750/0640. The process clears supplementary groups, sets GID 10001, sets UID 10001, verifies the resulting identity, and uses `execv` to replace the bootstrap process with Uvicorn.
- The application uses a restrictive umask and retains the production `APP_API_KEY` startup requirement. Demo mode remains enabled, the embedded worker is configured only for the one-service Railway topology, and all paid provider/financial/data-sharing gates stay off.
- No secret or account credential is stored in source control.

## Automated validation

The new `.github/workflows/container-runtime.yml` workflow:
1. Builds the actual production Docker image.
2. Starts it with a temporary mounted directory and a synthetic, masked application key.
3. Verifies `/health` and `/ready`, verifies protected runtime status returns 401 without a bearer key, then reads it with the synthetic key and checks provider/external/financial execution remain disabled.
4. Reads `/proc/1/status` to verify the actual PID 1 Uvicorn process runs with effective UID/GID 10001 (not merely that a separate `docker exec` process does).
5. Runs SQLite integrity verification as the application user.
6. Stops and removes the container, recreates it against the same mounted directory, then verifies the database remains readable and passes integrity verification.
7. Prints sanitized container logs only on failure and always removes the test container.

Unit tests exercise narrow ownership changes, preservation of unrelated volume files, symlink/non-regular-file rejection, exact fixed database path, removal of supplementary groups, gid/uid drop ordering and port validation.

The workflow is a CI simulation on an ephemeral Docker volume. It does not provision or deploy Railway resources and is not proof of a live Railway volume or owner-operated production instance.

## Deployment topology and safety boundary

- Keep one Railway API service, one Singapore replica and one 500 MB volume mounted at `/app/data` while SQLite is authoritative.
- Do not add a second API/worker service or scale to multiple replicas until every SQLite-backed state store and queue has been migrated to shared transactional storage and distributed queue semantics are tested.
- Keep `DEMO_MODE=true`, `LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED=false`, `LIVE_DATA_SHARING_REVIEW_CONFIRMED=false`, and paid provider dispatch disabled.
- Inject `APP_API_KEY` only into Railway's secret manager before a deployment. Never commit it to source or the IaC file.
- Configure daily volume backups only after provisioning and prove a restore before relying on durable task history.
- The existing Railway project is currently empty. Source configuration is not applied infrastructure. Review the Railway plan first and obtain explicit cost/resource approval before applying it; no resources are provisioned by this stage.

## Acceptance criteria

- Exact-head six-platform Python CI passes.
- Exact-head CodeQL passes all configured languages/workflows.
- Container image build and runtime smoke workflow passes.
- The API starts with a valid synthetic production bearer key and fails protected-route checks without it.
- PID 1 runs as UID/GID 10001, with no supplementary groups inherited from the root bootstrap.
- SQLite is writable by UID 10001, passes `PRAGMA integrity_check`, and remains available after the container is replaced against the same mount.
- Demo-only and external action gates remain disabled.
- Railway remains unprovisioned until a separately reviewed plan and cost approval are completed.

## Remaining live-operations evidence

A passing CI container test does not prove:
- Railway will provision the exact intended plan or mount the live volume correctly.
- APP_API_KEY has been entered into Railway secret storage.
- A Railway deployment reaches `SUCCESS` and exposes valid TLS/health/readiness.
- Daily backups are configured or restorable.
- The owner has completed the separate local Ollama run with an actual installed model.
- Provider adapters, external spend caps, buyer-facing operations or revenue are live.

Those remain separate acceptance gates and must not be inferred from CI or a branch preview.

## Merge and exact-head validation — 3 December 2026

This stage was merged in PR #172 as `0d7a135714986f81205ae746cc3cf231627db1b0`.

- Six-platform CI [47108580750](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47108580750): 6/6 passed; every platform reported 1,372 passed, 1 skipped, 2 warnings.
- CodeQL [47108569547](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47108569547): 3/3 analyses passed.
- Production container build and persistence smoke test [47108580733](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47108580733): passed, including actual non-root PID 1 identity, SQLite write and reuse across container replacement.
- The Railway API's current plan rejected the previous 512 MB volume size; the follow-up PR #173 aligns the planned volume and documentation to 500 MB. The matching 500 MB volume and Singapore service replica are staged only and have not been provisioned.
