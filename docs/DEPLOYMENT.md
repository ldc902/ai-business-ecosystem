# Deployment Checklist

## GitHub
- The dedicated private repository is ldc902/ai-business-ecosystem; application files live at the repository root on main.
- Never commit .env, provider credentials, personal data, or database files.
- Confirm GitHub Actions CI passes before connecting hosting.

## Railway
- Authorize Railway to access the private GitHub repository.
- Review the .railway/railway.ts configuration plan before applying it. The service source is the repository main branch and the build context is its root.
- Keep APP_ENV=production and DEMO_MODE=true for initial deployment.
- Set a strong APP_API_KEY in Railway's secret variables. Protected API routes fail closed without it. /health remains public for platform health checks.
- Do not distribute the generated domain before authentication and usage controls are verified.

## Persistence
The default SQLite path resolves under /app/data in the Docker container. Attach a Railway Volume at /app/data and set DATABASE_PATH=/app/data/ai_company.sqlite3 before relying on task history. Do not scale this SQLite service to multiple replicas. Use PostgreSQL and a durable queue before horizontal scaling.

## Paid AI providers
Only after the demo deployment and API authentication have been verified:
1. Create provider credentials in the official provider consoles.
2. Set keys and exact model IDs as secret variables.
3. Configure billing limits and alerts with each provider.
4. Set DEMO_MODE=false and redeploy.
5. Run one controlled test and verify provider, model, token usage, and audit events.

## Release gates
- CI passes and /health returns HTTP 200.
- Missing/wrong bearer keys are rejected; the configured key is accepted.
- Production fails closed if APP_API_KEY is absent.
- Persistent storage is verified before task history is relied upon.
- No public write, publishing, payment, or banking actions are connected.
