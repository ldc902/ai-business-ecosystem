# Deployment checklist

## Owner-supplied project instructions

Before planning deployment or making architecture, product, or business decisions, consult [the owner-supplied project instructions (verbatim)](OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md). The linked document preserves the wording provided by the owner on 2 December 2026 without editorial rewriting.

These instructions establish the project's vision and intended direction. They do not override applicable law, provider or platform terms, repository protections, security controls, or action-specific approval requirements. In particular, a general request for autonomy is not blanket authorization for spending, publishing, account changes, financial transactions, legally binding commitments, or irreversible external actions. Keep the deployment requirements below as operational safeguards and record any material interpretation or conflict in the project decision log.


## GitHub

- The dedicated private repository is `ldc902/ai-business-ecosystem`. Keep the application files at the repository root on `main`.
- Keep `.env`, API keys, personal data, and database files out of version control.
- Confirm the GitHub Actions CI workflow is green before connecting hosting.

## Railway

- Create a Railway project and connect a service to `ldc902/ai-business-ecosystem` (or the actual private repository owner/name).
- Deploy from the repository root. The root `Dockerfile` provides the container build and start command.
- `.railway/railway.ts` describes one API service, one 512 MB persistent volume at `/app/data`, one Singapore replica, and the embedded worker enabled in demo mode. This is unapplied source configuration; the Railway project currently has no deployed services or volumes. This project deliberately avoids the legacy `railway.json` / `railway.toml` config-as-code mechanism.
- Set `APP_ENV=production` and keep `DEMO_MODE=true`. The IaC does not include provider keys, an application API key, owner-admin credentials, or a public domain.
- `LLM_TIMEOUT_SECONDS` is bounded to 5–120 seconds; `MAX_OUTPUT_TOKENS_PER_AGENT` is capped at 4096; `MAX_CONCURRENT_REVIEWS` is capped at four (default: one). Automatic SDK retries are disabled to avoid unplanned duplicate requests. Invalid `DEMO_MODE` values fail startup rather than silently enabling live calls.
- Generate a strong unique bearer key locally and set `APP_API_KEY` as a Railway secret variable after provisioning. Protected API routes fail closed in production when this is missing. `/health` is a public liveness endpoint and `/ready` is the public readiness endpoint.
- Do not create or distribute a public domain until the API key, HTTPS, readiness, runtime status, and backup policy have been checked. Review `railway config plan` before provisioning and do not apply without explicit owner approval because cloud resources may incur charges.

## Embedded queue worker

The API supervises one embedded worker inside the same process through FastAPI lifespan management. The Railway IaC proposal sets `EMBEDDED_WORKER_ENABLED=true` only with one replica and persistent storage. Local `.env.example` retains the safer opt-out default `false`.

- Keep exactly one API replica. Each API process would start its own worker and scheduler; SQLite is not a distributed queue.
- Mount the persistent Railway volume at `/app/data` and set `DATABASE_PATH=/app/data/ai_company.sqlite3`.
- Keep `DEMO_MODE=true` for the first launch. The worker may process demo council jobs without provider calls and will also execute the fixed catalogued read-only public-source schedules.
- Keep provider keys absent until provider-side spending limits and controlled live-mode checks are completed.
- Set `APP_API_KEY` as a secret before exposing protected routes. Owner-admin secrets are not needed by the worker because no external-write handlers are registered.
- Use public `GET /ready` as the worker-aware readiness check. Use authenticated `GET /v1/runtime/status` to inspect state, registered task types, queue counters, provider configuration presence, and disabled external/financial capabilities. Neither route reveals secrets or job input payloads.
- Configure and verify daily volume backups in the Railway dashboard; the repository IaC does not create backup schedules.

When enabled, the worker starts with the API, shuts down through the API lifespan, and fails API startup if its initial readiness check fails. If it stops later, `/ready` returns HTTP 503 so the platform can detect the unhealthy deployment, and runtime status reports the worker failure. A future multi-replica deployment must migrate every remaining SQLite store and queue semantics to a shared database before adding separate API/worker services.

## Persistent data

