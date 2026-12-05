# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Controlling directive:** `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`, interpreted with `docs/PROJECT_CHARTER.md` and `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`.

## Mission and hard boundaries

Build the governed multi-agent ecosystem itself. Agents should own routine research, planning, implementation, tests, internal review, GitHub operations, product work and durable records. Do not ask the owner routine engineering questions.

Never claim human status, consciousness, unattended operation, real provider calls, deployment, publication, sales, payouts or revenue without direct evidence. Keep secrets out of chat and this public repository. Paid provider requests, secret retrieval, purchases, KYC/legal acts, buyer contact, public publication, production deployment and financial actions require specific owner authorization. The owner's possible 10 million VND ceiling is not spending approval. Generated code remains non-executable by default.

## Verified baseline

- Live `main`: `ebbcdab776c0070305493575d02a25117e15a81b` (PR #201 / Stage 95 merge).
- PR #201 is merged; post-merge six-platform CI [47510343568](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47510343568) and CodeQL [47510343443](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47510343443) passed.
- PR [#202](https://github.com/ldc902/ai-business-ecosystem/pull/202) / Stage 96 remains Draft/open at `1ac64fda408eb80e0c8fccd5a03be4ec5a1a4d41`; its exact-head six-platform CI and CodeQL passed, but it has no genuine governed council decision.
- The five-role council protocol exists, but the queued council handler still uses the demo-only legacy gateway. The separate source-bound provider executor is for individual agent runs and is not connected to each council role. Live mode must remain blocked by `governed_provider_dispatch_runtime_not_integrated`.

## Current active task — Stage 97 / PR #203

- Draft PR: https://github.com/ldc902/ai-business-ecosystem/pull/203
- Branch: `feat/council-runtime-readiness-diagnostics-2026-12-05`
- Base: `ebbcdab776c0070305493575d02a25117e15a81b`
- PR head when opened: `56210fc902859f3e3ca54a3ef3932583e8a23074`. The checkpoint update advances it; re-fetch the live head before using any CI result.
- Adds `src/ai_company/council_readiness.py`, authenticated `GET /v1/council/readiness`, runtime status metadata, unit/API tests, and Stage 97 documentation.
- Exact-head CI run [47520180901](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47520180901) and CodeQL [47520178269](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47520178269) were still in progress when observed. Ubuntu/Python 3.11 compile passed and pytest started; no complete matrix/CodeQL pass is claimed.
- Initial PR check inventory contained only the six CI jobs and three CodeQL analyzers; no Cloudflare Pages preview or production-deployment check appeared. Re-check after the new checkpoint commit.
- Keep PR #203 Draft and unmerged. Automated checks/static review are not the genuine AI-council approval required by the owner directive.

## One next action

Fetch PR #203's current exact head and inspect its complete check inventory. Follow its new six-platform CI and CodeQL runs to completion, recording actual pytest summaries. Keep it Draft and unmerged until the technical checks and genuine governed council approval criterion are satisfied.

## Next architectural dependency

Integrate each council role with the existing source-bound run ledger, provider dispatch coordinator, exact one-shot owner approval, VND budget reservation, immutable pricing snapshot, credential broker, bounded adapter and usage receipt. Then build independent auditable council adjudication. Reuse existing approval and spend ledgers; do not create parallel governance. Do not remove the live-mode blocker until the complete route is implemented and verified.

## Do not repeat or claim

- Do not merge stale PRs #184, #186–#198 wholesale; selectively recover changes in dependency order.
- Do not claim PR #202 or #203 is council-approved because CI/CodeQL passes.
- Do not replay the consumed historical owner-machine Ollama authorization.
- Do not claim Railway production deployment, continuous worker operation, successful live provider use, publication, buyer contact, sale, payout or revenue.
- Do not access credentials, reserve real spend, publish, deploy or contact buyers under a generic “continue” instruction.

## Durable records

The full chronological checkpoint and exact evidence remain in `docs/PROJECT_STATE.md`. Stage 97 scope and acceptance criteria are in `docs/STAGE_97_COUNCIL_RUNTIME_READINESS_DIAGNOSTICS_2026-12-05.md`.