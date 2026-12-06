# AI Business Ecosystem — Starter 0.3.4

A governed AI orchestration prototype with local agent execution, durable task/audit state, provider and owner-approval boundaries, and several local-first products. **It is not an autonomous company, is not an unattended service, and is not production-ready.**

## Current status — 6 December 2026

- Repository is public. Treat source, branches, issues, pull requests, workflow logs and artifacts as public; never commit secrets, customer exports or private evidence.
- Verified `main`: `1e614b9339c021c40894f60b0d65096fcbb1da2c`. Exact main CI passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs; CodeQL passed all three analyzers. See [the current checkpoint](docs/PROJECT_STATE.md) for run links and PR state.
- The latest merged PR #210 changed the owner project instruction document only; it did not change application code or infrastructure.
- PR #208 is open + Draft at exact head `3013c6d4eee7660d01947ec03dabe3a3acc04e81`. Its exact-head PR-event CI passed 6/6, push CI passed 6/6, and CodeQL passed 3/3 (16/16 combined check runs). It still has zero independent reviews and zero inline review threads; the complete-diff human security review remains outstanding. The frozen bootstrap snapshot `54cc5e0fc6bd330f4cfe11ff2b98487b35665865` is separately preserved as the base of PR #212.
- PR #202 and #203 remain Draft recovery candidates. PR #207 was closed as stale; its branch and unique expanded research were preserved.
- PR #212 is the separate one-time Stage 98 enablement PR, open/Draft at exact head `4a1a25f0d3e81d050f322e62dfad14c81c5462cc`, based on the frozen bootstrap snapshot. Push CI and PR CI each passed 6/6; CodeQL passed 3/3; all three reviewer-admission jobs were skipped. No live reviewer inference, signed execution receipt, authenticated vote or Council decision exists.
- PR #213 proposes the owner-selected Apache-2.0 licence at exact head `7a1be8acf00ecbfc79ba439da2e4764ce01431b9`; exact-head checks passed 15/15, including CI 6/6, CodeQL 3/3 and all four standalone product builds. The licence is not effective on `main` until PR #213 is merged.
- Railway has one API service and a 500 MB volume staged-create only in a 25-change production patch. Live inventory reports zero deployments, no live service/domain and no always-on worker; no deploy was triggered.
- OpenAI, DeepSeek and Groq individual-agent adapters exist, but dispatch remains disabled. The business-opportunity council uses a demo-only legacy gateway. No live provider call, paid usage, customer sale or revenue is verified.
- Historical local Ollama review ended blocked; its one-run authorization is consumed. Do not replay it.

See [the canonical project checkpoint](docs/PROJECT_STATE.md) for current architecture, dependencies, exact evidence and the single next action.

## Included products and utilities

- **CSV Quality** — local-only CSV profiling, non-destructive cleanup and configurable validation; see `products/csv-quality-starter/` and the [pilot playbook](docs/STAGE_10G_CSV_VALIDATION_PILOT_PLAYBOOK.md).
- **CSV Schema Guard** — local-only comparison of recurring CSV exports with a saved schema baseline; see `products/csv-schema-guard/`.
- **Finance Operations Exception Auditor** — local-only invoice/payment CSV exception review with JSON/XLSX output; see `products/finance-ops-exception-auditor/`.
- **Bank & Ledger Reconciliation** — local-only conservative CSV matching; exact unique reference matches can be accepted, while ambiguous amount/date candidates remain review-only; see `products/bank-ledger-reconciliation/`.
- **Creative Pack Workbench** — deterministic local brief-to-creative-pack preparation and silent procedural motion-graphics mockup rendering; it is not a generative video/voice/music service.
- **Short-form Ad Studio collateral** — draft offer, listing, fulfillment and proposal materials under `products/ai-shortform-ad-studio/`; not a live generative-media service, published offer or evidence of a buyer.
- **Commercial research assets** — cross-sector opportunity review, unit-economics calculator, product briefs and historical buyer-discovery materials. These are research hypotheses and internal tools, not evidence of current demand, a live offer or revenue.

