# Deployment checklist

## GitHub

- The dedicated private repository is `ldc902/ai-business-ecosystem`. Keep the application files at the repository root on `main`.
- Keep `.env`, API keys, personal data, and database files out of version control.
- Confirm the GitHub Actions CI workflow is green before connecting hosting.

## Railway

- Create a Railway project and connect a service to `ldc902/ai-business-ecosystem` (or the actual private repository owner/name).
- Deploy from the repository root. The root `Dockerfile` provides the container build and start command.
- Apply `.railway/railway.ts` using the current Railway Infrastructure as Code workflow. This project deliberately avoids the legacy `railway.json` / `railway.toml` config-as-code mechanism.
- Set `APP_ENV=production` and `DEMO_MODE=true`. Demo mode is a hard no-network/no-billing switch even when valid provider credentials are present.
- `LLM_TIMEOUT_SECONDS` is bounded to 5–120 seconds; `MAX_OUTPUT_TOKENS_PER_AGENT` is capped at 4096; `MAX_CONCURRENT_REVIEWS` is capped at four (default: one). Automatic SDK retries are disabled to avoid unplanned duplicate requests. Invalid `DEMO_MODE` values fail startup rather than silently enabling live calls.
- Generate a strong bearer key locally and set `APP_API_KEY` as a Railway secret variable. Protected API routes fail closed in production when this is missing. `/health` is intentionally public for platform checks.
- Initially keep the generated domain private or do not distribute it until authentication and usage controls are checked.

## Embedded queue worker

The API can supervise one worker inside the same process through FastAPI lifespan management. This is an opt-in single-instance deployment mode; `EMBEDDED_WORKER_ENABLED=false` remains the default in `.env.example` and Railway IaC.

Before setting `EMBEDDED_WORKER_ENABLED=true`:

- Keep exactly one API replica. Each API process would start its own worker and scheduler; SQLite is not a distributed queue.
- Attach durable storage at `/app/data` and set `DATABASE_PATH=/app/data/ai_company.sqlite3`. Do not enable the worker on an ephemeral filesystem if queued work and task history must survive restarts.
- Keep `DEMO_MODE=true` for the first launch. The worker may process demo council jobs without provider calls and will also execute the fixed catalogued read-only public-source schedules.
- Keep provider keys absent until provider-side spending limits and controlled live-mode checks are completed.
- Set `APP_API_KEY` as a secret before exposing protected routes. Owner-admin secrets are not needed by the worker because no external-write handlers are registered.
- Use the protected `GET /v1/runtime/status` route to read the worker state, registered task types, queue counters, provider configuration presence, and disabled external/financial capabilities. It does not reveal secrets or queue inputs.

When enabled, the worker starts with the API, shuts down through the API lifespan, and fails API startup if its initial readiness check fails. If it stops later, runtime status reports the worker failure. A future multi-replica deployment must migrate the queue and all task ledgers to shared PostgreSQL before adding separate API/worker services.

## Persistent data

The default SQLite path is `./data/ai_company.sqlite3`, which resolves under `/app/data` in the included Dockerfile. A container filesystem is not a durable database. If task history must survive restarts, attach a Railway Volume at `/app/data` and set `DATABASE_PATH=/app/data/ai_company.sqlite3`. Do not scale this SQLite service to multiple replicas. For multi-user or horizontally scaled use, migrate to managed PostgreSQL and a durable job queue before adding replicas.

## Live-mode activation gate

Setting `DEMO_MODE=false` now fails API and standalone-worker startup unless all of these checks pass:

- `APP_API_KEY` contains at least 32 non-control characters. Live mode requires this even in development, so a live endpoint cannot accidentally become unauthenticated.
- The four required role routes (`research`, `strategy`, `critic`, `executive`) each have an API key and model ID.
- At least two distinct provider routes are configured. This confirms route diversity only; it does not independently verify model lineage.
- `LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED=true` is set after the operator configures and checks spending limits/alerts directly in each provider account.
- `LIVE_DATA_SHARING_REVIEW_CONFIRMED=true` is set after the operator reviews provider data handling, retention terms, applicable agreements and the intended data scope.

The last two values are explicit operator attestations. The application cannot query or independently verify provider-account budgets, legal agreements, data retention settings, or the human quality of that review. Runtime status reports them as `operator_attested_not_independently_verified`; never treat them as proof of compliance.

Both flags default to `false`. Keep them false and leave `DEMO_MODE=true` unless the checks have actually been completed. After configuration, use authenticated `GET /v1/runtime/status` to inspect `live_mode_readiness` and confirm that all required provider routes are present. Credential presence is not a connectivity test; test connectivity only in a separate, tightly capped validation step. Provider calls can incur charges.

## Activate paid model providers

Only after the demo deployment and API key have been verified:

1. Create provider credentials in each provider's official console.
2. Set each provider key and exact model ID as secret/service variables.
3. Check provider-side billing limits and alerts. Application token limits are not account-level spending limits.
4. Complete the [Live-mode activation gate](#live-mode-activation-gate), set both operator attestation flags to `true`, and confirm that authenticated `GET /v1/runtime/status` reports `live_mode_readiness.ready=true`.
5. Only then set `DEMO_MODE=false` and redeploy. Run one small controlled request within provider-side spend caps and verify provider/model/token metadata in the task result and audit log.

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