The default SQLite path is `./data/ai_company.sqlite3`, which resolves under `/app/data` in the included Dockerfile. A container filesystem is not a durable database. The Railway IaC proposal attaches a 512 MB volume at `/app/data` and points `DATABASE_PATH` to `/app/data/ai_company.sqlite3`. Monitor volume usage and database growth; revisit capacity before it fills. Configure daily backups in Railway after provisioning and verify restoration. Do not scale this SQLite service to multiple replicas. For multi-user or horizontally scaled use, migrate all SQLite-backed stores to managed PostgreSQL and a distributed queue before adding replicas.

## Governed live-provider runtime status

**Live provider inference is currently disabled.** Keep `DEMO_MODE=true` in development and production. Setting `DEMO_MODE=false` fails API and standalone-worker startup with `governed_provider_dispatch_runtime_not_integrated`. The legacy `LLMGateway` also refuses direct non-demo calls, even when model IDs or environment credentials are present.

The default `.env.example` contains model IDs and role routing only; provider API keys are no longer loaded from `.env`. The local credential CLI stores API keys only in an approved operating-system keyring:

- Windows Credential Locker
- macOS Keychain
- Freedesktop Secret Service
- KDE KWallet

Install dependencies with `python -m pip install -e ".[dev]"`, then use `ai-ecosystem-provider-credential set openai` (or another supported provider) to enter a key with hidden terminal input. The command asks for confirmation and prints only a success/failure status. `ai-ecosystem-provider-credential status` shows whether each provider credential is configured without revealing any value. `ai-ecosystem-provider-credential delete openai` requires typed confirmation.

The application rejects null, plaintext, unapproved third-party and unapproved file-based keyring backends. If an approved OS keyring backend is unavailable or locked, credential operations fail closed; there is no environment-variable or plaintext-file fallback. Linux desktop/headless deployments may need a logged-in Secret Service or KWallet session. The local OS keyring is not automatically shared with Railway or another cloud host.

The one-time credential broker revalidates the running agent, source-bound task, current registry snapshot, privacy classification, exact one-shot owner approval and active VND budget before retrieving a credential. It marks the reservation's one-time credential handoff before returning the key in local process memory. It does not create an SDK client or send a network request. If the process stops after the handoff marker, the same reservation cannot retrieve the key again and must be reconciled by an owner.

The source-bound approval and VND reservation stages, local keyring storage and credential broker are in place. A narrow OpenAI Responses adapter and one-attempt execution service now exist. A versioned owner-confirmed price ledger now records exact per-model USD-per-million rates for ordinary input, cached input, 30-minute cache writes, 12-hour cache writes and output, plus a source-backed USD/VND conversion snapshot. It computes a worst-case token quote rounded upward to whole VND, binds an immutable price snapshot to the reservation before credentials or attempts, and settles actual VND cost from the immutable provider usage receipt. The app and supervised worker are not wired to the OpenAI execution service and its network switch defaults off. No pricing schedule is seeded: an owner must explicitly confirm exact model pricing and an HTTPS FX source before a reservation can be bound. Keep `DEMO_MODE=true`. Do not set `DEMO_MODE=false`, perform a live connectivity test or enter provider keys until the runtime and live-mode gate have been completed and explicitly reviewed.

## Release gates

- CI tests pass.
- `/health` returns HTTP 200.
- Protected API routes reject a missing or wrong bearer key.
- Protected API routes accept the configured key.
- Production starts fail-closed if `APP_API_KEY` is absent.
- Persistent task storage is verified before relying on task history.
- No public write/publish/payment/banking actions are connected.


## Local settlement analyzer (0.3.1)

- The analyzer is a local CLI, not an upload endpoint. It does not store source workbooks or call LLM providers.
- Use the Seller Center Finance / Settled export, not an order/shipping export containing buyer details. The parser rejects common personal-contact/delivery headers.
- It requires a known Order/adjustment ID and Settlement amount header. Unsupported layouts fail rather than guess.
- It infers the revenue/fee formula from the sign convention in the actual file and reports the formula used. Verify every financial result against the Fees Explanation tab and your accountant before action.
- Do not deploy file-upload or cross-border personal-data processing until Vietnamese privacy and e-commerce compliance has been reviewed.
