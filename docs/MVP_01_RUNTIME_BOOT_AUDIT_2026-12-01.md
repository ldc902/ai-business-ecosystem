# MVP-01 — minimum runtime boot-path audit

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Audited commit:** `d5a899bfb98f008780bfae2050d18254d2ba70eb`  
**Status:** **Static source audit complete; local runtime activation and runtime smoke tests remain pending.**

## 1. Purpose

The owner's latest directive sets a new immediate objective: activate the minimum governed AI ecosystem first, then hand the existing product portfolio to that ecosystem. MVP-01 checks whether the repository already has a viable local boot path and separates existing code from capabilities that are only planned, mocked, or blocked.

This report is a GitHub source inspection. It is **not** evidence that the application was started, that tests passed, that a provider was contacted, or that any service is deployed.

## 2. Existing components found in the integration branch

### API and local owner console

- The application is a FastAPI app with an ASGI lifespan hook. See [api.py, lifespan](../src/ai_company/api.py#L167-L217).
- The static operator console is served from the same origin at `/console`. See [api.py, console route](../src/ai_company/api.py#L278-L311).
- The console provides `/help`, `/status`, `/agents`, `/review`, `/queue`, and `/job` commands. Free text is routed to `/review`, a bounded strategy/research review—not a general-purpose command router or unrestricted shell. See [console.js, command guide and routing](../src/ai_company/static/console.js#L171-L183) and [console.js, command dispatch](../src/ai_company/static/console.js#L279-L314).
- Liveness, readiness, and runtime status endpoints exist: `GET /health`, `GET /ready`, and `GET /v1/runtime/status`. Runtime status reports worker state, queue counts, autonomy state, provider routes, and capability flags. See [api.py, health/readiness/status](../src/ai_company/api.py#L810-L900).

### API + embedded worker + persistent database

- The worker is opt-in. When `EMBEDDED_WORKER_ENABLED=true`, the API lifespan creates exactly one embedded `WorkerService` in the same process and closes it during shutdown. This is intentionally a single-node topology while SQLite is used. See [api.py, lifespan](../src/ai_company/api.py#L167-L217).
- The worker constructs the durable queue, spend ledger, data-sharing ledger, portfolio registry, provider gateway, task handlers, and scheduler. The portfolio preflight handler deliberately stops at the `planning` state; it does not apply patches, run commands, or change Git refs. See [worker_service.py, service setup](../src/ai_company/worker_service.py#L132-L204) and [worker_service.py, portfolio preflight](../src/ai_company/worker_service.py#L290-L330).
- SQLite and PostgreSQL database configuration are supported in the database layer. The existing local activation runbook selects a single SQLite file. See [database.py](../src/ai_company/database.py#L56-L100) and the [Stage 44 local activation runbook](STAGE_44_LOCAL_DEMO_ACTIVATION_RUNBOOK_2026-11-30.md).

### Multi-agent and provider foundation

- The business council has distinct research, secondary research, strategy, critic, and executive roles. See [agents.py, role prompts](../src/ai_company/agents.py#L38-L79).
- The provider adapter currently supports OpenAI, DeepSeek, and Groq official endpoints. Meta, Anthropic, and Gemini adapters are not present in this audited provider gateway. See [providers.py, supported endpoints](../src/ai_company/providers.py#L58-L65).
- Provider role routing is configurable. The current example routes research/strategy to DeepSeek, critic to Groq, executive to OpenAI, and secondary research to Groq. The example credentials and model IDs are blank. See [config.py, provider setup](../src/ai_company/config.py#L139-L193) and [.env.example](../.env.example).
- In demo mode, the gateway returns deterministic demo responses and makes no network/provider call. This mode is suitable for plumbing tests only; it does not prove genuine model intelligence or cross-provider collaboration. See [providers.py, gateway completion](../src/ai_company/providers.py#L230-L309).

## 3. Critical blockers

### A. Live mode is deliberately impossible at present

The live-readiness function checks for a strong application key, configured required role routes, at least two distinct configured providers, billing-limit confirmation, data-sharing review confirmation, and a positive review spend cap. It then unconditionally adds `business_council_live_mode_locked_pending_validation`, causing live startup to fail even when the other settings are supplied. See [config.py, live readiness](../src/ai_company/config.py#L301-L363).

This is a deliberate safety lock, not a missing API key. Do **not** remove it by changing an environment flag. It must be replaced only after the live provider/spend/data-sharing path has end-to-end regression coverage and the owner-side billing and privacy conditions are independently confirmed.

### B. Runtime activation has not been evidenced

The [Stage 44 runbook](STAGE_44_LOCAL_DEMO_ACTIVATION_RUNBOOK_2026-11-30.md) describes an owner-run Windows/PowerShell local demo. It explicitly records that no local process or hosted resource was started from the session. The current example configuration keeps `DEMO_MODE=true`, `EMBEDDED_WORKER_ENABLED=false`, provider keys blank, and proposal sandbox execution/security attestation false.

This session has no checked-out copy of the repository in its execution workspace and cannot start a process on the owner's Windows machine. Therefore no local health check, worker heartbeat, persistent restart, backup/restore, or browser-console interaction was executed for this audit.

### C. The current console is not yet the complete ecosystem command interface

The console can review an objective and queue a council review while the worker is running. It cannot yet take an arbitrary owner goal and autonomously decompose it into product, engineering, research, publishing, finance, and operations tasks with durable cross-agent ownership. The existing product preflight path stops at planning.

### D. Safe source execution is still disabled

The proposal snapshot/validation path is present, but the real OCI runtime and security attestation have not been verified on a host with the required isolation capability. Stage 48E validation-run journaling and real-host acceptance remain required before model-generated code can be executed. No host-shell fallback is permitted.

## 4. Existing tests found, not executed

The branch contains test modules for embedded-worker lifespan, live-mode readiness/startup, console assets/authentication, council job APIs, and worker lifecycle. Their presence is source evidence only. No test command was run for this report, and no CI workflow was triggered.

Relevant test files:
- `tests/test_embedded_worker_lifespan.py`
- `tests/test_live_mode_readiness.py`
- `tests/test_live_mode_startup.py`
- `tests/test_console.py`
- `tests/test_council_queue_api.py`
- `tests/test_worker_service.py`

## 5. MVP-01 conclusion

The repository already contains a viable **local demo boot path** and an operator console, but the minimum operational multi-provider AI ecosystem is **not yet active**.

Verified source-level capabilities:
- FastAPI API and same-origin console;
- embedded single-process worker option;
- persistent database/queue/portfolio foundations;
- multi-role council and OpenAI/DeepSeek/Groq adapters;
- health/readiness/runtime status;
- demo/live separation and provider spend/data-sharing gates.

Not verified or currently blocked:
- owner-run local process activation;
- actual model-provider calls;
- real cross-provider collaboration;
- an arbitrary-goal task planner and general task handoff;
- safe proposal code execution;
- hosted deployment;
- autonomous product completion;
- public monetization or owner-account revenue.

## 6. Next exact action

**MVP-01B — owner-run local demo smoke test.** The next unavoidable human action is to start the local service on the owner's computer, because this session cannot control that machine. Use the [Stage 44 local activation runbook](STAGE_44_LOCAL_DEMO_ACTIVATION_RUNBOOK_2026-11-30.md) and its cross-platform `scripts/owner_local_smoke.py` helper. Keep `DEMO_MODE=true`, leave all provider keys blank, keep the proposal sandbox flags false, and do not enable live mode. Set only the local owner-admin key and approver identifier in the uncommitted `.env`; set `EMBEDDED_WORKER_ENABLED=true`; start one Uvicorn process. Run `python scripts/owner_local_smoke.py`; it verifies `/health`, `/ready`, `/v1/runtime/status`, `/console`, and `/docs`, then attempts graceful shutdown. Save its JSON output. Do not apply portfolio seed data during this smoke test.

Expected result: a local demo console and embedded worker can be observed running, with zero provider calls and no billable provider usage. This is a **local demo**, not the operational multi-provider ecosystem.

After the smoke result is recorded, continue MVP-02: close runtime gaps, build the durable owner-goal task lifecycle, then prepare the real-provider end-to-end validation needed to replace the live-mode lock safely.

## 7. Cost and effect record

- GitHub documentation/source reads only.
- No GitHub Actions run triggered.
- No provider API call, paid token usage, new subscription, Railway resource, deployment, account creation, listing, post, advertisement, buyer message, contract, purchase, or payout.
- No secret or personal financial information was requested or committed.
