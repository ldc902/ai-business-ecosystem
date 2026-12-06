# AI Business Ecosystem — current project checkpoint

**Checkpoint:** 6 December 2026 (Asia/Ho_Chi_Minh)  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified default branch:** `main` at `1e614b9339c021c40894f60b0d65096fcbb1da2c` ([commit](https://github.com/ldc902/ai-business-ecosystem/commit/1e614b9339c021c40894f60b0d65096fcbb1da2c)).  
**Checkpoint update surface:** PR #211 branch `docs/project-state-sync-2026-12-06`; this update advances that branch, so re-fetch its live head before the next write.  
**Authority:** The current owner instruction `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md` and deployment directive are read from `main`. This checkpoint does not amend either directive.

## 1. Executive status

The repository contains a substantial governed AI orchestration codebase, provider/spend controls, durable ledgers, local-first products and a new Stage 98 source-review Council implementation in Draft PRs. It is **not yet an operational autonomous business or production service**.

The immediate Stage 98 implementation is materially further along than the older checkpoint stated, but its runtime is deliberately not activated. Exact-head CI and CodeQL are green on PR #212; the role dispatcher skipped all three admission jobs; no live model execution, authenticated vote, final Council decision, production service, buyer sale, revenue or payout is evidenced.

| Capability | Verified state |
|---|---|
| Durable agents, queues, task/run/message ledgers and control plane | Implemented in source; no always-on production worker verified |
| Five-role business-opportunity Council | Exists, but its legacy `LLMGateway` remains demo-only |
| Individual-agent provider execution | OpenAI Responses, DeepSeek and Groq adapters exist behind shared controls; live dispatch remains default-off |
| GitHub source-review Council | Substantial Stage 98 implementation in PR #212; not operational |
| Local Ollama runtime | Bounded operator-started path exists; historical semantic review was blocked and its one-run authorization is consumed |
| Hosting | No live Railway service/deployment; API service and volume are staged only |
| Products | Local packages and draft commercial assets exist; no verified customer validation, sale, cleared revenue or payout |

## 2. Current main baseline

Main is `1e614b9339c021c40894f60b0d65096fcbb1da2c`.

- Main CI [47586329753](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47586329753): six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed (6/6).
- Main CodeQL [47586329993](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47586329993): Python, JavaScript/TypeScript and GitHub Actions analyzers passed (3/3).
- Wheel build and attestation [47586948977](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47586948977): both checks passed.
- PR #210 merged the owner's revised instruction file into main. Its change was documentation-only; it did not activate application code or deploy infrastructure.

The active main ruleset is [ID 28840062](https://github.com/ldc902/ai-business-ecosystem/rules/28840062): enforcement active; one approving review required; last-push approval and review-thread resolution required; six OS/Python CI contexts and three CodeQL contexts required; strict checks; deletion/non-fast-forward restrictions; no bypass actors.

## 3. Stage 98 — source-review Council

### PR #208 — authorized bootstrap, exact-head checks complete

[PR #208](https://github.com/ldc902/ai-business-ecosystem/pull/208) is open, Draft, unmerged, and mergeable against its current base. It is the single bootstrap PR covered by the owner's one-time external-review exception [Issue #204 comment 7444215382](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7444215382).

- Branch: `feat/stage-98-council-bootstrap-2026-12-06`
- Base: `main` at `1e614b9339c021c40894f60b0d65096fcbb1da2c`
- Exact current head: `3013c6d4eee7660d01947ec03dabe3a3acc04e81`
- Current diff: 31 paths, 15,707 additions, 1 deletion.
- Exact-head PR-event CI [47668559137](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47668559137): **6/6 passed** (Ubuntu/macOS/Windows × Python 3.11/3.12).
- Exact-head push CI [47668551358](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47668551358): **6/6 passed**.
- Exact-head dynamic CodeQL [47668552219](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47668552219): **3/3 passed** (Python, JavaScript/TypeScript, GitHub Actions).
- Exact current check inventory: **16/16 passed**, zero failures, skips or pending checks. These checks apply to `3013c6d...` only.
- The latest four commits after frozen snapshot `54cc5e0fc6bd330f4cfe11ff2b98487b35665865` are fixture-only updates across two paths. They repair the test database's shared owner-managed `agent_registry` setup, bind assignments to current enabled registry versions/provider/model/adapter, make re-use of existing test profiles safe, and correct a same-lineage adapter test. The production vote-time registry guard and fail-closed behavior were not weakened. The original nine fixture failures on `94269f...` and three remaining failures on `554ac51...` are historical and are superseded by the passing exact head.
- Current full 31-path diff is listed and scoped in [the independent human-review handoff](STAGE_98_HUMAN_REVIEW_REQUEST_2026-12-06.md). The handoff identifies OIDC/JWKS, GitHub source/check/policy/deployment evidence, SQLite registry/vote integrity, HTTP trust boundaries, receipts, and operational limitations.

**Independent review is still mandatory.** PR #208 has zero submitted independent reviews and zero inline review threads. CI/CodeQL and this implementation agent's checks do not satisfy the one-time human security-review requirement. Keep the PR Draft/unmerged until a qualified independent human reviews the complete exact base/head diff, records traceable approval/report, and findings are resolved. Any material source push invalidates that review and requires a new review of the new head.

### Frozen-base ancestry and the required integration order

Fresh GitHub commit comparisons establish the exact dependency order:

- `main` `1e614b9339c021c40894f60b0d65096fcbb1da2c` → frozen Stage 98 base `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`: **91 commits ahead, 0 behind, 31 paths**.
- Frozen base `54cc5e0...` → PR #208 head `3013c6d...`: **4 commits ahead, 0 behind, 2 paths**.
- `main` → PR #208 head `3013c6d...`: **95 commits ahead, 0 behind, 31 paths**.

The frozen PR #212 base is a direct ancestor of PR #208's current head. The safe sequence is: (1) complete the independent human review and all merge gates for PR #208; (2) merge PR #208 only when review, exact checks, resolved findings, ruleset and mergeability are all satisfied; (3) only after that, re-fetch current `main` and re-evaluate PR #212's merge base, complete diff, changed paths, mergeability/conflicts and overlapping tests. Do not merge or retarget PR #212 against today's old main. Do not assume a conflict-free or review-equivalent integration just because the frozen base becomes an ancestor.

### PR #212 — one-time Stage 98 enablement implementation

[PR #212](https://github.com/ldc902/ai-business-ecosystem/pull/212) remains open, Draft, unmerged and mergeable only relative to its frozen non-main base.

- Branch: `feat/stage-98-council-enable-2026-12-06`
- Exact head: `4a1a25f0d3e81d050f322e62dfad14c81c5462cc`
- Base: `stage-98-bootstrap-base-54cc5e0` at `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`
- Scope: 45 changed paths, 7,578 additions, 269 deletions.
- Exact-head check inventory: **18 total = 15 successful + 3 skipped**, zero failures and zero pending. Push CI 6/6, PR-event CI 6/6 and CodeQL 3/3 passed; all three role-admission jobs skipped because owner-managed `COUNCIL_REVIEW_WORKFLOWS_ENABLED` and `COUNCIL_REVIEW_API_URL` remain unset.
- No independent human review, authenticated live OIDC admission, provider inference, cryptographically verified real execution receipt, authenticated vote or final Council decision exists.
- [The independent review handoff](STAGE_98_INDEPENDENT_SECURITY_REVIEW_HANDOFF_2026-12-06.md) on PR212 is preparation only. The owner separately authorized this one-time additional enablement PR in [Issue #204 comment 7455452085](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7455452085); it needs its own independent human review of its final integrated exact diff after PR208 is dealt with.
- No trusted production OIDC/API receiver is configured; its router is intentionally not mounted in `api.py`. No GitHub App installation/private key supplier, enrolled Ed25519 owner trust root/key custody, rotation or anti-rollback control is established. Role workflows are identity admission only, not model execution or votes. Provider dispatch remains default-off. Council output is advisory only and never authorizes merge/deployment.

Do not retarget or merge PR212 directly into current main. After PR208 merges, rebase/reconcile only under the one-time owner authorization already recorded, then repeat exact-source checks and require independent review of the final integrated diff. The old 15-pass/3-skip record does not validate a changed head.

## 4. Documentation checkpoint PR #211

[PR #211](https://github.com/ldc902/ai-business-ecosystem/pull/211) is the existing Draft documentation review surface, branch `docs/project-state-sync-2026-12-06`, based on main `1e614b9339c021c40894f60b0d65096fcbb1da2c`.

- The root resume pointer maps the one-time bootstrap exception to PR #208 (Issue #204 comment 7444215382) and distinguishes the separately authorized PR #212 enablement change (Issue #204 comment 7455452085), which needs its own independent human review after integration.
- Exact documentation head before this route-qualification update: `3abb2cb4715917e445a0f66f5155c7ae4b245e8f`. Dynamic CodeQL [47676697342](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47676697342) passed all three analyzers (3/3). PR-event CI [47676702843](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47676702843) had three of six matrix jobs passed and three in progress at the last read, with zero failures. Therefore the nine required contexts were not yet complete on that exact revision.
- This route-qualification update advances the documentation branch again. The new resulting commit must receive its own exact-head PR-event CI and CodeQL validation; no predecessor result transfers to the new head. Re-fetch the current branch SHA and checks before relying on this documentation update.
- PR #211 remains Draft/open/unmerged with zero submitted reviews and zero inline review threads. The active main ruleset requires one approving review, approval of the last push and resolved threads. Do not self-approve or bypass protection.

## 5. Apache 2.0 licence transition — PR #213

The owner selected the Apache License, Version 2.0 on 6 December 2026. The change is prepared in [PR #213](https://github.com/ldc902/ai-business-ecosystem/pull/213); it is **open, ready for review, unmerged**, and is not yet effective on `main`.

- Branch: `legal/apache-2.0-license-2026-12-06`
- Exact head: `7a1be8acf00ecbfc79ba439da2e4764ce01431b9`
- Base: `main` at `1e614b9339c021c40894f60b0d65096fcbb1da2c`
- Eleven paths: root `LICENSE`, `README.md`, root `pyproject.toml`, and a `LICENSE` plus `pyproject.toml` in each of the four standalone Python product packages.
- Root and standalone package metadata now uses SPDX `Apache-2.0`, `license-files = ["LICENSE"]`, and `setuptools>=77.0.3` for PEP 639 metadata support.
- Exact-head validation: **15/15 check runs passed**, with zero failures or pending jobs. The six OS/Python CI matrix jobs passed 6/6; CodeQL passed 3/3; all four standalone package build/smoke-test workflows passed.
- Build logs for all four standalone packages explicitly show `LICENSE` included in the wheel under `*.dist-info/licenses/LICENSE`. No package was published.
- PR #213 has no submitted review. The active main ruleset requires one approval and the nine exact required status contexts; do not bypass it.

Until PR #213 is merged, `main` still carries its prior proprietary package metadata and does not yet contain the Apache licence file. The selected licence is intended for project-owned repository materials; third-party components remain subject to their own applicable licences.

## 6. Other open recovery PRs

- [PR #202](https://github.com/ldc902/ai-business-ecosystem/pull/202), Stage 96 semantic-review diagnostics: open Draft, not source-Council approved.
- [PR #203](https://github.com/ldc902/ai-business-ecosystem/pull/203), Stage 97 runtime readiness diagnostics: open Draft, not source-Council approved.

Do not merge older stacked ancestry wholesale. Compare any candidate increment against current main and the controlling Stage 98 gates before recovery.

## 7. Existing architecture — reuse, do not rebuild

Main already includes:
- FastAPI control plane and browser console;
- SQLite-backed queues, scheduler, agent/product registries, goals, runs, messages and append-only audit history;
- source-bound task/run contracts and artifact verification;
- owner-scoped approval, VND reservation, immutable provider pricing, credential broker and usage settlement;
- OpenAI Responses, DeepSeek and Groq adapters behind shared provider controls;
- bounded local Ollama runtime and workspace reader;
- CSV Quality, CSV Schema Guard, Finance Operations Exception Auditor, Bank & Ledger Reconciliation and Creative Pack workbenches.

The five-role business-opportunity Council is separate from the GitHub source-review Council and still uses a demo-only legacy gateway. The individual-agent provider adapters do not make the business Council live. Preserve standalone package parity boundaries. Do not rebuild completed infrastructure.

## 8. Provider, deployment and commercial reality

- `DEMO_MODE=true` remains the safe default. OpenAI/DeepSeek/Groq dispatch and live billing/data-sharing confirmations remain off.
- Plugin discovery in this environment surfaced documentation and productivity integrations, but no direct connected Anthropic, DeepSeek or Groq inference connector. Discovery is not proof that no provider exists elsewhere.
- Live Railway read: production environment `de061f35-5f61-4687-955e-3a23fb001f6a` has no live services, no buckets and zero deployments. API service `ai-business-ecosystem-api` and its volume are only staged in patch `132629c2-08a3-4416-808e-ff9f57cb6e7d`; its live config is empty and staged service config marks it `isCreated=true`. Two read endpoints disagree on staged-change counts, so neither count is relied upon. Do not apply this patch under a generic continuation prompt.
- No interviews, sanitized customer-export validations, signed pilot, buyer contact, published offer, payment, cleared revenue or payout is evidenced.
- The first-week revenue objective remains a goal, not a guarantee. Existing local products and draft offers must not be represented as paid or operational services.

## 9. One next action

**Monitor and qualify responses to the public no-cost independent human-review request on PR #208** ([comment 7460834825](https://github.com/ldc902/ai-business-ecosystem/pull/208#issuecomment-7460834825)). It binds the complete exact diff at base `1e614b9339c021c40894f60b0d65096fcbb1da2c` → head `3013c6d4eee7660d01947ec03dabe3a3acc04e81` (31 paths, 15,707 additions, 1 deletion). PR #208 has 16/16 combined exact-head checks successful, but still zero independent reviews and zero inline threads. No reviewer has accepted the request yet. The full 31-path handoff is `docs/STAGE_98_HUMAN_REVIEW_REQUEST_2026-12-06.md`.

### Human-review route qualification

No candidate has accepted or guaranteed independent human review of the complete exact PR #208 diff.

- **Protected Labs** ([free deep audit](https://protected.sh/deep-audit), [about](https://protected.sh/about)) remains an unqualified human-led lead. Its free offer reports one verified critical exploit but does not promise manual review of every changed path or a merge-approval opinion. Its application requires a real name/work email; public privacy/terms do not define repository code handling/retention. No application/contact was made.
- **Proof** ([free open-source audit](https://reqproof.com/prove)) accepts one bounded component per week and requires public requirements/findings/reproducers. It says a person validates every finding but does not explicitly promise that a human manually examines every file/security contract in this entire PR. Provider allowlisting, public evidence and pre-fix embargo conditions need written agreement. No application/contact was made.
- **Enclave Open Source Security Program** (https://enclave.ai/open-source) offers contributed credits for an initial codebase audit and ongoing PR security review. Its published workflow is agent-led (Enclave agents audit the codebase; findings are validated and reproduced) and does not promise a named independent human to manually review every line of this exact diff. Its separate PR-review page says agents inspect each changed file and validate candidate issues against context (https://enclave.ai/solutions/pr-review). It may add supplementary security signal only. Before any repository connection, written scope, human-review identity/coverage, permissions, provider/subprocessor, retention, disclosure and no-cost credit conditions would need agreement. No application, GitHub App installation or access grant was made.
- **Calif / OpenAI Patch the Planet** (https://calif.io/patch-the-planet) offers free security audits using frontier GPT cyber models, with a human researcher checking every finding and private reporting of high/critical bugs only. It does not promise a human to manually inspect every changed path/security contract or submit an exact-PR approval opinion. Its stated target is critical open-source projects, so project fit is unverified and likely weak without downstream adoption/criticality evidence. It is supplementary only; no nomination was submitted.
- **ULAM LABS** (https://ulam.io/software-services/free-code-audit/) offers a free AI-powered repository scan with senior-engineer verification of findings and read-only repository access; the page says code is discarded after the report. The deeper hands-on human review is a separate in-depth engagement. Its free offer is positioned around AI-built/healthcare software; this repository is not currently a healthcare product and the free scan is not a full manual review of this exact PR. No application or connection was made.
- **SecDim Open Source Community Program** (https://secdim.com/open-source/) offers free Professional access and community support for qualifying community-run projects, with README/logo and logo-showcase conditions. It does not promise a manual audit or review of a particular PR/SHA, so it is a support/tooling lead only. No application or branding change was made.
- **Open Technology Fund Security Lab** (https://www.opentech.fund/labs/security-lab/) describes funded independent expert audits and architecture reviews for internet-freedom tools. No demonstrated project use-case currently establishes that eligibility, so this is low-likelihood and not a PR-specific commitment. No application or nomination was made.
- **OSTIF**'s 30 November 2026 open call (https://ostif.org/audit-team-open-call-2026-2027/) recruits security firms into its auditor network; it is not a project-owner intake or free audit offer. Its previously published typical initial audit budgets of US$30,000–US$200,000 remain outside the current no-spend path. No firm application, funding request or audit engagement was made.
- **Eclipse Foundation Rapid Security Reviews** (https://newsroom.eclipse.org/eclipse-newsletter/2025/april/raising-security-bar-eclipse-foundation-rapid-security-reviews) is tied to Eclipse projects and lifecycle reviews; this repository is not an Eclipse project.
- **Anthropic OSS Scanner** (https://red.anthropic.com/oss-scanner/) provides periodic AI scans with standard reports human-reviewed under coordinated disclosure, but its stated eligibility favors established critical projects and says brand-new projects typically do not qualify. Fast-track results are unreviewed model output. No enrollment was submitted.
- **OpenSec**, **ZeroQuarry**, **Greptile**, **4Tify**, **Veridical.dev** and **Snyk** remain automated/AI-assisted scanning or developer tooling, not a qualifying independent human review of this exact PR/SHA. **Codersarts** advertises exact-commit human review from around US$299 and remains outside the no-spend path.
- New no-contact route qualification is recorded in [Issue #204 comment 7461240226](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7461240226) and [comment 7461286100](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7461286100); earlier candidate research is in [comment 7460783922](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7460783922). The public review invitation on PR #208 (comment 7460834825) still has no accepted reviewer. No vendor application, private contact, repository invitation, source transfer, paid review, purchase, provider inference, publication, deployment or money movement has occurred.

### Required integration sequence

1. Obtain independent human review of the complete PR #208 diff at the exact base/head above, resolve findings, revalidate exact checks and satisfy the active ruleset.
2. Merge PR #208 only when the human review and all branch protections are satisfied. Never bypass branch protection.
3. After PR #208 merges, refresh main and reconcile PR #212's exact merge base, complete diff, changed files, conflicts and overlapping tests. Then rerun exact-head CI/CodeQL and obtain a separate human review of PR #212's final integrated exact diff.
4. Only after authenticated reviewer roles, execution receipts, trust roots, deployment inventory, API/TLS/owner authentication and durable production state are genuinely operational can later source changes move through the Council path. Do not activate paid inference or production deployment under a generic continuation instruction.

Keep PR #208 and PR #212 Draft/unmerged until their respective review gates pass. Do not submit applications, contact vendors or reviewers, share source or grant access before exact scope, reviewer identity, data-processing, publication and owner-approval conditions are satisfied.
## 10. Owner-gated actions

The owner directive asks the ecosystem to own routine engineering/research/product work. Do not transfer routine technical review or ordinary project management back to the owner. However, do not impersonate the owner or perform actions requiring their identity, signature, consent, legal authority or financial approval. Paid provider requests, credential retrieval, production deployment, public publishing, external buyer contact, purchases, KYC and money movement remain separately gated.

## 11. Do not repeat

- Do not recreate queues, registries, run/message ledgers, provider adapters, pricing/reservation controls, credential broker or existing product packages.
- Do not replay the consumed local Ollama authorization.
- Do not treat skipped role jobs, CI, CodeQL, static inspection, proposal validation, model agreement or the review handoff packet as Council votes or an independent human security review.
- Do not modify PR #208's frozen base ref or merge its later failing branch delta into PR #212 without explicit dependency reconciliation.
- Do not enable provider dispatch, retrieve credentials, deploy, publish, contact buyers, purchase, complete KYC or move money without the applicable gate.
