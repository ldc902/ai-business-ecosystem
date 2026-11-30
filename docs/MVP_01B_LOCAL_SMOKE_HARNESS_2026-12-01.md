# MVP-01B — owner-run local smoke harness

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Helper:** `scripts/owner_local_smoke.py`  
**Focused tests:** `tests/test_owner_local_smoke.py`  
**Status:** **MVP-01B passed on the owner's Windows machine (Python 3.12) on 1 December 2026.**

## Purpose

The MVP-01 static audit found a viable FastAPI + embedded-worker local boot path, but no evidence that it had been started on the owner's Windows machine. The existing Stage 44 runbook required manual startup and several separate endpoint checks.

This small follow-up adds a cross-platform harness to perform the local smoke procedure consistently. It is an aid for the required owner-machine action, not evidence that the application is running.

## Safety preflight

Before starting Uvicorn, the helper reads the local settings and fails closed unless:

- `APP_ENV=development`;
- `HOST=127.0.0.1` and a valid port are configured;
- `DEMO_MODE=true`;
- `EMBEDDED_WORKER_ENABLED=true`;
- a unique 32+ character owner-admin key and owner approver ID exist locally;
- all provider API keys and model IDs are blank;
- proposal sandbox execution and security-attestation flags are false.

The helper never prints the configured credentials. It does not apply seed data, contact an LLM provider, write to GitHub, publish, or perform financial actions.

## Checks performed by the helper

1. Starts exactly one `python -m uvicorn ai_company.api:app` process bound to loopback.
2. Waits for `GET /health` and `GET /ready`.
3. Reads `GET /v1/runtime/status`, using the configured `APP_API_KEY` only if present.
4. Requires demo mode, one ready embedded worker, no configured provider routes, and disabled external-write/financial/retry capabilities.
5. Requires `GET /console` and `GET /docs` to return HTTP 200.
6. Sends a graceful process interrupt and requires exit code 0 for a passing result.
7. Prints a machine-readable JSON result and exits non-zero on any failed check.

The server log is stored in the local temporary directory; it is not uploaded.

## Owner command

After following the environment preparation section of [Stage 44](STAGE_44_LOCAL_DEMO_ACTIVATION_RUNBOOK_2026-11-30.md), run from the repository root:

```powershell
python scripts/owner_local_smoke.py
```

Expected passing evidence includes `"result": "passed"`, a ready worker count of 1, zero configured provider routes, disabled external/financial capabilities, and `shutdown.graceful: true`. On Windows, `shutdown.exit_code` may be 3 with `shutdown.exit_code_interpretation: "uvicorn_sigbreak_reraised_after_clean_shutdown"`.

Do not apply `scripts/seed_initial_portfolio.py --apply` during this smoke step.

## Validation limits

- The GitHub Actions allowance remains a cost gate; no workflow was triggered.
- The current assistant execution environment has no mounted repository checkout at `/mnt/data/ai-business-ecosystem-work`, and this session cannot start a process on the owner's Windows computer.
- The owner ran the original helper on Windows with Python 3.12 and supplied its JSON output. The API/worker runtime checks passed, both UI/documentation routes returned HTTP 200, and the log showed `Application shutdown complete.` followed by `Finished server process`. The original helper still marked the run failed because Windows reported exit code 3 after this clean Uvicorn shutdown sequence.
- The owner reran the corrected helper and supplied a passing JSON result. Observed values: `result: passed`; runtime `demo_mode: true`; `worker_enabled: true`; `worker_state: ready`; `worker_count: 1`; `configured_provider_routes: 0`; external writes, financial actions and automatic provider retries all `false`; console HTTP 200 (`text/html`); API docs HTTP 200; `failure: null`; no portfolio seed, provider calls or proposal sandbox execution; shutdown `graceful: true`, exit code `3`, interpretation `uvicorn_sigbreak_reraised_after_clean_shutdown`.
- This is verified owner-machine local demo evidence. It does not prove provider connectivity, cross-provider collaboration, general task planning, code execution, production deployment, or revenue.
- The original harness and tests had only been source-read-back before the owner run. This report does not claim the new regression tests passed.
- The next evidence must come from running the command on the owner machine and preserving the JSON output and any failure log. This proves only a local demo runtime, not live provider collaboration, autonomous product work, safe code execution, deployment, or revenue.

## Next

Have the owner rerun the corrected local smoke helper and record its passing JSON result. Then continue with MVP-02: durable owner-goal task intake, planning, assignment, status, evidence, and review. Keep live provider calls and proposal execution disabled until their separate acceptance gates are satisfied.
