# Deployment checklist

> **Current deployment state — 5 December 2026:** Railway has one API service and one 500 MB volume staged in an unapplied 25-change production patch. There are zero verified deployments, no live domain and no running always-on worker. Treat the patch as a proposal only. Keep provider dispatch and external actions disabled. The deployment checklist below describes prerequisites and historical implementation decisions; the current status is in [`PROJECT_STATE.md`](PROJECT_STATE.md).


## GitHub

- The repository `ldc902/ai-business-ecosystem` is public. Keep the application files at the repository root on `main`; assume source, history, logs and workflow artifacts are publicly readable.
- Keep `.env`, API keys, personal data, and database files out of version control.
- Confirm the GitHub Actions CI workflow is green before connecting hosting.

## Public repository and workflow artifacts

This repository is public. Anyone with repository read access can download workflow artifacts. They are suitable only for synthetic samples and public release bundles, not confidential customer files, credentials, private execution evidence or unpublished customer deliverables. Do not describe these artifacts as private storage.

## Railway

- Create a Railway project and connect a service to the public repository `ldc902/ai-business-ecosystem` only after reviewing deployment permissions and the build context.
- Deploy from the repository root. The root `Dockerfile` provides the container build and start command.
- The image creates a dedicated `ai-ecosystem` identity (UID/GID 10001). Railway mounts volumes as root, so the deployment sets `RAILWAY_RUN_UID=0` for a restricted bootstrap step. It validates the fixed `/app/data` path, changes ownership only for that directory and the SQLite database plus its own journal/WAL sidecars, clears supplementary groups, then drops to UID/GID 10001 before `exec`-starting Uvicorn. It never recursively changes ownership of the volume. Do not add a Docker `USER` directive unless the platform's volume ownership contract changes and is re-tested.
- The dedicated `Container Runtime` workflow builds the production image, verifies that PID 1 runs as UID/GID 10001, checks production bearer authentication and demo-mode capabilities, runs SQLite integrity checks as the app user, and restarts the container against the same mounted directory to prove persistence. This is synthetic CI container evidence; it does not provision or deploy Railway resources.
- `.railway/railway.ts` describes one API service, one 500 MB persistent volume at `/app/data`, one Singapore replica, and the embedded worker enabled in demo mode. This is unapplied source configuration; one matching API service and volume are staged in an unapplied Railway patch, but no deployment or running service is verified. This project deliberately avoids the legacy `railway.json` / `railway.toml` config-as-code mechanism.
- Set `APP_ENV=production` and keep `DEMO_MODE=true`. Production startup requires a strong `APP_API_KEY` (at least 32 non-whitespace characters) even in demo mode; configure it as a Railway secret before the first deployment. The IaC does not include provider keys, an application API key, owner-admin credentials, or a public domain.
- `LLM_TIMEOUT_SECONDS` is bounded to 5–120 seconds; `MAX_OUTPUT_TOKENS_PER_AGENT` is capped at 4096; `MAX_CONCURRENT_REVIEWS` is capped at four (default: one). Automatic SDK retries are disabled to avoid unplanned duplicate requests. Invalid `DEMO_MODE` values fail startup rather than silently enabling live calls.
- Generate a strong unique bearer key locally and set `APP_API_KEY` as a Railway secret variable before deploying. The FastAPI lifespan refuses to start in production when the key is missing, shorter than 32 characters, or contains whitespace/control characters; this remains true with `DEMO_MODE=true`. `/health` and `/ready` are public only after the service has passed startup authentication.
- Do not create or distribute a public domain until the API key, HTTPS, readiness, runtime status, and backup policy have been checked. Review `railway config plan` before provisioning and do not apply without explicit owner approval because cloud resources may incur charges.

## Embedded queue worker

The API supervises one embedded worker inside the same process through FastAPI lifespan management. The Railway IaC proposal sets `EMBEDDED_WORKER_ENABLED=true` only with one replica and persistent storage. Local `.env.example` retains the safer opt-out default `false`.

