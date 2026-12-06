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

- The root resume pointer was corrected in commit `0aec4c49fa6cb43f7768d47be67b05eb2efbf6c3`. It now correctly maps the one-time bootstrap exception to PR #208 (Issue #204 comment 7444215382) and distinguishes the separately authorized PR #212 enablement change (Issue #204 comment 7455452085), which needs its own independent human review after integration.
- Immediately before this project-state update, PR #211's exact head was `0aec4c49fa6cb43f7768d47be67b05eb2efbf6c3`; its exact-head PR-event CI run [47671239659](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47671239659) had started and remained in progress at the latest read. No result from earlier heads transfers to this commit. The current checkpoint write advances the branch again, so re-fetch the final PR head and exact-head CI/CodeQL inventory before relying on any check result.
- PR #211 remains Draft/open/unmerged with zero submitted reviews. The active main ruleset requires one approving review, approval of the last push and resolved threads. Passing checks do not substitute for review; do not self-approve or bypass protection.
- PR #211 remains Draft/open/unmerged with zero submitted reviews. The active main ruleset requires one approving review, approval of the last push and resolved review threads. Passing checks do not substitute for review; do not self-approve or bypass protection.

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

**Complete no-contact qualification of an independent human security review for PR #208's exact final diff** at base `1e614b9339c021c40894f60b0d65096fcbb1da2c` → head `3013c6d4eee7660d01947ec03dabe3a3acc04e81`. The review handoff `docs/STAGE_98_HUMAN_REVIEW_REQUEST_2026-12-06.md` is now aligned to this exact 31-path diff, all 16 exact-head checks, and the verified dependency order. No reviewer has accepted the scope; no application or external contact has been submitted.

### Human-review candidate qualification

