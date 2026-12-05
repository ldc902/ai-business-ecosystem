# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Controlling directive:** `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`, interpreted with `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`, `docs/PROJECT_CHARTER.md` and `docs/CONTINUITY_PROTOCOL.md`.

## Mission and authorization boundaries

Build the governed multi-agent ecosystem itself. Agents should own routine research, planning, implementation, tests, internal review, GitHub operations, product work and durable records. Do not transfer routine engineering management to the owner.

Never claim conscious/human status, unattended operation, live provider calls, deployment, publication, sales, payouts or revenue without direct evidence. Never put secrets or private/customer data in this public repository. Paid model calls, credential retrieval, purchases, KYC/legal acts, buyer contact, public publication, production deployment and financial actions require their specific owner authorization. The possible 10 million VND ceiling is not spending approval. Generated code remains non-executable by default.

## Verified baseline

- Live `main`: `ebbcdab776c0070305493575d02a25117e15a81b` (Stage 95 / PR #201 merge).
- PR #201 post-merge CI [47510343568](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47510343568) and CodeQL [47510343443](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47510343443) passed.
- PR [#202](https://github.com/ldc902/ai-business-ecosystem/pull/202) / Stage 96 remains Draft/open at `1ac64fda408eb80e0c8fccd5a03be4ec5a1a4d41`; its exact-head CI and CodeQL passed, but there is no council decision and no accepted semantic reviewer result.
- PR [#203](https://github.com/ldc902/ai-business-ecosystem/pull/203) / Stage 97 remains Draft/open. Branch: `feat/council-runtime-readiness-diagnostics-2026-12-05`. Validated head before the latest checkpoint update: `00e494c8c5dcb9c8b4b81255fe748f7c917692db`. Exact-head CI run [47520281769](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47520281769) passed all six OS/Python matrix jobs, each 1,528 passed / 1 skipped / 3 warnings. CodeQL [47520277013](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47520277013) passed all 3 analyzers.
- PR #203 has no AI-council review record. The final check inventory showed no Cloudflare Pages preview or production deployment checks. The latest checkpoint update advances its head; fetch the branch's current SHA and require fresh exact-head checks before using validation as current-head evidence.
- The five-role business council still uses the demo-only legacy gateway. The separate provider executor is integrated for individual source-bound agent runs, not council roles.

## Architectural discovery

The open stacked development-agent PRs #195–#198 contain useful but incomplete stages:
- Stage 103: architect/implementer/test-engineer/reviewer task and path contracts.
- Stage 104: encrypted, source-bound proposal storage.
- Stage 105: deterministic proposal validation.
- Stage 106: authenticated proposal submission and reviewer inbox integration.

They are not merged and must not be merged wholesale. Their own specifications explicitly state that structural validation is not semantic approval, the reviewer remains blocked, and there is no patch application or council decision ledger. They do not yet satisfy the owner's AI-council source-approval requirement.

## One next action

Design the missing source-bound AI-council decision protocol: bind a decision to exact repository, PR, base/head SHAs and diff digest; require independent authenticated reviewer identities and evidence; prevent an author from voting on their own patch; require verified exact-head CI/security evidence; invalidate approval when the head changes; reuse current provider one-shot approvals, VND budgets and credential broker. Keep PRs #202 and #203 Draft/unmerged until the genuine council approval path exists.

## Do not repeat or claim

- Do not merge PR #202 or #203 without a real council decision.
- Do not merge PRs #195–#198 or older PR stacks wholesale.
- Do not treat a structural proposal validation or a deterministic blocked reviewer result as an approval.
- Do not replay the historical one-run local Ollama authorization.
- Do not claim Railway deployment, always-on worker operation, paid provider use, publication, customer contact, sale, payout or revenue.
- Do not perform paid model requests, credential access, purchases, public deployment/publication or external financial/business actions under a generic “continue” instruction.

## Durable evidence

Full chronology and exact source/check evidence: `docs/PROJECT_STATE.md`. Stage 97: `docs/STAGE_97_COUNCIL_RUNTIME_READINESS_DIAGNOSTICS_2026-12-05.md`. The latest handoff must be re-verified against live GitHub before the next operation.
