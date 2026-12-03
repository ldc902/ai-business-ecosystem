# Railway infrastructure configuration

`.railway/railway.ts` describes one API service and one persistent volume.

## Intended topology

- One service and one replica in Singapore.
- A 512 MB volume mounted at `/app/data`.
- `DATABASE_PATH=/app/data/ai_company.sqlite3`.
- The API supervises one embedded worker; no second service shares SQLite.
- Demo mode is hard-enabled; provider keys and `APP_API_KEY` are not stored in source.
- `RAILWAY_RUN_UID=0` lets the small startup entrypoint initialize the root-owned Railway volume. It changes ownership only for the fixed SQLite directory/database/sidecars, clears supplementary groups, then drops to UID/GID 10001 before starting Uvicorn.
- The Container Runtime workflow validates the built image, production authentication, API health, actual PID 1 identity, SQLite integrity and persistence across container replacement. It is not a Railway deployment and creates no cloud resources.

## Review before provisioning

The configuration is source-controlled intent, not applied Railway state. The current Railway project has no services or volumes.

After the project is linked and the private GitHub repository is authorized, run:

```bash
railway config plan
```

Review the complete plan. It should describe only the intended API service and persistent volume. Stop if the plan includes deletes, unrelated variable changes, extra services, extra replicas, or any unexpected billable resources.

**Do not run `railway config apply` without explicit owner approval.** Applying this file provisions cloud resources and may incur charges. Never place application/provider/owner secrets in this file.

After approved provisioning, add `APP_API_KEY` in Railway's secret manager, keep `DEMO_MODE=true` and provider keys absent, configure daily volume backups, and verify `/ready` plus authenticated `/v1/runtime/status`. See `docs/STAGE_09B_PERSISTENT_SINGLE_INSTANCE_RUNTIME.md` and `docs/DEPLOYMENT.md`.
