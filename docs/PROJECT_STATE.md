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
- Scope: 45 changed files, 7,578 additions and 269 deletions (84 commits in the PR).

**Main-integration ancestry finding — freshly verified against exact commits:**
- `main` `1e614b9339c021c40894f60b0d65096fcbb1da2c` → frozen base `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`: **91 commits ahead, 0 behind, 31 changed paths**.
- Frozen base → PR #212 head `4a1a25f0d3e81d050f322e62dfad14c81c5462cc`: **84 commits ahead, 0 behind, 45 changed paths**.
- `main` → PR #212 head: **175 commits ahead, 0 behind, 55 changed paths**.
- PR #212 is therefore based on a frozen, non-main Stage 98 bootstrap snapshot. GitHub's `mergeable=true` describes only its current base; it does **not** make this branch safe to merge directly into `main`. The frozen base contains 31 paths not yet in `main`; the 45-path PR #212 delta is not the complete main-relative review surface. Resolve PR #208's failing CI and reconcile the bootstrap and enablement changes on a deliberate integration branch from `main` before asking for final review. Any resulting combined diff needs fresh exact-head CI/CodeQL and a human review of the combined source. Preserve both frozen refs and histories; do not retarget or directly merge PR #212 to `main`. Implementation includes Council-specific provider dispatch through existing approval/reservation/pricing/credential/one-attempt/settlement controls; signed execution-receipt metadata and verification; authenticated vote submission; PR-scoped reviewer admission; three role-specific reusable workflows and a pinned dispatcher; deterministic unanimous decision/freshness gates; and adversarial tests.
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