Build workflows may create temporary wheel/ZIP artifacts for these products. Those artifacts are **not private storage** in this public repository. They contain only synthetic/public release materials; never include customer exports, confidential evidence, credentials or personal data.

## Integrated ecosystem architecture

Current code includes:

- FastAPI control plane, five-role research/strategy/critic/executive council, browser console and authenticated APIs.
- SQLite-backed task queue, agent registry, source-bound run ledger, message/audit records, idempotency, bounded retries, leases and stale-worker fencing.
- Owner-scoped action approvals, VND budget reservations, append-only adjudication/completion records and provenance checks.
- Local Ollama agent adapter, Git-object workspace reader, fixed-path artifact writer/verifier and independent reviewer.
- A shared one-attempt provider executor, with OpenAI Responses and fixed-base-URL DeepSeek/Groq Chat Completions adapters, behind source-bound agent identity, one-shot owner approval, VND budget reservation, immutable price binding, credential broker and usage receipts.
- A bounded verifier trust-bundle parser and caller-pinned Ed25519 signature verifier (Stage 109B.4/B). It verifies only against an explicitly supplied public key; it does not provide owner-root enrollment, trusted key custody, anti-rollback or host admission.
- A five-role business-opportunity council and separate source-bound proposal/reviewer primitives. These are not yet connected into a genuine GitHub PR/diff council that can issue a unanimous source-bound decision.

These are code capabilities, not proof that a production service or all providers are currently executing. The current local data model is SQLite and must be treated as **single-instance**. PostgreSQL/shared-queue migration is required before horizontal scaling or independent API/worker replicas.

## Provider support and execution reality

The current source has two distinct provider/council paths. Do not conflate them:

- **Business-opportunity council:** the legacy five-role research/strategy/critic/executive flow still uses the demo-only `LLMGateway`. Non-demo startup fails closed with `governed_provider_dispatch_runtime_not_integrated`. It does not review GitHub PR diffs.
- **Individual-agent provider execution:** `ProviderDispatchExecutionService` is a shared one-attempt executor. It supports the OpenAI Responses adapter plus fixed-base-URL DeepSeek and Groq Chat Completions adapters. These are wired through the same authenticated run, exact owner approval, VND reservation, immutable price binding, credential broker and usage-receipt controls.
- **Default-off:** `DEMO_MODE=true`; `OPENAI_AGENT_DISPATCH_ENABLED=false`, `DEEPSEEK_AGENT_DISPATCH_ENABLED=false`, `GROQ_AGENT_DISPATCH_ENABLED=false`; live billing-limit and data-sharing attestations are false by default. These adapters exist in source, not as proof of working provider accounts, enabled dispatch, a credential accessible to a remote worker, or a successful network call.
- **Engineering source-review council:** Stage 98's source-review protocol was first merged as a documentation specification. PR #208 contains unmerged bootstrap primitives for immutable source evidence, role-scoped task packets and OIDC admission, but the business-opportunity handler and individual-agent provider API are not yet wired to an operational GitHub PR/diff round with authenticated reviewer workflows, cryptographically verified execution receipts, immutable votes and a unanimous aggregate decision. This remains the source-change gate.
- Anthropic and Gemini adapters are not implemented in the governed executor.
- Ollama remains a bounded operator-started local inference path. A previous local review authorization was consumed; do not replay it or assume a new run is permitted.

Keep `DEMO_MODE=true`, all three provider dispatch switches false, and both live billing/data-sharing attestations false until the relevant policies, exact immutable price/FX snapshot, budgets, one-shot approval/reservation, provider credentials and council/runtime integration are actually configured and verified. A local OpenAI keyring status, registry label, model name or green CI run is not evidence of a live provider call.

## Run locally — API/demo mode

Use Python 3.11 or 3.12:

