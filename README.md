# AI Business Ecosystem — Starter 0.3.1

A governed multi-provider AI business orchestration prototype. It is not an autonomous company and is not production-ready.

## Included
- Four specialist roles: Market Research, Business Strategy, Independent Critic, and Executive Director.
- Configurable OpenAI, DeepSeek, and Groq API routing.
- Parallel research and strategy, followed by critique and executive synthesis.
- SQLite task history and audit events.
- A bounded SQLite work queue with idempotency, atomic claims, allowlist-filtered claims, lease expiry/renewal, retry limits, and stale-worker fencing.
- An allowlisted async worker library and a supervised local service CLI with bounded task timeouts, graceful signal shutdown, structured aggregate health output, and a durable interval scheduler (not deployed or running as a service).
- Scoped-approval and VND-only budget-reservation primitives, plus a separate owner-authenticated control-plane API for exact-scope grants, revocation, budget limits, and audit reads (not configured or connected to external actions).
- Default-deny governance, a separate fail-closed owner approval control plane, and a public-source evidence pipeline with a fixed six-source catalog, recurring read-only queue handler, durable provenance, per-host throttling, and a deterministic claim/evidence ledger (no automatic LLM synthesis yet).
- Demo mode that never contacts providers, bounded provider timeouts, disabled automatic retries, Dockerfile, GitHub Actions CI, and Railway Infrastructure as Code.

## Limitations
The system is not yet an unattended business: the queue, allowlisted worker, supervised service CLI, durable scheduler, and catalogued public-source research handler are implemented, but no worker process or external process supervisor is deployed or running. Stage 04H adds six fixed public sources with weekly/fortnightly schedules, staggered first runs, durable per-host throttling, and evidence-only task results; no actual worker fetch has been performed. Stage 04I adds an append-only claim/evidence ledger with exact excerpts, freshness and contradiction status on the current branch; it does not prove truth or customer demand and no LLM synthesis is enabled. The owner-control API uses a separate 32+ character bearer secret and server-configured approver identity; the secret is unset, no budget is configured, and no external action executor is connected. No autonomous account creation, publishing, email sending, purchases, money movement, or banking access is enabled. Demo results are illustrative, not market evidence. Revenue is not guaranteed. Spending must follow customer validation.

## Run locally
Use Python 3.11 or 3.12. Create a virtual environment, install development dependencies with `python -m pip install -e ".[dev]"`, copy `.env.example` to `.env`, keep DEMO_MODE=true, and run `uvicorn ai_company.api:app --reload` from the project root. Open http://127.0.0.1:8000/docs.

## API
POST /v1/strategy/review accepts an objective and optional constraints. Protected routes accept an Authorization Bearer token when APP_API_KEY is configured. In production, missing APP_API_KEY causes ordinary protected routes to fail closed. /health remains public for health checks. Owner-only routes under /v1/owner require the separate OWNER_ADMIN_API_KEY (32+ characters) and OWNER_APPROVER_ID; they fail closed when unset and require HTTPS unless accessed over loopback. This secret belongs only in the API process's secret store, never in worker processes.

## Providers
Set API keys and exact model IDs locally or in the hosting provider's secret manager. Assign providers through RESEARCH_PROVIDER, STRATEGY_PROVIDER, CRITIC_PROVIDER, and EXECUTIVE_PROVIDER. DEMO_MODE=true is a hard no-network/no-billing switch even when provider credentials are configured. Only set DEMO_MODE=false after testing credentials and configuring provider-side billing limits. Provider timeouts are bounded by LLM_TIMEOUT_SECONDS (5–120 seconds), output tokens per agent are capped at 4096, and SDK retries are disabled by default to avoid surprise duplicate usage. Invalid demo-mode values fail closed, request constraints are bounded, and concurrent opportunity reviews are capped at four per process (default: one). Never share or commit secrets.

## Deployment
This private repository is ldc902/ai-business-ecosystem. Railway's IaC definition points to its main branch. Authorize Railway to access the repository, review an IaC plan before applying, and set APP_API_KEY as a secret before exposing a public domain. Attach persistent storage at /app/data before relying on SQLite task history. Do not use multiple replicas with SQLite; migrate to PostgreSQL and a durable queue first.

## Marketplace reconciliation prototype

