# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Controlling directive:** `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`, interpreted with `docs/PROJECT_CHARTER.md` and `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`.

## Mission and non-negotiable boundaries

Build the governed multi-agent ecosystem itself. Agents should own routine research, planning, implementation, tests, internal review, GitHub operations, product work and durable record-keeping. Do not ask the owner for routine engineering decisions.

Never claim human status, consciousness, unattended operation, real provider calls, deployment, publication, sales, payouts or revenue without direct evidence. Keep secrets out of chat and the public repository. Paid provider requests, keyring access, purchases, KYC/legal acts, buyer contact, public publication, production deployment and financial actions require their specific owner authorization. The owner's possible 10 million VND ceiling is not spending approval. Generated code remains non-executable by default.

## Verified baseline

- Live `main`: `ebbcdab776c0070305493575d02a25117e15a81b` (PR #201 / Stage 95 merge).
- PR #201 is merged; post-merge six-platform CI [47510343568](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47510343568) and CodeQL [47510343443](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47510343443) succeeded.
- PR [#202](https://github.com/ldc902/ai-business-ecosystem/pull/202) / Stage 96 remains Draft/open at `1ac64fda408eb80e0c8fccd5a03be4ec5a1a4d41`. Its exact-head six-platform CI and CodeQL 3/3 passed. It is blocked from merge because genuine governed AI-council approval is not integrated; no review submission/threads exist.
- The five-role research/strategy/critic/executive council exists, but the queued council handler still uses the demo-only legacy LLM gateway. The separate source-bound provider executor and reservation controls support individual agent runs, not yet council-role runs. Non-demo readiness must stay blocked with `governed_provider_dispatch_runtime_not_integrated`.

## Current active task — Stage 97

- Objective: add truthful, authenticated, read-only council runtime diagnostics; do not enable live dispatch.
- Branch: `feat/council-runtime-readiness-diagnostics-2026-12-05`.
- Base: `ebbcdab776c0070305493575d02a25117e15a81b`.
- Head at checkpoint: `48652e416e849d942f37b722cf2162398d700eba`.
- Files: `src/ai_company/council_readiness.py`, `src/ai_company/api.py`, `tests/test_council_readiness.py`, `tests/test_council_readiness_api.py`, `docs/STAGE_97_COUNCIL_RUNTIME_READINESS_DIAGNOSTICS_2026-12-05.md`.
- Added authenticated `GET /v1/council/readiness` and a `council_runtime` section to `GET /v1/runtime/status`.
- The diagnostic reports model configuration, default-off dispatch switches, registry profile counts, and the fact that council per-role source-bound dispatch and independent adjudication remain unintegrated. It never reports live readiness true.
- No PR or exact-head test result existed when this checkpoint was written. Static inspection found no newly added source/test lines over 100 characters.

## One next action

Open one focused Draft PR from the Stage 97 branch into `main`. Then verify all six Ubuntu/macOS/Windows × Python 3.11/3.12 CI jobs, CodeQL, exact tested head, and the complete deployment/check inventory. Stop if a Pages preview or production deployment side effect unexpectedly appears.

## Next engineering dependency after Stage 97

Integrate each council role with the existing source-bound run ledger, provider dispatch coordinator, exact one-shot owner approval, VND reservation, pricing snapshot, credential broker, bounded adapter call and immutable usage receipt. Add independent auditable council adjudication. Reuse the existing financial/credential governance; do not build a parallel spend ledger. Do not remove the live-mode blocker until these gates are complete and tested.

## Do not repeat or claim

- Do not merge stale PRs #184, #186–#198 wholesale; recover increments in dependency order.
- Do not claim PR #202 is council-approved because CI/CodeQL passed.
- Do not replay the consumed historical owner-machine Ollama authorization.
- Do not claim Railway production deployment, continuous worker operation, successful live provider use, public publication, buyer contact, sale, payout or revenue.
- Do not re-enable live provider mode, read credentials, reserve actual spend, publish, deploy or contact buyers under a generic continue instruction.

## Durable project evidence

The full chronological checkpoint, PRs, exact SHAs, tests, blockers, and earlier recovery evidence remain in `docs/PROJECT_STATE.md`. Stage 97 scope and acceptance criteria are in `docs/STAGE_97_COUNCIL_RUNTIME_READINESS_DIAGNOSTICS_2026-12-05.md`.