```bash
python -m venv .venv
# Activate the environment for your platform, then:
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
# Copy .env.example to .env and keep DEMO_MODE=true.
uvicorn ai_company.api:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` or `http://127.0.0.1:8000/console`. Protected API routes require the configured bearer key; production startup refuses to proceed without a strong `APP_API_KEY`, even when demo mode is enabled. The owner control plane uses a separate owner-admin key and configured approver identity.

## Local agent runtime

The repository's [minimum local operating guide](docs/MINIMUM_LOCAL_AI_ECOSYSTEM_OPERATING_GUIDE_2026-12-02.md) describes Windows, macOS and Linux setup, Ollama installation, one-time local agent credentials, source-pinned tasks and independent review. Keep the API and Ollama endpoints bound to loopback. The independent reviewer verifies artifact bytes and records a blocked verdict; it does not grant completion or automatically execute generated code.

The `ai-ecosystem-local-run --model <exact-installed-ollama-model>` command preflights the model, starts a temporary loopback API, runs one source-bound task, hands it to the reviewer and shuts the API down. It is a one-task operator-started cycle, not a persistent worker. Use it only from a reviewed checkout containing the command; see the current checkpoint for whether the change is merged.

## Tests and packaging

```bash
python -m compileall -q src tests
python -m pytest -q
```

GitHub Actions CI runs Python 3.11 and 3.12 on Ubuntu, macOS and Windows. Selected product workflows separately build/install/smoke-test standalone packages. A passing test matrix verifies repository code on its runner; it does not prove local Ollama availability, production deployment, real provider access, buyer validation or revenue.

## Deployment, security and scale limits

- This GitHub repository is public. Keep secrets in approved secret stores; never commit `.env`, API keys, databases, buyer data or private evidence. Public workflow artifacts are temporary distribution outputs only.
- The Docker build context is restricted by `.dockerignore` to the project metadata, README and application source. Review this allowlist before adding COPY inputs.
- `.railway/railway.ts` is an unapplied proposal. It does not create services, storage, backups, secrets or a public domain. Do not provision billable resources without owner approval.
- The proposed topology is one API/worker instance with persistent storage. Do not scale SQLite to multiple replicas; finish the shared PostgreSQL/schema migration first.
- The active `main` repository ruleset is ID `28840062`. A live GitHub read on 6 December 2026 confirms it requires one approving review, approval of the latest push, resolved review threads, stale-approval dismissal after new commits, all six CI matrix jobs and all three CodeQL analyzers; deletion and non-fast-forward restrictions remain active, with no bypass actors. `dismiss_stale_reviews_on_push=true` now satisfies the Stage 98 stale-review invalidation policy check. Classic branch-protection enforcement is disabled; the repository ruleset is active.
- The current container runs as root. A non-root change needs a tested persistent-volume ownership plan before it is safe to apply.
- A successful Cloudflare PR check is a branch preview, not proof of a production deployment or canonical production hostname.

## Governance and project records

Public read-only research and reversible local work may proceed within the tool and privacy boundaries. Publishing, contacting buyers, account/KYC actions, purchases, paid provider calls, public production deployment, payouts and other financial/legal actions require their specific approval. The 10,000,000 VND figure in historical project materials is a ceiling hypothesis, not spending authority.

- [Project charter](docs/PROJECT_CHARTER.md)
- [Autonomy operating charter](docs/AUTONOMY_OPERATING_CHARTER.md)
- [Implementation roadmap](docs/ROADMAP.md)
- [Deployment checklist](docs/DEPLOYMENT.md)
- [Consolidation audit](docs/REPOSITORY_CONSOLIDATION_AUDIT_2026-12-03.md)
- [Current project checkpoint](docs/PROJECT_STATE.md)
- [Documentation map](docs/README.md)
- [Continuity handoff](CONTINUE_HERE.md)

A generated artifact, drafted offer, impression, proposal or model consensus is not a sale. Record revenue only when independently supported by a real payment and, when relevant, settlement evidence.
