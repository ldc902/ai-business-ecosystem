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

## Persistent data

The default SQLite path is `./data/ai_company.sqlite3`, which resolves under `/app/data` in the included Dockerfile. A container filesystem is not a durable database. If task history must survive restarts, attach a Railway Volume at `/app/data` and set `DATABASE_PATH=/app/data/ai_company.sqlite3`. Do not scale this SQLite service to multiple replicas. For multi-user or horizontally scaled use, migrate to managed PostgreSQL and a durable job queue before adding replicas.

## Activate paid model providers

Only after the demo deployment and API key have been verified:

1. Create provider credentials in each provider's official console.
2. Set each provider key and exact model ID as secret/service variables.
3. Check provider-side billing limits and alerts. Application token limits are not account-level spending limits.
4. Set `DEMO_MODE=false` and redeploy.
5. Run a small controlled request and verify provider/model/token metadata in the task result and audit log.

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