This release adds an **offline-only** analyzer for TikTok Shop Vietnam finance settlement exports. It summarizes the actual settlement, reported revenue and fees, checks an expected payout only when the fee-sign convention and all required values are consistent, and flags incomplete or duplicate references. It does not calculate product profit, provide tax advice, or prove underpayment. It rejects common buyer contact/delivery headers and does not send source files to AI providers. Header screening is not a complete privacy classifier; inspect every export before processing.

Install and run:

```bash
python -m pip install -e ".[dev]"
ai-ecosystem-reconcile examples/tiktok_settlement_synthetic.csv --currency VND
```

The example is synthetic. `--output report.json` writes a report; use `--force` only when intentionally replacing an existing report. For XLSX exports, use Seller Center Finance / Settled, not buyer order/shipping exports. Check the report's warnings and verify fee arithmetic against Seller Center's Fees Explanation tab. A real Seller Center workbook has not yet been validated against the parser.

The initial opportunity research, direct-competitor comparison, and privacy/legal review items are in `docs/OPPORTUNITY_001.md`. The **Stage 01 market-check memo** is in `docs/STAGE_01_MARKET_CHECK_2026-11-27.md`. The Vietnamese seller-interview script is in `docs/SELLER_INTERVIEW_GUIDE_VI.md`. **Stage 02 recruiting, screening, consent, interview operations and evidence tracking** are in `docs/STAGE_02_CUSTOMER_DISCOVERY_KIT_VI.md`, with an empty, non-identifying CSV template in `docs/SELLER_DISCOVERY_TRACKER_TEMPLATE.csv`. The **Stage 03 recruitment channel plan** in docs/STAGE_03_RECRUITMENT_CHANNEL_PLAN_VI.md documents verified public channels, permission-first outreach routes and an initial eight-invitation batch. The blank channel-level funnel template is docs/SELLER_OUTREACH_BATCH_TEMPLATE.csv. No invitations or interviews are claimed as completed. The **Stage 03B self-selection recruitment kit** in docs/STAGE_03B_SELF_SELECTION_RECRUITMENT_VI.md provides a copy-ready public invitation, privacy-preserving screening-form specification, and fallback plan for a researcher without seller contacts. A self-contained offline HTML screening form is in tools/seller_screening_form_vi.html; it has no network submission or browser persistence. Usage and privacy limitations are in docs/STAGE_03C_LOCAL_SCREENING_TOOL_VI.md. The self-selection screening form is publicly hosted at https://seller-screening-research.pages.dev on Cloudflare Pages Free. It performs screening locally in the respondent's browser and does not transmit or persist answers. No recruitment invitation has been posted and no seller interviews are claimed. The **Stage 03D static hosting bundle** is in `site/` with Cloudflare Pages headers, robots rules, a deterministic copy script, and a ZIP packaging script. Deployment instructions and privacy caveats are in `docs/STAGE_03D_STATIC_HOSTING_VI.md`. The bundle is deployed as Cloudflare Pages project seller-screening-research at https://seller-screening-research.pages.dev on the Free plan. The production verifier passed in GitHub Actions run https://github.com/ldc902/ai-business-ecosystem/actions/runs/46046995086, checking HTTPS, content, response headers, CSP, CORS removal and crawler rules. The **Static seller screening package** workflow generates a private downloadable ZIP artifact for 14 days on matching main-branch changes. The current decision is to validate customer demand before building hosted SaaS.

See `docs/ROADMAP.md`, `docs/DECISION_LOG.md`, and `docs/DEPLOYMENT.md` for phase gates and operating policies. The autonomy goals and boundaries are defined in `docs/AUTONOMY_OPERATING_CHARTER.md`; Stage 04 queue, worker, governance, and scheduler details are in `docs/STAGE_04_DURABLE_WORK_QUEUE_VI.md`, `docs/STAGE_04B_ALLOWLISTED_WORKER_VI.md`, `docs/STAGE_04C_SCOPED_APPROVALS_AND_BUDGETS.md`, `docs/STAGE_04D_SUPERVISED_WORKER_SERVICE.md`, `docs/STAGE_04E_DURABLE_SCHEDULER_VI.md`, `docs/STAGE_04F_OWNER_ADMIN_CONTROL_PLANE_VI.md`, `docs/STAGE_04G_PUBLIC_SOURCE_EVIDENCE_VI.md`, and `docs/STAGE_04H_ALLOWLISTED_RESEARCH_WORKER_VI.md`, and `docs/STAGE_04I_EVIDENCE_CLAIM_LEDGER_VI.md`.
