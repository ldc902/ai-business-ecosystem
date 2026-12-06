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

### PR #208 — frozen bootstrap lineage with a later failing branch head

[PR #208](https://github.com/ldc902/ai-business-ecosystem/pull/208) is open, Draft and unmerged.

- Branch: `feat/stage-98-council-bootstrap-2026-12-06`
- Live branch head: `94269f07e880105839d76304441d9cd4e392fdcd`; base: main `1e614b9339c021c40894f60b0d65096fcbb1da2c`.
- The original one-time Stage 98 enablement authorization froze its base snapshot at `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`. The separate immutable ref `stage-98-bootstrap-base-54cc5e0` preserves that exact commit and is the base of PR #212.
- On the live PR #208 head `94269f...`, all six matrix CI jobs failed in runs [47638649138](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47638649138) and [47638653138](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47638653138). The recorded failure investigation identifies nine council-ledger tests whose fixtures do not initialize the shared owner-managed `agent_registry` table/profile needed by the new transactional fail-closed check.
- Exact-head CodeQL [146047810414](https://github.com/ldc902/ai-business-ecosystem/runs/146047810414) passed all three analyzers on `94269f...`.
- Do not treat the original frozen snapshot's older green CI as validation of the live PR #208 branch. Do not move the frozen ref or merge/rebase the later PR #208 delta into PR #212 without a new dependency review.

### PR #212 — owner-authorized one-time enablement implementation

[PR #212](https://github.com/ldc902/ai-business-ecosystem/pull/212) is open, Draft, unmerged and reported mergeable.

- Branch: `feat/stage-98-council-enable-2026-12-06`
- Exact current head: `4a1a25f0d3e81d050f322e62dfad14c81c5462cc`
- Base: `stage-98-bootstrap-base-54cc5e0` at exact SHA `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`
- Scope: 45 changed files, 7,578 additions and 269 deletions (84 commits in the PR). Implementation includes Council-specific provider dispatch through existing approval/reservation/pricing/credential/one-attempt/settlement controls; signed execution-receipt metadata and verification; authenticated vote submission; PR-scoped reviewer admission; three role-specific reusable workflows and a pinned dispatcher; deterministic unanimous decision/freshness gates; and adversarial tests.
- Push CI [47657849682](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47657849682): 6/6 matrix jobs passed.
- PR-event CI [47657856022](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47657856022): 6/6 matrix jobs passed.
- Stage 98 CodeQL [47657849748](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47657849748): 3/3 analyzers passed, each reporting zero query results. SARIF files were retained as ordinary seven-day Actions artifacts and were not uploaded to GitHub Code Scanning.
- Dispatcher [47657856172](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47657856172): all three role jobs were skipped, as expected while `COUNCIL_REVIEW_WORKFLOWS_ENABLED` and `COUNCIL_REVIEW_API_URL` remain unset. No OIDC admission, model inference, receipt, vote or Council decision occurred.
- There are zero submitted PR reviews and zero inline review threads.

The handoff `docs/STAGE_98_INDEPENDENT_SECURITY_REVIEW_HANDOFF_2026-12-06.md` is on this PR branch. It is a preparation packet only, not a completed review.

**One-time review gate:** Issue #204 owner authorization [comment 7455452085](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7455452085) authorized this single additional Stage 98 enablement PR and explicitly required an independent human security review of its final exact diff before merge. Any material push invalidates that review. FreeCodeAudit/Webisoft is only an unconfirmed candidate: it has not agreed to review this exact PR/head; its form requires owner-provided name and work email. No form was submitted and no external reviewer was contacted. Do not impersonate the owner or invent contact details.

**Additional operational blockers:**
- No trusted production host/receiver is configured to provide owner authentication, TLS/transport enforcement, rate limiting, OIDC/JWKS validation and the live evidence adapter; the router is not mounted into `api.py`.
- No GitHub App installation/private-key supplier or production Ed25519 signing-key custody, enrolled trust root, rotation or anti-rollback control is established.
- Role workflows provide identity admission only; they do not call a model or cast a vote. Owner-managed workflow/API variables are unset.
- Provider dispatch remains default-off. No provider credential was read and no paid inference or settled usage has occurred.
- The final Council outcome is advisory only; it never grants merge or deployment authority.

The one-time bootstrap exception for PR #212 does not replace the required genuine AI-Council review path for subsequent source changes.

## 4. Documentation checkpoint PR #211

[PR #211](https://github.com/ldc902/ai-business-ecosystem/pull/211) is the existing Draft documentation review surface, branch `docs/project-state-sync-2026-12-06`, based on main `1e614b9339c021c40894f60b0d65096fcbb1da2c`.

- Last fully validated predecessor head: `29e2fabb6c131f7097e6b99cf607e54674e44598`.
- Its exact-head PR CI [47660884438](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47660884438) passed **6/6** and CodeQL [47660882904](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47660882904) passed **3/3** (10/10 check runs successful).
- This checkpoint adds a subsequent documentation-only refresh on the same PR #211 branch. Re-fetch the branch's latest exact SHA and require fresh CI/CodeQL before relying on it; predecessor checks are not substituted.
- PR #211 remains Draft/open/unmerged with zero submitted reviews. The active main ruleset still requires one approving review, approval of the last push and resolved review threads. Do not bypass it.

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

**Continue the no-cost route to a qualified, independent human security review of PR #212's exact live head `4a1a25f0d3e81d050f322e62dfad14c81c5462cc`.** The Stage 98 implementation has 6/6 push CI, 6/6 PR CI and 3/3 CodeQL checks passing, but all three reviewer-admission jobs were skipped; no genuine review, model execution, signed provider receipt, authenticated vote or final Council decision exists.

Additional no-cost options screened on 6 December 2026:

- **GitHub Security Lab:** offers open-source security research collaboration, CodeQL tooling/community packs, education and developer engagement. Its published description does not promise a bespoke review of a specified PR SHA. [Official overview](https://securitylab.github.com/for-llms/) and [Taskflow Agent announcement](https://blog.github.com/security/community-powered-security-with-ai-an-open-source-framework-for-security-research/).
- **Alpha-Omega / OpenSSF:** Q4 2026 grant intake runs through 31 December and requires an OSI-approved licence plus demonstrated security impact. It is a security-improvement grant, **not** a human PR review. PR #213 proposes Apache-2.0, but it has not merged; project criticality/impact is not yet established. Treat this only as a possible future funding route after the licence is effective and eligibility is evidenced. No application was submitted. [Eligibility and intake](https://alpha-omega.dev/grants/how-to-apply/).
- **Anthropic OSS Scanner:** provides no-cost periodic model-driven scans and says reports go through human review as part of its coordinated vulnerability-disclosure process. Eligibility is selective and the programme does not promise a human review of this exact PR diff/head. [Programme](https://red.anthropic.com/oss-scanner/).
- **Enclave:** its open-source support programme may provide AI security audit credits and hands-on support for qualifying projects, but does not publicly guarantee a human-authored, SHA-specific PR review. [Programme](https://enclave.ai/open-source).
- **OWASP OASIS:** recruits human validators for AI-generated security fixes; it is not a general pre-merge code-audit service. [Programme](https://www.owasp-oasis.org/support).
- **Xalgorix:** advertises a free GitHub App PR security review, but it is an automated security-analysis product, not an accountable independent human review. It has not been installed or granted repository access. [Project and App description](https://github.com/xalgorix/xalgorix).

FreeCodeAudit/Webisoft still advertises a no-cost engineer-led audit, but its FAQ distinguishes a codebase audit from a one-PR pre-merge review. It has not agreed to review PR #212's exact SHA, and its form requires owner-provided contact details. No external request, app installation, repository access grant, credentials or payment has been made. Codersarts' directly matching manual PR review starts at US$299, so it is outside the current no-risk budget and is not being pursued.

Keep PR #212 Draft/unmerged. Do not spend on a reviewer or paid inference, send source to a third party, enable reviewer/provider workflows, or weaken the three-role quorum. Continue public read-only screening and local/deterministic validation; exact review eligibility must be confirmed before any service is counted as satisfying the human-review gate.


## 10. Owner-gated actions

The owner directive asks the ecosystem to own routine engineering/research/product work. Do not transfer routine technical review or ordinary project management back to the owner. However, do not impersonate the owner or perform actions requiring their identity, signature, consent, legal authority or financial approval. Paid provider requests, credential retrieval, production deployment, public publishing, external buyer contact, purchases, KYC and money movement remain separately gated.

## 11. Do not repeat

- Do not recreate queues, registries, run/message ledgers, provider adapters, pricing/reservation controls, credential broker or existing product packages.
- Do not replay the consumed local Ollama authorization.
- Do not treat skipped role jobs, CI, CodeQL, static inspection, proposal validation, model agreement or the review handoff packet as Council votes or an independent human security review.
- Do not modify PR #208's frozen base ref or merge its later failing branch delta into PR #212 without explicit dependency reconciliation.
- Do not enable provider dispatch, retrieve credentials, deploy, publish, contact buyers, purchase, complete KYC or move money without the applicable gate.
