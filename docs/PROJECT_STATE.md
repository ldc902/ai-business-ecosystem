# AI Business Ecosystem — current project checkpoint

**Checkpoint date:** 6 December 2026 (Asia/Ho_Chi_Minh)  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified main:** `1e614b9339c021c40894f60b0d65096fcbb1da2c` (PR #210 owner-instruction merge).  
**Canonical status:** This file is the only current operational checkpoint. Stage reports and PR descriptions are supporting evidence, not competing status sources.

## 1. Executive status

The repository contains a governed orchestration prototype, provider execution controls, durable state ledgers and six local-first product/workbench areas. It is **not an operational autonomous business or production service**. Stage 98 now has substantial implementation in two Draft PRs, but no genuine live Council review, reviewer model execution, Council vote/quorum, production deployment, customer sale or revenue is evidenced.

| Capability | Verified state |
|---|---|
| Durable agent/task/control-plane foundations | Implemented in source; no always-on production worker verified |
| Five-role business-opportunity council | Exists, but legacy `LLMGateway` remains demo-only |
| Individual-agent provider execution | OpenAI, DeepSeek and Groq adapters exist behind common controls; dispatch and live billing/data-sharing confirmations remain off |
| GitHub source-review Council | Implementation split into frozen bootstrap PR #208 and owner-authorized enablement PR #212; not operational |
| Local Ollama runtime | Bounded operator-started path exists; historical review was blocked and its one-run authorization is consumed |
| Hosting | Railway API service and 500 MB volume are staged only; zero live deployments |
| Products | Local packages/workbenches and draft collateral exist; no customer validation, sale or revenue verified |

## 2. Current main and baseline checks

Main remains `1e614b9339c021c40894f60b0d65096fcbb1da2c`.

- Main CI [47586329753](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47586329753): six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed (6/6).
- Main CodeQL [47586329993](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47586329993): Python, JavaScript/TypeScript and GitHub Actions passed (3/3).
- PR #210 merged the 6 December owner-instruction revision; it changed documentation only and did not deploy application code or infrastructure.

These checks validate the stated main commit, not the newer Stage 98 PR code.

## 3. Stage 98 source-review Council

### Frozen bootstrap — PR #208

[PR #208 — source-bound Council bootstrap](https://github.com/ldc902/ai-business-ecosystem/pull/208) remains open, Draft and unmerged.

- Branch: `feat/stage-98-council-bootstrap-2026-12-06`
- Live head: `94269f07e880105839d76304441d9cd4e392fdcd`; base: main `1e614b9339c021c40894f60b0d65096fcbb1da2c`.
- The branch advanced from the previously authorized frozen snapshot `54cc5e0fc6bd330f4cfe11ff2b98487b35665865` by a separate reviewer-registry transaction check in `council_review_ledger.record_vote`. This session did not modify PR #208.
- Exact-head CodeQL on `94269f...` passed its three analyzers.
- Exact-head CI on `94269f...` fails in nine ledger tests because the affected test fixtures do not initialize/configure the shared owner-managed `agent_registry` table/profile required by the new fail-closed transaction guard. Ubuntu evidence: 1,916 passed, 9 failed, 1 skipped. The failing behavior is not evidence of an operational Council.

The original one-time enablement authorization explicitly froze the base at `54cc5e0...`. The ref `stage-98-bootstrap-base-54cc5e0` preserves that exact commit; do not move it. PR #212 is deliberately based on that ref. Preserve both histories; do not merge/rebase/retarget the new PR #208 delta into the enablement stack without a new explicit dependency reconciliation.

### Enablement — PR #212

[PR #212 — source-bound Council enablement](https://github.com/ldc902/ai-business-ecosystem/pull/212) remains open, Draft and unmerged.

- Branch: `feat/stage-98-council-enable-2026-12-06`
- Exact current head: `dc6553995178ee9d81f88fa14fe75808baa1445a`
- Base ref: `stage-98-bootstrap-base-54cc5e0`, exact base SHA `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`
- It reuses existing provider pricing, VND reservation, one-shot owner approval, credential broker, one-attempt executor and settlement. It adds typed Council dispatch, Ed25519 server-attested execution receipts, a vote-submission service and bounded no-store HTTP adapter, PR-scoped reviewer admission, three role-specific reusable workflows, a pinned pull-request dispatcher and a deterministic final-decision gate.
- The final gate permits only advisory `approved_for_merge_consideration` when all three roles have matching consumed OIDC identities, signed execution receipt records, cryptographically verified receipt/vote bindings, unanimous approve votes, no blocker findings, adequate model/provider lineage and fresh source/check/policy/deployment evidence. Missing evidence blocks; stale/expired evidence stays stale. The advisory result does not merge or deploy.
- The privacy scanner now exempts only standalone canonical lower-case SHA-1/SHA-256 digest values from phone/card-like numeric false positives; actual phone/card data adjacent to those digests remains blocked.

**Exact-head CI evidence for `dc655399...`:**
- Push CI [47645875111](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47645875111): all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed (6/6).
- The completed matrix jobs each reported 1,971 passed, 1 skipped and 2 warnings.
- Pull-request CI [47645879326](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47645879326): five of six jobs passed at this checkpoint update; Windows/Python 3.12 remains in progress. The exact job must be rechecked before marking the PR-event matrix complete.
- No CodeQL check for this exact PR #212 head has been observed. A previous CodeQL result on PR #208 is not a substitute.
- No independent human security review has been submitted; PR #212 has no submitted reviews or review threads. Keep Draft.

The three role workflows perform **identity admission only**. They use the immutable workflow pin `0013fe04718c78e244319c2d5bff215ef7650922`, accept the PR number from the pull-request dispatcher, request a short-lived GitHub OIDC token for the fixed audience and call the PR-scoped admission endpoint. They explicitly do not execute a model or create a vote. The dispatcher run [47645879337](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47645879337) completed with all three role jobs **skipped**, because the owner-managed repository variables `COUNCIL_REVIEW_WORKFLOWS_ENABLED` and `COUNCIL_REVIEW_API_URL` are unset. This is the intended default-off state; no OIDC token was requested and no live receiver was contacted.

### What remains before Stage 98 can be operational

- Trusted production host wiring for OIDC/JWKS retrieval and pinned reusable-workflow bindings, live GitHub PR/run/source/check/policy/deployment evidence loaders, owner authentication, TLS/rate limiting and safe API router mounting.
- Signing-key custody, public trust-root enrollment/rotation and protected runtime injection; do not store signing keys or secrets in this public repository.
- A trusted deployed runtime/receiver and owner-managed endpoint configuration. The router is currently unmounted.
- Actual execution through the governed provider path remains disabled by default. No provider credential has been read, no model inference or paid token usage occurred, and no signed real execution receipt, authentic vote set or Council decision has been created.
- The one-time independent human security review of the final exact PR #212 diff is still outstanding. CI and scanners are not Council votes and are not a human review.

## 4. Documentation synchronization — PR #211

[PR #211](https://github.com/ldc902/ai-business-ecosystem/pull/211) is the existing Draft documentation checkpoint surface, branch `docs/project-state-sync-2026-12-06`, based on main `1e614b9339c021c40894f60b0d65096fcbb1da2c`. This checkpoint update creates a new documentation head; re-fetch its exact head and checks before relying on any predecessor validation. Keep this PR Draft until its own review/check requirements are satisfied.

## 5. Other open recovery PRs

- [PR #202](https://github.com/ldc902/ai-business-ecosystem/pull/202): Stage 96 semantic-review diagnostics, open Draft, not source-Council approved.
- [PR #203](https://github.com/ldc902/ai-business-ecosystem/pull/203): Stage 97 readiness diagnostics, open Draft, not source-Council approved.

Both are based on older source history and remain recovery candidates. Do not merge old stacked ancestry wholesale or let either bypass Stage 98. Compare exact incremental changes against current main after the controlling source-review gate is resolved.

## 6. Existing architecture — reuse, do not rebuild

Current main already contains the FastAPI control plane and browser console; SQLite-backed queue, scheduler, agent/product registries and task/run/message ledgers; approvals, VND budget reservations, pricing and credential controls; OpenAI Responses, DeepSeek and Groq adapters; local Ollama safeguards; artifact/review/provenance tools; and the product/workbench packages.

Do not recreate these components. The five-role business-opportunity council and the GitHub source-review Council are separate systems. Individual-agent provider adapters do not make the business council live. The standalone packages for CSV Quality, CSV Schema Guard, Finance Operations and Bank & Ledger Reconciliation are intentional packaging boundaries with parity tests; preserve them.

## 7. Provider, runtime and deployment reality

- `DEMO_MODE=true` remains the safe default. OpenAI, DeepSeek and Groq dispatch remain disabled; live billing-limit and provider data-sharing confirmations remain false.
- No real provider request or paid inference/settlement has been evidenced. Anthropic and Gemini adapters are not implemented in the governed executor.
- Railway inventory previously verified one staged API service and one 500 MB volume in an unapplied 25-change patch; zero live deployments, no verified production domain and no always-on worker. Do not apply the patch or inspect secret values under a generic continuation request.
- SQLite is single-instance; do not scale to multiple API/worker replicas before the shared-state migration/concurrency design is implemented.
- The repository, PRs, issues, CI logs and artifacts are public. Never commit credentials, customer exports, private evidence or personal data.

## 8. Products and commercial status

| Product/workbench | Truthful position |
|---|---|
| CSV Quality Starter | Local-only utility; no customer validation/revenue evidenced |
| CSV Schema Guard | Local-only schema-drift tool; supported customer kit is manual CLI use |
| Finance Operations Exception Auditor | Local-only exception review; no customer financial files/revenue evidenced |
| Bank & Ledger Reconciliation | Conservative local pilot candidate; no real export/customer validation evidenced |
| Creative Pack Workbench | Deterministic brief/asset prep and silent procedural mockup; not generative footage, voice or music |
| Short-form Ad Studio | Draft offer and fulfillment collateral; not a live/published generative-media service |

No buyer contact, signed pilot, customer sale, payout or cleared revenue is verified. Research, listing copy, interview guides and proposals are not customer activity or revenue evidence.

## 9. Issues, owner gates and rules

- **Issue #204 — source-bound AI Council:** Stage 98 implementation and independent human security review are the controlling source-review gate.
- **Issue #103 — provider-neutral spend enforcement:** reuse existing executor, approval, pricing, VND reservations and credential controls for the business council; do not add a parallel spend system.
- **Issue #109 — durable provider usage receipts/crash-safe settlement:** retain uncertain reservations; never replay a paid request to recover missing usage.
- **Issue #102 — Actions runner allocation:** historical; current main CI has allocated runners.
- **Issue #104 — Windows scheduled runner:** deferred; do not promise automation beyond the manual CLI path.
- **Issue #106 — Higgsfield integration:** deferred until spend controls, provider/account access, cost/rights checks and authorization exist.
- **Issue #2 — seller-demand validation:** unresolved; no customer interviews, sanitized export validations, paid pilots or revenue may be claimed.

The live `main` ruleset previously verified on 6 December is ID `28840062`; it requires one approving review, latest-push approval, resolved review threads and strict required CI/CodeQL checks, and forbids force pushes/bypass. Re-fetch the live ruleset before any merge decision.

Do not edit the owner-authored `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md` without a new owner instruction. Do not weaken mandatory three-role unanimity, the separate independent human security review, source binding, budget/credential gates or deployment authorization.

## 10. Do not repeat

- Do not recreate Stage 11A, durable queues/ledgers, provider executor/adapters, credential broker, VND approval/budget controls, artifact verification or existing product packages.
- Do not alter PR #208 or move frozen ref `stage-98-bootstrap-base-54cc5e0`.
- Do not rebase/retarget/force-push PR #212 or merge its base branch.
- Do not treat admission workflow skips, CI, CodeQL, static review, bot output or this agent as Council votes or model execution.
- Do not repeat local keyring setup or the consumed owner-machine Ollama run.
- Do not retrieve secrets, enable provider dispatch, spend paid tokens, deploy Railway, publish, contact buyers, purchase services, complete KYC or move money without the specific required owner authorization.

## 11. One next action

Complete exact-head validation of PR #212 `dc6553995178ee9d81f88fa14fe75808baa1445a`: re-check the pending Windows/Python 3.12 PR-event job and obtain/verify the required exact-head CodeQL analysis. Then continue only the remaining no-paid, no-deploy trusted-host/OIDC/evidence-loader work within the existing one-time authorization. Keep PR #212 Draft until its exact final diff has a genuine independent human security review and every required check passes. The three role workflows and API receiver must remain disabled/unmounted until trusted owner-managed runtime configuration is legitimately available.
