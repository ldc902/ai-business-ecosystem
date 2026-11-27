# AI Business Ecosystem — Starter 0.2.2

A governed multi-provider AI business orchestration prototype. It is not an autonomous company and is not production-ready.

## Included
- Four specialist roles: Market Research, Business Strategy, Independent Critic, and Executive Director.
- Configurable OpenAI, DeepSeek, and Groq API routing.
- Parallel research and strategy, followed by critique and executive synthesis.
- SQLite task history and audit events.
- Default-deny governance and bearer-key API protection.
- Demo mode that never contacts providers, strict fail-safe mode parsing, bounded provider timeouts, disabled automatic retries, constrained request sizes and concurrency, Dockerfile, GitHub Actions CI, and Railway Infrastructure as Code.

## Limitations
No autonomous account creation, publishing, email sending, purchases, money movement, banking access, or live web research is enabled. Demo results are illustrative, not market evidence. Revenue is not guaranteed. Spending must follow customer validation.

## Run locally
Use Python 3.11 or 3.12. Create a virtual environment, install development dependencies with `python -m pip install -e ".[dev]"`, copy `.env.example` to `.env`, keep DEMO_MODE=true, and run `uvicorn ai_company.api:app --reload` from the project root. Open http://127.0.0.1:8000/docs.

## API
POST /v1/strategy/review accepts an objective and optional constraints. Protected routes accept an Authorization Bearer token when APP_API_KEY is configured. In production, missing APP_API_KEY causes protected routes to fail closed. /health remains public for health checks.

## Providers
Set API keys and exact model IDs locally or in the hosting provider's secret manager. Assign providers through RESEARCH_PROVIDER, STRATEGY_PROVIDER, CRITIC_PROVIDER, and EXECUTIVE_PROVIDER. DEMO_MODE=true is a hard no-network/no-billing switch even when provider credentials are configured. Only set DEMO_MODE=false after testing credentials and configuring provider-side billing limits. Provider timeouts are bounded by LLM_TIMEOUT_SECONDS (5–120 seconds), output tokens per agent are capped at 4096, and SDK retries are disabled by default to avoid surprise duplicate usage. Never share or commit secrets.

## Deployment
This private repository is ldc902/ai-business-ecosystem. Railway's IaC definition points to its main branch. Authorize Railway to access the repository, review an IaC plan before applying, and set APP_API_KEY as a secret before exposing a public domain. Attach persistent storage at /app/data before relying on SQLite task history. Do not use multiple replicas with SQLite; migrate to PostgreSQL and a durable queue first.

See docs/ROADMAP.md, docs/DECISION_LOG.md, and docs/DEPLOYMENT.md for phase gates and operational policies.