- Current exact head: `e649c0600b75b3344e3cdf081b3871f0d0855a4b`.
- Exact-head PR checks [47667029218](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47667029218) and CodeQL [146137393080](https://github.com/ldc902/ai-business-ecosystem/runs/146137393080): **10/10 check runs passed**, with all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs and all three CodeQL analyzers successful; zero failures and zero pending checks.
- PR #211 remains Draft/open/unmerged with zero submitted reviews. The active main ruleset still requires one approving review, approval of the last push and resolved review threads. Passing checks do not substitute for review; do not self-approve or bypass protection.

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

**Qualify a no-cost, human-validated assurance audit for PR #212 without moving or changing its exact source revision.** First resolve the main-integration ancestry above: the frozen base is 91 commits/31 paths ahead of `main`, and the current PR head is 175 commits/55 paths ahead of `main`. A review limited to the 45-path PR #212 delta does not review the entire main-relative integration. Keep the PR/base frozen; do not retarget or merge the non-main-based PR directly. Current Stage 98 head is `4a1a25f0d3e81d050f322e62dfad14c81c5462cc`, based on frozen bootstrap `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`. Exact-head push CI 6/6, PR CI 6/6 and CodeQL 3/3 passed; all three reviewer-admission jobs were skipped. No live inference, signed provider receipt, authenticated vote, final Council decision or independent human review exists.

### Best new no-cost candidate: Proof open-source pre-release audit

[Proof's open-source audit](https://reqproof.com/prove) offers one self-funded project audit per week, with no fee and no commercial follow-up. Its published requirements are explicit:

- a maintainer agrees to the audit, answers questions about intended behavior and reads the report;
- the project builds from a clean checkout using documented steps;
- the scope is one named, bounded component, not the whole repository;
- the requirements, findings and reproducers can be published in its public register.

Its accountability page identifies founder/assurance lead Leonid Bugaev and states that a person validates every finding. The public register records open, fixed, withdrawn, reviewed and missed findings. The rsync case report describes human triage, reproduction and maintainer review during the 3.5.0 security cycle; the author reports 99 filed findings, 28 later withdrawn and 33 security fixes in that release. These are provider-authored programme and case-study claims, not an independent certification of the service. Sources: [About and named accountability](https://reqproof.com/about), [public findings register](https://reqproof.com/findings), [rsync case report](https://blog.reqproof.com/p/a-few-months-inside-rsync).

The scope worksheet explicitly asks for baseline and candidate revisions, exact revisions, commands, observed results, raw artifacts, exclusions and acceptance criteria. This makes a SHA-bound request plausible, but **Proof has not accepted PR #212 or promised a full security review of its diff**. The PR changes 45 files and adds roughly 7,578 lines, so its integrated Stage 98 council feature may exceed the programme's one-component limit. The required contact would need to ask whether the whole feature can be bounded as one component, or whether a narrower audit would only be supplemental. Source: [Proof scope worksheet](https://reqproof.com/scope-worksheet).

Important fit and disclosure conditions:

- Proof lists Python support, but its own methodology says the current Python 3.12+ measurement records condition observations without complete MC/DC independence witnesses; older Python paths import branch data. It says GitHub Actions/YAML is not a named native coverage target. Ask for explicit human review of OIDC/reusable-workflow security beyond automated coverage, and do not represent unsupported measurements as passed. Source: [Proof verification instruments and language limits](https://reqproof.com/engine).
- The open-source application requires publication of requirements/findings/reproducers. Its trust page separately says security-relevant findings follow coordinated disclosure and that private engagement findings are not publicly named without written approval. Before any audit, written terms must reconcile publication with an embargo until a security defect is fixed; otherwise do not submit a pre-fix audit. Source: [Proof trust and disclosure](https://reqproof.com/trust).
- The trust page says public-source audits need no repository access token; private code would require an NDA and scoped read-only access. This project is public, so no credential or collaborator invitation should be necessary. It also states Proof does not currently hold SOC 2 certification. Neither fact prevents a free public-code assessment, but they belong in the risk assessment. Source: [Proof trust page](https://reqproof.com/trust).
- Proof's trust page also identifies Anthropic, OpenAI and xAI as code/model subprocessors for engagement work; data is processed on Proof systems and those commercial APIs, providers are allowlisted at scoping, access is limited to named personnel, data is encrypted in transit/at rest, source is not used for model training, and work data is deleted within 30 days after exit. **xAI has not been established as an owner-approved processor for this project**, so no source may be sent to it without a separate, explicit owner decision. An external audit is not a GitHub-only local action.
- The public audit application expects publication of requirements, findings and reproducers; the separate trust/disclosure page describes client-controlled publication and coordinated disclosure for security findings. Obtain written clarification of how those terms work together, including a safe embargo until any vulnerability is fixed, before submitting a pre-fix audit request.
- Proof explicitly distinguishes this offer from a certified penetration test, black-box red team, infrastructure test or social-engineering engagement. Treat it only as a candidate for human-validated code/requirements assurance, not a penetration test or comprehensive security certification.
- Its assurance model is broader than a conventional line-by-line code review: it binds requirements, code, tests, hazards and evidence, and says a human validates each finding. A clean report does not prove the absence of every defect. It must explicitly agree to inspect the security boundaries listed in the Stage 98 handoff.

No application or email has been submitted. The public form requires a maintainer email and a description of the concern; no owner contact identity has been supplied for this purpose, and no email was taken from Git commit metadata. Do not submit until the precise source scope and disclosure terms are accepted. No code, secret, credential or non-public evidence has been sent to Proof.

### Other no-cost options

- **Enclave** offers contributed credits for an AI codebase audit and ongoing PR security reviews, with private findings and agreed access/scope. Its open-source programme targets actively maintained, openly licensed projects that others rely on; PR #213's Apache-2.0 change is not yet merged, and downstream adoption has not been established. The public page does not promise a named human-authored review of a specific SHA. Its [usage policy](https://enclave.ai/legal/usage-policy) says inputs may be routed to one or more third-party AI providers and AI-generated assessments are not a substitute for professional security review. Its [privacy policy](https://enclave.ai/legal/privacy-policy) says code/repo results may be used for model training only if the user opts in; do not opt in. Its [DPA](https://enclave.ai/legal/data-processing-agreement) points to a dynamic trust centre for the subprocessor list, which could not be verified in this check. Before sharing any source, require written provider allowlisting (only owner-approved providers), no training, retention/deletion terms, exact-SHA scope and an explicit named human review responsibility. No application, connection, invitation or source sharing has occurred.
- **Anthropic OSS Scanner** offers free periodic scans; the standard reporting path has human review under its coordinated-disclosure process, while its optional fast track sends unvalidated model findings. It is not a review of this exact PR/SHA. The published criteria are similar to OSS-Fuzz and emphasize established projects with critical security impact, users/dependent projects, usage and open-source standing; a new project with no demonstrated ecosystem dependencies is a weak/uncertain fit. Enrollment requires a primary-contact email and an offline audit Dockerfile; no enrollment or owner contact has been submitted. [Programme and eligibility](https://red.anthropic.com/oss-scanner/).
- **Pavora** advertises a free no-signup audit of public repositories with runnable proof witnesses, but its PR checks/audits are an automated reviewer, not the required independent human security review. Treat only as supplemental evidence and do not connect its GitHub App without separate approval. [Product description](https://pavora.vulcora.se/).
- **Codersarts** remains outside the current no-risk budget: its direct exact-commit PR security review starts at US$299. No quote or engagement is being pursued.

Keep PR #212 Draft/unmerged and preserve its exact head. Do not enable role workflows, perform inference, grant access or deploy. The next external-review step is a no-contact qualification packet: compare the candidate's eligibility, exact SHA coverage, named human responsibility, Python/GitHub Actions review capability, approved provider allowlist, no-training/retention terms and vulnerability-disclosure terms. Enclave is a possible ongoing AI-assisted review partner, not yet a qualifying independent human reviewer; Proof is the clearest named-human candidate but has unresolved xAI processor and public-disclosure conditions; Anthropic OSS Scanner has genuine human-reviewed reporting but uncertain eligibility and does not promise exact-PR review. Do not submit an application, connect an App, share source or contact a vendor until the applicable written conditions can be satisfied. If no candidate qualifies, keep the source gate closed rather than weakening it.


## 10. Owner-gated actions

The owner directive asks the ecosystem to own routine engineering/research/product work. Do not transfer routine technical review or ordinary project management back to the owner. However, do not impersonate the owner or perform actions requiring their identity, signature, consent, legal authority or financial approval. Paid provider requests, credential retrieval, production deployment, public publishing, external buyer contact, purchases, KYC and money movement remain separately gated.

## 11. Do not repeat

- Do not recreate queues, registries, run/message ledgers, provider adapters, pricing/reservation controls, credential broker or existing product packages.
- Do not replay the consumed local Ollama authorization.
- Do not treat skipped role jobs, CI, CodeQL, static inspection, proposal validation, model agreement or the review handoff packet as Council votes or an independent human security review.
- Do not modify PR #208's frozen base ref or merge its later failing branch delta into PR #212 without explicit dependency reconciliation.
- Do not enable provider dispatch, retrieve credentials, deploy, publish, contact buyers, purchase, complete KYC or move money without the applicable gate.