- **Proof** ([open-source audit](https://reqproof.com/prove)) remains the best current fit to investigate first: one no-cost audit per week, one bounded component, clean documented build, maintainer Q&A, and a public requirements/findings/reproducers register; its programme says a person validates findings and its [scope worksheet](https://reqproof.com/scope-worksheet) accepts exact baseline/candidate revisions and evidence. Proof has not accepted PR208 or promised full 31-path review. It must confirm in writing that the whole Council bootstrap is one scope and inspect all security boundaries in the handoff.
  - Provider processing: its [trust page](https://reqproof.com/trust) says the client allowlists providers and the engagement runs only on allowed providers. xAI is a possible provider, not mandatory. A request would require written allowlisting of only owner-approved providers and explicit exclusion of xAI unless separately authorized.
  - Disclosure: the open-source offer requires public evidence, while the trust page describes client findings as private and security defects as coordinated disclosure. Written terms must reconcile exact public content, anonymization, naming permission and a pre-fix security embargo. The trust page also reports no SOC 2 certification. No code may be shared before those conditions are resolved.
  - Its one-component limit and 31-path/15,707-addition diff may make acceptance uncertain. A narrower review would be supplemental only, not the full PR approval. The form requires a maintainer email; no owner contact identity is confirmed, and no email was taken from Git commit metadata.
- **greatai Review** ([clinic](https://greatai.dev/clinic)) offers a no-cost public-repository process with optional human expert review by vetted volunteer reviewers and limited slots. It does not publicly guarantee a named reviewer for a specific PR/base/head SHA or provide complete processor/retention commitments. Lead only until exact-SHA scope and human responsibility are confirmed.
- **Yarify** ([code audit](https://yarify.tech/services/code-audit)) advertises a free senior-engineer codebase audit, read-only access and an NDA on request, but no exact PR/SHA review promise. Supplemental only unless written exact-scope acceptance is obtained.
- **FreeCodeAudit/Webisoft** ([FAQ](https://freecodeaudit.com/faq)) describes a free human engineer codebase audit and says source is not retained/shared/trained on, but explicitly distinguishes a codebase audit from a one-change PR review. Its form requires owner name/work email; no owner contact fields supplied, no form/contact submitted.
- **Striga** ([open-source programme](https://www.striga.ai/open-source)) provides free release audits for widely used/critical/actively maintained projects; it does not promise exact PR review and project eligibility is unverified.
- **Anthropic OSS Scanner** ([programme](https://red.anthropic.com/oss-scanner/)) routes standard periodic-scan findings through human review under coordinated disclosure, but does not promise review of this exact PR and its published selection favors established high-impact projects; this repo has no demonstrated downstream dependencies. Its optional fast track is unvalidated model output, not human review.
- **Codersarts** offers an exact-commit human PR review but starts around US$299; no quote, contact or engagement is pursued under the current no-risk budget.
- **OSTIF** ([audit intake](https://ostif.org/get-an-audit/), [recent audits](https://ostif.org/audits/)) organizes genuine expert-led audits including manual code review. Its public intake says initial audits commonly cost US$30,000–US$200,000 and may require sponsorship; this is not a no-cost exact-PR review, so no engagement is pursued.
- **Mozilla Secure Open Source (SOS)** ([programme](https://www.mozilla.org/en-US/moss/secure-open-source/)) supports audits/remediation for actively maintained OSI/FSF-licensed projects. Mozilla selects candidates based partly on usage, network exposure and security criticality. PR #213's Apache-2.0 change is not yet on main, and downstream adoption/criticality is not evidenced; this is only a low-likelihood future audit-funding route, not an exact-head PR review.
- **4Tify** ([open-source programme](https://4tify.io/open-source)) advertises free 105-check scans for accepted projects and specialist retesting of fixes, but does not promise a full independent manual review of this source diff. Supplementary scanning only.
- **Veridical.dev** ([pricing](https://veridical.dev/pricing)) offers AI-assisted PR reviews for public repositories; it does not identify an accountable human reviewer for this exact diff and cannot satisfy the human-review gate.

No application, external email/contact, repository invitation, GitHub App installation, source sharing, provider inference, paid review, purchase, publication or deployment has occurred. Supplemental no-contact qualification was recorded in [Issue #204 comment 7460460070](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7460460070).

### Required integration sequence

1. Obtain qualified independent human review of the complete PR #208 diff at exact base/head above, resolve any findings, revalidate exact checks and satisfy the active main ruleset.
2. Merge PR #208 only when that external human review and all main protections are satisfied. Never bypass branch protection.
3. After PR #208 merges, refresh main and PR #212's exact merge base/diff/mergeability; resolve integration changes, then re-run CI/CodeQL and obtain independent review of PR #212's final integrated exact diff.
4. Only after Council reviewers, execution receipts, trust roots, deployment inventory, API/TLS/owner authentication and durable production state are genuinely operational can later source changes move through the Council path. Do not activate paid inference or production deployment under the generic continuation prompt.

Keep PR #208 and #212 Draft/unmerged until their respective gates pass. Do not contact a vendor, submit an application, share source, add access, enable workflows or spend inference tokens without the applicable owner-only conditions.
  

## 10. Owner-gated actions

The owner directive asks the ecosystem to own routine engineering/research/product work. Do not transfer routine technical review or ordinary project management back to the owner. However, do not impersonate the owner or perform actions requiring their identity, signature, consent, legal authority or financial approval. Paid provider requests, credential retrieval, production deployment, public publishing, external buyer contact, purchases, KYC and money movement remain separately gated.

## 11. Do not repeat

- Do not recreate queues, registries, run/message ledgers, provider adapters, pricing/reservation controls, credential broker or existing product packages.
- Do not replay the consumed local Ollama authorization.
- Do not treat skipped role jobs, CI, CodeQL, static inspection, proposal validation, model agreement or the review handoff packet as Council votes or an independent human security review.
- Do not modify PR #208's frozen base ref or merge its later failing branch delta into PR #212 without explicit dependency reconciliation.
- Do not enable provider dispatch, retrieve credentials, deploy, publish, contact buyers, purchase, complete KYC or move money without the applicable gate.
