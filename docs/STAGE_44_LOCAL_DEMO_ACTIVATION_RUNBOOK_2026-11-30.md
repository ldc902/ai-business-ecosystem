# Stage 44 — single-instance local demo activation runbook

**Date:** 30 November 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** owner-run local demo smoke passed on Windows/Python 3.12 on 1 December 2026. No hosted resource was started.

## 1. Operating model

Use the existing FastAPI lifespan integration to start exactly one embedded `WorkerService` in the API process. The API, portfolio registry, work queue, evidence stores and governance ledgers share one SQLite database file. This is a single-node design; do not run separate API/worker services or multiple replicas against the same SQLite file.

`EMBEDDED_WORKER_ENABLED` defaults to false. It must be explicitly enabled for this local demonstration. `DEMO_MODE=true` is mandatory. The worker's new portfolio handler is deliberately limited to a deterministic prompt/privacy preflight and stops at `planning`.

## 2. Prepare the environment

Use Python 3.11 or 3.12:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Edit `.env` and set:

- `APP_ENV=development`
- `HOST=127.0.0.1`
- `PORT=8000`
- `DATABASE_PATH=./data/ai_company.sqlite3`
- `DEMO_MODE=true`
- `EMBEDDED_WORKER_ENABLED=true`
- `OWNER_ADMIN_API_KEY` to a unique random secret containing at least 32 characters
- `OWNER_APPROVER_ID` to a stable local operator identifier

Generate a local secret with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Keep `OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, and `GROQ_API_KEY` blank. Do not set either live-mode attestation to true. Never commit `.env` or put owner/provider secrets into the portfolio, work-item or queue payloads.

## 3A. Owner-run activation evidence — 1 December 2026

The owner executed the corrected helper on Windows with Python 3.12 and returned:

- `result: passed`, with `failure: null`;
- local runtime in demo mode and exactly one embedded worker in `ready` state;
- zero configured provider routes;
- external writes, financial actions and automatic provider retries all disabled;
- `/console` returned HTTP 200 with `text/html`; `/docs` returned HTTP 200;
- `provider_calls_enabled: false`, `portfolio_seed_applied: false`, `proposal_sandbox_execution_enabled: false`;
- shutdown `graceful: true`, process exit code `3`, interpreted by the guarded helper as `uvicorn_sigbreak_reraised_after_clean_shutdown`.

This closes the MVP-01B local smoke acceptance gate. It does not establish provider connectivity, cross-provider collaboration, autonomous planning, model-generated code execution, production deployment, or revenue. The full Python test suite and host/container security acceptance remain separate gates.

## 3. Start and verify the process

Run the bounded smoke harness from the repository root:

```powershell
python scripts/owner_local_smoke.py
```

The harness starts one Uvicorn process, waits for `/health` and `/ready`, authenticates to `/v1/runtime/status` with the configured `APP_API_KEY` only when present, verifies exactly one ready embedded worker and zero configured provider routes, checks `/console` and `/docs`, and then requests a graceful shutdown. On Windows, Uvicorn may re-raise the captured `SIGBREAK` after its application shutdown has completed; in that case the process can report exit code `3`. The helper accepts that Windows status only when the server log contains both `Application shutdown complete.` and `Finished server process`, and it preserves the actual exit code in its JSON report. It still exits non-zero if any check fails or a clean shutdown cannot be verified. It does not seed portfolio records or make provider calls.

This behavior follows Uvicorn's Windows `SIGBREAK` handling and signal-capture implementation: [Uvicorn release notes](https://uvicorn.dev/release-notes/#0220-april-28-2023) and [Uvicorn server signal handling](https://github.com/Kludex/uvicorn/blob/main/uvicorn/server.py). Python documents delivery of `CTRL_BREAK_EVENT` to a subprocess started with `CREATE_NEW_PROCESS_GROUP` [here](https://docs.python.org/3/library/subprocess.html#subprocess.Popen.send_signal).

The equivalent manual checks are:

- `GET http://127.0.0.1:8000/health` returns HTTP 200.
- `GET http://127.0.0.1:8000/ready` returns a ready worker state.
- `GET http://127.0.0.1:8000/v1/runtime/status` with the ordinary `APP_API_KEY` only when one is configured; it must show one embedded worker.
- `GET http://127.0.0.1:8000/console` and `/docs` return HTTP 200.

Owner-only routes require `Authorization: Bearer <OWNER_ADMIN_API_KEY>`. For security, owner-admin requests require HTTPS or a loopback connection; `127.0.0.1` is permitted in this local development profile.

## 4. Seed only after inspecting the target database

Run the seed command without `--apply` first:

```powershell
python scripts/seed_initial_portfolio.py
```

That prints the proposed products/work items and performs no database writes. Inspect the database state and the seed list before deciding whether to run:

```powershell
python scripts/seed_initial_portfolio.py --apply
```

Do not apply the seed blindly to a database that already contains portfolio state. Keep a verified local backup before any non-empty registry migration or seeding operation.

## 5. Exercise the no-provider work lifecycle

For one selected work item:

1. Register or select its product record through the owner-only portfolio API.
2. Create the work item with precise acceptance criteria and a narrow path allowlist. Use file-anchored patterns such as `docs/STAGE_44.md` or `products/example-product/**`; broad repository-wide scopes are rejected by the development contract.
3. Submit `POST /v1/owner/portfolio/work-items/{work_item_id}/enqueue-preflight` with a unique `plan_id`, one role (`architect`, `implementer`, `test_engineer`, or `reviewer`), and an idempotency key.
4. Poll `GET /v1/owner/portfolio/preflight-jobs/{job_id}` until the durable queue job is `succeeded` or `failed`.
5. For a succeeded preflight, check that the portfolio work item is `planning`, then call `POST /v1/owner/portfolio/work-items/{work_item_id}/development-preview` to inspect the exact no-store prompt/hash.

The queue result records a bounded summary and fingerprint, not the entire prompt. The direct preview endpoint is owner-authenticated and returns `Cache-Control: no-store, private`. A preflight that fails path or privacy validation moves the work item to `blocked`.

## 6. What this stage does not do

- No provider request, paid token usage or spend reservation.
- No model-generated patch or source-file write.
- No shell, test command, package build or code sandbox.
- No Git branch push, pull request, merge or deployment.
- No buyer/customer communication or financial action.
- No claim that CI or the Python test suite has passed.

The work item intentionally remains in `planning`; it is not represented as `proposal_ready`, `validation_passed` or `owner_review`.

## 7. Local test and release gate

Before using a non-demo provider path or attaching this branch to PR #101, run:

```powershell
python -m compileall -q src tests scripts
python -m ruff check src tests scripts
python -m ruff format --check src tests scripts
python -m pytest -q
python -m pip wheel . --no-deps --wheel-dir dist
```

Then run the Python 3.11 and 3.12 CI matrix only after the owner verifies the GitHub Actions included allowance has reset. Record the exact commit SHA and full command exit codes. A successful app startup is not a substitute for the complete test matrix.

## 8. Hosted activation remains separate

The Railway project was inspected read-only and had no production services, volumes or deployments. Do not provision or deploy from this runbook. The existing Railway blueprint describes a one-replica API with an embedded worker and a persistent volume, but provisioning can create recurring charges and requires a separate owner decision after local validation and security review.