- Keep exactly one API replica. Each API process would start its own worker and scheduler; SQLite is not a distributed queue.
- Mount the persistent Railway volume at `/app/data` and set `DATABASE_PATH=/app/data/ai_company.sqlite3`.
- Keep `DEMO_MODE=true` for the first launch. The worker may process demo council jobs without provider calls and will also execute the fixed catalogued read-only public-source schedules.
- Keep provider keys absent until provider-side spending limits and controlled live-mode checks are completed.
- Set `APP_API_KEY` as a secret before exposing protected routes. Owner-admin secrets are not needed by the worker because no external-write handlers are registered.
- Use public `GET /ready` as the worker-aware readiness check. Use authenticated `GET /v1/runtime/status` to inspect state, registered task types, queue counters, provider configuration presence, and disabled external/financial capabilities. Neither route reveals secrets or job input payloads.
- The supervised `WorkerService` now also registers `agent_run_no_provider` (PR #179): it can consume an idempotent, source-bound goal-task handoff, verify linked task context against the immutable run contract, and record a status receipt. This handler performs no provider inference, credential retrieval, code execution or repository write. It does not start the separate local `AgentRuntimeClient`/`AgentReviewClient` CLIs; a unified local runtime supervisor is still a required milestone before claiming autonomous product execution.
- Configure and verify daily volume backups in the Railway dashboard; the repository IaC does not create backup schedules.

When enabled, the worker starts with the API, shuts down through the API lifespan, and fails API startup if its initial readiness check fails. If it stops later, `/ready` returns HTTP 503 so the platform can detect the unhealthy deployment, and runtime status reports the worker failure. A future multi-replica deployment must migrate every remaining SQLite store and queue semantics to a shared database before adding separate API/worker services.

## Persistent data

The default SQLite path is `./data/ai_company.sqlite3`, which resolves under `/app/data` in the included Dockerfile. A container filesystem is not a durable database. The Railway IaC proposal attaches a 500 MB volume at `/app/data` and points `DATABASE_PATH` to `/app/data/ai_company.sqlite3`. Monitor volume usage and database growth; revisit capacity before it fills. Configure daily backups in Railway after provisioning and verify restoration. Do not scale this SQLite service to multiple replicas. For multi-user or horizontally scaled use, migrate all SQLite-backed stores to managed PostgreSQL and a distributed queue before adding replicas.

## Governed live-provider runtime status

**Live provider inference is currently disabled.** Keep `DEMO_MODE=true` in development and production. Setting `DEMO_MODE=false` fails API and standalone-worker startup with `governed_provider_dispatch_runtime_not_integrated`. The legacy `LLMGateway` also refuses direct non-demo calls, even when model IDs or environment credentials are present.

The default `.env.example` contains model IDs and role routing only; provider API keys are no longer loaded from `.env`. The local credential CLI stores API keys only in an approved operating-system keyring:

- Windows Credential Locker
- macOS Keychain
- Freedesktop Secret Service
- KDE KWallet

Install dependencies with `python -m pip install -e ".[dev]"`, then use `ai-ecosystem-provider-credential set openai` (or another supported provider) to enter a key with hidden terminal input. The command asks for confirmation and prints only a success/failure status. `ai-ecosystem-provider-credential status` shows whether each provider credential is configured without revealing any value. `ai-ecosystem-provider-credential delete openai` requires typed confirmation.

The application rejects null, plaintext, unapproved third-party and unapproved file-based keyring backends. If an approved OS keyring backend is unavailable or locked, credential operations fail closed; there is no environment-variable or plaintext-file fallback. Linux desktop/headless deployments may need a logged-in Secret Service or KWallet session. The local OS keyring is not automatically shared with Railway or another cloud host.

The one-time credential broker revalidates the running agent, source-bound task, current registry snapshot, privacy classification, exact one-shot owner approval and active VND budget before retrieving a credential. It marks the reservation's one-time credential handoff before returning the key in local process memory. It does not create an SDK client or send a network request. If the process stops after the handoff marker, the same reservation cannot retrieve the key again and must be reconciled by an owner. The FastAPI execution builder constructs `KeyringSecretStore` inside the API process, so the credential must exist in that API host's approved OS keyring. A Railway container cannot read the owner's desktop Credential Locker/Keychain; no cloud-secret-manager adapter is currently implemented. Do not add plaintext/environment fallback or assume the local keyring is shared with Railway. Cloud provider execution requires a separately reviewed cloud secret-store integration or a local API/executor deployment.

Groq's Chat Completions adapter uses the documented `max_completion_tokens` field; DeepSeek's Chat Completions adapter uses `max_tokens`. This distinction is bound into the exact owner-approved request fingerprint and checked immediately before SDK invocation. PR #178 also adds and passes a full deterministic Groq reservation → one-time keyring broker → one provider request → usage receipt → VND settlement integration test (fake credentials/client only); DeepSeek and Groq therefore both have full mocked settlement-path coverage. This is code-level evidence only, not a live provider-account or invoice reconciliation.

The source-bound approval and VND reservation stages, local keyring storage, one-time credential broker, immutable price-binding ledger, durable usage receipt and one-attempt settlement service are implemented. PR #175 now wires OpenAI Responses plus fixed-endpoint DeepSeek/Groq Chat Completions adapters into the authenticated FastAPI agent-reservation/execution routes and the local `AgentRuntimeClient`. Every adapter uses a one-time broker-issued lease; DeepSeek/Groq switches are default-off, OpenAI remains default-off, and the API rejects all provider network calls whenever `DEMO_MODE=true`. Exact request bodies are approval-fingerprint-bound, retries and tools are disabled, and uncertain outcomes retain the reservation for owner reconciliation. The standalone `WorkerService`, `CouncilReviewTaskHandler` and `BusinessOrchestrator` are not yet integrated with these source-bound agent runs; they continue to use the intentionally demo-only legacy `LLMGateway`. Consequently `validate_live_mode_readiness()` still blocks every `DEMO_MODE=false` startup with `governed_provider_dispatch_runtime_not_integrated`. The versioned price ledger supports text input/cached-input/cache-write/output categories and immutable owner-confirmed USD/VND snapshots, but no production price schedule is seeded or bound. No provider-side hard caps have been verified in real accounts and no invoice reconciliation pilot has been completed. Keep `DEMO_MODE=true`, all provider switches false, and do not enter real provider credentials or perform connectivity/billing tests until the council/worker integration, exact model price cards, account hard caps, owner approval and global readiness checks have been completed.

## Release gates

- CI tests pass.
- `/health` returns HTTP 200.
- Protected API routes reject a missing or wrong bearer key.
- Protected API routes accept the configured key.
- Production starts fail-closed if `APP_API_KEY` is absent, shorter than 32 characters, or contains whitespace/control characters. This check is independent of `DEMO_MODE`.
- Persistent task storage is verified before relying on task history.
- No public write/publish/payment/banking actions are connected.


## Local settlement analyzer (0.3.1)

- The analyzer is a local CLI, not an upload endpoint. It does not store source workbooks or call LLM providers.
- Use the Seller Center Finance / Settled export, not an order/shipping export containing buyer details. The parser rejects common personal-contact/delivery headers.
- It requires a known Order/adjustment ID and Settlement amount header. Unsupported layouts fail rather than guess.
- It infers the revenue/fee formula from the sign convention in the actual file and reports the formula used. Verify every financial result against the Fees Explanation tab and your accountant before action.
- Do not deploy file-upload or cross-border personal-data processing until Vietnamese privacy and e-commerce compliance has been reviewed.


## Historical operation boundary — Stage 93 (3 December 2026)

Main now contains PR #179 (`e0bebf86957e926e727a320844175acc0c81e9b4`). The goal planner can assign exact persisted plan tasks to enabled specialists and enqueue them on the durable queue. The worker validates source-bound message/task context and writes status receipts only. It does not implement a product, execute generated code, call an AI provider or mark work complete.

The bounded local `AgentRuntimeClient` and independent `AgentReviewClient` remain separate loopback CLIs rather than one supervised process. Do not expose those CLIs on a public interface or persist their one-time agent credentials in plaintext. A secure local supervisor and reviewed token handoff are required before a real product workload can be run end-to-end.

Keep `DEMO_MODE=true`, all provider dispatch flags false, and Railway resources unapplied. The main branch is currently unprotected. The staged Railway service/volume plan is not a deployed service and carries separate recurring-cost approval, backup/restore and public-domain gates. No provider API request, customer release, sale or payout is evidenced.


## Bounded local goal-to-review run

The local command `ai-ecosystem-local-run --model <installed-ollama-tag>` now uses the existing persisted owner-goal and portfolio records, `GoalRunPlanner`, and the task-filtered `WorkerService --once --task-type agent_run_no_provider` handoff before running the local implementer and independent reviewer. The two subprocesses receive the exact bootstrapped run ID, preventing unrelated older inbox work from being processed.

The command validates the exact installed Ollama model tag and loopback URL before creating the run. Its temporary FastAPI process binds only to `127.0.0.1`, uses a minimal child environment with demo mode forced on, disables the embedded all-purpose worker, pipes one-time agent credentials over stdin, and stops the API at exit. It does not execute generated code, write source files, push commits, create PRs, publish, contact buyers or enable paid model dispatch.

Use `--path <repo-relative-path>` to grant a narrow source path and `--criterion <requirement>` for each acceptance criterion. The default path is `README.md`; do not use a broad repository scope for a first run. The independent reviewer remains a deterministic evidence gate and does not grant owner acceptance. A passing synthetic GitHub integration test does not prove that Ollama is installed or that a real local inference run has succeeded. See `docs/STAGE_94_GOAL_DRIVEN_LOCAL_SUPERVISOR_2026-12-03.md`.
