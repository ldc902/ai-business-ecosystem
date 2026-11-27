# Deployment checklist

## GitHub

- The dedicated private repository is ldc902/ai-business-ecosystem. Keep application files at the repository root on main.
- Keep .env, API keys, personal data and database files out of version control.
- Confirm the GitHub Actions CI workflow is green before connecting hosting.

## Railway

- Authorize Railway to access the private GitHub repository.
- Deploy from the repository root. The root Dockerfile provides the container build and start command.
- Apply .railway/railway.ts using the current Railway Infrastructure as Code workflow.
- Keep APP_ENV=production and DEMO_MODE=true. Demo mode is a hard no-network/no-billing switch even when valid provider credentials are present.
- LLM_TIMEOUT_SECONDS is bounded to 5–120 seconds; MAX_OUTPUT_TOKENS_PER_AGENT is capped at 4096; MAX_CONCURRENT_REVIEWS is capped at four per process (default: one). Automatic SDK retries are disabled.
- Generate a strong bearer key locally and set APP_API_KEY as a Railway secret variable. Protected API routes fail closed in production when this is missing. /health is intentionally public for platform checks.
- Do not distribute the generated domain before authentication and usage controls are checked.

## Persistent data

The default SQLite path resolves under /app/data in the Docker container. Attach a Railway Volume at /app/data and set DATABASE_PATH=/app/data/ai_company.sqlite3 before relying on task history. Do not scale this SQLite service to multiple replicas. For multi-user or horizontally scaled use, migrate to managed PostgreSQL and a durable job queue.

## Paid AI providers

Only after the demo deployment and API key have been verified:
1. Create provider credentials in each provider's official console.
2. Set each provider key and exact model ID as secret/service variables.
3. Check provider-side billing limits and alerts. Application token limits are not account-level spending limits.
4. Set DEMO_MODE=false and redeploy.
5. Run a small controlled request and verify provider/model/token metadata in the task result and audit log.

## Local settlement analyzer (0.3.0)

- The analyzer is a local CLI, not an upload endpoint. It does not store source workbooks or call LLM providers.
- Use the Seller Center Finance / Settled export, not an order/shipping export containing buyer details.
- It requires known Order/adjustment ID and Settlement amount headers. Unsupported layouts fail rather than guess.
- It infers the revenue/fee formula from the sign convention in the actual file and reports which formula it used. Verify every financial result against the Fees Explanation tab and your accountant before action.
- Header-based personal-data screening catches common fields but is not a complete privacy classifier; inspect the file before processing.
- Do not deploy file-upload or cross-border personal-data processing until Vietnamese privacy and e-commerce compliance has been reviewed.
