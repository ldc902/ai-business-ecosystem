# AI Business Ecosystem — current project checkpoint

**Checkpoint date:** 2026-12-03  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Visibility:** Public. Treat all source, branches, PRs, workflow logs, and checkpoint material as public.  
**Last verified main:** `c1fbf18c90ef1edf1545a3b9e320945b98ae829b` (PR #180 merge commit; re-verified 2026-12-03)
**Current working objective:** Prove the merged Stage 94 local goal-to-queue-to-Ollama-runtime-to-reviewer path on the owner's machine, then onboard the first unfinished product repository with a pinned source SHA and narrow path allowlist. PR #180 is merged; do not recreate its queue, supervisor or ledgers. No real local inference or production/cloud operation is claimed.

This checkpoint supersedes stale status statements in earlier sections of this file. The latest authoritative addendum is at the end. Re-read live GitHub state before any operation; this document is a continuity guide, not authority to spend or enable a provider.

## 1. Mission and non-negotiable operating constraints

Build a coherent, testable, governed multi-agent AI ecosystem, not a collection of unrelated demos. The preferred first cloud provider is OpenAI; other providers discussed include Anthropic, Gemini, DeepSeek, and Groq. Never assume a provider account, credential, policy, price, or quota is configured.

- No claims of consciousness, human status, or unattended/background work unless a real worker is directly verified as running.
- Never put API keys or other secrets in chat, source, PRs, issues, logs, or checkpoints.
- Paid provider use requires explicit owner authorization, the configured approval/budget controls, a confirmed price snapshot, and secure local credential storage.
- The owner has granted standing approval to merge the currently open repository backlog when dependency order, current mergeability, exact-head CI and security checks are satisfied. Do not ask again for routine code-only merges. This does not authorize paid provider execution, real keyring/credential access, actual budget reservations, buyer contact, listing/publishing actions, purchases, payouts, manual production changes, or a merge that triggers an external public deployment. Such a merge-triggered deployment requires its own action-specific approval or a verified decoupling of the deployment integration.
- Keep generated code non-executable by default; do not write generated content into tracked source files or publish/contact buyers/move money without the required owner gate.
- Preserve strict PR dependency order. A later stage is not eligible to merge before its predecessor.
- Work in small resumable increments and record exact commits, checks, costs, and blockers. Never restart from an earlier stage just because conversation context changed.

## 2. Current integration baseline

**Verified main:** `c1fbf18c90ef1edf1545a3b9e320945b98ae829b` (3 December 2026).

- Stage 11A is merged through PR #92. Stages 88, 89 and 90 are merged; PR #127 remains the canonical provider-dispatch, pricing and billing foundation.
- PR #167 merged as `929fb9ffd7dc8883da5c200394d28475d48a59af`. It integrated the bounded one-command local runner, environment/dotenv isolation, package/API version consistency, Docker build-context allowlist, CI concurrency/timeout controls, public-artifact disclosures, and refreshed architecture/continuity docs.
- PR #176 merged as `b8c87f38c85e1ba850b6c495f6445bb745baa0da`, refreshing Stage 92/93 checkpoint and deployment truth. Exact-head six-platform CI [47134128250](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47134128250) passed 6/6; CodeQL [47134114612](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47134114612) passed 3/3; Cloudflare Pages preview passed. Post-merge main CI [47142815850](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47142815850) passed all six jobs; main CodeQL [47142811727](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47142811727) passed 3/3; wheel build/attestation [47143784091](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47143784091) and the Cloudflare Pages check passed.
- PR #180 merged as `c1fbf18c90ef1edf1545a3b9e320945b98ae829b`, integrating Stage 94's persisted owner-goal bootstrap, task-filtered no-provider queue handoff, exact-run local implementer and independent reviewer. Exact PR-head CI [47146727249](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47146727249) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs; CodeQL [47146710201](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47146710201) passed all three analyzers; Cloudflare Pages PR preview passed. Post-merge main CI [47148616558](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47148616558) and CodeQL [47148614716](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47148614716) were pending at checkpoint creation; the main-commit Cloudflare Pages check succeeded.
- Exact PR #167 head `19e869f573256e8849ff75a3314f544cdac8a094` passed six-platform CI run [47080122115](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47080122115): Ubuntu/macOS/Windows × Python 3.11/3.12, **1,333 passed and 1 skipped on each job** (two warnings). CodeQL run [47080110919](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47080110919) passed Actions, Python and JavaScript/TypeScript. Finance Ops, Bank Ledger, CSV Quality and CSV Schema Guard packaging/smoke checks passed in runs [47080122092](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47080122092), [47080122324](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47080122324), [47080121966](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47080121966) and [47080122056](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47080122056).
- Post-merge main CI [47081390208](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47081390208), CodeQL [47081388549](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47081388549), and signed build attestation [47082231129](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47082231129) all succeeded on the merge commit.
- The old 15-PR stacked queue (#130, #131, #137–#147, #149–#150) is closed with individual supersession/deferment comments. Branches and commit history are preserved; #131's lexical index remains deferred as optional work. Do not reopen/merge these stacks wholesale.
- Main remains unprotected (`protected: false`) and no repository rulesets are configured. The connected GitHub administration surface has no branch-protection mutation action.

## 3. Current active change

**PR #168 — draft, open, targeting main:**  
https://github.com/ldc902/ai-business-ecosystem/pull/168

- Branch: `fix/production-api-startup-auth-2026-12-03`.
- Implementation commit at PR creation: `d86a34fa05ba9e20dfe6b103c5cceec9e18af59b`; read the live PR for the current head because the checkpoint update itself is part of this branch.
- Fixes a verified contract mismatch: a production API with `DEMO_MODE=true` could start without `APP_API_KEY`, even though deployment docs said production startup fails closed. The existing live-provider readiness helper returned early in demo mode, and the API lifespan did not have a separate production-authentication check.
- Adds `validate_production_authentication()` to the FastAPI lifespan. Production HTTP API startup requires an application key of at least 32 non-whitespace characters even in demo mode; local development and standalone worker readiness remain compatible without an HTTP key. Docker defaults `APP_ENV=production`.
- Adds unit and FastAPI-lifespan regression tests and corrects README/deployment wording. No provider flags, credentials, spending, hosting resources or external actions are changed.
- Earlier PR #168 CI run [47084901536](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47084901536) found two existing test fixtures with short production placeholder keys (`tests/test_console.py` and `tests/test_embedded_worker_lifespan.py`): 1,340 passed, 1 skipped, 2 failed on both Ubuntu versions. The new startup guard rejected the fixtures as intended; the fixtures and demo readiness metadata are corrected in the latest branch revision. The new exact-head CI must be rechecked before merge.

## 4. Repository backlog and unresolved issues

No other pull requests were open at the last live queue check. The former stacked draft branches were preserved, not deleted.

Open issues reviewed on 3 December:
- **#103 — critical live-provider release blocker:** provider-neutral spend enforcement for the legacy multi-provider council is not integrated. Keep live council mode locked and `DEMO_MODE=true`.
- **#109 — billing recovery gap:** durable idempotent usage receipts are needed to reconcile a provider response after a process crash without another dispatch. Retain uncertain holds; never retry a paid call to recover usage.
- **#102 — GitHub Actions runner allocation incident:** historical November quota/billing block; current December CI runs now receive runners and pass. The actual account billing/payment settings have not been changed or re-verified; do not assume future compute is unlimited.
- **#104 — Windows scheduled-runner path issue:** deferred; current CSV Schema Guard customer kit is manual CLI use and does not include the old Task Scheduler wrapper.
- **#106 — Higgsfield API integration:** deferred until the provider-neutral spend guard and media rights/cost controls exist. No generation or API top-up was made.
- **#2 — seller-demand validation:** still open; no interview, sanitized export validation, funded pilot, sale or revenue is claimed.

## 5. Operational and provider reality

- Railway production was rechecked after PR #167: **zero services, zero volumes, zero buckets, zero deployments**, and no staged changes. No hosted API or always-on worker is deployed.
- The one-command `ai-ecosystem-local-run` provides a bounded, operator-started local cycle: model preflight, source-bound task bootstrap, temporary loopback API, one Ollama inference, independent reviewer handoff and shutdown. It does not run continuously, execute generated code, write tracked source, dispatch cloud providers, publish or move money.
- No actual Ollama inference on the owner's computer has been recorded. The local runtime therefore remains implemented but operationally unverified.
- Legacy council inference remains demo-only. The separate agent-authenticated OpenAI execution path is integrated but default-off and tested with fakes; no real provider credential was retrieved, no paid provider request was sent and no API credit was spent.
- DeepSeek/Groq routing configuration is not proof of live execution. Anthropic/Gemini adapters are not implemented.
- SQLite is single-instance only. No replicas or separate API/worker services until every SQLite-backed state/queue dependency has a reviewed shared-database and concurrency design.
- No customer order, buyer contact, public listing, sale, payout or recurring autonomous revenue is verified. The Cloudflare GitHub App is configured to deploy when PRs are merged. PR #167's merge to main received a successful Cloudflare Pages check for project `seller-screening-research` (check run `144166056226`, main SHA `929fb9f`), with a commit-specific `pages.dev` URL. The canonical custom domain/production branch configuration is not verified. Treat merges to main as public Pages deployment events until the Cloudflare project is reconfigured or the owner separately approves publication.

## 6. Security, authority and merge policy

- The repository is public. Source, history, branches, PRs, logs and workflow artifacts are readable by repository readers. Never commit credentials, customer files or private execution evidence.
- The owner has granted standing authorization to merge eligible in-scope repository PRs once dependencies, review, current-head checks and mergeability pass. Do not ask again for each routine repository merge.
- Standing merge authorization does not permit paid provider execution, OS keyring/credential retrieval, budget reservations, purchases, buyer contact, listings, KYC, payouts, manual production deployment, or automatic Cloudflare Pages publication caused by a merge.
- PR #167 was left as a branch by the assistant earlier without a PR and without completing exact-head validation. That was a process failure. It was subsequently submitted as PR #167 and merged by the repository owner on 3 December 2026 at 09:58:34 UTC. Do not describe it as still unmerged.
- The current branch/main protection remains disabled; the connected app cannot change it. Recommend enabling main protection and required checks in repository settings, but do not claim it has been done.
- Keep `DEMO_MODE=true`, `EMBEDDED_WORKER_ENABLED=false` by default for local development, `OPENAI_AGENT_DISPATCH_ENABLED=false`, and live billing/data-sharing attestations false until prerequisites and action-specific approvals are satisfied.

## 7. Next actions — exact order

1. Finish PR #168's latest exact-head six-platform CI and CodeQL/relevant package/security checks. Review the final diff, especially production startup/authentication and Docker default behavior.
2. If checks are green, mark PR #168 ready for review. Keep it unmerged until the owner separately approves the Cloudflare Pages publication caused by a merge, or an authorized administrator decouples/disables the main-branch production deploy. The owner's standing authorization covers routine code-only merges, not this known publishing side effect.
3. Verify the exact post-merge main SHA, CI, CodeQL and signed build evidence; update this checkpoint with the resulting merge SHA.
4. Perform the actual one-task Ollama cycle on the operator's machine and record exact source SHA, run ID, artifact digest and blocked reviewer outcome. Until then, local operation remains unverified.
5. Only after a genuine local cycle, complete hosting readiness: secure secret injection, persistence, backup/restore test, TLS, monitoring, volume ownership, public domain and one-replica SQLite constraints. Do not provision billable resources or manually publish without the required action-specific approval.
6. Keep #103 and #109 as the next live-provider safety work, in dependency order. Do not switch on paid provider execution to make the ecosystem appear operational.

## 8. Continuity rules

> **Historical record note:** Addenda 9–13 below preserve earlier snapshots and merge-process evidence. Their embedded SHAs, PR states and next actions are historical. The current baseline and active work are defined by Sections 2–7 above and the latest addendum at the bottom.

- Re-read this checkpoint and live PR/ref/workflow state before each session's first write.
- The live branch refs and checks supersede any embedded SHA in conversation history or old addenda.
- Distinguish implementation success, CI success, security analysis, artifact build, branch-preview deployment, production deployment, owner approval, operational execution and revenue evidence.
- Never claim validation for a commit other than the exact tested SHA.
- Keep one active next action. A reviewable branch must be surfaced as a focused draft PR, not left orphaned.
- Close superseded PRs with a clear reason comment and preserve their branches/history.
- Record meaningful work, failures, cancellations, merge decisions and the next action in this checkpoint.

## 9. Latest authoritative addendum — 3 December 2026

This addendum supersedes the earlier Stage 89/90 status statements in Sections 3, 4 and 7.

**Current main:** `6913af21e4dba88f5088c11609cf390de5a3ac29`.

### Completed since the previous checkpoint

- **Stage 89 / PR #162** merged as `1a3eebfa08cbec8ee072ceb298086efb70345b30`. Exact-head CI passed 1,173 tests on Python 3.11 and 1,173 on Python 3.12; all three CodeQL analyses passed. The OpenAI execution gate remains default-off.
- **Stage 90 / PR #163** merged as `d5b98d5624a7f9a422ac6a87f46ab27958771380`. Fresh PR merge-commit CI passed 1,177 tests on Python 3.11 and 1,177 on Python 3.12; all three CodeQL analyses passed. Post-merge main CI passed 1,177 tests per version; CodeQL, wheel build, wheel attestation, and Cloudflare deployment checks succeeded.
- **PR #158** recovered and merged the standard-library short-form unit-economics calculator as `c1dc663b9e5b015cadc830382784d3bc7b750f87`. Exact PR-head CI passed 921 tests per Python version; CodeQL passed all three analyses.
- **PR #156** recovered and merged bounded-memory CSV Quality and staged output publication as `6913af21e4dba88f5088c11609cf390de5a3ac29`. Exact PR-head CI passed 904 tests per Python version; the dedicated distribution build-and-smoke workflow and all three CodeQL analyses passed.
- Post-merge at `6913af...`: full CI passed **1,206 tests on Python 3.11 and 1,206 on Python 3.12**; CodeQL passed Actions, Python, and JavaScript/TypeScript; the standalone CSV Quality smoke workflow passed; Cloudflare reported "Deployed successfully." The exact-main signed-build run `47052081164` built wheel `ai_business_ecosystem-0.3.4-py3-none-any.whl`, generated SLSA provenance, verified the attestation, and uploaded the signed artifact bundle.
- PR #161 / Stage 88 remains merged at `7fbbb7074c940b7a8bac75709238cb0fa92ecca6`. PR #127 remains the canonical provider-dispatch, adapter, pricing, and billing stack.

### Current gates and remaining work

- Keep `OPENAI_AGENT_DISPATCH_ENABLED=false` and both live billing/data-sharing attestations false. No real OS keyring was accessed, provider request was sent, VND reservation created, or API credit spent for these integrations.
- Stage 90 worker code has only been tested with fake provider execution; it has not been validated as an actual local/always-on worker. Do not claim autonomous production operation.
- Successful Cloudflare checks do not establish a known production hostname or public production environment.
- Main branch protection remains disabled (`protected: false`); the connected GitHub administration surface has not exposed permission to change it.
- PR #157 is the documentation/audit refresh and must complete its refreshed exact-head checks. PR #153 is the next creative-pack recovery candidate, but its old feature head is not yet mergeable against current main; reconcile without force-push and rerun its six-platform matrix. The #137–#152 and #130–#131 branches remain staged/overlapping; continue dependency-first function-level consolidation.
- Preserve the distinction between code, CI, signed artifacts, branch-preview/deployment checks, production availability, and real customer/revenue operations.




## 10. Operational recovery checkpoint — 3 December 2026

This addendum supersedes earlier status and next-action statements in this file where they conflict.

### Verified integration baseline

- Live main is 04cca9e1a167a18d81080d21df6ec5b347a7f7a2, commit dated 2026-12-03T07:40:51Z.
- Stages 88, 89 and 90 are merged. The canonical Stage 62–66 provider-dispatch/billing stack and Stage 88–90 owner reservation/agent handoff code are present. The OpenAI agent-dispatch feature remains off; demo mode and live provider/data-sharing attestations remain fail-closed.
- Exact-main CI run [47059931158](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47059931158) and signed-build workflow run [47060647016](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47060647016) report success for this main SHA.
- The live AI Business Ecosystem Railway production environment has zero services, zero volumes, zero buckets and zero deployments. No hosted runtime is deployed.
- Main reports protected: false; do not claim branch protection is active.
- There are 15 open draft PRs in the old stacked #130–#150 dependency chain. They are not a single ready-to-merge backlog. Several earlier items have already been selectively integrated through newer recovery PRs; compare exact current heads before any further consolidation.

### Continuity reconciliation

- The live main docs and branch refs contain Stage documents through Stage 90, but no Stage 91 document, Stage 91-named branch, or Stage 91 pull request was found in the accessible repository records.
- Do not infer or relabel a stage from the PR number. The owner's requested outcome is clear: make the ecosystem operational. The next bounded acceptance target is a real, operator-started local cycle using Ollama; this is not asserted to be Stage 91.

### Recovered one-command local runner candidate

- Candidate branch: feat/bounded-local-ecosystem-runner-2026-12-03, based directly on the verified main SHA above, with no main-behind commits at the last compare.
- The candidate adds ai-ecosystem-local-run: it preflights one exact installed Ollama model, bootstraps one source-bound task, starts a temporary API bound to 127.0.0.1, runs one real local inference, submits its artifact to the independent evidence reviewer, and shuts down the temporary API.
- It does not run continuously, execute generated code, write tracked source, dispatch cloud providers, create a production service, publish, contact buyers, or move money. The default reviewer outcome remains blocked; owner adjudication is separate.
- Security hardening at commit 6c60db60130ebede9f985355aa95b96a55925b9e restricts child-process environment inheritance to an OS-variable allowlist and forces demo mode. Regression coverage at a643f479b794502c2a49d87b85e3e42cb30c1ba1 asserts unrelated API, GitHub, Railway and AWS secrets are not inherited. Follow-up security commit f099673c999732c4decf2606ae6960f3fe94baf4 disables python-dotenv autoload in temporary child processes so a repository .env file cannot repopulate their environment; test commit 9614d4646782f3967bc48c9bb959836371c2c6a0 asserts this fail-closed setting.
- The local operating guide documents the one-command path. The last exact-head Actions run before the documentation/checkpoint updates passed at aa33b968ff759f9effcf586fb60785fb42f5203a; fresh CI for the subsequent hardening and documentation commits is required before review/PR.
- No actual Ollama server/model on the owner's machine has been observed. Therefore, the one-command cycle is implemented but not yet demonstrated on the owner's hardware.

### Operational status and gates

- Not operational as a hosted service. Railway has no deployed services or persistent volume.
- Not yet proven as a local cycle. The owner's installed Ollama model and machine-specific execution remain unverified.
- No live paid provider path. OpenAI agent dispatch is disabled; no provider credential was retrieved, no provider request was sent and no API credit was spent.
- Do not provision Railway resources, create a public domain, enable provider dispatch, retrieve OS keyring credentials, make paid requests, or change production settings without the required action-specific approval and cost/security review.

### One next action

Wait for exact-head CI on the hardened/documented local-runner branch. If all six platform/Python jobs pass and a focused security review finds no blocker, create one draft PR for owner review. Do not merge or deploy it as part of this recovery step.




## 11. Repository-wide review and correction checkpoint — 3 December 2026

This addendum supersedes the stale main SHA, product/PR next actions and recovery status in earlier sections.

### Verified baseline

- Main SHA: `04cca9e1a167a18d81080d21df6ec5b347a7f7a2`; repository is public.
- Stages 11A and 88–90 are merged. PRs #153, #154, #156, #158 and #160–#166 are integrated; PR #127 remains the canonical provider-dispatch/pricing/billing foundation.
- Main branch protection is disabled; the repository has no rulesets.
- Railway AI Business Ecosystem project has zero deployed services and no persistent volume.
- Legacy provider council remains demo-only; OpenAI agent dispatch disabled; DeepSeek/Groq config presence is not proof of live execution; Anthropic/Gemini adapters absent.
- No real Ollama local run or unattended runtime has been evidenced.

### Current active correction branch

- Branch: `feat/bounded-local-ecosystem-runner-2026-12-03`, based on main `04cca9e1a167a18d81080d21df6ec5b347a7f7a2`.
- It carries the one-command bounded local runtime and security hardening plus this repository correction pass.
- Corrections now added: package/API version alignment (0.3.4), regression test for package/API metadata equality, CI concurrency and job timeout, tracked `.env.example` comment correction, public repository/artifact disclosure in README, Docker build-context allowlist, and revised governance/deployment/checkpoint wording.
- The latest CI result before these additional review changes was 5 jobs passed, 1 macOS 3.12 job cancelled, with no test assertion failure in completed jobs. Every commit added by this correction pass requires a fresh exact-head matrix.
- The branch remains unmerged and no PR exists yet. A draft PR must be opened once the corrected head's matrix is green or the single remaining runner cancellation has been retried and successful. Do not merge while a public deployment consequence is unresolved.

### Explicit reason merge was withheld

The branch was not merged because it had no PR, exact-head CI was incomplete on its latest commit, and the repository policy prohibits merging a change that may trigger public production deployment without action-specific owner approval. The first two are execution/process mistakes: the branch should have been submitted as a focused draft PR and the final cancelled job rerun, rather than being left as an unreviewed branch. This addendum records that mistake so it is not repeated.

### One next action

Finish the batched correction changes on this branch, run exact-head CI, then open one draft PR targeting `main` with a precise deployment-impact note. Do not merge or deploy until exact validation and the deployment approval boundary are satisfied.




## 12. Full-project audit and corrections — 3 December 2026

This is the latest authoritative checkpoint. It supersedes earlier branch, CI, current-main and next-action snapshots in previous addenda where they differ.

### Verified repository baseline

- `main` remains `04cca9e1a167a18d81080d21df6ec5b347a7f7a2`.
- The active correction branch at the start of this checkpoint is `feat/bounded-local-ecosystem-runner-2026-12-03`, head `2aa7d67a8c5e485091360de352100c17c65e6a9f`, 34 commits ahead and 0 behind `main`.
- The repository is public; `main.protected=false`; no repository rulesets were returned.
- Railway project `AI Business Ecosystem` has zero services. No hosted API or persistent worker is deployed.
- The old open draft PR chain #130–#150 still contains 15 PRs stacked on one another. Most source functionality in #130 and #137–#150 is already integrated into current `main` through the selective recovery and merged Stages 88–90. These should be closed as superseded only after exact file/history comparison and with branches preserved. #131's lexical evidence index is not in `main`; it is a deferred optional retrieval experiment, not a required runtime dependency.

### Corrections on the active branch

- Package metadata, Python package `__version__` and FastAPI OpenAPI `app.version` now consistently report 0.3.4; a new regression test checks all three against `pyproject.toml`.
- CI now uses a per-branch/PR concurrency group with `cancel-in-progress: true` and a 20-minute job timeout, preventing obsolete full matrices from queuing indefinitely.
- `.dockerignore` now default-denies the build context and allowlists only `pyproject.toml`, `README.md` and `src/`, matching the current Dockerfile COPY inputs.
- The tracked `.env.example` template comment is corrected; the actual untracked `.env` is the secret-bearing file.
- The public-repository and artifact-access disclosures are now aligned across README, deployment, charter, roadmap, product READMEs, historical distribution notes and static-site packaging. A follow-up audit corrected residual misleading `private workflow/artifact` labels and the historical Stage 03D visibility note. Workflow artifacts are public-accessible outputs, never private storage; private local temporary directories and buyer-controlled report folders are separate concepts.
- Provider documentation now distinguishes configured role routing from implemented live execution. The legacy council is demo-only; the agent-authenticated OpenAI path is default-off; DeepSeek/Groq routing config is not proof of live execution; Anthropic/Gemini adapters are not implemented.
- Stage 11A is correctly recorded as merged via PR #92; the worker is still not deployed.
- Project Charter, Autonomy Operating Charter, Roadmap, Consolidation Audit, Owner Directives Index and this checkpoint now state the latest operational priority and current deployment limitations.

### Current exact-head validation

- The most recent workflow triggered by the previous branch head was run `47077431405` for commit `2aa7d67a8c5e485091360de352100c17c65e6a9f`. At checkpoint authoring it was pending; no result is claimed until GitHub reports its completed job matrix.
- The previous head `3f30cf075fd2cfac8774c435357882a2553b5bdd` had five successful jobs and one cancelled macOS 3.12 job. Earlier complete CI at `f1158ba2bfca79a9932b11c7e35fd981b7d7abd3` passed 6/6 but predates later dependency and audit corrections. Neither is a substitute for exact-head validation of the final branch.
- A real Ollama execution on the owner's computer remains unverified. The local launcher code is an operator-started one-task cycle, not an always-on service.

### Why the branch was not merged

The earlier recovery work was left as a branch without a pull request. That was a process failure: it should have been submitted for review instead of being left orphaned. It also lacked a complete exact-head matrix on its latest commit, with one macOS job cancelled. In addition, the repository's deployment policy requires explicit approval for a merge that may trigger a public production deployment; the Cloudflare merge-trigger consequence has not been established by the current evidence. The correct path is one focused PR with current checks and a clear deployment-impact note—not a direct merge, and not a pile of speculative PRs.

### Current operational status

- Not a verified hosted service: Railway has no service or persistent volume.
- Not a verified local end-to-end cycle: no operator Ollama run was observed.
- No live paid provider call, customer contact, public listing, sale, payout or revenue has been evidenced.
- Keep demo mode on, embedded worker default-off in local configuration, OpenAI dispatch off, and live billing/data-sharing attestations false.

### One next action

Complete the exact-head six-platform CI for this correction branch. If all six jobs pass (or a runner-only cancellation is retried successfully), create exactly one draft PR to `main` with the full diff, test evidence and deployment-impact note. Close only the old PRs proven to be superseded, preserving their branches and history. Do not merge/deploy until validation and the deployment-approval boundary are satisfied.




## 13. Active review and PR-queue cleanup — 3 December 2026

This is the latest authoritative PR/continuity status and supersedes Addenda 11–12 on those subjects.

- The prior stacked draft PRs #130, #131, and #137–#147, #149 and #150 (15 PRs total) were reviewed individually and closed as superseded/deferred. Each has a reason comment; **all branches and commits were preserved**. #131's unique lexical evidence index is deferred as optional research rather than a required runtime dependency.
- The current correction branch is presented in **draft PR #167**: https://github.com/ldc902/ai-business-ecosystem/pull/167. It targets `main` directly. GitHub currently reports the PR mergeable, but draft status and running checks mean it is not ready to merge.
- At PR creation, exact-head CI was in progress. The active PR check run is [47078073305](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47078073305). Related CodeQL and product packaging workflows were also triggered by the PR and must be checked at their exact head.
- Cloudflare Pages reports a PR branch-preview check, not a verified production deployment. No canonical production hostname or merge-trigger behavior is established by that check.
- The old PR queue is no longer open; #167 is the one active review surface. No old implementation branches were deleted or force-pushed.

### Merge decision

The earlier branch was not merged because no PR had been created, exact-head validation was incomplete (the macOS 3.12 job had been cancelled), and the effect of merging on a public production deployment was not verified. Leaving the branch orphaned was an avoidable process failure. It has now been corrected by opening PR #167. The PR must remain draft until exact-head CI/CodeQL/product packaging checks are complete; do not merge if the merge may trigger public production deployment until the deployment consequence is explicitly cleared.

### One next action

Finish all required checks on PR #167's exact head, then review the final combined diff and the Cloudflare/Railway deployment impact. Keep the PR open and unmerged until those gates are satisfied.



## 14. Live state reconciliation after PR #167 merge — 3 December 2026

This is the latest authoritative addendum. It supersedes stale main/PR/CI/deployment statements in Addenda 9–13.

- Live `main`: `929fb9ffd7dc8883da5c200394d28475d48a59af`, the merge commit for PR #167.
- PR #167 merged at 2026-12-03T09:58:34Z. It was merged by the repository owner account, not by the assistant. The earlier assistant failure was leaving the recovery work on an unattached branch and over-applying deployment safeguards before creating a review PR. The owner later created/merged #167 after exact checks. That is the corrected history.
- Exact PR-head checks: CI run 47080122115 (6/6); CodeQL run 47080110919 (3/3); product distribution/smoke runs 47080122092, 47080122324, 47080121966 and 47080122056 (all successful).
- Exact post-merge main checks: CI 47081390208, CodeQL 47081388549, signed build attestation 47082231129 (all successful).
- PR queue: PR #168 is the single open draft PR; no other PR was open at the latest check. Re-read the live queue before further work.
- PR #168 is based directly on main and adds the production API authentication startup gate. Its initial implementation commit is d86a34fa05ba9e20dfe6b103c5cceec9e18af59b; the current head must be read from the live PR because subsequent checkpoint changes also update the branch.
- Railway production has no services, volumes, buckets or deployments, and no staged patch. There is no deployed service.
- No local Ollama run, live paid provider call, buyer contact, listing, sale, payout or recurring revenue has been evidenced.
- Main protection and repository rulesets remain disabled/absent.

### Exact next action

Finish and review PR #168's latest exact-head validation. If green and mergeable, merge using the owner's existing standing repository-merge authorization. Do not create hosting resources or manually deploy. After merge, record the new main SHA and checks, then complete the operator-side Ollama E2E evidence gate.


## 15. Cloudflare merge-trigger deployment gate and latest PR #168 checks — 3 December 2026

This addendum supersedes earlier statements that assumed main merges were code-only unless a manual deployment was performed.

- The Cloudflare Workers and Pages GitHub App metadata explicitly states that it automatically deploys code when a pull request is merged.
- PR #167's resulting main commit `929fb9ffd7dc8883da5c200394d28475d48a59af` has Cloudflare Pages check run [144166056226](https://github.com/ldc902/ai-business-ecosystem/commit/929fb9ffd7dc8883da5c200394d28475d48a59af/checks), status "Deployed successfully", for Pages project `seller-screening-research`. Its check output includes commit-specific URL `https://8214b646.seller-screening-research.pages.dev`. This confirms a main-commit Pages deployment/build occurred; the custom production domain and Pages production-branch configuration are not identified by the surfaced evidence.
- PR #168's own Cloudflare comment provides branch/commit preview URLs. That PR preview is distinct from the main-merge deployment. Do not call the preview production.
- Consequently, **merging PR #168 to main triggers a Cloudflare Pages publication/deployment action**. The owner's standing code-merge authorization does not authorize that publication. Do not merge until the owner gives action-specific approval for this main-merge deployment, or an authorized owner-side administrator decouples the Pages deployment from merge/push events. No available connected action can change the Cloudflare Git integration settings.
- Latest PR #168 source head: `74916e0d7569ae1ec535ed659c9d2788f5412452`. Latest CodeQL run [47086395322](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47086395322) passed all three analyses. Latest CI run [47086406542](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47086406542): Ubuntu 3.11/3.12, macOS 3.11 and Windows 3.11/3.12 have passed or are in progress as last checked; macOS 3.12 remains queued. Recheck the live run before marking ready.
- PR #168 remains draft/open, based directly on main, and unmerged. The code change enforces production HTTP API authentication while leaving standalone worker-only readiness independent of the HTTP API key.
- Exact next action: finish the sixth CI job, perform final diff/review, mark PR #168 ready, then stop at the Cloudflare publication approval gate. Keep paid provider, keyring, billing, Railway provisioning and manual deployment gates unchanged.



## 16. Full audit, exact-head validation and security-settings reconciliation — 3 December 2026

This is the latest authoritative checkpoint. It supersedes earlier next actions, branch/PR counts, check statuses and merge explanations wherever they conflict.

### Live repository and PR state

- Repository: `ldc902/ai-business-ecosystem`; public; default branch `main`.
- Verified `main` SHA remains `929fb9ffd7dc8883da5c200394d28475d48a59af` (PR #167 merge commit).
- The historical stacked PR queue (#130, #131, #137–#147, #149–#150) is closed with individual supersession/deferment comments. The branches and commits were preserved, not deleted. Do not reopen or merge those old stacks wholesale.
- The only open PR is #168: https://github.com/ldc902/ai-business-ecosystem/pull/168. It targets `main`, is mergeable, and contains one focused correction series. The live PR is the authority for its latest head/draft state; recheck before acting.
- Current reviewed PR head at the time of this checkpoint: `3713ee5e589cb73c4212ae68b29c25734778f2fc`.

### Completed audit corrections on PR #168

1. Production API startup now independently requires a strong `APP_API_KEY` even when `DEMO_MODE=true`. This closes the mismatch where production HTTP API could previously start unauthenticated because the shared live-provider readiness function returned early for demo mode.
2. The gate is scoped to the FastAPI HTTP process; standalone worker-only readiness is not unnecessarily coupled to an HTTP bearer key.
3. Docker defaults `APP_ENV=production`.
4. API-key validation rejects whitespace and all Unicode `Cc` control characters, including C1 controls `U+0080` and `U+009F`. Regression tests cover these cases.
5. Corrected misleading public/private artifact descriptions in the static-site packaging workflow, standalone CSV product READMEs, roadmap, historical distribution notes, Stage 03D visibility note, and consolidation audit. GitHub Actions artifacts in this public repository are not confidential storage.
6. Reconciled the project checkpoint so it no longer claims all historical public-artifact labels had already been corrected before the follow-up audit found residual labels.

### Exact-head validation evidence

All checks below refer to the same PR head `3713ee5e589cb73c4212ae68b29c25734778f2fc`:

- Six-platform CI run [47089375017](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47089375017): **6/6 jobs passed** (Ubuntu, macOS and Windows × Python 3.11 and 3.12). Each job reported **1,345 passed, 1 skipped, 2 warnings**.
- CodeQL run [47089361602](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47089361602): all three analyses passed (Actions, Python, JavaScript/TypeScript).
- CSV Quality distribution [47089375284](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47089375284): wheel build/install, smoke tests and application/standalone module parity passed.
- CSV Schema Guard distribution [47089375213](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47089375213): wheel and customer starter kit built; Ubuntu and Windows package validation/smoke tests passed.
- Cloudflare Pages check on the PR head passed for its branch preview. It is a preview, not proof of production availability.
- No provider credential was retrieved, no paid model request/API credit was used, and no Railway resource was created or deployed.

### Why #168 is not merged

There are two separate facts; do not conflate them.

- The earlier recovery work was left on a branch without a focused PR and with an incomplete latest-head validation. That was an avoidable assistant process failure. It caused continuity confusion and rework; it should have been opened as one reviewable PR earlier. PR #167 was subsequently merged by the owner. The former stacked PR queue was deliberately closed only after overlap/dependency review, with branches and history preserved.
- PR #168 now has a focused PR, a reviewed security fix, and complete exact-head checks. However, the Cloudflare Workers and Pages GitHub App automatically deploys when a PR is merged. PR #167's merge commit `929fb9f` has successful main-commit Cloudflare Pages deployment evidence for project `seller-screening-research`. Therefore merging #168 to `main` is also a public Pages deployment/publication action, not a code-only merge. The owner's standing authorization for routine repository merges does not cover that external publication. Keep #168 unmerged until the owner explicitly approves that merge-triggered Pages deployment, or an authorized administrator decouples the Pages integration from main merges.
- The initial reason #168 remained draft was exact-head CI/CodeQL completion. That dependency is now satisfied for the head above. After confirming no newer commit superseded it, mark it ready for review; do not use draft status as a substitute for the distinct deployment gate.

### Repository protection settings — still unresolved

- Read-only API and live Settings > Branches inspection under owner account `ldc902` confirmed `main` has no branch protection rules and the repository has no rulesets.
- A narrowly scoped ruleset, `Protect main - PR, CI and CodeQL`, was configured in the GitHub UI form for `main`: PR required (zero additional approvals), all six matrix checks and three CodeQL checks required, force-push and branch deletion blocked, no bypass actors, and no feature-branch restrictions.
- GitHub required a fresh owner-password confirmation when Create was pressed. No password was supplied to the assistant and the ruleset was **not saved**. Therefore `main` remains unprotected. The owner must confirm the operation directly in GitHub's password dialog or create the same ruleset in Settings > Branches. Do not claim protection is active before re-reading the saved ruleset.
- Repository visibility remains public. Branch rules protect writes to `main`; they do not make source code confidential or prevent reading/forking. Do not change visibility or Cloudflare integration as part of routine code review.

### Full project operational status and outstanding blockers

- Railway production was rechecked: zero services, zero volumes, zero buckets and zero deployments. No hosted API or always-on worker exists.
- The one-command local Ollama cycle is implemented, but no actual successful run on the owner's computer has been evidenced. Record source SHA, local run ID, artifact digest and reviewer outcome before calling the local system operational.
- Keep demo mode enabled, embedded worker disabled by default, OpenAI agent dispatch default-off, and live billing/data-sharing attestations false.
- Open issue #103 remains a critical live-provider blocker: provider-neutral spend limits and atomic pre-call reservations are not yet integrated into the legacy multi-provider council.
- Open issue #109 remains a crash-recovery accounting blocker: durable idempotent usage receipts are needed to settle after a provider response without dispatching again.
- Open issue #104 remains a Windows Task Scheduler/virtualenv executable-path gap; the current customer kit is manual CLI use.
- Open issue #106 (Higgsfield API) remains deferred until budget/quote, consent, billing and media-rights controls exist. No generation or API top-up is claimed.
- Open issue #102 records a historical November GitHub Actions billing/runner-allocation block. December exact-head CI has received hosted runners and passed; account payment settings were not changed or independently reverified.
- Open issue #2 remains seller-demand validation. The repository has no evidence of ten completed interviews, three consented and sanitized real-export validations, two paid-pilot commitments, customer sale or revenue.
- Root Dockerfile still needs non-root runtime and volume-ownership hardening before a hosted deployment. The Railway IaC is a proposal only; no secret values belong in source. Production deployment requires securely injecting `APP_API_KEY`, verifying persistent storage/backup restore/TLS/monitoring and keeping the single-replica SQLite constraint.

### Exact next actions

1. Re-read live PR #168 and confirm its head is still `3713ee5e589cb73c4212ae68b29c25734778f2fc`; if so, mark it ready for review. If the head changed, revalidate the new exact head.
2. Stop at the Cloudflare publication gate. Ask the owner for explicit approval before merging #168 if the merge will trigger Pages deployment. If the owner does not approve, keep the PR ready but unmerged.
3. Have the owner complete the GitHub password confirmation for the prepared `main` ruleset, then verify it is active via both Settings and the rulesets API.
4. Next product/runtime proof is the owner-machine one-task Ollama cycle. Keep live provider spending and Railway deployment disabled until their separate gates pass.




## 17. Shared API-key policy hardening — 3 December 2026

This addendum supersedes Addendum 16's stated PR head and validation state where they differ.

- Follow-up source review found that the production-startup key validator had been tightened, but the separate non-demo live-provider readiness validator still used its older ASCII-only control check.
- A shared `_is_strong_api_key` helper now enforces the same rule in both locations: at least 32 characters, no leading/trailing or embedded whitespace, and printable characters only. This also rejects invisible Unicode format controls such as zero-width space and bidirectional overrides, in addition to C1 controls.
- Regression tests now cover C1 values (`U+0080`, `U+009F`) and invisible format values (`U+200B`, `U+202E`) for production startup and live-mode readiness.
- Source/test branch head before this documentation addendum: `b2717ee1ebedb3fba10d1353d7d1697cdedf475c`. This is a new source change after the six-platform green baseline at `3713ee5`; **do not reuse that earlier result as exact-head validation**.
- Fresh runs launched for the then-current source head: CI [47092062526](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47092062526), CodeQL [47092054206](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47092054206), CSV Schema Guard [47092062713](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47092062713), and CSV Quality [47092062561](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47092062561). Their completion and any later runs must be checked against the live PR head.
- No merge/deployment decision changes: PR #168 remains the sole open PR and stays unmerged at the Cloudflare Pages publication gate. Main ruleset remains unsaved pending direct owner password confirmation.
- Next action: finish exact-head validation after this checkpoint update, update PR #168 with the true current run links, then mark ready for review only when all required checks on the latest head are successful.




## 18. Latest verified PR #168 head and GitHub Actions security audit — 3 December 2026

This is the latest authoritative checkpoint for PR state, exact-head validation and Actions settings. Re-read live GitHub before any merge/deploy operation.

### Live PR and main

- `main` remains `929fb9ffd7dc8883da5c200394d28475d48a59af`, merged from PR #167.
- PR #168 is the only open PR, titled `fix: enforce production API authentication at startup`, targeting `main`. It is now **ready for review (not draft)** and is mergeable.
- Latest code-bearing head before this checkpoint update: `c739847dc9eb1212e61e63e935516710c00f8ce6`.
- PR #168 changes 20 files. The final diff was reviewed; there are no submitted review comments or review threads. It contains the production FastAPI startup authentication gate, shared printable API-key validator, regression tests for C1 and invisible Unicode formatting characters, Docker production default, and corrections to misleading public workflow-artifact wording.

### Exact-head validation — commit c739847

All validation below refers to the same PR head `c739847dc9eb1212e61e63e935516710c00f8ce6`:

- Six-platform CI [47092170572](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47092170572): **6/6 jobs passed** (Ubuntu, macOS, Windows × Python 3.11 and 3.12). Every job reported **1,347 passed, 1 skipped, 2 warnings**.
- CodeQL [47092164586](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47092164586): **3/3** analyses passed (Actions, Python, JavaScript/TypeScript).
- CSV Schema Guard distribution [47092170534](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47092170534): build and Windows validation passed.
- CSV Quality Starter distribution [47092170302](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47092170302): wheel build/install, smoke test and module parity passed.
- Cloudflare Pages branch preview check passed; it is preview evidence only, not production-health proof.

### GitHub Actions settings audit

Live Settings > Actions was inspected under repository owner account `ldc902`. No settings were changed.

- Actions access policy: selected actions — allow owner-created actions and selected non-owner actions.
- GitHub-created actions allowed; Marketplace-verified creators not globally allowed; additional allowlist field empty.
- **Require actions to be pinned to a full-length commit SHA: enabled.**
- All eight workflow files were inspected; all `uses:` references use 40-character commit SHAs.
- Default `GITHUB_TOKEN` permissions: read-only contents/packages.
- Allow GitHub Actions to create and approve pull requests: disabled.
- Fork PR approval: first-time contributors require approval.
- Artifact/log retention: 30 days.

### Main branch protection remains unsaved

- The owner-account Settings > Branches page still showed no branch rulesets.
- The prepared ruleset named `Protect main - PR, CI and CodeQL` targets only `main`, requires PRs and nine status checks (six CI matrix jobs plus three CodeQL analyses), blocks force pushes and deletion, has no bypass actors, and does not restrict feature branches.
- GitHub presented a fresh owner-password confirmation when Create was pressed. The ruleset was not saved. No password was provided to the assistant. **Main remains unprotected** until the owner confirms directly in GitHub and the saved ruleset is independently verified.
- Actions SHA enforcement is already active; do not repeat or toggle it.

### Why PR #168 remains unmerged

- The PR is now ready and exact-head checks are green. Do not keep it in draft or rerun completed work merely because the chat changed.
- A merge of #168 to `main` triggers the connected Cloudflare Workers and Pages GitHub App. PR #167's main commit has already demonstrated a successful deployment to the `seller-screening-research` Pages project. Thus this merge is also a public Pages publication/deployment action.
- Routine repository-merge approval does not authorize this external public deployment. Keep #168 unmerged until the owner explicitly approves that merge-triggered Pages deployment or an authorized administrator decouples Pages deployment from merge/push events. Do not silently merge or change Cloudflare deployment settings.
- No Railway resources have been provisioned and no AI Business Ecosystem API/worker is hosted. No paid provider calls, account actions, customer outreach, sale or payout are evidenced.

### Next action

1. If no newer PR head supersedes `c739847`, keep PR #168 ready and validated; review the final body and checks.
2. Obtain the separate owner decision on the Cloudflare Pages publication consequence before merging. Do not ask again for routine code-only PR approval.
3. Owner completes GitHub's direct password confirmation to save the prepared main ruleset; then re-read Settings and the rulesets API.
4. Continue to the owner-machine one-task Ollama end-to-end proof. Do not claim the ecosystem is operational until a real local run, artifact digest and reviewer outcome are recorded.

## 19. Live-state continuity and provider-recovery checkpoint — 3 December 2026

This addendum supersedes earlier PR #168 head/check status and provider-recovery next-action snapshots wherever they differ. It records the live repository state immediately before this checkpoint-only commit. Re-read GitHub before any merge or deployment.

### Live branch and PR state

- `main` remains `929fb9ffd7dc8883da5c200394d28475d48a59af`.
- PR #168 remains open, ready for review, mergeable, and based directly on main. Its previously validated head was `ca83ec92c6466dcc162a82d612a1b0dc7b085793`; that commit only updated this checkpoint and did not alter application code/tests.
- Exact PR-event validation for PR #168 head `ca83ec9` completed: CI [47094930283](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47094930283) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs, each reporting 1,347 passed, 1 skipped, 2 warnings. CodeQL [47094920200](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47094920200) passed 3/3 analyses. CSV Quality [47094930337](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47094930337), CSV Schema Guard [47094930381](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47094930381), and the Cloudflare branch-preview check also succeeded.
- A separate push-event CI run for `ca83ec9` was cancelled by push/PR concurrency; this is not a test failure. The required pull-request CI run passed 6/6.
- PR #169 is now the second open PR: https://github.com/ldc902/ai-business-ecosystem/pull/169. It is ready for review, mergeable, and based directly on `main`, with one commit `ceaf190a1aa20004d0bd22388c8efaa497cbcfec`. Its diff is exactly one test file, `tests/test_provider_dispatch_executor.py`, +130 lines and no deletions.

### PR #169: crash/replay regression coverage

- Added `test_provider_usage_receipt_can_be_reconciled_after_process_restart`: persist an immutable fake response receipt, reconstruct the SQLite-backed dispatch/pricing/approval ledgers, and settle the existing reservation from its frozen pricing snapshot without another provider invocation.
- Added `test_provider_settlement_recovers_after_budget_commit_acknowledgement_is_lost`: simulate the VND budget commit succeeding while its acknowledgement is lost before dispatch settlement, then reconstruct all ledgers and replay local settlement idempotently.
- Exact-head CI [47096368508](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47096368508) passed **6/6** platform/Python jobs. Each reported **1,335 passed, 1 skipped, 2 warnings**.
- CodeQL [47096362227](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47096362227) passed **3/3** analyses. Cloudflare Pages PR branch preview succeeded; it is not production deployment proof.
- Tests use temporary SQLite and fake credential/provider fixtures only. No provider API call, key retrieval from the owner's OS keyring, API credit, paid usage or production configuration was involved.
- PR #169 does not close issue #109. It adds the missing direct restart and settlement-acknowledgement-loss regression evidence, but controlled operator reconciliation, malformed/mismatched/unavailable receipt handling and broader provider acceptance still require implementation and review.

### Provider-control architecture reconciliation

- Issue #103's original description was stale. On current main, `src/ai_company/providers.py` implements a deliberately demo-only legacy `LLMGateway`. With `DEMO_MODE=false`, it rejects before SDK/client construction or network access. `BusinessOrchestrator` and `CouncilReviewTaskHandler` still use that simulated gateway; they are not live multi-provider dispatch paths.
- The modern gated execution path is separate and already contains `ProviderDispatchCoordinator`, `ProviderDispatchPolicyLedger`, `ProviderModelPricingLedger`, `ReservedProviderCredentialBroker`, `ProviderDispatchExecutionService` and `OpenAIResponsesAdapter`. It binds source/task/agent identity, one-shot owner approval, a VND reservation, immutable model pricing, one-time credential handoff, one attempt and durable normalized response usage.
- Only the OpenAI Responses adapter is currently integrated with that execution service. Pricing catalog entries for other providers are not evidence of completed provider-specific adapters. Do not restore direct secret/SDK access in the legacy gateway or create a second unrelated spend ledger.
- Issue #103 was updated with this source audit and the dependency-first direction: implement a provider-neutral adapter/usage-normalization contract over the existing reservation/pricing/receipt control plane, then add each vendor adapter and verify external provider hard limits and invoice reconciliation. Live multi-provider operation remains blocked.

### Merge/deployment and security gates remain unchanged

- Merging PR #168 or PR #169 to `main` triggers the connected Cloudflare Workers and Pages integration. PR #167's main commit already demonstrated a successful Pages deployment for `seller-screening-research`. Neither PR may be merged until the owner explicitly approves this merge-triggered public publication or an authorized administrator decouples Pages deployment from main merges.
- Main branch ruleset remains unsaved; it is not protected. The owner must perform GitHub's direct password confirmation and verify the saved ruleset. Never place the password in chat.
- Railway production still has zero services, volumes, buckets and deployments. No hosted AI API or persistent worker is operational.
- Keep demo mode enabled, embedded worker disabled by default, OpenAI agent dispatch disabled, live billing/data-sharing attestations false, and provider spending off. No production secrets were configured and no local Ollama execution on the owner's computer has been evidenced.
- The one-command local Ollama cycle still needs an owner-machine run with source SHA, run ID, artifact digest and reviewer outcome. Customer-demand validation and product/revenue evidence remain absent.

### Next actions

1. Recheck the new PR #168 head produced by this documentation-only checkpoint commit and complete its exact-head CI/CodeQL validation. No application code changed in this checkpoint.
2. Review PR #169 as a focused test-only change; do not merge it while the Cloudflare publication gate remains uncleared.
3. Continue issue #109 with controlled reconciliation and fail-closed identity/malformed receipt cases; continue issue #103 by integrating adapters into the existing shared control plane, not through a parallel ledger.
4. Keep runtime/paid-provider deployment disabled until owner-machine Ollama evidence, provider billing caps, durable storage/backup, production secret injection and security review are complete.

## 20. Consolidated recovery work and next-session source of truth — 3 December 2026

This addendum supersedes Addendum 19 and earlier embedded PR #168/#169 state wherever they differ. It captures the live repository immediately before this checkpoint-only commit. Always re-read the branch refs and checks before changing anything.

### Main and open pull requests

- Default branch `main` remains `929fb9ffd7dc8883da5c200394d28475d48a59af`. No merge occurred in this session.
- Only two PRs remain open:
  - **PR #168** — [fix: enforce production API authentication at startup](https://github.com/ldc902/ai-business-ecosystem/pull/168), ready for review, mergeable, current pre-checkpoint head `66956c7c44ca70afbfbf029482125d22366c825f`.
  - **PR #170** — [feat: add owner-controlled provider usage reconciliation](https://github.com/ldc902/ai-business-ecosystem/pull/170), ready for review, mergeable, head `01900fa68144cc4a5769678d0b9885d3fe238061`.
- **PR #169 is closed as superseded, not merged.** Its direct ledger restart and lost-acknowledgement recovery tests were incorporated into PR #170. Its branch `test/provider-usage-receipt-recovery-2026-12-03` and commit `ceaf190a1aa20004d0bd22388c8efaa497cbcfec` remain preserved; no branch or commit history was deleted or rewritten.

### PR #168: production API startup authentication and audit corrections

- Current pre-checkpoint head `66956c7c44ca70afbfbf029482125d22366c825f` contains Addendum 19 and has complete exact-head validation:
  - Pull-request CI [47097542594](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47097542594): **6/6 passed**, every platform reported **1,347 passed, 1 skipped, 2 warnings**.
  - CodeQL [47097533871](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47097533871): **3/3 analyses passed**.
  - CSV Schema Guard [47097542663](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47097542663), CSV Quality Starter [47097542556](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47097542556), Windows distribution validation and Cloudflare branch preview all passed.
- The current PR code requires a strong API key for production FastAPI startup, shares validation with non-demo readiness, rejects invisible/control characters, sets Docker's default app environment to production, and corrects public-artifact/distribution documentation.
- This checkpoint commit will advance PR #168 to a new documentation-only head and restart exact-head workflows. Do not use the preceding `66956c7` results as validation of the new tip.

### PR #170: owner-controlled usage reconciliation, including crash/replay tests

- PR #170 consolidates the former PR #169 direct ledger tests with the missing owner-only reconciliation route. Exactly two files are changed: `src/ai_company/api.py` (+100 lines) and `tests/test_provider_dispatch_executor.py` (+311 lines).
- Adds `POST /v1/owner/provider-dispatch/reservations/{reservation_id}/reconcile`, protected by owner-admin authentication and requiring explicit `confirm_recorded_usage_settlement: true`. It accepts only a persisted immutable provider response receipt and complete normalized usage; it reuses the frozen owner-confirmed price snapshot and existing idempotent VND settlement.
- The endpoint does not call a provider, retrieve a credential, retry execution, create a new provider attempt or release an uncertain budget hold. Responses are no-cache and expose a bounded settlement receipt.
- Tests cover direct SQLite-backed process restart and lost budget-commit acknowledgement; API owner authentication; explicit confirmation; missing receipt fail-closed behavior; reserved/uncertain reconciliation; idempotent replay; budget/audit state; unknown reservation and extra-field rejection.
- Exact-head validation on `01900fa68144cc4a5769678d0b9885d3fe238061`:
  - CI [47099809500](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47099809500): **6/6 passed** (Ubuntu/macOS/Windows × Python 3.11/3.12); every job reported **1,339 passed, 1 skipped, 2 warnings**.
  - CodeQL [47099798989](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47099798989): **3/3 analyses passed**.
  - Cloudflare Pages PR branch preview succeeded; this is not production deployment evidence.
- PR #170 remains unmerged and does not close issue #109; edge cases around malformed/mismatched provider receipts, provider invoice reconciliation and wider adapter integration remain future work.

### Issue #103: current architecture, not stale assumptions

- The legacy `LLMGateway` remains intentionally demo-only. The council/orchestrator paths using it are not live multi-provider dispatch paths.
- The gated one-shot path is separate and uses the existing dispatch policy, owner approval, VND reservation, immutable pricing, credential broker, one-attempt permit and response-receipt ledger.
- Only the OpenAI Responses adapter is wired into that execution service. Provider names in a price catalog are not proof of working adapters. Keep the legacy gateway demo-only; add vendor adapters over the existing shared control plane, not a second independent spend ledger.
- Issue #103 has been updated with this architecture correction and the dependency-first adapter integration direction. Paid multi-provider council dispatch remains disabled.

### Security, deployment and operational boundaries

- The repository remains public. Commit pinning is enabled for GitHub Actions, all eight current workflows use full-length SHA references, and default GITHUB_TOKEN permissions are read-only.
- **Main remains unprotected.** The prepared ruleset was not saved because GitHub requested fresh owner-password confirmation. The owner must confirm directly in GitHub; never transmit the password through chat.
- Merging a PR to main triggers the connected Cloudflare Workers and Pages integration. A prior main commit already had a successful deployment check for the `seller-screening-research` Pages project. A PR preview is not production deployment evidence.
- Do not merge #168 or #170 until the owner explicitly approves this merge-triggered public Pages publication or an authorized administrator decouples the deployment integration.
- If publication is authorized, merge/review order is **#168 first**. Then bring PR #170 up to date with the resulting main without force-pushing, inspect/resolve any API/test conflicts, rerun exact-head CI and CodeQL, and only then consider #170.
- Railway still has zero services, volumes, buckets and deployments. No hosted AI API/persistent worker is operational. No owner-machine Ollama end-to-end run has been evidenced. Keep demo mode enabled, embedded worker default-off, paid provider dispatch disabled and live billing/data-sharing attestations false.
- No live provider request, keyring credential retrieval, API-credit spend, customer outreach, public listing, sale, payout or revenue was performed or evidenced.

### Next actions in dependency order

1. Recheck the new PR #168 checkpoint-only head and finish its exact-head CI, CodeQL and package checks. Keep it ready but unmerged while the Cloudflare publication gate is unresolved.
2. Keep PR #170 ready and exact-head green; do not close #109 until controlled receipt exception handling, provider-side invoice reconciliation and broader provider acceptance are addressed.
3. Resolve the Cloudflare merge-triggered publication decision and save/verify the main branch ruleset directly in GitHub.
4. After publication authority is clear, integrate #168 first; then synchronize #170 with new main, re-review and rerun checks before merge.
5. Continue issue #103 by implementing provider-specific adapters and normalized usage handling on the existing shared budget/receipt path. Keep live dispatch gated until provider hard billing caps, data-sharing review and keyring credentials are owner-confirmed.
6. Run the bounded local Ollama one-task cycle on the owner's machine and record source SHA, run ID, artifact digest and reviewer outcome. Do not describe the ecosystem as operational before this proof and hosted persistence/security/backup requirements are satisfied.

## 21. Integration progress and persistent-runtime hardening — 3 December 2026

This addendum supersedes older embedded PR and deployment state in prior addenda wherever they differ. Re-read live GitHub and Railway state before each deployment or write.

### Merged changes and verified integrations

- **PR #168** merged as `525c8817e096a6289e4ba60c624e0779e900599b`. It enforces a strong `APP_API_KEY` on every production FastAPI startup, independent of demo mode, adds Unicode/control-character regression checks, sets the Docker application environment default to production and corrects public-artifact documentation.
  - Exact post-merge main CI [47103187096](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47103187096): 6/6 passed; each job reported 1,347 passed, 1 skipped, 2 warnings.
  - CodeQL [47103183148](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47103183148): 3/3 analyses passed. CSV Quality, CSV Schema Guard and Cloudflare main deployment checks passed.
- **PR #170** merged as `0b00b28aff4e7c4a8dbdf334b7d21d88aea1e4cb`. It adds the owner-admin protected usage-reconciliation API for already-persisted provider receipts, and direct crash/restart/lost-acknowledgement tests. The endpoint only settles local VND bookkeeping using the original immutable receipt/pricing snapshot; it does not dispatch or retry a provider.
  - Exact post-merge main CI [47103916509](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47103916509): 6/6 passed.
  - CodeQL [47103913583](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47103913583): 3/3 analyses passed. Cloudflare main deployment succeeded.
- **PR #171** merged as `3b997ff8b11ecd10e121eab3a5c6909f18b5f248`. It adds a subprocess-level integration test for the bounded local runtime: source-pinned temporary Git checkout → temporary FastAPI process → actual agent subprocess/HTTP adapter → artifact manifest → independent reviewer → API shutdown. The Ollama-compatible server is a deterministic loopback fake, not a real language model.
  - Exact PR-head CI [47105854341](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47105854341): 6/6 passed; each job reported 1,354 passed, 1 skipped, 2 warnings.
  - CodeQL [47105840678](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47105840678): 3/3 analyses passed.
  - The Cloudflare main deployment check for merge commit `3b997ff` succeeded. Post-merge main CI [47107548899](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47107548899) and [47107413597](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47107413597), plus CodeQL [47107412108](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47107412108), were still running at checkpoint creation. Do not report post-merge checks complete until rechecked.
- **PR #169** remains closed as superseded, not merged; its branch and original test commit are preserved.
- Main at this checkpoint: `3b997ff8b11ecd10e121eab3a5c6909f18b5f248`.

### Railway project: live inventory and provisioning gate

- The connected Railway account/project was checked directly. Project `AI Business Ecosystem` ID `e0ef2d48-ed08-42db-96c6-4ea4233d17fb`; production environment ID `de061f35-5f61-4687-955e-3a23fb001f6a`.
- The production environment currently has **zero services, zero volumes, zero buckets and no staged changes**. No Railway resource has been created or deployed.
- Existing source IaC proposes one API/embedded-worker service, one Singapore replica and one 500 MB volume mounted at `/app/data`. This remains unapplied source intent, not live infrastructure.
- Railway volumes are mounted as root-owned. Simply adding Docker `USER 10001` would make SQLite unwritable. A narrowly scoped entrypoint is being prepared: start root only for volume initialization, validate the exact fixed database path, change ownership only for `/app/data` and the SQLite database plus known journal/WAL/SHM sidecars, clear supplementary groups, drop to UID/GID 10001, verify the identity, then `exec` Uvicorn. It never recursively changes unrelated volume files.
- A new `Container Runtime` workflow builds the production image and smoke-tests production API authentication, readiness, actual PID 1 identity, SQLite integrity and persistence when a replacement container reuses the same mount.
- These are source/CI changes only. **Do not apply the Railway plan or create billable resources until the owner has explicitly bounded the acceptable Railway spend and approved the exact provisioning plan.** The prior approval covered PR merge-triggered Cloudflare Pages publication; it did not specify a Railway subscription or recurring cloud spend.
- Keep `DEMO_MODE=true`, `LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED=false`, `LIVE_DATA_SHARING_REVIEW_CONFIRMED=false`, provider credentials absent, and paid dispatch disabled. Set `APP_API_KEY` only through Railway secret storage after provisioning approval. Configure and test volume backups before relying on durable production state.

### New deployment-hardening branch under validation

- Branch: `feat/railway-volume-nonroot-runtime-2026-12-03-synced`, created directly from the new main revision after PR #171. It consolidates the prior working branch without force-pushing or rewriting any original history.
- Expected focused changes:
  - Root startup bootstrap and non-root UID/GID 10001 API runtime in Docker.
  - Railway `RAILWAY_RUN_UID=0` for the volume-initialization step.
  - Unit tests proving path confinement, no recursive chown, preservation of unrelated volume files, symlink/non-file rejection and privilege-drop ordering.
  - Docker build/smoke-test workflow with explicit demo mode and an ephemeral synthetic API key.
  - Stage 91 documentation and updated deployment instructions.
- No Railway resources are provisioned by this branch. Its exact-head six-platform CI, Ruff and Docker smoke workflow must pass before creating/merging a PR.

### Remaining operational acceptance gates

1. Complete and review the Railway non-root/persistent-volume branch; merge only after its exact-head CI, CodeQL and container smoke workflow pass.
2. Recheck post-merge main CI/CodeQL for PR #171's merge commit.
3. Obtain a separate bounded Railway resource-cost approval, review the actual Railway plan, then provision only the one-service/one-volume/single-replica demo topology.
4. Add a strong API bearer key in Railway secret storage; verify production authentication, `/health`, worker-aware `/ready`, authenticated `/v1/runtime/status`, persistence after restart, daily backup and restore.
5. Run the local Ollama one-task cycle on the owner's computer using a real installed model. Record source SHA, run ID, artifact digest and independent reviewer outcome. The merged CI test uses a fake Ollama transport and does not satisfy this gate.
6. Continue issue #103 by adding provider-specific adapters and normalized usage accounting on the existing shared approval/pricing/receipt control plane. Only OpenAI Responses has an adapter; the multi-provider council remains demo-only. Do not turn on provider spend until per-provider billing caps, usage reconciliation, data-sharing review and owner-held credentials are independently verified.

### Current security and commercial boundaries

- Repository remains public; treat source, workflow history and artifacts as public.
- GitHub Actions full-length commit pinning is enabled. Main branch protection/ruleset remains unsaved because GitHub requires direct owner password confirmation; never request or transmit that password in chat.
- No production Railway service, API worker, volume, bucket, domain or backups exist.
- No real provider request, OS-keyring credential retrieval, API credit spend, customer outreach, public listing, sale, payout or revenue is evidenced.
- A successful Cloudflare Pages deployment serves the connected Pages project; it is not proof that the AI API or worker is deployed on Railway or operational.

## 22. PR #172 merged; Railway 500 MB staged plan and activation gate — 3 December 2026

This addendum supersedes Addendum 21's earlier statement that the Railway environment had no staged changes. The production environment still has no live service, volume, bucket, or deployment; one non-destructive review patch is now staged.

### PR #172: non-root persistent-volume runtime merged

- PR #172 merged to `main` as `0d7a135714986f81205ae746cc3cf231627db1b0`.
- Exact PR-head validation on `f355a5f5c2e5577609e836fbe40a1bce4c741913`:
  - Six-platform CI [47108580750](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47108580750): **6/6 passed**, each job reported **1,372 passed, 1 skipped, 2 warnings**.
  - CodeQL [47108569547](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47108569547): **3/3 analyses passed**.
  - Container Runtime [47108580733](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47108580733): Ruff, production Docker build, bearer authentication, readiness, actual PID 1 UID/GID 10001, no supplementary groups, SQLite write/integrity, and persistence after container replacement all passed.
  - Cloudflare Pages main deployment succeeded.
- Post-merge verification on main commit `0d7a135`: CodeQL 3/3 and Container Runtime passed; Cloudflare Pages succeeded. Main push CI [47110011695](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47110011695) reported four successful platform jobs while the two macOS jobs remained queued; the exact merged PR head itself had 6/6 green CI.

### PR #173: Railway volume cap correction

- Draft PR #173: [align Railway volume size with the current workspace plan cap](https://github.com/ldc902/ai-business-ecosystem/pull/173).
- Railway rejected a 512 MB volume creation with the explicit API error that the current plan permits at most 500 MB. No 512 MB volume was created.
- PR #173 changes the source IaC, deployment/Stage 09B/Stage 91/roadmap documentation and topology test from 512 MB to **500 MB**.
- Exact PR head at checkpoint creation: `7581cdd20510dda85647920009e7c06908d32cfe`. Exact-head six-platform CI and CodeQL passed; Container Runtime and Cloudflare PR preview passed. The PR remained draft pending the checkpoint correction commit; revalidate the new tip before merge.

### Railway production environment: staged review plan, not deployed

- Project ID: `e0ef2d48-ed08-42db-96c6-4ea4233d17fb`; production environment ID: `de061f35-5f61-4687-955e-3a23fb001f6a`.
- Staging patch ID: `132629c2-08a3-4416-808e-ff9f57cb6e7d`, status `STAGED`, **25 changes**, marked non-destructive by Railway.
- Staged service: `ai-business-ecosystem-api`, ID `faa70b96-6b34-4844-ac88-3411300736e9`, source `ldc902/ai-business-ecosystem` branch `main`, **one Singapore replica** (`asia-southeast1-eqsg3a`).
- Staged volume: `ai-business-ecosystem-state`, ID `6c69d6ef-38d9-4987-af05-ff8a3ad44609`, **500 MB**, same Singapore region, mounted at `/app/data` on the staged service. Service and volume regions now match.
- Staged service configuration includes Dockerfile `Dockerfile`, readiness path `/ready` with 60-second timeout, restart policy `ALWAYS`, serverless sleep disabled, the one-replica region setting, persistent mount and production demo configuration.
- Staged environment variables include `APP_ENV=production`, `DATABASE_PATH=/app/data/ai_company.sqlite3`, `DEMO_MODE=true`, `EMBEDDED_WORKER_ENABLED=true`, `RAILWAY_RUN_UID=0`, `OPENAI_AGENT_DISPATCH_ENABLED=false`, `LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED=false`, `LIVE_DATA_SHARING_REVIEW_CONFIRMED=false`, and a strong generated `APP_API_KEY` stored as an encrypted Railway variable. **Never record or print the APP_API_KEY value in GitHub, logs, docs or chat.**
- Railway accepted the stage patch; however, no `accept-deploy` action has been taken. `describe-environment` shows both service and volume as `staged-create`, no latest deployment, no bucket and no domain. There is **no live Railway service or persistent volume yet**.
- The Railway update API refused per-service CPU/memory limits while the service is staged-create (`Service Instance not found`). No resource ceiling is currently staged. Resolve the supported resource-limit method before production activation.
- Daily volume backups have not been configured; automated volume backups require a supported plan and a separate review. No backup/restore evidence exists yet.

### Cost control and explicit activation requirements

- The earlier owner authorization covered merging PRs and the resulting Cloudflare Pages publication. It did **not** authorize recurring Railway subscription/compute/storage costs.
- Railway pricing is usage-based: the current plan and actual consumption are not readable through the connected account actions. A compute hard limit is configured at workspace scope in Railway Workspace Usage; reaching it takes all workspace workloads offline. The Railway integration available here cannot set that billing limit.
- Do not call `accept-deploy` or otherwise provision the staged patch until the owner has set/approved a bounded compute hard limit and email alert for the workspace, and the staged resource/config plan has been re-reviewed.
- Do not enable a public domain until a live deployment has passed production bearer auth, `/health`, worker-aware `/ready`, authenticated `/v1/runtime/status`, volume persistence and a verified backup/restore procedure.
- Keep provider keys absent and paid dispatch off. Do not infer live model inference, customer contact, revenue or autonomy from a passing container smoke test.

### Remaining operational acceptance gates

1. Complete PR #173's new checkpoint-head CI/CodeQL, then merge it after exact-head verification.
2. Resolve Railway service resource limits and confirm the service, volume, mount, Singapore region, healthcheck, restart and secure variables in the 25-change staged patch.
3. Set a bounded Railway workspace compute hard limit and alert; then obtain explicit approval to commit the staged Railway resources. Do not commit the patch before that approval.
4. After an approved first deploy, verify live service health/auth/runtime status, persistent SQLite, configure supported daily backups and prove restoration.
5. Obtain a real owner-machine Ollama run with an installed model and record its source SHA, run ID, artifact digest and reviewer outcome. The merged CI path uses only a deterministic fake Ollama HTTP server.
6. Continue issue #103: only the OpenAI Responses adapter is wired to the governed one-shot path; the multi-provider council remains demo-only until provider-specific adapters, normalized usage and account hard caps are integrated.

### Security and commercial boundary

- GitHub repository remains public; source, workflow logs/history and artifacts must be treated as public.
- Main branch is still unprotected; saving the prepared ruleset requires owner confirmation directly in GitHub. Never transmit the account password through chat.
- No Railway deploy has occurred, no live provider request/keyring credential retrieval/API-credit spend has occurred, and there is no evidenced customer outreach, sale, payout or revenue.
- A Cloudflare Pages deployment does not prove the AI API or worker is live on Railway.

## 23. PR #173 merged; current Railway stage and post-merge verification — 3 December 2026

This addendum supersedes earlier checkpoint statements that PR #173 was draft/unmerged and that Railway had no staged resources. The Railway service and volume remain staged, not live.

### PR #173: volume-plan correction merged

- PR #173, [fix: align Railway volume with workspace plan cap](https://github.com/ldc902/ai-business-ecosystem/pull/173), merged as main commit `82e1cd55705d32ac0c1fa0e5ebf280c95d47328d`.
- The connected Railway plan rejected 512 MB with the explicit maximum-size response of 500 MB. No 512 MB volume was created. The source IaC, topology test and deployment/roadmap/stage documentation now all specify 500 MB.
- Exact PR-head validation on `e5547f5493c3aac1cda5819710e5babec1e21c31`:
  - CI [47111865415](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47111865415): **6/6 passed** across Ubuntu/macOS/Windows × Python 3.11/3.12. Every job: **1,372 passed, 1 skipped, 2 warnings**.
  - CodeQL [47111860074](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47111860074): **3/3 analyses passed**.
  - Container Runtime [47111865454](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47111865454): Ruff, production image build, bearer authentication/readiness, non-root PID 1 identity, SQLite write/integrity and persistence after container replacement passed.
  - Cloudflare Pages preview succeeded. The main deployment check after merge succeeded.
- Main at this checkpoint: `82e1cd55705d32ac0c1fa0e5ebf280c95d47328d`.

### Main-branch post-merge validation

- Post-merge push CI [47112831903](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47112831903): Ubuntu Python 3.11/3.12 passed; macOS Python 3.12 and Windows Python 3.11/3.12 were still in progress, and macOS Python 3.11 was queued at checkpoint time. Do not call the post-merge matrix complete until all six legs finish.
- Post-merge CodeQL [47112824167](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47112824167): 3/3 analyses passed.
- Post-merge Container Runtime [47112831780](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47112831780): passed, including Docker build and the SQLite persistence smoke test.
- Cloudflare Pages check on the merge commit: succeeded.
- Main remains unprotected. The repository ruleset still needs direct owner confirmation in GitHub; do not request or transmit the account password through chat.

### Railway: exact review patch, still not applied

- Project: `AI Business Ecosystem`, ID `e0ef2d48-ed08-42db-96c6-4ea4233d17fb`.
- Production environment: ID `de061f35-5f61-4687-955e-3a23fb001f6a`.
- Current patch: `132629c2-08a3-4416-808e-ff9f57cb6e7d`; state `STAGED`; **25 changes**; Railway reports `destructive=false`.
- Staged service `ai-business-ecosystem-api`, service ID `faa70b96-6b34-4844-ac88-3411300736e9`:
  - source `ldc902/ai-business-ecosystem:main`;
  - exactly one replica in `asia-southeast1-eqsg3a` (Singapore);
  - Dockerfile `Dockerfile`;
  - `/ready` health check, 60 seconds;
  - restart policy `ALWAYS`;
  - `sleepApplication=false` (required for an always-running embedded worker but can incur compute usage);
  - 500 MB volume mounted at `/app/data`.
- Staged volume `ai-business-ecosystem-state`, volume ID `6c69d6ef-38d9-4987-af05-ff8a3ad44609`: 500 MB, Singapore region, mounted on the staged API service at `/app/data`.
- Encrypted staged variables include `APP_ENV=production`, `DATABASE_PATH=/app/data/ai_company.sqlite3`, `DEMO_MODE=true`, `EMBEDDED_WORKER_ENABLED=true`, `RAILWAY_RUN_UID=0`, `OPENAI_AGENT_DISPATCH_ENABLED=false`, `LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED=false`, `LIVE_DATA_SHARING_REVIEW_CONFIRMED=false`, `PORT=8000`, and a strong `APP_API_KEY` stored as an encrypted Railway variable. The key value is not in source, project docs or this checkpoint; never reveal it in chat or logs.
- The region mismatch discovered during staging has been corrected: service and volume are both in Singapore.
- Railway API rejected a per-service CPU/RAM-limit change against the staged-create service with `Service Instance not found`; **no CPU/memory resource ceiling has been staged**. Resolve this using a supported Railway method before activation.
- `describe-environment` currently reports the service and volume as `staged-create`, latest deployment `null`, no bucket and no domain. No Railway deployment or live volume exists. Do not treat the staged patch as an operational service.

### Railway spend approval and production-readiness blockers

- The prior authorization covered merging PRs and merge-triggered Cloudflare Pages publication. It did **not** authorize recurring Railway compute/storage spending.
- Railway usage hard limits are managed at workspace billing level. The Railway connector available in this conversation exposes resource staging/deployment but does not expose a workspace usage-limit setter. Current compute hard limit and email alert were not inspected or changed.
- Railway's documented compute hard limit requires a minimum whole-dollar value of **US$10**; custom email alert threshold is at least **US$5**. Reaching the hard limit shuts down all workspace workloads. The account's current plan and consumption were not verified, so do not infer actual monthly cost from the resource size alone.
- No `accept-deploy` call has been made. Do not commit patch `132629c2-08a3-4416-808e-ff9f57cb6e7d` until the owner sets/approves a bounded workspace compute limit and alert, reviews the complete staged plan, and explicitly authorizes recurring Railway costs.
- Volume backup schedules are not yet set, and no restore has been exercised. Do not expose a public domain before live authentication, HTTPS, health/readiness, runtime status, persistent data, and backup/restore are verified.
- Keep provider keys absent and live provider execution disabled. Paid multi-provider dispatch remains locked.

### Next actions in dependency order

1. Recheck post-merge main CI [47112831903] and record all six final results; do not repeat already-passed code changes.
2. Resolve the supported per-service resource-limit configuration for the staged Railway service.
3. Have the owner set/approve a Railway workspace compute hard limit and email alert, then review the staged plan and recurring-cost exposure. Only after explicit approval may the staged Railway patch be accepted.
4. After the first approved Railway deployment, verify production bearer-key enforcement, `/health`, worker-aware `/ready`, authenticated `/v1/runtime/status`, SQLite persistence through a service restart, and supported daily backup plus an actual restore.
5. Obtain a real local Ollama run using an installed model on the owner's computer; record exact source SHA, run ID, artifact digest and independent reviewer result. The CI runtime integration test is still deterministic fake Ollama transport.
6. Continue issue #103 over the existing shared owner approval/reservation/pricing/receipt architecture. Only OpenAI Responses is currently wired; DeepSeek/Groq provider-specific adapters, usage normalization and verified provider hard caps remain open. Keep all paid dispatch disabled.

### Operational truth at checkpoint creation

- GitHub main: `82e1cd55705d32ac0c1fa0e5ebf280c95d47328d`.
- PR #173 is merged; Cloudflare main publication succeeded.
- Railway: one API service and one 500 MB volume are **staged only**, not live.
- No provider call, API-credit spend, customer contact, product sale, payout or revenue is evidenced.
- A working Docker smoke test and successful Cloudflare Pages deployment do not prove that the AI API or worker is operational on Railway.


## 24. PR #175 merged — governed DeepSeek/Groq agent dispatch extension — 3 December 2026

### Integration result

- PR #175, [feat: add governed DeepSeek and Groq agent dispatch](https://github.com/ldc902/ai-business-ecosystem/pull/175), merged at 2026-12-03 13:36:07 UTC as main commit `acc84b4461e084668c9429b047acc85cf9b9c6d0`.
- Exact PR-head CI run [47116428693](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47116428693) passed all six jobs: Ubuntu/macOS/Windows × Python 3.11/3.12. Each job reported **1,390 passed, 1 skipped, 2 warnings**.
- Exact-head CodeQL run [47116420138](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47116420138) passed all three analyzers: Python, Actions, and JavaScript/TypeScript.
- The exact-head Cloudflare Pages preview passed. Post-merge push CodeQL [47117422557](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47117422557) passed 3/3 analyzers.
- Post-merge six-platform main CI [47117424611](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47117424611) was still running when this checkpoint was written: Ubuntu 3.11/3.12 had passed, Windows 3.11/3.12 were running tests, and macOS 3.11/3.12 were queued. Recheck the exact main SHA and this run before relying on post-merge validation.

### What PR #175 integrated

- Added default-off `DEEPSEEK_AGENT_DISPATCH_ENABLED` and `GROQ_AGENT_DISPATCH_ENABLED`; the existing OpenAI switch also remains default-off.
- Added `OpenAICompatibleChatCompletionsAdapter` with fixed DeepSeek and Groq API base URLs. It uses the OpenAI-compatible SDK without SDK retries, streaming, tool calls, or caller-supplied endpoints.
- The adapter verifies the broker-issued one-time credential lease and SHA-256 of the exact owner-approved request body, accepts exactly one final text choice, validates model/response identity and token usage, and normalizes provider cache usage.
- Extended `ProviderDispatchExecutionService` to dispatch OpenAI, DeepSeek or Groq through the same reservation, one-time keyring handoff, single-attempt marker, durable usage receipt, immutable price binding and VND settlement architecture. OpenAI's original execution method remains available.
- Added the exact provider/version allowlist to the local `AgentRuntimeClient`, and provider reservation lookup/execution API routes for all three providers.
- `DEMO_MODE=true` is now an absolute no-network barrier at the provider execution API, even if a provider switch and both live attestations are accidentally set. All provider switches remain disabled by default.
- Regression tests cover the adapter contracts, demo-mode barrier, local DeepSeek worker handoff, and a full mocked DeepSeek broker -> one request -> usage receipt -> VND settlement path. The Groq adapter now also has a full fake-client reservation-to-settlement integration test via PR #178; real external-provider invoice reconciliation and actual provider-account hard-cap verification remain outstanding.

### What this merge does not activate

- No paid provider call was made. No API key was retrieved from a real OS keyring. No price schedule was seeded or owner-bound. No provider-side hard billing cap was verified in an actual provider account.
- Credential locality is a separate cloud blocker: the FastAPI execution service constructs `KeyringSecretStore` inside the API process. It reads the OS keyring of the machine/container hosting that API; it cannot read the owner's local Windows Credential Locker or macOS Keychain from Railway. No cloud secret-manager adapter is implemented. Do not add plaintext/environment fallbacks or upload provider keys to Railway as a shortcut; a reviewed cloud-secret-store design or a local API/executor deployment is required first.
- DeepSeek/Groq model names and price schedules remain exact-owner-allowlist items; do not treat test fixture model IDs as a current production model recommendation.
- `WorkerService` and `CouncilReviewTaskHandler` still construct and use the deliberately demo-only legacy `LLMGateway`. `BusinessOrchestrator`'s research/strategy/critic/executive flow is **not** yet wired to source-bound agent runs, one-shot reservations and the shared provider executor.
- `validate_live_mode_readiness()` still fails closed for `DEMO_MODE=false` with `governed_provider_dispatch_runtime_not_integrated`. Keep `DEMO_MODE=true`.
- Railway patch `132629c2-08a3-4416-808e-ff9f57cb6e7d` remains STAGED with 25 changes. The one API service and 500 MB SQLite volume are staged-create only; no deployment, volume, public domain or live worker exists.
- No GitHub repository rulesets are configured; `main` remains unprotected. Do not expose owner passwords or personal access tokens in chat.

### Next actions, in dependency order

1. Recheck post-merge main CI run [47117424611](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47117424611) on `acc84b4461e084668c9429b047acc85cf9b9c6d0`; record all six final outcomes.
2. Integrate the existing source-bound run/reservation/approval/credential/pricing/execution path into the durable council/worker flow. Reuse the existing ledgers; do not create another provider spend ledger or restore direct SDK/key access in `LLMGateway`.
3. Build owner-confirmed, effective-dated model/rate-card allowlists; verify all response usage fields and unknown/unpriced usage rejection, provider-side hard caps, dashboard usage and invoice reconciliation before a live pilot.
4. Preserve the global live-mode lock until both synchronous API and supervised worker/council execution use the same governed path and have tested uncertainty/recovery behavior.
5. Separately resolve Railway resource-limit support, obtain owner approval for the workspace hard limit/alerts and recurring cost, review the 25-change staged patch, then request explicit approval before applying it. No resource acceptance is authorized by this code merge.
6. Before any cloud paid inference, design and review a cloud-host credential store that preserves the broker's one-time semantics; alternatively keep the API/executor on the owner machine with its approved OS keyring. The current local keyring is not remotely shareable with Railway.
7. After an approved deployment, prove production auth, worker-aware readiness, persistent SQLite through restart, and backup/restore. Obtain a real owner-machine Ollama run with source SHA, run ID, artifact digest and reviewer outcome.

### Operational truth at this checkpoint

- Main: `acc84b4461e084668c9429b047acc85cf9b9c6d0`; PR #175 merged.
- PR-head CI: 6/6 passed; CodeQL: 3/3 passed; post-merge main CI was not yet complete.
- Provider dispatch code: OpenAI/DeepSeek/Groq agent-run path is implemented, but all live switches are off and demo mode blocks network execution.
- Council/worker live integration: incomplete; global live mode remains locked.
- Railway: staged only; no deployed service/volume/domain.
- No live provider request, credential retrieval, customer outreach, contract, payment, payout or revenue is evidenced.


## 25. PR #177 merged — Groq Chat Completions compatibility — 3 December 2026

- PR [#177](https://github.com/ldc902/ai-business-ecosystem/pull/177), `fix: use Groq max_completion_tokens`, merged as `8899f79365ed77514c5b211d142942b150f83a6a`.
- The provider dispatch coordinator now generates `max_completion_tokens` for Groq and retains `max_tokens` for DeepSeek. The adapter validator checks the exact provider-specific field before any SDK request, preserving the broker-lease fingerprint binding.
- Official contracts: [Groq API reference](https://console.groq.com/docs/api-reference) and [DeepSeek Chat Completions API](https://api-docs.deepseek.com/api/create-chat-completion/).
- Exact PR-head CI [47118923911](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47118923911) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs; each reported **1,390 passed, 1 skipped, 2 warnings**.
- PR-head CodeQL [47118917060](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47118917060) passed all three analyzers; Cloudflare Pages preview passed.
- Post-merge main CI [47120350072](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47120350072) was queued and post-merge CodeQL [47120347647](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47120347647) was in progress when this addendum was prepared. Recheck both against the exact current main SHA.

### Operational truth after PR #177

- Main is `8899f79365ed77514c5b211d142942b150f83a6a`.
- Open PR #176 is the docs-only checkpoint; its branch must be validated against this current main after being advanced.
- All provider switches remain default-off and `DEMO_MODE=true` remains a hard no-network barrier.
- The API-host OS-keyring limitation remains: Railway cannot access the owner's desktop keyring; no cloud secret manager is implemented.
- Council/WorkerService integration remains incomplete; global live mode remains blocked.
- Railway staged patch remains unapplied; no service, volume, domain, paid provider call, real credential retrieval, sale, payout or revenue is evidenced.


## 26. PR #178 merged — full Groq reservation-to-settlement integration test — 3 December 2026

- PR [#178](https://github.com/ldc902/ai-business-ecosystem/pull/178), `test: verify full Groq provider execution and VND settlement`, merged at 2026-12-03 14:02:00 UTC as `f44e210f3947e858594952c3ad79949478effb08`.
- Adds an end-to-end deterministic fake-client test through the real source-bound control plane: Groq owner policy + one-use financial approval + VND reservation + one fake OS-keyring retrieval + one Chat Completions request + normalized usage receipt + immutable price snapshot + VND settlement. It verifies Groq uses `max_completion_tokens`, `max_retries=0`, no streaming or tools, one request and one keyring read.
- Exact PR-head CI [47120839461](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47120839461) passed all six OS/Python jobs (Ubuntu/macOS/Windows × Python 3.11/3.12). Each reported **1,391 passed, 1 skipped, 2 warnings**.
- Exact-head CodeQL [47120831695](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47120831695) passed 3/3 analyzers.
- Post-merge main CI [47122092071](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47122092071) and post-merge CodeQL [47122089902](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47122089902) were still running when this checkpoint was refreshed. Recheck their conclusions against exact main `f44e210f3947e858594952c3ad79949478effb08`.

### Operational truth after PR #178

- Main: `f44e210f3947e858594952c3ad79949478effb08`; PRs #175, #177 and #178 merged.
- Both DeepSeek and Groq now have deterministic full mocked broker → one request → receipt → VND settlement tests; this is not evidence of real provider invoice reconciliation.
- All provider switches remain default-off; `DEMO_MODE=true` remains a hard no-network barrier. No real credential was retrieved or paid provider call made.
- The council and supervised worker are not integrated with the source-bound path; global live-mode readiness remains blocked.
- Railway remains staged-only; no deployment, domain, or recurring-cost approval is evidenced.
- PR #176 is the current docs-only checkpoint and is being validated on this main SHA.


## 27. PR #179 merged — goal-plan to durable no-provider agent handoff — 3 December 2026

### Integration result

- PR [#179](https://github.com/ldc902/ai-business-ecosystem/pull/179), `feat: connect goal assignments to durable agent worker`, merged into `main` as merge commit `e0bebf86957e926e727a320844175acc0c81e9b4`. Implementation head: `5340bfb2984de529d0ff7d1efb576b2508485333`.
- Restored `src/ai_company/agent_run_worker.py`, which the existing goal planner imported but which was absent from the main tree. Registered the `agent_run_no_provider` task with the existing supervised `WorkerService`, reusing the existing SQLite `WorkQueue`, `AgentRunLedger`, `AgentMessageLedger`, `AgentRegistry`, portfolio and owner-goal stores.
- Added owner-authenticated `POST /v1/owner/goals/{goal_id}/tasks/{plan_task_id}/assign`. It only assigns persisted plan tasks whose objective and acceptance criteria exactly match one queued/planning portfolio work item, with a pinned product branch/SHA and explicit path allowlist. It selects enabled agent identities by exact role, capability and least-privilege scopes, creates the source-bound run and linked `task_context` message, and inserts an idempotent durable queue batch.
- The no-provider worker verifies queue-batch digest/message identifiers, run linkage, recipient/correlation, agent registry snapshot and exact task-contract context. It acknowledges eligible messages, writes a correlated status receipt, and blocks mismatched task context. It never marks a run successful.
- Corrected the goal planner's earlier dependency-state mismatch: `AgentRunLedger` deliberately has no agent-controlled `succeeded` state. Downstream work is gated on the exact linked run being `awaiting_review` and its portfolio work item reaching `accepted` or `done` through the separate owner-controlled adjudication/completion lifecycle. Agent capacity is released only when that portfolio record reaches an owner-controlled terminal state or the run is cancelled.

### Exact-head validation

- PR-head CI [47130101941](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47130101941): all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed. Ubuntu/Python 3.12 reported **1,400 passed, 1 skipped, 2 warnings**.
- PR-head CodeQL [47130087018](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47130087018): all three analyzers passed.
- Post-merge main CI [47131667226](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47131667226) subsequently completed successfully: all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed. Post-merge CodeQL [47131664928](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47131664928) passed all three analyses. Main-commit wheel build and attestation [47132776395](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47132776395) also passed, and the Cloudflare Pages check on the main commit succeeded.

### What this enables — and what it does not

- The owner goal planner can now create a real source-bound work assignment and place a bounded validation task in the supervised durable queue. The handler performs context/integrity validation only.
- It does **not** yet connect that queue handler to the separate local `AgentRuntimeClient` and `AgentReviewClient` loops. The local implementer and independent reviewer still run through their separate bounded loopback CLIs; there is no verified unified local supervisor that runs planner → queue → model runtime → reviewer → owner adjudication automatically.
- No generated code is executed; no repository files are modified or pushed by the agent; no PR is opened by the runtime. No provider credential is read and no provider request or charge occurred in PR #179.
- The council's `BusinessOrchestrator` / `CouncilReviewTaskHandler` and supervised `WorkerService` still rely on the deliberately demo-only legacy `LLMGateway` for their existing council flow. The new handoff does not resolve issue #103's live provider/council integration criteria. All provider switches remain default-off and `DEMO_MODE=true` remains the hard no-network barrier.
- Railway resources remain staged only; no live API/worker deployment, public domain, recurring-cost approval, cloud credential store or actual provider-account hard cap/invoice reconciliation is evidenced. GitHub `main` is still unprotected.

### Next work, in dependency order

1. Build a single supervised **local-only** runtime that coordinates the already-existing bounded `AgentRuntimeClient`, `LocalMockAgentWorker`, `AgentReviewClient` and review worker against the same loopback API and persistent database. Do not duplicate the existing ledgers or queue.
2. Resolve local agent-token lifecycle securely before unattended use. Agent bearer tokens are currently issued one-time and persisted only as digests; do not put token plaintext into SQLite, source, environment variables, logs or chat. Use an explicitly reviewed OS-keyring handoff or a secure in-memory startup prompt that avoids persistence.
3. Add restart, lease expiry, duplicate delivery, reviewer failure, artifact mismatch, owner adjudication and exact-source regression tests for the unified local supervisor. Keep the reviewer unable to approve work; owner adjudication remains authoritative.
4. Register the user's unfinished product repositories as portfolio products/work items with exact branch/SHA, path allowlists, dependencies and acceptance criteria. Only then use them as the ecosystem's first real workloads.
5. Continue issue #103's shared source-bound provider integration and recovery work. Keep live provider calls disabled until owner policy, pricing, hard limits, credential locality and invoice reconciliation are verified.
6. Separately resolve the Railway staged plan, compute limits, recurring-cost approval, backup/restore and deployment gates. Do not apply the staged patch or expose a public domain without the required action-specific approvals.

### Operational truth at this checkpoint

- Main before the documentation checkpoint PR: `e0bebf86957e926e727a320844175acc0c81e9b4`; PRs #173–#175 and #177–#179 merged, with PR #176 carrying the refreshed checkpoint.
- PR #179 exact-head CI: 6/6 passed; CodeQL: 3/3 passed.
- Goal-plan → capability assignment → source-bound run/message → durable no-provider queue handler is integrated.
- Unified local runtime/reviewer supervision is still incomplete; live council/provider operation remains blocked.
- `DEMO_MODE=true`; live provider dispatch flags remain false.
- Railway: staged only, not deployed; main branch: not protected.
- No real provider call, API-credit usage, customer contact, product release, sale, payout or revenue is evidenced.


## 28. Stage 94 in progress — goal-driven local supervisor — 3 December 2026

### Current integration baseline

- Verified `main`: `b8c87f38c85e1ba850b6c495f6445bb745baa0da`; PR #176 is merged. Do not repeat the Stage 92/93 integrations or the PR #176 checkpoint refresh.
- The only open PR at this checkpoint is [#180 — connect goal-plan queue to the supervised local runtime](https://github.com/ldc902/ai-business-ecosystem/pull/180).
- Branch: `feat/stage-94-goal-driven-local-supervisor-2026-12-03`.
- Exact implementation head at this checkpoint: `88aecab098f29bfc70b95150523b2b9d682b5fba`.
- PR is draft/open and mergeable, 37 commits / 18 changed files, and 37 commits ahead / 0 behind the verified main baseline. The exact net diff contains only the 18 listed Stage 94 source, test and documentation files; no older stacked PR is being merged.

### Delivered on PR #180

- `local_bootstrap_cli` now creates the source-pinned portfolio product/work item, a persisted owner goal and one-task plan, enables a least-privilege executive planner identity, and assigns through the existing `GoalRunPlanner`. The planner emits the existing `agent_run_no_provider` queue item.
- `QueueWorker` and `WorkerService` can select only explicitly registered task types. The local supervisor runs a single `WorkerService --once --skip-scheduler-tick --task-type agent_run_no_provider` pass, so it neither materializes other due scheduled occurrences nor claims unrelated autonomy/research tasks. Ordinary WorkerService runs retain scheduler ticking by default. The scheduler-free one-shot option has a dedicated regression test.
- The Stage 93 handler validates the linked task context and immutable source/task contract, transitions the run from planned to running, acknowledges the message and records a status receipt.
- `AgentRuntimeClient` handles both planned runs (start itself) and already-running runs (resume after the Stage 93 queue transition); it no longer attempts an invalid running-to-running transition.
- Agent and reviewer inbox APIs/clients/CLIs accept exact run-ID targeting. The local supervisor passes the bootstrapped run ID to both subprocesses, so older pending assignments in a persistent database are not accidentally implemented or reviewed. Direct FastAPI integration tests cover both exact-run filters.
- The independent review inbox sets `Cache-Control: no-store` and `Pragma: no-cache` even on early empty responses; an API integration test covers this. Exact-run agent/reviewer inbox routes have direct FastAPI integration tests for both matching and non-matching run IDs.
- Local one-time tokens remain stdin-only and are redacted; the temporary API binds to loopback and is stopped in `finally`. The task-specific queue process does not materialize unrelated schedules or run other service handlers.

### Exact-head checks

- Superseded exact-head CI [47146102663](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47146102663) on the previous documentation head `993f9403a2e75bd8458d1ea8a5be5fd27fb665c2` found one compatibility failure in Ubuntu/Python 3.11 and 3.12: `tests/test_agent_runtime_cli.py::test_cli_runs_bounded_worker_and_never_prints_agent_token` expected callers without a `run_id` attribute to remain valid. Each Ubuntu job reported **1,406 passed, 1 failed, 1 skipped, 2 warnings**. Fixed in `88aecab098f29bfc70b95150523b2b9d682b5fba` by reading the new optional CLI argument with `getattr(args, "run_id", None)`; the Stage 94 supervisor still supplies the exact run ID. No claim that the old CI run passed.
- Current-head CI [47146554309](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47146554309) on `88aecab098f29bfc70b95150523b2b9d682b5fba`: four of six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs were in progress and two queued at checkpoint update; no pass claim yet.
- Current-head CodeQL [47146555604](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47146555604): all three analyzers were in progress at checkpoint update; no success claim yet.
- Exact-head Cloudflare Pages preview: **passed**.
- Post-merge main baseline validation for `b8c87f38c85e1ba850b6c495f6445bb745baa0da`: CI [47142815850](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47142815850) 6/6 passed; CodeQL [47142811727](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47142811727) 3/3 passed; wheel build/attestation [47143784091](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47143784091) passed; Cloudflare Pages check passed.
- No local test command was run in this ChatGPT environment. CI exact-head results are the required evidence; the full deterministic fake-Ollama local-stack integration test is included in PR #180 and pending this CI run.

### Not enabled / not proven

- No owner-machine Ollama run has been observed. The deterministic fake Ollama test is not proof that an installed local model works on the owner's computer.
- No paid provider credentials were retrieved and no OpenAI/DeepSeek/Groq request was made. `DEMO_MODE=true` and all paid dispatch flags remain off.
- No generated-code execution, tracked-source modification, GitHub write by an agent, PR creation by the runtime, publication, buyer contact, purchase, payout or revenue occurred.
- Railway remains staged-only. No resources were applied, no recurring cost was approved, and no production API/worker service or public domain is live.
- Reviewer output remains an evidence-gate verdict, not semantic completion approval. Owner adjudication remains authoritative.
- The user's unfinished product repositories are not yet onboarded into the portfolio; first validate this local supervisor and then register one product with exact branch/SHA, dependencies, acceptance criteria and narrow path allowlists.

### Next action — exactly one

Recheck exact-head CI run [47146554309](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47146554309) and CodeQL [47146555604](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47146555604) for PR #180 head `88aecab098f29bfc70b95150523b2b9d682b5fba`. Confirm the optional `run_id` compatibility fix passes across all six OS/Python jobs. The Pages preview has passed. Then mark ready and merge after all required checks pass. Do not enable providers or apply Railway resources.

### Owner decisions and standing gates

- Standing approval to merge in-scope PRs remains active after dependency order, review, mergeability and exact-head CI/security checks pass.
- No approval is present to spend paid provider credits, retrieve real provider credentials, accept the staged Railway patch, incur recurring hosting cost, enable a public domain, publish/customer-contact, make purchases or move money.
- The next owner-machine smoke test must use an already-installed Ollama model and exact source SHA; no API key is required for that local-only check.

### Do not repeat

- PR #176 checkpoint update and merge: completed as `b8c87f38c85e1ba850b6c495f6445bb745baa0da`.
- Stage 93 planner → source-bound message → durable no-provider queue handoff: already merged in PR #179.
- Do not create a second local queue, run ledger, message ledger, artifact store, spend ledger or local supervisor implementation.


## 29. Stage 94 merged — local execution proof is the next gate — 3 December 2026

### Verified integration state

- `main` is `c1fbf18c90ef1edf1545a3b9e320945b98ae829b`, the merge commit for PR [#180](https://github.com/ldc902/ai-business-ecosystem/pull/180). PR #180 is closed/merged; its implementation head was `a1d8faec4cdc8b1b5639723d3ca98cfc902991b8`. The feature diff contains only the 18 reviewed Stage 94 source, test and documentation files and is based directly on the prior main baseline `b8c87f38c85e1ba850b6c495f6445bb745baa0da`.
- Exact PR-head CI [47146727249](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47146727249) passed **6/6** OS/Python matrix jobs (Ubuntu, macOS and Windows × Python 3.11/3.12). Exact-head CodeQL [47146710201](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47146710201) passed **3/3** analyzers (Python, Actions and JavaScript/TypeScript). The Cloudflare Pages PR preview passed.
- Post-merge main CI [47148616558](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47148616558) was queued/in progress and CodeQL [47148614716](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47148614716) was in progress when this checkpoint was prepared; do not report either as complete until rechecked against `c1fbf18c90ef1edf1545a3b9e320945b98ae829b`. The main-commit Cloudflare Pages check succeeded. This Pages deployment is not an AI API/worker deployment.
- The open-PR queue was empty immediately after merging #180. Main remains unprotected until the owner completes GitHub's direct confirmation for the prepared ruleset; no password or token is to be shared in chat.

### What Stage 94 now integrates

- Local bootstrap persists the owner goal and one-task plan, delegates through the existing `GoalRunPlanner`, and enqueues the existing `agent_run_no_provider` item.
- The bounded supervisor consumes only that registered queue task type in a one-shot WorkerService pass with schedule materialization skipped, then runs the implementer and reviewer for the same exact run ID.
- Runtime resume logic accepts the queue handler's `running` transition. Exact-run inbox filters prevent older unrelated work in the persistent database from being consumed. The temporary API remains loopback-only; one-time credentials are passed over stdin; the API is stopped on exit.
- The queue item's `succeeded` receipt means handoff validation only. It does not mean product-task success. The agent run still requires independent evidence review and owner adjudication; the reviewer cannot approve work.

### Remaining gates — do not conflate implementation with operation

- **Not demonstrated:** no real Ollama inference has been run on the owner's computer. CI uses a deterministic fake loopback Ollama server. The repository implementation is merged, but the local runtime is not yet proven operational on the target machine.
- Run the local command on the operator's machine from the verified `c1fbf18c90ef1edf1545a3b9e320945b98ae829b` checkout using an already-installed Ollama model tag, a safe narrow repo-relative path (default `README.md`), and explicit acceptance criteria. Record the source SHA, run ID, durable queue receipt, artifact digest, reviewer verdict and process exit code. Never transmit one-time tokens or secrets in chat; share only non-secret evidence.
- Only after the real one-task local cycle is verified should the first unfinished product repository be registered with its exact branch/SHA, explicit dependencies, acceptance criteria and least-privilege path allowlist. The user's unfinished product repositories are not yet onboarded.
- Keep `DEMO_MODE=true`, OpenAI/DeepSeek/Groq provider switches disabled and live billing/data-sharing attestations false. No paid credential retrieval or provider API request occurred.
- Railway's existing service/500 MB volume patch remains staged and unapplied. No AI API/worker deployment, recurring cloud-cost approval, public domain or backup/restore proof is established. Do not accept the Railway patch or incur recurring costs without the separate approval gates.
- No generated-code execution, repository write by an agent, public product release, buyer contact, purchase, payout or revenue is evidenced.

### Next action — exactly one

Complete the one-task, provider-free Ollama smoke test on the owner's machine against `c1fbf18c90ef1edf1545a3b9e320945b98ae829b`; do not start product onboarding until its source SHA, run ID, artifact digest and independent reviewer outcome are captured. Do not repeat Stage 93/94 implementation or create parallel queues, ledgers or supervisors.


## 30. Owner-machine local smoke-test blocked before inference; bootstrap identity fix in progress — 3 December 2026

### Observed operator-machine evidence

- The operator cloned main at **c1fbf18c90ef1edf1545a3b9e320945b98ae829b** into a clean Git checkout, verified a clean branch state, installed the Python 3.12 editable package at version **0.3.4**, and confirmed that Ollama lists **qwen3:1.7b**.
- The first local-run attempt used the default README.md and stopped at the workspace-reader size limit. A read-only preflight then verified the Stage 94 supervisor document as a 6,820-byte source file and confirmed it passes the 8,192-byte per-file reader limit.
- Retrying with that document stopped earlier, during local bootstrap (exit code 1). No successful implementer inference, task-result artifact or reviewer verdict is evidenced.
- The first attempt's audit history was preserved: its run and linked portfolio work item were moved to failed/cancelled through the application ledgers; its durable queue handoff receipt remains recorded as succeeded. That queue receipt is not model-task success.
- A read-only database inspection showed three additional owner goals in planned state with the same one-task plan. The only assignment row belongs to the earlier cancelled goal/run. No additional agent run or queue receipt was present in that inspection. The operator also verified an intact SQLite database. Credential values and digests were not displayed or copied into the repository.

### Source-level diagnosis and corrective change

- local_bootstrap_cli creates a fresh portfolio work item for each invocation, then asks GoalRunPlanner to rediscover it by objective and acceptance-criteria text.
- GoalRunPlanner._find_work_item deliberately rejects multiple queued/planning work items with identical task text. This is the likely cause of the repeated bootstrap failure pattern; the failed subprocess previously suppressed its underlying safe exception type, so the exact exception from that local attempt remains unverified.
- The correction is under draft PR #182 on branch fix/stage-94-exact-bootstrap-work-item-2026-12-03. At this checkpoint its head is 7dc048c4bfb0d3ca643ebe661576f7ebfd8ca2b7, based on main c1fbf18c90ef1edf1545a3b9e320945b98ae829b. It adds exact work_item_id binding from bootstrap, validates the selected work item against the saved plan task, preserves ambiguity rejection for callers without an ID, and exposes only an allowlisted bootstrap exception type. Exact-head CI and CodeQL are pending; do not use earlier or superseded workflow results as proof.
- Regression tests cover duplicate matching task text and ensure the diagnostic does not echo credential-like content. These tests are not yet claimed as passed; exact-head CI/security validation is pending.

### Current operational truth and next action

- The local runtime has **not** completed a real Ollama inference/reviewer cycle on the operator's machine. Product onboarding remains blocked.
- Preserve the local SQLite audit history. Do not delete goals, work items, assignment records, credentials or queue receipts merely to make the retry pass.
- **Next action:** finish exact-head CI and CodeQL for PR #182; after all required checks pass and the repository fix is merged, have the operator update the checkout and retry the one-task local run. Keep provider dispatch disabled, generated-code execution disabled, and Railway staged/unapplied.
## 31. PR #182 exact-head validation and runner-allocation blocker — 4 December 2026

### Verified repository state

- main remains c1fbf18c90ef1edf1545a3b9e320945b98ae829b, the merge commit for Stage 94 / PR #180.
- The sole open PR is [#182](https://github.com/ldc902/ai-business-ecosystem/pull/182), “fix: bind Stage 94 bootstrap to exact portfolio work item”, branch fix/stage-94-exact-bootstrap-work-item-2026-12-03.
- The implementation head reviewed immediately before this documentation refresh was eb0293ff1c556303d436550736a4ea95a7d9f143, based on the exact current main SHA above. This checkpoint-only commit advances the PR head; re-fetch the live branch/PR head before relying on any check result.

### Exact-head check evidence before checkpoint refresh

- PR CI run [47157219719](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47157219719), on reviewed implementation head eb0293ff1c556303d436550736a4ea95a7d9f143: five of six matrix jobs passed. Ubuntu/macOS/Windows × Python 3.11/3.12 were configured; the five completed jobs each reported 11 steps and conclusion success.
- The only outstanding job was test (macos-latest, 3.12), still queued with runner_id=0, empty runner_name, and zero steps. It had not started, so no application test result exists for that combination. Do not describe it as a test failure or as a pass.
- Exact-head CodeQL run [47157199262](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47157199262) passed all three analyzers (Python, JavaScript/TypeScript, Actions); GitHub reports no new alerts.
- The PR's Cloudflare Pages workflow created a branch preview only. This is not a production release or AI service deployment.
- GitHub's official [incident history](https://www.githubstatus.com/history) records a Dec 2, 2026 incident affecting Webhooks and Actions, including backlog/paused lower-priority Actions processing and warnings that some workflow runs may be delayed. The current status page reports Actions operational. This is plausible context for a queued job but does not prove the cause of this specific job; its runner was never allocated and there are no job steps/logs to inspect.
- A verification note was added to PR discussion comment [7386076589](https://github.com/ldc902/ai-business-ecosystem/pull/182#issuecomment-7386076589).

### Code review summary

- The bootstrap now passes the exact newly created portfolio work-item ID to GoalRunPlanner.assign_task; the planner verifies the selected item's objective and acceptance criteria and retains the existing lifecycle, blocker, source-SHA and path-allowlist checks.
- Callers that omit an explicit work-item ID retain the existing exact-text discovery behavior and ambiguity rejection.
- The local launcher only surfaces a fixed allowlisted exception-type token; it does not echo arbitrary child stderr or credential-like content.
- Focused regression tests cover duplicate matching task descriptions and safe exception reporting. Their required validation is the new exact-head CI run after this checkpoint refresh; earlier results apply only to the reviewed parent head.

### Current operational truth

- PR #182 remains a draft and unmerged. Keep it that way until all six jobs and CodeQL pass on the exact current PR head and mergeability is reverified.
- The owner's local run stopped before inference. No real local Ollama response, task-result artifact or independent reviewer verdict has been demonstrated. Do not ask the owner to retry until the code fix is merged.
- Preserve the local SQLite audit history. Do not reset/delete records to hide repeated bootstrap attempts.
- Keep DEMO_MODE=true, provider dispatch disabled, generated-code execution disabled and Railway staged/unapplied. No production deployment, paid provider request, buyer contact, publication, purchase, payout or revenue is evidenced.

### Next action — exactly one

Re-fetch the live PR #182 head after this checkpoint-only push, then inspect the new CI run and CodeQL results for that exact SHA. Merge only after all six CI matrix jobs and all three CodeQL analyzers have completed successfully and the PR remains mergeable. Do not reuse the five green checks from the prior head and do not repeat the local smoke test before merge.

### Do not repeat

- Do not recreate Stage 93/94 queues, planners, run ledgers, message ledgers, artifacts or supervisors.
- Do not repeat the failed local-run command yet; no output is needed to continue the repository correction.
- Do not interpret a durable queue handoff receipt as successful model inference or reviewer acceptance.

## 32. PR #182 merged; final local-test gate and reader-limit correction — 4 December 2026

### Verified merge and exact-head evidence

- Live `main` advanced to merge commit **`793632a5e2273aa4a5bde4a30c9f15e7bb8b1398`**. PR [#182](https://github.com/ldc902/ai-business-ecosystem/pull/182) is closed/merged. It fixes Stage 94 bootstrap identity by passing the exact newly-created portfolio `work_item_id` into `GoalRunPlanner.assign_task`, validating it against the saved objective and acceptance criteria, and preserving ambiguity rejection for callers without an explicit ID.
- Exact PR-head CI [47160361193](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47160361193) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs. Both macOS logs show **1,409 passed, 1 skipped, 2 warnings**. Exact PR-head CodeQL [47160345867](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47160345867) passed all three analyzers with no new alerts.
- The Cloudflare Pages check for the merge commit reports “Deployed successfully” and provides the commit-specific Preview URL `https://3cf8c46e.seller-screening-research.pages.dev`. This proves the Pages check/preview result only; do not infer an AI API/worker deployment or the state of the production alias from it.

### Post-merge validation status

- Main push CI run [47162071430](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47162071430) is running on exact merge commit `793632a5e2273aa4a5bde4a30c9f15e7bb8b1398`. At this checkpoint refresh: Ubuntu Python 3.11 and 3.12 plus macOS Python 3.12 passed; Windows Python 3.11 and 3.12 were in progress; macOS Python 3.11 was queued. Re-fetch before proceeding.
- Main CodeQL run [47162081112](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47162081112) completed successfully across Python, Actions and JavaScript/TypeScript.
- Main is not branch-protected according to the live branch response (`protected=false`). Do not weaken security or bypass review; preserve the repository's PR-based workflow.

### Owner-machine retry constraints and correction

- The earlier local attempt stopped in bootstrap before real Ollama inference. The terminal output was deleted; it is not required to continue the repository fix. Preserve the existing SQLite database and audit records.
- The Stage 94 detail document now measures **10,025 bytes**, above the workspace reader's **8,192-byte per-file limit**. The prior 6,820-byte preflight applied to the earlier version only. `README.md` was also measured at 9,443 bytes. Do not use either file for the next local run.
- The refreshed `CONTINUE_HERE.md` is the compact, current source input for the next one-task local run. Its final byte size must be rechecked on this PR head and kept below 8,192 bytes. The owner's existing package/runtime facts were verified on the older clone at main `c1fbf18c90ef1edf1545a3b9e320945b98ae829b`: Python 3.12, editable package 0.3.4, Ollama model `qwen3:1.7b`. The checkout must be fast-forwarded to current main before retry.
- Do not rerun until post-merge main CI is 6/6 green. Then request one controlled run using `--path "CONTINUE_HERE.md"`, not the oversized Stage 94 document. On failure, stop after the first attempt, preserve the database, and inspect the exact output; no blind retries.
- A successful local Ollama response, durable task-result artifact/digest and independent reviewer verdict are still **not demonstrated**. Product onboarding remains blocked.

### Safety boundaries

Keep `DEMO_MODE=true`, paid provider dispatch disabled, generated-code execution disabled and Railway staged/unapplied. The Pages preview is not an AI worker deployment. No buyer contact, public product launch, paid provider spend, purchases, payouts or revenue are evidenced.

### Next action — exactly one

Re-fetch exact-head post-merge main CI run [47162071430](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47162071430). When it is 6/6 green, have the owner fast-forward the existing clone and perform the single local test against the refreshed `CONTINUE_HERE.md`. Do not onboard products or create parallel queues/ledgers before the real task-result and reviewer evidence exists.


## 33. Post-merge main validation complete; local smoke test is next — 4 December 2026

### Current verified state

- PR #182 is merged as `793632a5e2273aa4a5bde4a30c9f15e7bb8b1398`.
- Post-merge main CI [47162071430](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47162071430) completed successfully on that exact SHA: **6/6** Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed.
- Main CodeQL [47162081112](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47162081112) passed all three analyzers. Wheel build and attestation checks passed. Cloudflare Pages returned a commit-specific Preview URL, not evidence of an AI service deployment.
- Documentation PR [#183](https://github.com/ldc902/ai-business-ecosystem/pull/183) updates the canonical handoff. Its branch head is subject to exact-head CI/CodeQL and merge checks; re-fetch its live head after this checkpoint update.

### Local run-input validation

- The current compact `CONTINUE_HERE.md` on the PR #183 branch is **4,181 bytes**, below the known 8,192-byte local workspace-reader limit.
- Do not pass `README.md` (9,443 bytes) or `docs/STAGE_94_GOAL_DRIVEN_LOCAL_SUPERVISOR_2026-12-03.md` (10,025 bytes) to the runner.
- The prior local attempt stopped before real Ollama inference. No successful task artifact or independent reviewer verdict is evidenced. Preserve the local SQLite database and all audit records.

### Next action — exactly one

After PR #183's exact-head checks pass and it merges, have the owner fast-forward the existing clean checkout to live `origin/main`. Verify the resulting full HEAD SHA and clean tracked worktree, then run `ai-ecosystem-local-run` **once** with model `qwen3:1.7b` and `--path "CONTINUE_HERE.md"`. If the tracked worktree is not clean, stop before pulling; preserve ignored database files. On any runtime failure, stop after this single attempt and inspect its complete credential-redacted output; do not blindly retry.

Keep `DEMO_MODE=true`, paid provider dispatch disabled, generated-code execution disabled, and Railway staged/unapplied. A queue receipt is not inference or reviewer proof. Require the exact run ID, model result, task-result artifact/digest, independent reviewer verdict and process exit code before moving on to product onboarding.


## 34. First real local Ollama inference completed; artifact verification blocked — 4 December 2026

### Owner-machine execution evidence

The owner supplied the terminal output for one bounded local run against exact `main@153addf21f599d62181faac79fb4ee633bffac46`:

- Run ID: `7b94efb8-d5dc-4641-98c9-f8e830f0ea26`.
- Model: `qwen3:1.7b`; provider snapshot/runtime path: local `ollama-http-v1`.
- The runtime reported `Simulated only: False`, `Tasks handed to review: 1`, and run status `awaiting_review`.
- The durable queue handoff returned `succeeded (agent_run_no_provider)`; this is the queue handoff status, not task completion.
- Provider dispatch and generated-code execution remained disabled. The temporary API was loopback-only and automatically shut down.
- The independent reviewer recorded one review and returned `blocked`; owner completion approval was not granted.
- Task-result message: `e85cfe03-1e6b-40ae-821d-ed25bb403927`.
- Review-result message: `9f4dfc06-5664-484a-bb94-c156528ef7b3`.

This is the first verified real local Ollama inference milestone. It proves the model request completed and the source-bound task result reached the reviewer. It does not prove artifact integrity, semantic correctness, acceptance criteria completion, owner approval, product readiness, deployment, sales or revenue.

### Reviewer output and exact diagnosis needed

The reviewer summary was:

- `artifact_bytes_verified=False`
- `semantic_assessment=not_run`
- `criteria_assessed=0`
- `validation_evidence=not_supplied`
- `validation_tests=None`
- `findings=1`

The reviewer is a deterministic evidence gate, not an LLM authority. Its verdict stays blocked by design; `semantic_assessment=not_run` is expected when no optional distinct `--semantic-model` is configured. `validation_evidence=not_supplied` means the separate operator validation bundle was not supplied. Neither explains the artifact verification failure.

Source inspection of `agent_review_client.py` confirms that, with the configured local artifact verifier and exactly one non-empty artifact reference, `findings=1` means the verifier produced one concrete integrity/provenance error. The CLI reports only the count, not the finding text. The exact string is stored in the `review_result` message payload. The task-result and review-result messages have already been recorded; do not blindly rerun or redeliver this run.

### Preserve the local state

Before the successful fast-forward, the owner observed untracked `data/` and `src/ai_business_ecosystem.egg-info/`. The fast-forward to `153addf21f599d62181faac79fb4ee633bffac46` succeeded and the one-task local run completed. Do not delete these directories, reset/clean the checkout, or alter the SQLite database and append-only audit records.

The expected artifact location is `.agent-artifacts/7b94efb8-d5dc-4641-98c9-f8e830f0ea26/`, containing the fixed `result.md` and `manifest.json` files. The next action is read-only inspection of those files plus the exact `task_result` / `review_result` SQLite rows using a read-only database connection. Capture:
- exact reviewer finding text;
- presence/type/size/SHA-256 for each artifact file;
- task-result artifact reference and summary byte count/hash;
- manifest run/source/agent/provider/model/contract identity and artifact entry;
- whether the artifact bytes match the task summary, manifest and content-addressed reference.

Do not print the complete model result unless required for debugging. Do not edit or recreate artifacts or messages. Once the precise verifier error is known, implement only a minimal evidence-backed correction. A new local run is not the next step unless the original artifact cannot be recovered or verified and the root cause has been corrected.

### Safety and next dependency

Keep `DEMO_MODE=true`, paid-provider dispatch disabled, generated-code execution disabled, and Railway staged/unapplied. The user's unfinished product repositories remain un-onboarded. Require a verified run-scoped result/manifest and independent evidence assessment before owner adjudication or product onboarding. The prior sections describing the local inference as unverified are superseded by this recorded owner-machine run; the artifact/review gate remains unresolved.


## 35. Artifact diagnosis confirmed; reviewer-inbox metadata fix in PR #185 — 4 December 2026

The owner supplied the read-only inspection output for run `7b94efb8-d5dc-4641-98c9-f8e830f0ea26`.

### Artifact integrity evidence

- `.agent-artifacts/<run-id>/result.md` exists: **151 bytes**.
- Result SHA-256: `a3df07cf432b0f0db0a6f4d773e7e8980fa08934c90d5c7d1b141e487992236c`.
- `manifest.json` exists: **521 bytes**, SHA-256 `11b8d5fe890c53b90516f1c1b5d7179058d399999f44519a54b7d36dfd930c34`.
- Manifest encoding is canonical and its immutable run/source/agent/provider/model/contract identity matches the persisted SQLite run record.
- Result bytes match the task-result summary, content-addressed task-result reference, and manifest-declared digest.
- Task-result message `e85cfe03-1e6b-40ae-821d-ed25bb403927` is acknowledged. Review-result message `9f4dfc06-5664-484a-bb94-c156528ef7b3` is recorded with verdict `blocked`.

### Exact root cause

The persisted reviewer finding is:

`Artifact integrity verification failed: The run provider_name metadata is invalid.`

The API endpoint `POST /v1/agent/reviews/inbox` in `src/ai_company/api.py` constructs a reduced run dictionary and omits `provider_snapshot` and `model_snapshot`. The artifact verifier's `LocalAgentArtifactVerifier._run_identity()` requires both fields and rejects the API packet before it can compare the on-disk manifest. The SQLite source row and manifest contain the correct immutable values. The artifacts are not corrupt, and the previously considered whitespace-normalization hypothesis is disproved by byte-for-byte equality.

### Corrective PR

PR [#185](https://github.com/ldc902/ai-business-ecosystem/pull/185) adds both fields directly from the persisted run record and adds a regression assertion comparing them with the stored run. It does not infer these values from the current agent registry. Exact-head CI and CodeQL must pass before merge.

### Historical state and next action

Do not reset/reissue the already acknowledged task-result, overwrite the blocked review-result, or modify SQLite/artifacts. The historical blocked review must remain intact. No new local run or reviewer replay is warranted until PR #185 merges and a deliberate safe path is selected. The original real inference is confirmed; artifact content and hashes are consistent; the reviewer API omission is the demonstrated blocker. Product onboarding and owner acceptance remain gated.


## 36. Reviewer-inbox fix fully validated; merge held at public Pages publication gate — 4 December 2026

### Exact-head PR #185 validation

- Main remains at `153addf21f599d62181faac79fb4ee633bffac46`.
- PR [#185](https://github.com/ldc902/ai-business-ecosystem/pull/185), branch `fix/reviewer-inbox-provider-model-snapshots-2026-12-04`, exact head `9cc738a1480bf040ff016e29db6e361780267269`, remains open and mergeable.
- CI run [47173147274](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47173147274) completed successfully on retry attempt 2: **6/6** Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed.
- The previously failing Windows Python 3.11 job passed on retry. Its final test output: **1,409 passed, 1 skipped, 2 warnings in 227.93s**. The first failure was a 10-second timeout during a temporary test-fixture `git add .`; the retry passed without code changes.
- Exact-head CodeQL and all three analyzers passed. Cloudflare Pages branch-preview check passed.
- The source change is limited to the reviewer-inbox packet serialization and one regression test. It includes `provider_snapshot` and `model_snapshot` from the persisted immutable run row and asserts each value against that row. No registry reconstruction, DB migration, artifact edit, or local run was added.
- PR #185 is validated and ready from the code/CI perspective. It has not been merged.

### PR #184 checkpoint validation

- PR [#184](https://github.com/ldc902/ai-business-ecosystem/pull/184), docs-only branch `docs/stage94-local-inference-review-diagnostic-2026-12-04`, exact head before this checkpoint update was `120515788a21a5edde4c15808067e31556ce6d07`.
- Exact-head CI run [47173951832](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47173951832) passed all six platform/Python jobs. CodeQL, all three analyzers, and the Cloudflare Pages PR preview also passed on that exact head.
- This update adds the current CI result, status, and remaining publication gate to the compact handoff and project checkpoint. Its new head requires fresh exact-head checks before any future merge.

### Public publication merge gate

- The repository charter states that the connected Cloudflare Pages GitHub App automatically deploys on PR merges. It explicitly classifies this as public publication requiring separate action-specific owner approval, or authorized administrative decoupling.
- The owner's general instruction to continue building and standing permission for ordinary repository merges do not silently authorize this public publication.
- Therefore PR #185 and PR #184 are intentionally left open and unmerged. No production deployment was initiated. A Pages branch-preview success is not evidence of a production deployment or an AI API/worker deployment.
- To proceed with either merge, obtain explicit owner approval for the associated Cloudflare Pages publication, or have an authorized administrator decouple the automatic production deployment. Re-fetch exact PR heads and required checks immediately before any merge.

### Preserve the original local run

Keep run `7b94efb8-d5dc-4641-98c9-f8e830f0ea26`, acknowledged task-result `e85cfe03-1e6b-40ae-821d-ed25bb403927`, and blocked review-result `9f4dfc06-5664-484a-bb94-c156528ef7b3` unchanged as historical audit records. The owner's read-only evidence confirmed the result/manifest integrity; the defect was the API packet omission. Do not reset, replay, rewrite, or delete those records or the local SQLite/artifact state.

After PR #185 is merged under the publication approval gate, the next technical acceptance step is one new controlled owner-machine local Ollama/reviewer cycle against the corrected main revision. Do not onboard unfinished product repositories until its artifact provenance and independent review evidence are verified.

### Safety boundary

Keep `DEMO_MODE=true`, paid-provider dispatch disabled, generated-code execution disabled, and Railway staged/unapplied. No provider spend, external buyer contact, purchase, public product launch, payout, or revenue is evidenced. Preserve the existing local untracked directories `data/` and `src/ai_business_ecosystem.egg-info/`.

**One next action:** obtain explicit authorization for the Cloudflare Pages production publication on merge, or authorized administrative decoupling; then re-verify exact PR heads/checks and proceed with PR #185.


## 37. PR #185 merged; corrected reviewer code is in main — 4 December 2026

### Merge and validated PR-head evidence

- PR [#185](https://github.com/ldc902/ai-business-ecosystem/pull/185) merged at **`9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`**. Live main was re-fetched at this exact SHA after merge.
- The merge contains only `src/ai_company/api.py` and `tests/test_agent_runtime_client.py`. The reviewer inbox now transmits `provider_snapshot` and `model_snapshot` from the immutable persisted run record; the regression test asserts both exactly match the persisted record.
- PR-head CI [47173147274](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47173147274) passed all six OS/Python combinations on retry attempt 2. Windows Python 3.11 final log: **1,409 passed, 1 skipped, 2 warnings**.
- PR-head CodeQL and all three analyzers passed. Cloudflare Pages branch check passed.

### Post-merge checks and publication result

- Post-merge CI [47180296901](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47180296901) is running on exact merge SHA `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`. All six matrix jobs have been created; some are queued and some are running. Do not claim post-merge CI green until all six succeed.
- Post-merge security analysis [47180293725](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47180293725) is still running; some analyzers have passed, others remain in progress.
- The Cloudflare Pages check for the merge commit completed successfully with output **“Deployed successfully”** and preview URL `https://eda03a64.seller-screening-research.pages.dev`. This proves the Pages deployment job produced the commit-specific preview. It does not establish the production alias, a deployed AI FastAPI service, a persistent worker, or an operational ecosystem.
- The user explicitly authorized the PR #185 merge knowing its configured Cloudflare Pages side effect. That approval is scoped to PR #185. The docs-only PR #184 remains open and must not be merged without separate confirmation for its own Pages publication side effect.

### Corrected local acceptance gate

After post-merge main CI 6/6 and all security checks pass, request one new controlled owner-machine run using the corrected main SHA. The original run `7b94efb8-d5dc-4641-98c9-f8e830f0ea26`, acknowledged task-result `e85cfe03-1e6b-40ae-821d-ed25bb403927`, and blocked review-result `9f4dfc06-5664-484a-bb94-c156528ef7b3` remain unchanged as historical audit evidence.

The next run must create a new run ID, artifact and reviewer result. Verify that the reviewer receives both snapshots and that the artifact verifier passes. Semantic acceptance, evidence supplied by an operator, and owner completion acceptance are separate gates. Do not onboard unfinished product repositories until the new result is verified.

Preserve the local SQLite database, fixed artifact store, untracked `data/` and `src/ai_business_ecosystem.egg-info/`. Keep `DEMO_MODE=true`, paid provider dispatch disabled, generated-code execution disabled, and Railway staged/unapplied.

**One next action:** finish exact-SHA post-merge CI and security validation, then perform one new controlled local Ollama/reviewer cycle.


## 38. Exact-main CI, security and wheel provenance passed — 4 December 2026

### Verified source and validation

- Live main remains at `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`, the PR #185 merge containing the reviewer-inbox serialization fix.
- Post-merge main CI [47180296901](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47180296901) completed successfully with all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs green. Both macOS jobs reported **1,409 passed, 1 skipped, 2 warnings**.
- Post-merge security [47180293725](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47180293725) completed successfully; Python, Actions and JavaScript/TypeScript analyzers all passed.
- Main wheel build and signed provenance [47181699305](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47181699305) completed successfully. The workflow built the wheel from the exact main revision, generated SLSA provenance, verified the signed artifact, and uploaded the verified wheel/provenance bundle.
- Cloudflare Pages check succeeded for the commit-specific preview URL `https://eda03a64.seller-screening-research.pages.dev`. This is not evidence of a production alias, AI API deployment, persistent worker, or operational ecosystem.

### Next acceptance gate

The source-level reviewer-inbox fix is validated by PR-head regression tests and the complete post-merge checks above. The first owner-machine local run `7b94efb8-d5dc-4641-98c9-f8e830f0ea26` remains historical and blocked; preserve its acknowledged task-result, blocked review-result, SQLite rows, artifacts, and digests unchanged.

The next step is exactly one fresh local Ollama run on main SHA `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`. Require a new run ID, reviewer inbox receipt with immutable provider/model snapshots, and successful result/manifest integrity verification. A queue receipt alone is not completion. Semantic assessment, operator validation evidence, and owner completion acceptance remain separate gates. Do not onboard unfinished product repositories until the new run passes and is adjudicated.

Preserve the local SQLite database and untracked `data/` and `src/ai_business_ecosystem.egg-info/` directories. Keep `DEMO_MODE=true`, paid provider dispatch and generated-code execution disabled, and Railway staged/unapplied. No buyer contact, product publication, purchases, payout, revenue, or AI worker deployment is evidenced.


## 39. Owner-machine bootstrap criterion limit — 4 December 2026

The owner fast-forwarded the existing Windows checkout to main SHA `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`; the only status entries were the preserved untracked `data/` and `src/ai_business_ecosystem.egg-info/` directories. The new command stopped in bootstrap with `PortfolioError`, before Ollama inference or reviewer execution.

Root cause: the single supplied `--criterion` was 582 characters. `PortfolioRegistry.create_work_item` caps each criterion at 500 characters, and the later goal-plan validator caps each at 300. In bootstrap order, local agent profiles are configured and the source-bound product is registered before work-item validation. The validation fails before inserting a work item; no goal, plan, run, queue handoff or one-time credentials are then created. The product registration is idempotent for an identical source SHA/branch/product profile, so the corrected command can reuse it. Preserve the existing DB and any local profile/audit changes.

The compact handoff now splits the constraints into repeated `--criterion` values, each below 300 characters. One corrected retry is appropriate on the same clean main checkout and pinned SHA. Do not replay historical run `7b94efb8-d5dc-4641-98c9-f8e830f0ea26`, reset SQLite, or delete artifacts/untracked directories. Stop if any new failure occurs.


## 40. Second local bootstrap blocked by valid active implementer reservation — 4 December 2026

The owner supplied a read-only SQLite diagnostic after the second post-fix attempt. The local checkout is main at `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`. The three built-in agents are enabled and have the expected roles/capabilities/scopes. There is exactly one eligible implementer.

### Confirmed capacity conflict

- Historical run `7b94efb8-d5dc-4641-98c9-f8e830f0ea26`: `awaiting_review`, pinned to old source `153addf21f599d62181faac79fb4ee633bffac46`.
- Linked portfolio work item `c9f65595-bb2a-4ec4-8692-0613b01897ee`: still `queued`.
- Implementer slot references that exact run/goal/assignment; it is not an unbound or expired reservation.
- Planner capacity logic counts awaiting-review runs as active unless their linked work item has an owner-controlled terminal status. The work item is queued, so the sole implementer is ineligible. Product lifecycle, pinned head SHA, path allowlist, planner profile and implementer profile are otherwise valid.
- The second failure therefore occurs during specialist selection before a new assignment reservation, run, or durable queue handoff is created.

### Partial records created by the second failed bootstrap

- Product `local_ecosystem_9c41fbb2d1ce` already exists with branch `main`, head SHA `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`, lifecycle `development`, and no declared blockers.
- Work item `d19a1288-9a2d-4f56-991c-51dae2cb6e3b` is queued and has no assignment/run.
- Goal `2a503bb0-f912-4d09-a6c8-285fe0e3173e` is planned and has no task assignment/run.
- Historical original goal `faffa3fb-5975-4797-abde-81ff1ca4f3e8` is queued and has the assignment to the historical run.

### Minimal recovery proposal, pending owner authorization

Use the official append-audited lifecycle methods, not direct SQL. Owner may choose to cancel (a) old diagnostic work item `c9f65595-bb2a-4ec4-8692-0613b01897ee` and its goal `faffa3fb-5975-4797-abde-81ff1ca4f3e8`, and (b) partial-bootstrap work item `d19a1288-9a2d-4f56-991c-51dae2cb6e3b` and goal `2a503bb0-f912-4d09-a6c8-285fe0e3173e`. These transitions append audit events; they do not delete or rewrite the historical run, assignment, blocked reviewer message, task-result message, or artifacts. Marking the old linked work item `cancelled` makes its assignment capacity terminal; on the next assignment the planner's reservation ledger can release the old slot and reserve it to the new goal. Do not delete the slot manually or cancel the historical run/review.

No such cancellation has been performed. Wait for explicit owner authorization, then use a small preflight-guarded Python script that calls `PortfolioRegistry.transition_work_item` and `OwnerGoalLedger.transition_goal`. After the owner-approved transitions, run the local bootstrap only once. Preserve the DB, original run, audit messages, fixed artifacts and untracked directories.

## 41. Qwen3 local-run cleanup completed; PR #186 is the validated next code revision — 4 December 2026

The owner supplied a read-only verification report for run `28a10049-e392-4af1-99de-16efe806910f`. The three explicitly authorized transitions have completed through the supported ledger APIs:
- Run `running -> failed`; owner audit event `1a73073c-e502-4620-90c3-e1d8046af66e`.
- Work item `893fa1c2-ac31-4b0b-8d5e-6913a8fd6ec7`, `queued -> cancelled`; owner audit event `e1e8a812-6cdb-44bc-832e-3d4637e12ea6`.
- Goal `ecec7001-7d42-4ace-9da7-1371d5289a19`, `queued -> cancelled`; owner audit event `1fb51cb9-ab3d-4265-97aa-9ea85cb3967a`.

All read-only checks passed: immutable run identity preserved; exact final statuses present; all three owner status-change events present; original assignment, implementer reservation and two linked messages preserved; no task-result message or artifact directory created. The reservation remains stored by design. Since its linked work item is now terminal, `GoalTaskAssignmentLedger.reserve_agent` can reclaim it automatically on the next assignment. Do not delete the slot or repeat lifecycle transitions. The earlier script abort was a final-verification assertion mismatch after all three transition methods had returned successfully; it did not roll back the committed transitions.

### Qwen3 root cause and fix

The local diagnostic found Ollama 0.40.19 / `qwen3:1.7b` returned HTTP 200 and `done=true` but empty `message.content`, while using the output budget in its separate thinking field. A direct owner probe using `think: false` returned a 3-character final answer, no thinking content, and 3 output tokens.

PR [#186](https://github.com/ldc902/ai-business-ecosystem/pull/186), exact head `aa50fe072d027cc6ed6336a19ac3c172d40ff037`, implements `think: false`, preserves fail-closed behavior when final content is empty, and exposes only fixed sanitized adapter errors in the local CLI. Exact PR-head CI run [47191999174](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47191999174) passed 6/6 Ubuntu/macOS/Windows × Python 3.11/3.12 jobs; CodeQL plus Python, Actions, and JavaScript/TypeScript analyzers passed; commit-specific Pages preview passed. PR #186 is open, non-draft and mergeable, but unmerged. Its merge triggers public Cloudflare Pages publication; no action-specific approval for that publication has been given. Do not merge it on the basis of the PR #185 approval.

### Current next step

Test the exact PR #186 source revision locally with one new bounded, read-only Stage 94 cycle. Pin the source SHA to `aa50fe072d027cc6ed6336a19ac3c172d40ff037`; require a new run ID, provider/model snapshots in the reviewer inbox, artifact and manifest integrity, and an independent review result. Stop without retry on failure. Do not modify old run records, messages, artifacts, or SQLite manually. Keep `DEMO_MODE=true`, paid-provider dispatch disabled, generated-code execution disabled, and Railway staged/unapplied. No production worker/API, product onboarding, external publication, buyer contact, purchase, payout, or revenue is verified.


## Stage 94 third local run — 4 December 2026

The owner supplied a read-only SQLite/artifact diagnostic for run `b687c8f7-f610-4c44-9a4a-b877297f81d7`, pinned to source `aa50fe072d027cc6ed6336a19ac3c172d40ff037` on branch `local-validation/pr186-qwen3-20261204`, with Ollama `qwen3:1.7b`. Provider/model snapshots (`ollama_local` / `qwen3:1.7b`) reached the reviewer inbox. Task-result message `9a246a67-7d9a-4e60-89d9-484bc4fca540` was acknowledged; review message `eaf4f96a-233c-4f24-b3d5-966d5839fa3c` was recorded.

**Outcome: BLOCKED, not accepted.** Reviewer reported 11 findings, semantic assessment not configured, 0 criteria assessed, validation evidence not supplied, and owner acceptance not granted. Command exit code 0 only confirms the bounded CLI completed. Result artifact is 1,836 bytes, SHA-256 `6790c804c7878c4442866375b3c4b8656269b5eb7323f4a1dac3a93fb33d4287`; canonical manifest is 555 bytes, SHA-256 `4e7ed4b33de58061e7e5fb72e950dbbea98f5511d161d25666e6c0774548c196`. Manifest/run/provider/model/source/contract/result references and artifact bytes match. This establishes integrity and provenance only, not semantic correctness.

The generated result itself is unreliable: it repeats a stale instruction to run the command again and falsely claims `aa50fe0...` was merged into main. Cited workflows [47162071430](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47162071430) and [47162081112](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47162081112) actually belong to main SHA `793632a5e2273aa4a5bde4a30c9f15e7bb8b1398`, not the pinned local source. Do not repeat this Stage 94 task or treat its narrative as validated.

At the latest verification, PR #186 is still open/unmerged at `5de0f6d4970d8c18bdf309a15e996acf24539424`. It now forwards `--semantic-model` and `--validation-run-id`; five of six exact-head matrix jobs passed and macOS Python 3.11 was still queued; CodeQL and the three analyzers passed. PR #186 still requires separate owner approval before merge because merge triggers Cloudflare Pages publication.

Next work: finish exact-head checks; confirm a distinct local Ollama reviewer model and generate/inspect local validation evidence for the exact checked-out branch/SHA. Any later Stage 94 attempt must use a new task/goal contract and separate explicit owner authorization, never replay run `b687c8f7-...`. Semantic assessment is advisory, and local evidence is not signed CI attestation. Preserve all local records and artifacts. Continue to keep paid-provider dispatch and generated-code execution disabled; do not deploy, publish products, contact buyers, purchase, or move funds.


## Stage 94 task-input scope finding and current PR status — 4 December 2026

The owner-provided read-only diagnostic for run `b687c8f7-f610-4c44-9a4a-b877297f81d7` was further reconciled against the pinned source reader. The local command declared only `CONTINUE_HERE.md` as its `--path`. `GitWorkspaceReader` reads only its explicit tracked-Git-object allowlist; it does not inspect arbitrary repository files. The reader allows at most 12 files, 8,192 bytes per file and 24,576 bytes total. The model therefore received the handoff text but not the implementation source. Its result repeats the stale next-step instruction and is not a genuine source-code readiness analysis. The run and reviewer messages remain immutable historical evidence; do not replay them.

For a future, separately authorized bounded source analysis on PR #186, two suitable tracked inputs at head `5de0f6d4970d8c18bdf309a15e996acf24539424` are:
- `src/ai_company/workspace_reader.py`: 7,104 bytes.
- `tests/test_workspace_reader.py`: 3,928 bytes.
Both fit the reader's per-file and aggregate limits. A future task must name its actual code/test inputs and require file-specific findings; `CONTINUE_HERE.md` alone is not source scope.

The local validation-evidence runner intentionally refuses to start when Git reports untracked/modified files. Preserve the owner's local SQLite database, WAL/SHM sidecars, artifact directories, build metadata and all other local state. Never use `git clean`, reset, or deletion as a workaround. Repository ignore rules will be tightened only for known local runtime storage and generated metadata; inspect any remaining untracked path before excluding it.

### Live checks after prior checkpoint

- Main remains `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.
- PR #184 checkpoint branch reached commit `b2fea2610dcd522437c95a9b3f5794035d5a2288`; its exact-head six-platform CI, CodeQL, all three analyzers, and Pages Preview passed.
- PR #186 remains open/unmerged at `5de0f6d4970d8c18bdf309a15e996acf24539424`. After retrying only the cancelled macOS Python 3.11 job, five matrix jobs and all analyzers passed; the retried macOS Python 3.11 job was queued at the latest read. Pages Preview passed.
- Both PRs remain unmerged because merging either triggers a Cloudflare Pages publication outside the separately authorized scope. A Preview success is not AI API/worker production deployment.

**Next action:** finish the retried PR #186 macOS Python 3.11 job, complete the narrow input/ignore-rule corrections on the existing PR #186 branch, and update this checkpoint with the new exact head and checks. Do not execute another local run without a new task/goal contract and explicit owner authorization. No product onboarding, paid-provider use, generated-code execution, buyer contact, purchasing, payouts or production deployment is authorized.


## Current resume checkpoint — 4 December 2026 (post Stage 94 source-scope correction)

Verified main remains `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.

- PR #184 remains open/draft/unmerged at `e6b2871bfb730e0906693bc5469d88f0256ddc67`. Exact-head CI run [47201518250](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47201518250): five platform jobs passed, Windows Python 3.12 still running at the latest read. CodeQL [144594435532](https://github.com/ldc902/ai-business-ecosystem/runs/144594435532), all three analyzers [47201505131](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47201505131), and Pages Preview passed.
- PR #186 remains open/non-draft/unmerged at `79a452015bf90e452fb7ca0f169f19045262e6fd`, mergeable against main. Exact-head CI [47202109007](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47202109007) was still running across the six-platform matrix. CodeQL [144596477596](https://github.com/ldc902/ai-business-ecosystem/runs/144596477596), all three analyzers [47202095857](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47202095857), and Pages Preview passed.
- PR #186 changes include Qwen3 final-answer handling, semantic/validation option forwarding, ignore rules for root `/data/`, SQLite sidecars and `*.egg-info/`, README/status corrections, and direct tests of reader per-file (8,192-byte), aggregate (24,576-byte), and file-count (12-file) limits. These additions have not yet passed their own exact-head CI.
- A suitable narrow source-analysis allowlist at the current PR #186 head is `src/ai_company/workspace_reader.py` (7,104 bytes) and `tests/test_workspace_reader.py` (5,663 bytes), total 12,767 bytes. This assesses the workspace reader only, not whole-project or operational readiness.
- The original run `b687c8f7-f610-4c44-9a4a-b877297f81d7` remains blocked historical evidence, not accepted work. It used only `CONTINUE_HERE.md`, so the model did not receive implementation source. Preserve all local records and artifacts; do not repeat the run.

Both PRs remain unmerged because their merge workflows trigger public Cloudflare Pages publication and separate approval is not recorded. A Pages Preview is not an AI API/worker production deployment. Paid provider dispatch, generated-code execution, production deployment, product publication, buyer contact and financial actions remain disabled or owner-gated. Railway remains staged/unapplied.

**Next action:** recheck the exact-head six-platform CI for PR #186 and the remaining Windows job for PR #184; inspect any failures on the precise head. Do not launch a local task without a new task/goal contract and separate explicit owner authorization.


## 35. Exact-head review and validation-evidence preflight — 4 December 2026

### Live repository state at this checkpoint

- Main remains `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`; PR #185 is already integrated.
- PR #184 remains open/draft/unmerged. Its documentation branch is three commits behind current main (merge base `153addf21f599d62181faac79fb4ee633bffac46`). Its previous head `72363be7d7dee9d0295eb0cb0e366304ea1702cb` passed six-platform CI [47202558260](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47202558260), CodeQL, all three analyzers [47202547054](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47202547054), and Pages Preview. The compact handoff was rewritten to 6,114 UTF-8 bytes and committed as `76faffcf2815627edd36bfc4376b63f4e6c099cb`; exact checks must be re-fetched for this new head.
- PR #186 remains open, unmerged and mergeable against main. New head: `fd70ac06c19bdff3b20ee9c5612490da326e69ed`. Its previous head `79a452015bf90e452fb7ca0f169f19045262e6fd` passed all six OS/Python CI jobs, CodeQL, all three analyzers, and Pages Preview. The two new commits add a read-only validation-evidence preflight and regressions; exact-head checks are not yet verified green. The latest analyzer run [47204983430](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47204983430) was in progress at the first read.
- Both open PRs trigger public Cloudflare Pages publication when merged. The specific authorization for PR #185 does not extend to #184 or #186. Keep them open/unmerged absent separate approval. A Pages Preview is not evidence of an AI API/worker deployment.

### PR #186 code-review finding and correction

Source review found that the supervisor validated the syntax of `--validation-run-id` before bootstrap, but it did not verify that the referenced local bundle existed, was internally consistent, and matched the current checked-out branch/SHA until after inference and reviewer startup. That could waste a bounded run on an unusable or source-mismatched evidence bundle.

PR #186 now calls `LocalValidationEvidenceVerifier.verify()` before database-directory creation, model preflight, bootstrap, credential issuance or inference when the optional ID is supplied. It rejects invalid bundles and branch/SHA mismatches before those side effects. The reviewer retains its independent post-run verification to detect changes after preflight. Regression tests cover a matching bundle, a missing/invalid bundle, and a source mismatch. This evidence remains unsigned local context and cannot prove who executed tests or grant acceptance.

The existing safeguards remain: distinct model tag preflight; loopback-only Ollama/API; paid provider dispatch disabled; generated-code execution disabled; reviewer verdict blocked; owner approval separate. The semantic assessor is advisory only.

### Stage 94 historical result — no replay

Run `b687c8f7-f610-4c44-9a4a-b877297f81d7`, pinned to `aa50fe072d027cc6ed6336a19ac3c172d40ff037`, remains blocked and historical. The owner verified result/manifest byte integrity and provenance, but zero criteria were semantically assessed, validation evidence was not supplied, and owner acceptance was not granted. Its task input contained only `CONTINUE_HERE.md`, not implementation source; its generated result repeated stale instructions and made an incorrect merge claim. Preserve its run, messages, audit records and artifacts unchanged. Do not replay or re-review it.

### Next action and execution boundary

1. Verify all exact-head checks for PR #186 `fd70ac0...` and the updated PR #184 handoff commit `76faffc...`; inspect any failure on its exact SHA.
2. Keep both PRs unmerged pending action-specific approval for public Pages publication.
3. A future Stage 94 cycle requires a new goal/task contract, exact source SHA, explicit source/test allowlist, prepared exact-source validation bundle, and separate explicit owner authorization. The prior one-run authorization is exhausted.
4. Local SQLite, `.agent-artifacts/`, `.agent-validation/` and Ollama exist only on the owner's machine. The owner must run tasks requiring those local assets; GitHub Actions cannot inspect them. Preserve local state; never clean/reset or delete it to satisfy validation preconditions.
5. Continue to keep Railway staged/unapplied. No production worker/API, product launch, buyer contact, purchase, payout or revenue is verified.

## 36. Bounded Git output protection and exact-head Stage 94 fixes validated — 4 December 2026

### Live repository state

- Verified main remains `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`. PR #185 is integrated.
- PR #186 remains open, unmerged, non-draft and mergeable at exact head `88c3d74ec128ac45e272bc03178344397d010562`. It fixes Qwen3 final-answer extraction, adds early validation-bundle and checkout-SHA preflight, verifies independent local reviewer identity by content digest, sanitizes local adapter errors, and moves Git stdout collection to a bounded streaming helper.
- Exact-head PR CI [47214234383](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47214234383) passed all 6 Ubuntu/macOS/Windows × Python 3.11/3.12 jobs. Ubuntu Python 3.11 and 3.12 each reported 1,428 passed and 1 skipped. CodeQL and all three analyzers passed. Cloudflare Pages Preview passed for this exact SHA.
- The previous head `3e21b16d3ba279995422b9740d479156eefaab47` failed two Ubuntu jobs because the newly added invalid-UTF-8 test wrote literal ASCII escape characters instead of the intended invalid bytes. The fixture was corrected to write `0xff 0xfe` on `88c3d74...`; the current complete matrix is green. This was a test-fixture defect, not a production reader failure.
- At the validated PR #186 head, the bounded source-review inputs are `src/ai_company/workspace_reader.py` (6,892 bytes), `src/ai_company/bounded_git.py` (3,125 bytes), and `tests/test_workspace_reader.py` (7,887 bytes). Aggregate 17,904 bytes; each is below 8,192 and aggregate below 24,576. The focused workspace-reader suite has 13 tests, including streaming overflow, invalid UTF-8 and submodule gitlink rejection.
- PR #184 remains documentation-only (four existing documentation paths), open/draft/unmerged. Its latest checkpoint commit is `38d8277404596efbb031963526031e155ba6a927`; `CONTINUE_HERE.md` is 6,916 bytes. The branch is 38 commits ahead and 3 behind current main; merge base `153addf21f599d62181faac79fb4ee633bffac46`. Exact-head workflow [47215245995](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47215245995) is in progress. At the time of this checkpoint update, the new exact-head check listing had analyzers queued and Pages Preview building; do not infer docs-PR validation success until the six-platform matrix and all checks finish.
- Merging either open PR triggers public Cloudflare Pages publication. Separate action-specific approval is not recorded; PR #185's publication approval is not reused. Keep #184 and #186 open/unmerged. A Pages Preview is not an AI API/worker production deployment.

### Source and local-run boundary

- Initial source inspection at PR #186 head `88c3d74...` confirmed the reader verifies the active branch and full commit SHA, uses literal Git pathspecs, retrieves immutable Git blobs rather than working-tree files, rejects non-regular tree modes (including symlinks and submodules), enforces per-file and aggregate content caps, and requires strict UTF-8 with NUL-byte rejection.
- `bounded_git.py` drains stdout incrementally and retains at most the configured limit plus one byte before terminating the child. The 5-second timeout is per Git subprocess. Consider an overall multi-command deadline and explicit normal-path stdout closure as additional hardening before treating this reader as production infrastructure; these are review observations, not current CI failures.
- The historical owner-machine run `b687c8f7-f610-4c44-9a4a-b877297f81d7` remains **blocked, not accepted**: zero criteria assessed, validation evidence absent, 11 findings, no owner acceptance. Its input contained only `CONTINUE_HERE.md`, not implementation source; its result also included an incorrect merge claim. Artifact and manifest provenance match, but this is not semantic correctness or acceptance. Preserve its local ledger, messages, audit events and artifacts; never replay or re-review it.
- No new local run has been started. A further owner-machine task requires a new goal/task contract with explicit implementation-file inputs, exact clean checkout SHA, distinct local reviewer model if semantic review is enabled, and separate explicit owner authorization. Local SQLite, artifacts and Ollama remain accessible only on the owner's Windows machine.

### One next action

After PR #184's current exact-head workflow finishes, refresh its checks and preserve the final status in the checkpoint. Then the next technical acceptance task is a narrowly scoped, read-only source review of the three files above, using a new task contract and separate owner authorization for any owner-machine execution. Keep paid-provider dispatch and generated-code execution disabled; keep Railway staged/unapplied. No production worker/API, product launch, buyer contact, purchases, payouts or revenue are verified.

## 37. Bounded Git stdout lifecycle follow-up — 4 December 2026

### Live repository state

- Main remains `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`; PR #185 is integrated.
- PR #186 remains open, unmerged and mergeable. Latest branch head: `f707c393a4c187f4f163c116a4ac6797e553c18c`.
- The preceding PR #186 head `88c3d74ec128ac45e272bc03178344397d010562` passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs, CodeQL, the Python/JavaScript/TypeScript/Actions analyzers, and Cloudflare Pages Preview. Its Ubuntu logs each reported 1,428 passed and 1 skipped.
- A narrow source review found that `run_bounded_git` closed stdout during stuck-reader cleanup, but did not explicitly close the pipe after a normal successful read. The follow-up at `f707c393...` closes stdout after the drain thread finishes normally and adds `tests/test_bounded_git.py` to assert the behavior. This is a resource-lifecycle improvement; no production behavior or task contract was changed.
- Exact follow-up PR CI [47217020695](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47217020695) is pending/running at the latest read. CodeQL passed; Python analysis and the six-platform matrix are running/queued; Actions and JavaScript/TypeScript analyses passed; Cloudflare Pages Preview passed. Do not use the prior head's green matrix as validation of the follow-up.
- Current review/task files were re-fetched at the follow-up branch head: `workspace_reader.py` 6,892 bytes; `bounded_git.py` 3,339 bytes; `tests/test_workspace_reader.py` 7,887 bytes; `tests/test_bounded_git.py` 978 bytes. Aggregate 19,096 bytes; each file is below 8,192 bytes and aggregate below 24,576 bytes.
- PR #184 remains open/draft/unmerged and documentation-only. Its exact-head CI [47215574530](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47215574530) passed all six platform/Python jobs; CodeQL, all three analyzers and Pages Preview passed. The latest handoff checkpoint update will trigger a new validation cycle.
- Merging either PR triggers public Cloudflare Pages publication. Separate action-specific approval is not recorded; PR #185's approval is not reused. Keep #184 and #186 open/unmerged. A successful Pages Preview is not AI API/worker production deployment.

### Source-review findings and remaining hardening

- `GitWorkspaceReader.read` verifies the current branch and full source SHA before reading, uses literal Git pathspecs, reads immutable blobs by object SHA, rejects non-regular tree modes, rejects NUL-containing/binary data and invalid UTF-8, and enforces 12-file, 8,192-byte per-file and 24,576-byte aggregate bounds.
- `run_bounded_git` drains stdout incrementally, retains at most the configured output cap plus one byte, terminates the child on overflow, and applies a five-second timeout per Git subprocess. The new change explicitly closes stdout after the normal drain path.
- The timeout is per subprocess, not one total deadline for the complete multi-file read. An overall monotonic deadline across a whole `GitWorkspaceReader.read` call could be considered as a future hardening task; do not silently widen scope before a separate review identifies the desired total budget.
- The source-bound review itself has not been run by the local ecosystem. Reading these files through GitHub for this review is not equivalent to a local Stage 94 task execution, semantic acceptance, or owner approval.

### Historical local result and next action

The owner-machine run `b687c8f7-f610-4c44-9a4a-b877297f81d7` remains blocked historical evidence: zero criteria assessed, no validation evidence, 11 findings and no owner acceptance. Its task input included only `CONTINUE_HERE.md`, not implementation source; its generated result also included an incorrect merge claim. Preserve its SQLite rows, work-item/goal history, messages, audit events and artifacts. Never replay or re-review it.

**Next action:** finish exact-head validation for PR #186 at `f707c393...`, then complete a read-only source review of the four measured files. Any owner-machine task still requires a new goal/task contract, exact clean checkout SHA, explicit implementation-file inputs and separate explicit owner authorization. Keep paid-provider dispatch and generated-code execution disabled; keep Railway staged/unapplied. No production worker/API, product launch, buyer contact, purchase, payout or revenue is verified.

## 38. Shared workspace-read deadline and exact-source review handoff — 4 December 2026

### Live PR and validation state

- Main remains `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`; PR #185 is integrated.
- PR #186 remains open, unmerged and mergeable at `12f677d28f5c791b3f0090bc7536984a19a1aaad`.
- This PR adds a 30-second monotonic deadline across the complete `GitWorkspaceReader.read` operation, while retaining a maximum five-second timeout for each Git subprocess. The bounded helper incrementally drains stdout, captures at most the configured output limit plus one byte, terminates the child on overflow/timeout, and closes stdout after normal completion.
- It adds regression tests for normal stdout closure, per-command timeout and termination, and expiry of the overall workspace-read deadline before another Git call can begin. Existing workspace reader tests cover exact branch/SHA pinning, Git-object-only reads, allowlist path safety, symlink/submodule/binary/UTF-8 rejection, output/file/count/aggregate bounds and the literal-pathspec case.
- Exact-head PR CI [47217926063](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47217926063) passed five of six matrix jobs at the latest read: Ubuntu Python 3.11/3.12, macOS Python 3.11/3.12 and Windows Python 3.11. Windows Python 3.12 remains in progress, with no failure reported. The four Ubuntu/macOS jobs each reported 1,431 passed and 1 skipped; Windows Python 3.11 completed successfully (its count was not separately retrieved).
- CodeQL, all three analyzers, and Cloudflare Pages Preview passed on PR #186's exact current head. Do not mark the matrix complete until the Windows Python 3.12 job passes.
- The five current source/test task inputs at PR #186 head have been remeasured: `workspace_reader.py` 7,611 bytes; `bounded_git.py` 3,641 bytes; `test_workspace_reader.py` 7,887 bytes; `test_bounded_git.py` 2,197 bytes; `test_workspace_reader_deadline.py` 799 bytes. Aggregate 22,135 bytes. Each file is below 8,192 bytes and aggregate below 24,576 bytes.
- PR #184 remains open/draft/unmerged and documentation-only. Its prior head `98bd1ec88519281db15859b19f58f021ca50c27c` passed all six matrix jobs in CI [47217307008](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47217307008), CodeQL, all three analyzers, and Pages Preview. The compact handoff has since been refreshed in commit `6fb0dc2ac09c1b2f2bf7f33cba2446b8e8f5408d` (6,769 bytes), which starts a new docs-branch validation cycle.
- Merging either PR triggers public Cloudflare Pages publication. Separate action-specific approval is not recorded; PR #185's approval is not reused. Keep both PRs open/unmerged. A Pages Preview is not an AI API/worker production deployment.

### Exact local task input scope — prepare only, do not execute

The current `ai-ecosystem-local-run` CLI accepts repeated `--path` values (up to ten) and repeated `--criterion` values (up to ten). This makes it possible to supply the five bounded source/test files as explicit task inputs; do not repeat the earlier mistake of passing only this handoff file.

A candidate read-only objective is: “Review the exact pinned workspace-reader and bounded-Git source and tests. Do not edit files, execute arbitrary commands, access the network, alter the database, or claim whole-ecosystem readiness. Tie each finding to named source/test functions, separate verified facts from assumptions, and identify the smallest safe next step.”

The five file paths and latest measured aggregate (22,135 bytes) are recorded above. Any future local task still requires a new goal/task contract, exact clean checkout branch/SHA, explicit five-file allowlist, separate explicit owner authorization and a locally prepared validation-evidence bundle for the same SHA if that evidence is required. Before owner execution, inspect `git status --short --untracked-files=all`; never clean/reset/delete local state. Semantic reviewer configuration is optional and advisory; if enabled for a local Ollama implementer, verify a distinct installed model by digest. No new local task has been started or authorized in this work.

### Historical local run — preserve and do not replay

Run `b687c8f7-f610-4c44-9a4a-b877297f81d7` remains blocked: zero criteria assessed, validation evidence absent, 11 findings, and no owner acceptance. Its task included only `CONTINUE_HERE.md`, not implementation files, and the output contained an incorrect merge claim. Preserve the run, work item/goal, local SQLite records, messages, audit events and artifacts. The GitHub source review is not a local run, semantic acceptance, or owner approval.

### Next action

Finish exact-head Windows Python 3.12 CI for PR #186. If it passes, record the fully green state in the handoff, then prepare—not execute—the new five-file, read-only local task contract. The owner must separately authorize any new local run. Keep paid-provider dispatch and generated-code execution disabled; keep Railway staged/unapplied. No production worker/API, product launch, buyer contact, purchase, payout or revenue is verified.

## 39. PR #186 shared-deadline matrix fully green — 4 December 2026

### Exact code-head validation

- Main remains `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`; PR #185 remains integrated.
- PR #186 remains open, unmerged and mergeable at `12f677d28f5c791b3f0090bc7536984a19a1aaad`.
- Exact-head PR CI [47217926063](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47217926063) completed successfully: all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed.
- Every matrix log reports **1,431 passed, 1 skipped**. The Windows Python 3.12 job—the last outstanding job in the prior checkpoint—also passed.
- CodeQL passed with no new alerts in code changed by the PR. Python, JavaScript/TypeScript, and Actions analyzers all passed. Cloudflare Pages Preview succeeded for this exact head.
- The code adds a 30-second monotonic deadline shared across the entire `GitWorkspaceReader.read` operation and keeps a five-second maximum wait for each Git subprocess. `run_bounded_git` streams output with a strict cap, terminates on overflow/timeout, and closes stdout after normal completion. Regression tests cover normal pipe closure, command timeout/termination, and overall deadline expiration.
- Current five source/test inputs at the exact head: `workspace_reader.py` 7,611 bytes; `bounded_git.py` 3,641 bytes; `test_workspace_reader.py` 7,887 bytes; `test_bounded_git.py` 2,197 bytes; `test_workspace_reader_deadline.py` 799 bytes. Aggregate 22,135 bytes; each file is below 8,192 bytes and aggregate below 24,576 bytes.
- The five-file GitHub source review is still only a source inspection. No local Stage 94 task, semantic acceptance, or owner approval has been performed.

### Documentation checkpoint and publication gate

- PR #184 remains open, draft, unmerged and documentation-only (four existing document paths). Before the latest checkpoint commit, docs head `98bd1ec88519281db15859b19f58f021ca50c27c` passed exact-head CI [47217307008](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47217307008) 6/6, CodeQL, all three analyzers, and Pages Preview.
- The compact handoff update was committed as `ee7692e34cdf75551cf87dfa86768dac073a7b43`, measured 6,859 bytes, below the 8,192-byte limit. This commit triggers a fresh PR #184 validation cycle; exact-head CI/security results must be re-fetched before claiming it green.
- The project-state log now has this append-only Addendum 39; earlier history remains unchanged.
- Both PRs remain unmerged because merging either triggers public Cloudflare Pages publication. No separate action-specific publication approval exists; PR #185's approval is not reused. A Preview success is not an AI API/worker production deployment.

### Next local review task — preparation only

The local CLI at current PR #186 code head accepts repeated `--path` values, up to ten, and repeated `--criterion` values, up to ten. The next candidate is a read-only review of all five measured files, with findings tied to named functions/tests and verified facts separated from assumptions. Do not pass only `CONTINUE_HERE.md`; that was the source-scope defect in historical run `b687c8f7...`.

Any owner-machine attempt still requires a new goal/task contract, exact clean checkout branch/SHA, explicit five-file input allowlist, separate explicit owner authorization, and an exact-source local validation bundle if required. Inspect `git status --short --untracked-files=all` before an authorized local action; do not clean/reset/delete owner data. Semantic review is optional and advisory; if used for a local Ollama implementer, confirm a distinct installed reviewer model by content digest. No new local run has been started or authorized.

### Historical local outcome and operating boundary

The owner-machine run `b687c8f7-f610-4c44-9a4a-b877297f81d7` remains blocked and immutable: zero criteria assessed, validation evidence absent, 11 findings, no owner acceptance. Its task named only `CONTINUE_HERE.md`, not implementation source, and its response included an incorrect merge claim. Preserve its local SQLite rows, run/work-item/goal history, messages, audit events and artifacts. Never replay or re-review it.

Paid-provider dispatch and generated-code execution remain disabled; Railway remains staged/unapplied. No production AI worker/API, product launch, buyer contact, purchase, payout or revenue is verified. Keep PR #184 and #186 open/unmerged pending separate Pages publication approval.

## 40. Inter-command shared-deadline regression added — 4 December 2026

### Code branch

- PR #186 remains open, unmerged and mergeable. Latest head: `a8667c954b923523e20c541b0a87c47ab66b3657`.
- Prior exact head `12f677d28f5c791b3f0090bc7536984a19a1aaad` passed exact-head CI [47217926063](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47217926063) **6/6** Ubuntu/macOS/Windows × Python 3.11/3.12 jobs; all six logs reported 1,431 passed and 1 skipped. CodeQL, all three analyzers and Cloudflare Pages Preview passed.
- The new commit adds a second test to `tests/test_workspace_reader_deadline.py`. It proves a read stops before starting its next Git tree command when the shared deadline expires after the initial branch and SHA commands have succeeded. The earlier test covers expiry before the first Git invocation.
- This is a test-only extension to the already green 30-second shared workspace deadline and five-second per-command timeout. Its exact-head checks must be fetched separately; the preceding commit's green state does not validate it.
- Five source/test files remain under context limits at the pre-test-expansion sizes except the deadline test, now 1,795 bytes: `workspace_reader.py` 7,611 bytes; `bounded_git.py` 3,641 bytes; `test_workspace_reader.py` 7,887 bytes; `test_bounded_git.py` 2,197 bytes; `test_workspace_reader_deadline.py` 1,795 bytes. Aggregate 23,131 bytes; each file is below 8,192 and aggregate below 24,576.
- The local CLI permits repeating `--path` values, up to ten, so the future read-only task can provide all five explicit code/test inputs. This task is prepared only; no owner-local run is authorized or started.

### Documentation branch and fresh validation

- PR #184 remains open/draft/unmerged and documentation-only. Latest compact handoff commit was updated to `ff0686f39cb0815f1c506321e1fae50b62383d1c` (6,970 bytes). This new checkpoint is being appended to the same branch; its commit will trigger another docs validation run.
- Previous docs head `98bd1ec88519281db15859b19f58f021ca50c27c` passed exact-head CI [47217307008](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47217307008) 6/6, CodeQL, all three analyzers and Pages Preview.
- The immediately preceding docs checkpoint commit `264aa374a001bd6680e6db57f183b003b7480665` had a fresh CI cycle starting, but its checks should be re-fetched for the final head rather than inferred from earlier green checks.
- Preserve the append-only state log. Current verified main remains `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.

### Next action and safety

1. Re-fetch PR #186 CI/security for exact head `a8667c954b923523e20c541b0a87c47ab66b3657`; inspect its fresh six-platform matrix and security results.
2. Re-fetch PR #184's exact-head checks after the latest checkpoint commits.
3. After PR #186 is green, conduct the read-only five-file review using named code/test evidence. A future owner-local task requires a new goal/task contract, exact clean checkout SHA, explicit five-file allowlist and separate explicit owner authorization. Preserve local SQLite, audit history and artifacts; never replay `b687c8f7...`.
4. Keep paid-provider dispatch and generated-code execution disabled; keep Railway staged/unapplied. No production AI worker/API, product launch, buyer contact, purchase, payout or revenue is verified. Both PRs remain open/unmerged until separate approval for the Pages publication side effect exists.

## 41. Post-command deadline rejection and latest validation cycle — 4 December 2026

### PR #186 current code head

- PR #186 remains open, unmerged and mergeable at `59310b812e6e4d1ed62d3df01c53244332870a6d`.
- `GitWorkspaceReader.read` now checks its shared 30-second monotonic deadline before and after every bounded Git invocation. A command result returned at or after the deadline is rejected; no later Git command is dispatched. The per-command wait remains capped at five seconds.
- A new regression test, `test_workspace_reader_rejects_git_result_returned_after_shared_deadline`, complements the tests for expiry before the first Git command and between successful branch/SHA checks and the next tree read.
- Exact-head CI [47219985617](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47219985617) is running on this latest code commit. At the latest read, all six matrix jobs were in the test phase with no failures reported. CodeQL, all three analyzers and Cloudflare Pages Preview passed; re-fetch matrix results before marking the commit validated.
- The preceding head `12f677d28f5c791b3f0090bc7536984a19a1aaad` had passed all six matrix jobs, each reporting 1,431 passed and 1 skipped, as well as CodeQL, all three analyzers and Pages Preview. The intermediate `a8667c9...` matrix was superseded/cancelled before full completion; do not use it as validation.
- The five current source/test files were remeasured: `workspace_reader.py` 7,779 bytes; `bounded_git.py` 3,641 bytes; `test_workspace_reader.py` 7,887 bytes; `test_bounded_git.py` 2,197 bytes; `test_workspace_reader_deadline.py` 2,526 bytes. Aggregate 24,030 bytes, below the 24,576-byte total and with every file below 8,192 bytes.

### PR #184 current documentation checkpoint

- PR #184 remains open/draft/unmerged and documentation-only. The compact handoff was refreshed and committed as `b90fd8e8f00e44506ad86a20eac7ddbd17425691`, 7,291 bytes. This supersedes the earlier handoff status and records the new code head plus the fresh validation run.
- The docs PR head immediately before the new handoff commit was `2a82268cd4efd67db60e5f0fda167756622c452a`. CI [47219719960](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47219719960) was still in progress at the last read: both Ubuntu jobs passed, both Windows jobs were still running, and both macOS jobs had queued/cancelled states. CodeQL, all three analyzers and Pages Preview passed. The new handoff commit `b90fd8...` triggers another exact-head validation cycle; do not reuse older docs checks for it.
- PR #184 remains 43 commits ahead and 3 behind main at its pre-refresh docs head; merge base is `153addf21f599d62181faac79fb4ee633bffac46`. Recompute against live main before any future merge.

### Source review and local execution boundary

The proposed local review must name all five measured source/test inputs, using repeated `--path` flags. Review exact branch/SHA pinning; literal allowlist path handling; immutable Git-object reads; symlink, submodule, binary, NUL and invalid UTF-8 rejection; per-file, aggregate and file-count limits; incremental stdout cap and process termination; stdout closure; the five-second per-command cap; and pre-/post-command checks against the 30-second overall deadline. Tie each finding to named source/test functions. Do not edit source or claim whole-project/production readiness.

No new owner-local task has been run or authorized. Any future local task requires a new goal/task contract, exact clean checkout SHA, explicit five-file scope and separate explicit owner authorization; prepare exact-source validation evidence separately if needed. Preserve local SQLite, audit events, messages and artifacts. Never replay historical run `b687c8f7-f610-4c44-9a4a-b877297f81d7`.

Both PRs remain open and unmerged because merging either triggers public Cloudflare Pages publication; separate approval is not recorded. Paid-provider dispatch and generated-code execution remain disabled; Railway remains staged/unapplied. No production AI worker/API, product launch, buyer contact, purchase, payout or revenue is verified.

## 42. Final post-command deadline regression and live CI state — 4 December 2026

### PR #186 latest source and validation

- PR #186 remains open, unmerged and mergeable at `59310b812e6e4d1ed62d3df01c53244332870a6d`.
- `GitWorkspaceReader.read` applies a shared 30-second monotonic deadline across its whole operation. Its Git wrapper checks remaining time before every subprocess and checks again after the subprocess returns; results returned after the deadline are rejected. Each subprocess wait is capped at five seconds.
- `tests/test_workspace_reader_deadline.py` now has three focused cases: deadline expires before the first Git call; expires between successful branch/SHA checks and the next tree read; or expires while the first Git command is returning, in which case the result is rejected and no next Git call is started.
- The previous head `12f677d28f5c791b3f0090bc7536984a19a1aaad` passed exact-head CI [47217926063](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47217926063) 6/6 across Ubuntu/macOS/Windows × Python 3.11/3.12, with all six logs reporting 1,431 passed and 1 skipped; CodeQL, all three analyzers and Pages Preview passed.
- Intermediate head `a8667c954b923523e20c541b0a87c47ab66b3657` had a matrix run superseded/cancelled before all jobs completed. Do not cite it as green.
- The latest exact-head CI [47219985617](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47219985617) is in progress on `59310b8...`. At the latest read, all six platform jobs were in progress; no failures were reported. CodeQL, Python, JavaScript/TypeScript and Actions analyzers passed, as did Cloudflare Pages Preview. Re-fetch the six exact-head jobs before claiming this latest source passed.
- The five source/test inputs have these measured sizes: `workspace_reader.py` 7,779 bytes; `bounded_git.py` 3,641 bytes; `test_workspace_reader.py` 7,887 bytes; `test_bounded_git.py` 2,197 bytes; `test_workspace_reader_deadline.py` 2,526 bytes. Aggregate 24,030 bytes; each file is below 8,192 bytes and aggregate below 24,576 bytes.

### PR #184 latest documentation checkpoint

- PR #184 remains open, draft, unmerged and documentation-only. Compact handoff latest commit: `06eb4423deafde49507119efccd25bcea9313f44`, 7,394 bytes (below 8,192). Append-only project-state log was updated at `ddbfcd9...` with Addendum 41; this Addendum 42 will become the next state commit.
- The last completed docs-head validation was for `98bd1ec...`, CI [47217307008](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47217307008), all six jobs green with CodeQL, all three analyzers and Pages Preview.
- PR #184's previous docs head `2a82268...` triggered CI [47219719960](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47219719960); at the latest read it was incomplete and some matrix jobs were cancelled or still running. The current docs branch has advanced beyond that commit; use its new exact-head workflow rather than relying on earlier docs checks.
- Latest source-of-truth compact handoff at `06eb442...` identifies current code head `59310b8...`, five task input sizes, and both CI blockers accurately.

### Execution boundary and next action

The GitHub source review is not a local Stage 94 execution, semantic acceptance, or owner approval. A future owner-local run requires a new goal/task contract, exact clean checkout branch/SHA, explicit five-file allowlist, separate explicit owner authorization, and an exact-source validation bundle if required. The local CLI allows repeated `--path` flags; do not repeat the old `CONTINUE_HERE.md`-only mistake. Preserve all SQLite, audit and artifact state; never replay `b687c8f7...`.

**Next action:** finish exact-head CI [47219985617](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47219985617) on PR #186 head `59310b8...`, then refresh PR #184's newly triggered docs checks. Keep both PRs open/unmerged because separate approval for their public Cloudflare Pages publication side effect is not recorded. Paid-provider dispatch and generated-code execution remain disabled; Railway stays staged/unapplied. No production worker/API, product launch, buyer contact, purchase, payout or revenue is verified.

## 43. Latest deadline-enforcement revision fully validated — 4 December 2026

### PR #186 exact-head validation complete

- PR #186 remains open, unmerged and mergeable at `59310b812e6e4d1ed62d3df01c53244332870a6d`.
- Exact-head PR CI [47219985617](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47219985617) completed successfully: **6/6** Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed.
- Every matrix job log reports **1,433 passed, 1 skipped** (two warnings).
- CodeQL passed with no new alerts in changed code; Python, JavaScript/TypeScript and Actions analyzers all passed; Cloudflare Pages Preview passed.
- The shared 30-second monotonic deadline is checked before and after every bounded Git subprocess. Late-returning results are rejected. Each subprocess has a five-second cap. Three regression tests cover deadline expiry before Git, between commands, and after a command returns beyond the deadline.
- The five review/task input files remain measured at 24,030 bytes aggregate: `workspace_reader.py` 7,779; `bounded_git.py` 3,641; `test_workspace_reader.py` 7,887; `test_bounded_git.py` 2,197; `test_workspace_reader_deadline.py` 2,526. Every file is below 8,192 bytes and aggregate below 24,576.

### PR #184 documentation checkpoint

- PR #184 remains open/draft/unmerged and documentation-only. The compact handoff is now updated as commit `b943282928e1e14a396835d6b1d5b7761e880c4c`, 7,457 bytes.
- The prior docs head `1b124caa3c6671f9f216288ec6520809410db103` had a current validation run [47220460424](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47220460424) in progress: both Ubuntu jobs passed, both Windows jobs were running, macOS jobs queued, CodeQL and all three analyzers passed, and Pages Preview passed. The newer handoff commit triggers another docs-branch validation cycle; re-fetch exact-head checks before claiming it passed.
- The historical project-state log remains append-only. Earlier blocked local run records and all prior audit history remain unchanged.

### Next action and operating boundary

After the new PR #184 handoff commit passes its exact-head checks, the next technical task remains a read-only five-file source review using repeated `--path` values. The local CLI permits up to ten explicit paths; do not repeat the historical handoff-only input. This review has not been run locally. A future owner-machine run requires a new goal/task contract, exact clean checkout SHA, explicit five-file scope and separate explicit owner authorization.

Preserve local SQLite, messages, audit events and artifacts; never replay run `b687c8f7-f610-4c44-9a4a-b877297f81d7`. Paid-provider dispatch and generated-code execution remain disabled; Railway stays staged/unapplied. Both PRs remain open and unmerged because public Cloudflare Pages publication on merge lacks separate action-specific approval. No production worker/API, product launch, buyer contact, purchase, payout or revenue is verified.

## 44. Immutable Git object-read hardening — 4 December 2026

### PR #186 exact source and current validation

- PR #186 remains open, unmerged and mergeable at `040634d825f05d81f4afd86b57e4de9b26ace346`.
- A source review found that Git replacement refs and partial-clone lazy fetching could undermine the intended "read this exact local Git object only" behavior. Git uses replacement refs by default unless disabled, and may lazily fetch missing promisor objects unless prohibited.
- `run_bounded_git` now creates a sanitized child environment: inherited `GIT_*` variables are removed (including repository/object-directory overrides), `GIT_NO_REPLACE_OBJECTS=1` and `GIT_NO_LAZY_FETCH=1` are set, optional locks are disabled, and system/global configuration is excluded. The process continues to use `shell=False`, bounded stdout streaming, timeout and pipe cleanup.
- A new regression test, `test_bounded_git_isolates_repository_and_object_resolution_environment`, sets inherited repository/object override variables and asserts they do not reach the child while the mandatory hardening flags do.
- Exact-head CI [47222409067](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47222409067) is running for this change. Latest read: Ubuntu Python 3.11/3.12 and macOS Python 3.12 passed; macOS Python 3.11 and both Windows jobs were still in progress. CodeQL, Python, JavaScript/TypeScript and Actions analyzers passed; Cloudflare Pages Preview passed. Re-fetch all six matrix jobs before calling this head green.
- The preceding code commit `bb6881b...` only removed duplicate deadline tests and has not been used as validation for this environment hardening.

### Source-context budget and next local task

The five-file combined input now totals 26,824 bytes, above the reader's 24,576-byte aggregate cap. The viable focused four-file local task is 18,937 bytes:
- `src/ai_company/workspace_reader.py`: 7,935 bytes.
- `src/ai_company/bounded_git.py`: 4,218 bytes.
- `tests/test_bounded_git.py`: 4,096 bytes.
- `tests/test_workspace_reader_deadline.py`: 2,688 bytes.

The larger `tests/test_workspace_reader.py` is 7,887 bytes and was separately inspected through GitHub. It covers exact branch/SHA behavior, immutable Git-object reads, unsafe allowlist paths, symlink/submodule rejection, binary/invalid UTF-8 rejection, file/count/aggregate bounds, literal pathspec handling and streaming output overflow. It is intentionally omitted from the four-file local model bundle; do not claim the local model reviewed it.

The future local task remains read-only. Its acceptance criteria should ask for the exact Git child environment and subprocess argv, replacement-ref and lazy-fetch controls, source SHA/branch verification, literal allowlist path handling, tree-mode checks, byte/file/deadline bounds, and the specific regression tests. The model must distinguish code it can see from the omitted workspace-reader test module.

### PR #184 documentation branch

- PR #184 remains documentation-only, open/draft/unmerged. The compact handoff was refreshed at `ce024e8514c38c9e06c4f0aadf144ce7ef35fe29`; the historical Stage 94 review UUID was corrected.
- Exact-head CI [47221176505](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47221176505) passed all six platform/Python jobs; CodeQL, all three analyzers and Pages Preview passed. This latest documentation refresh will trigger a new validation run.
- Main remains `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.

### Execution and publication boundaries

No new local task was run or authorized. Any owner-local run requires a new goal/task contract, a clean exact-SHA checkout, the four explicit source inputs and separate explicit owner authorization. Preserve SQLite, audit records, messages and artifacts. Never replay `b687c8f7-f610-4c44-9a4a-b877297f81d7`.

Both PRs remain unmerged: merge triggers public Cloudflare Pages publication and separate action-specific approval is not recorded. Paid-provider dispatch and generated-code execution remain disabled; Railway remains staged/unapplied. No production worker/API, product launch, buyer contact, purchase, payout or revenue is verified.

## 45. Supervisor checkout-discovery Git environment isolation — 4 December 2026

### Current code branch

- PR #186 latest head: `600a39411b9902e1dd97f90cef00037dee6f6c68`; open, unmerged and mergeable.
- The new `isolated_git_environment()` helper centralizes the child environment used by bounded Git commands. It removes inherited `GIT_*` overrides and sets `GIT_NO_REPLACE_OBJECTS=1`, `GIT_NO_LAZY_FETCH=1`, `GIT_OPTIONAL_LOCKS=0`, `GIT_CONFIG_NOSYSTEM=1`, and `GIT_CONFIG_GLOBAL=os.devnull`.
- The local supervisor's three checkout-discovery calls (`rev-parse --show-toplevel`, `symbolic-ref --short HEAD`, and `rev-parse --verify HEAD^{commit}`) now use the same isolated environment. This closes a separate pre-reader redirect path from the parent shell.
- Regression test `test_repository_identity_ignores_inherited_git_environment` injects fake `GIT_DIR`, `GIT_WORK_TREE`, and `GIT_OBJECT_DIRECTORY` variables and verifies all three identity calls receive the isolated environment and the explicit replacement/lazy-fetch controls.
- Exact-head CI [47223281027](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223281027) is running on `600a394...`. At the last read all six matrix jobs were active; CodeQL, Actions and JavaScript/TypeScript analysis passed; Python analysis and Pages Preview were in progress. Re-fetch all six test jobs and all checks before claiming this head green.
- The preceding head `040634d...` had its CodeQL and Pages Preview checks pass; Ubuntu/macOS/Windows job results from that prior head do not validate the supervisor-discovery extension.

### Four-file local source review scope

The current focused four-file bundle is 18,999 bytes: `workspace_reader.py` 7,935; `bounded_git.py` 4,280; `test_bounded_git.py` 4,096; `test_workspace_reader_deadline.py` 2,688. Every file is below 8,192 bytes and aggregate below 24,576.

The larger `tests/test_workspace_reader.py` (7,887 bytes), `src/ai_company/local_stack_cli.py` (27,963 bytes), and `tests/test_local_stack_cli.py` (31,098 bytes) were separately inspected through GitHub but are excluded from the local model task context. The local model must not claim to have reviewed them. The supervisor-discovery call-site change is validated by CI test code but not included in the four-file local source-review bundle.

### PR #184 documentation branch

- PR #184 remains open/draft/unmerged. Latest compact handoff commit: `fbfe36f241046ec017af7a9900c0df8147b2c4ac`, 7,726 bytes.
- Prior docs head `b0df3ba...` had its dynamic documentation validation successful but exact-head PR checks were still in progress: Ubuntu Python 3.11/3.12 and macOS Python 3.11 passed; Windows jobs were in progress; macOS Python 3.12 queued; CodeQL and all analyzers passed; Pages Preview was building. The current documentation commit triggers another fresh validation run.

### Next action and safety

Re-fetch exact-head CI [47223281027](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223281027) for PR #186 and the fresh docs-branch workflow after the next checkpoint commit. If code CI passes, prepare the four-file read-only task contract but do not execute it locally without a new goal/task contract, exact clean checkout SHA, explicit four-file inputs and separate owner authorization.

Preserve historical run `b687c8f7-f610-4c44-9a4a-b877297f81d7` and all SQLite, audit, message and artifact state; never replay it. Paid-provider dispatch and generated-code execution remain disabled; Railway remains staged/unapplied. Both PRs remain open/unmerged because public Pages publication approval is not recorded. No production worker/API, product launch, buyer contact, purchase, payout or revenue is verified.

## 46. Exact supervisor Git-isolation validation status — 4 December 2026

### PR #186 current head and checks

- PR #186 remains open, unmerged and mergeable at `600a39411b9902e1dd97f90cef00037dee6f6c68`.
- The shared `isolated_git_environment()` helper is now used by both bounded Git object reads and `local_stack_cli._repository_identity` for all three checkout-discovery commands. It removes inherited `GIT_*` values, disables replacement refs and lazy fetch, disables optional locks, and excludes system/global config.
- Test `test_repository_identity_ignores_inherited_git_environment` injects `GIT_DIR`, `GIT_WORK_TREE`, and `GIT_OBJECT_DIRECTORY`; it verifies all three supervisor Git calls receive the isolated environment.
- Exact-head CI [47223281027](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223281027) is in progress. Latest read: Ubuntu Python 3.11/3.12 and macOS Python 3.11/3.12 passed; both Windows jobs remain active. CodeQL, Python, JavaScript/TypeScript and Actions checks passed; Pages Preview was still building. Re-fetch Windows jobs and Pages before marking the new head green.
- The focused four-file model review bundle is 18,999 bytes: `workspace_reader.py` 7,935; `bounded_git.py` 4,280; `test_bounded_git.py` 4,096; `test_workspace_reader_deadline.py` 2,688. The larger `tests/test_workspace_reader.py`, `local_stack_cli.py`, and `test_local_stack_cli.py` were inspected separately and are not part of the local model bundle.
- PR #186's exact-current-head CI and new regression evidence remain mandatory before any later approval or merge consideration.

### PR #184 current docs-head validation

- PR #184 remains open, draft, unmerged and documentation-only at head `39b022c8b0f7356ca952f659a69d1d1cc9fc482a`.
- Current PR workflow [47223576033](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223576033) is pending; dynamic validation [47223564150](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223564150) is running.
- At the latest read, CodeQL was **neutral** with a configuration warning: the Python default setup present on main was not found on the PR ref. This is not a code-scanning success result. Actions and JavaScript/TypeScript analyzers passed; Python analysis and Pages Preview remained in progress; the six matrix jobs had not yet been allocated. Re-fetch all checks before claiming docs validation.
- The prior docs head `5328cf4...` passed exact-head CI [47221176505](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47221176505) 6/6 plus CodeQL, all three analyzers and Pages Preview. That result does not establish the latest `39b022c...` docs head.

### Handoff and local-execution boundary

- Compact handoff now points to the current code head and docs head in commit `92a0c0cfdd39b1ff646f0e7f39f0cad1bb6f44ba`, 7,906 bytes (below the 8,192-byte reader limit). This project-state append will trigger another docs validation cycle.
- No new local Stage 94 task has been started or authorized. Any future local task requires a new goal/task contract, exact clean checkout SHA, explicit four-file scope and separate explicit owner authorization. Preserve SQLite, audit logs, messages and artifacts; never replay `b687c8f7-f610-4c44-9a4a-b877297f81d7`.
- Both PRs remain unmerged because merge triggers public Cloudflare Pages publication and separate action-specific approval is not recorded. Paid-provider dispatch and generated-code execution remain disabled; Railway remains staged/unapplied. No production worker/API, product launch, buyer contact, purchase, payout or revenue is verified.

## 47. Supervisor Git isolation fully matrix-validated — 4 December 2026

### PR #186 current code head and exact-head validation

- PR #186 remains open, unmerged and mergeable at `600a39411b9902e1dd97f90cef00037dee6f6c68`, based on main `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.
- Exact-head CI [47223281027](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223281027) completed successfully: **6/6** Ubuntu/macOS/Windows × Python 3.11/3.12 test jobs passed.
- Each of the six test logs reports **1,435 passed, 1 skipped, 2 warnings**.
- CodeQL passed with no new alerts. Python, JavaScript/TypeScript and Actions analyzers all passed.
- Cloudflare Pages Preview remains in progress at the latest read. It is the only outstanding check on PR #186; the code matrix and security checks are complete.
- `isolated_git_environment()` strips inherited `GIT_*` values, disables replacement refs and lazy fetching, optional locks, and system/global Git config. It is used for both bounded object reads and the supervisor's three initial checkout identity calls. The latter are covered by `test_repository_identity_ignores_inherited_git_environment`.
- The shared 30-second monotonic workspace-read deadline and five-second per-Git-command cap remain in place, with checks before/after commands and after final output processing.

### PR #184 current docs-head state

- PR #184 remains open, draft, unmerged, and documentation-only (four changed paths). Its current head is `816e2761161a0c801143e19b470ddfc0f54e367e`, targeting `main`. The PR base snapshot is `153addf21f599d62181faac79fb4ee633bffac46`; compared with current main, the docs branch is 62 commits ahead and 3 behind with that merge base.
- Dynamic validation [47224540084](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47224540084) succeeded.
- Exact-head checks report CodeQL success with no new alerts, plus Python, JavaScript/TypeScript and Actions analyzers passed.
- PR matrix [47224549990](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47224549990) is still in progress: Ubuntu Python 3.11 and 3.12 passed; Windows Python 3.11/3.12 are running; macOS Python 3.11/3.12 are queued.
- Cloudflare Pages Preview is still building for this docs head.
- The previous docs head `39b022c...` had a temporary neutral CodeQL configuration warning. That warning is not present on current head `816e276...`; current CodeQL is success.

### Durable handoff and local task scope

- Compact `CONTINUE_HERE.md` latest commit: `816e2761161a0c801143e19b470ddfc0f54e367e`, **7,903 bytes**, below the 8,192-byte handoff-reader limit. It now states PR #186's fully green code matrix and PR #184's current partial matrix.
- The focused four-file model-review bundle remains **18,999 bytes**: `workspace_reader.py` 7,935; `bounded_git.py` 4,280; `test_bounded_git.py` 4,096; `test_workspace_reader_deadline.py` 2,688. Every file is below 8,192 bytes and aggregate below 24,576 bytes.
- The larger `tests/test_workspace_reader.py`, `src/ai_company/local_stack_cli.py`, and `tests/test_local_stack_cli.py` were reviewed separately through GitHub and are excluded from the local model context; a local model must not claim to have inspected those modules.
- No new local Stage 94 task has been started or authorized. Any future owner-local task requires a new goal/task contract, clean exact-SHA checkout, explicit four-file allowlist, and separate owner authorization. Preserve local SQLite, audit records, messages and artifacts; never replay `b687c8f7-f610-4c44-9a4a-b877297f81d7`.

### Publication and operating boundary

Both PRs remain open and unmerged because merge triggers public Cloudflare Pages publication and separate action-specific approval is not recorded. Pages Preview is not a production AI API/worker deployment. Paid-provider dispatch and generated-code execution remain disabled; Railway remains staged/unapplied. No production worker/API, product launch, buyer contact, purchase, payout or revenue is verified.

## 48. Final handoff refresh and current validation gates — 4 December 2026

### PR #186 — current code result

- PR #186 remains open, unmerged and mergeable at `600a39411b9902e1dd97f90cef00037dee6f6c68`, based on current main `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.
- Exact-head CI [47223281027](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223281027) completed successfully: 6/6 Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed. Each job reported 1,435 passed, 1 skipped, 2 warnings.
- CodeQL passed with no new alerts; Python, JavaScript/TypeScript and Actions analyzers passed. Cloudflare Pages Preview was still building at the last check; no production AI worker/API is implied.
- The code now applies one isolated Git environment to both bounded Git object reads and initial supervisor checkout discovery. It strips inherited `GIT_*` variables, disables replacement refs and lazy fetch, optional locks and system/global Git configuration. The relevant tests passed in the six-platform matrix.
- The focused four-file model-review bundle is 18,999 bytes: `workspace_reader.py` 7,935; `bounded_git.py` 4,280; `test_bounded_git.py` 4,096; `test_workspace_reader_deadline.py` 2,688. Each is below 8,192 bytes and aggregate below 24,576 bytes. Larger workspace-reader and supervisor files were inspected separately, not included in the local model bundle.

### PR #184 — current docs branch

- PR #184 remains open, draft, unmerged and documentation-only, targeting `main`. Its base snapshot/merge base is `153addf21f599d62181faac79fb4ee633bffac46`; compared with current main it is 62 commits ahead and 3 behind.
- The latest compact handoff update was committed as `996b8abbc724985e60fe1cc643f486693feaca6f`, **6,347 bytes**, below the 8,192-byte reader limit. It corrects the historical Stage 94 review UUID, refreshes PR #186 to its fully green exact head, and instructs the next session to fetch the live PR #184 head instead of relying on a static stale SHA.
- The immediately preceding docs head `f71c265...` had dynamic validation success, CodeQL success and all three analyzers passed; its matrix had one Ubuntu job passed, while other five jobs were running/queued and Pages was building. The new handoff commit `996b8...` triggers a new docs validation cycle. At the first read, analyzer checks were queued and Pages Preview was building; there was not yet a workflow run ID available. Re-fetch the live checks before claiming this latest docs head passed.
- An earlier docs-head neutral CodeQL configuration warning was resolved on `816e276...` and later heads: current reported CodeQL result for `f71c265...` was success with no new alerts.

### Local review and safety boundary

The next task is still a **prepared, read-only four-file review**, not a local execution. It must explicitly include only these model inputs: `workspace_reader.py`, `bounded_git.py`, `test_bounded_git.py`, and `test_workspace_reader_deadline.py`. Do not claim the larger `tests/test_workspace_reader.py`, `local_stack_cli.py`, or `tests/test_local_stack_cli.py` were part of the model context; those were inspected separately through GitHub.

No new owner-local Stage 94 task has been run or authorized. Any future attempt requires a new goal/task contract, clean exact-SHA checkout, explicit four-file allowlist and separate explicit owner authorization. Preserve local SQLite, audit events, messages and artifacts. Never replay historical run `b687c8f7-f610-4c44-9a4a-b877297f81d7`.

Both PRs remain open/unmerged because merge triggers public Cloudflare Pages publication and separate action-specific approval is not recorded. Paid-provider dispatch and generated-code execution remain disabled; Railway remains staged/unapplied. No production worker/API, product launch, buyer contact, purchase, payout or revenue is verified.

## 49. Compact handoff synchronized to latest PR validation — 4 December 2026

### PR #186 fully validated code head

- PR #186 remains open, unmerged and mergeable at `600a39411b9902e1dd97f90cef00037dee6f6c68`.
- Exact-head CI [47223281027](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223281027) passed 6/6 Ubuntu/macOS/Windows × Python 3.11/3.12 jobs. Every job reported 1,435 passed, 1 skipped and 2 warnings.
- CodeQL reported no new alerts; Python, JavaScript/TypeScript and Actions analyzers passed. Pages Preview remains in progress at the latest check, so it is the only outstanding PR #186 status.
- The Git child environment helper applies to bounded Git reads and supervisor checkout discovery. It strips inherited `GIT_*` overrides, disables replacement refs and lazy fetch, optional locks, and system/global Git config. The six-platform CI includes regression tests for both call sites.

### PR #184 docs checkpoint and latest compact handoff

- PR #184 remains open/draft/unmerged, documentation-only and targets `main`. The base snapshot/merge base is `153addf21f599d62181faac79fb4ee633bffac46`; the branch is 66 commits ahead and 3 behind current main at the time of this check.
- Prior docs head `eeec583...` had dynamic validation [47225571211](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47225571211) success; CodeQL and all three analyzers passed. Matrix [47225583194](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47225583194) was incomplete at the latest read: Ubuntu Python 3.11 passed; Ubuntu Python 3.12, both Windows jobs and macOS Python 3.11 were running; macOS Python 3.12 was queued. Pages Preview was building.
- The compact handoff was updated in commit `e267e9cf5fbf3187d828e334442305e37c02ef4a`, **6,689 bytes**. It corrects docs workflow status, records the current exact code CI evidence, and reiterates the local four-file task scope. This docs commit triggers a new exact-head docs validation cycle; use the live PR head for status.
- The compact handoff remains below the 8,192-byte reader limit. The project-state log is append-only.

### Local-review boundary and publication gate

The focused local model task remains a read-only four-file review totaling 18,999 bytes: `workspace_reader.py`, `bounded_git.py`, `test_bounded_git.py`, and `test_workspace_reader_deadline.py`. Larger workspace-reader and supervisor files were inspected separately through GitHub and must not be described as local model inputs.

No new local Stage 94 task has been started or authorized. A future owner-local run needs a new goal/task contract, clean exact-SHA checkout, explicit four-file allowlist and separate explicit owner authorization. Preserve all local SQLite, audit, messages and artifact state; never replay historical run `b687c8f7-f610-4c44-9a4a-b877297f81d7`.

Both PRs remain unmerged because merge triggers public Cloudflare Pages publication and separate approval is not recorded. Pages Preview is not a production AI worker/API. Paid-provider dispatch and generated-code execution remain disabled; Railway is staged/unapplied. No product launch, buyer contact, purchase, payout or revenue is verified.

## 50. Four-file source review completed; binary-classification wording bounded — 4 December 2026

### PR #186 current code evidence

- PR #186 remains open/unmerged at `600a39411b9902e1dd97f90cef00037dee6f6c68`.
- Exact-head CI [47223281027](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223281027) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs, each with 1,435 passed, 1 skipped and 2 warnings. CodeQL reported no new alerts; Python, JavaScript/TypeScript and Actions analyzers passed. Pages Preview is the only outstanding check at the last read.
- Read-only review inspected these exact four inputs at that head: `workspace_reader.py` (7,935 bytes), `bounded_git.py` (4,280), `test_bounded_git.py` (4,096), and `test_workspace_reader_deadline.py` (2,688). Aggregate: 18,999 bytes.
- The workspace-reader tests were separately inspected from GitHub but were deliberately not part of the four-file model context. Likewise, `local_stack_cli.py` and `test_local_stack_cli.py` were inspected separately; do not claim that the local model received or reviewed those larger modules.

### Verified source properties

- `GitWorkspaceReader.read` validates a full lowercase 40-character source SHA and branch string; it verifies current HEAD and branch before reading.
- It uses literal Git pathspecs and validates each returned path against the requested path or descendants. It accepts only regular blob modes (`100644`, `100755`); symlink and submodule modes fail closed.
- It reads objects by immutable Git object SHA, not by working-tree path. It caps files at 12, each at 8,192 bytes, and aggregate content at 24,576 bytes.
- It applies a 30-second monotonic deadline across the full read, with a five-second per-Git-command cap; checks occur before and after each command and after output assembly. Late command results or final processing fail closed.
- `run_bounded_git` starts Git with `shell=False`, stdin/stderr redirected away, incrementally drains stdout and retains at most the configured output cap plus one byte. It kills the process on overflow/timeout, closes stdout and returns only after the reader thread is done.
- `isolated_git_environment()` strips inherited `GIT_*` variables; disables replacement refs and lazy fetch; disables optional locks and system/global Git config. This helper is used both by bounded Git reads and supervisor checkout identity discovery.
- Regression tests in the four-file bundle cover ordinary stdout closure, command timeout/kill, Git environment isolation, deadline expiration before a next command, late Git result, and late result processing. Separate GitHub-inspected tests cover path safety, exact source, unsafe tree modes, size/file bounds and literal pathspec behavior.

### Residual limitation found during review

The class docstring says binary files fail closed, but the implementation's content gate specifically rejects NUL-containing data and invalid UTF-8. A NUL-free file that is valid UTF-8 but still contains binary-like or control content can pass. Do not describe this as universal binary-format detection. The compact handoff now records this limitation. A future change may define an explicit text policy (for example, rejecting unsupported control characters) with dedicated tests, but no such behavior change was made in this review and the validated code head remains unchanged.

### PR #184 latest docs checkpoint

- PR #184 remains open/draft/unmerged and targets `main`; base snapshot/merge-base `153addf21f599d62181faac79fb4ee633bffac46`; 66 commits ahead and 3 behind current main at last comparison.
- Latest docs validation for `9f420a6...` had dynamic validation [47225940607](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47225940607) success; CodeQL success with no new alerts; and all three analyzers success. PR matrix [47226167896](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47226167896) was pending allocation at the first read; Pages Preview was building.
- Compact handoff was updated as commit `beb293c5c085e47273391b1b5f52841218e7df59`, **7,148 bytes**, below 8,192 bytes. It now carries the exact PR #186 result, latest docs validation status, four-file review scope, and the binary-classification caveat. This update triggers another docs validation cycle; fetch the live PR head and checks rather than reusing older workflow results.

### Execution and publication boundary

No new local Stage 94 task has been run or authorized. Any future owner-local task requires a new goal/task contract, exact clean checkout SHA, explicit four-file allowlist and separate owner authorization. Preserve SQLite, audit events, messages and artifacts; never replay `b687c8f7-f610-4c44-9a4a-b877297f81d7`.

Both PRs remain unmerged because merge triggers public Cloudflare Pages publication and separate action-specific approval is not recorded. Paid-provider dispatch and generated-code execution remain disabled; Railway remains staged/unapplied. No production worker/API, product launch, buyer contact, purchase, payout or revenue is verified.


## 51. Live handoff and deployment-readiness reconciliation — 4 December 2026

### Verified GitHub baseline

- Live default branch is `main` at `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`; repository is public.
- PR #185 is merged at that SHA. Its fix preserves immutable provider/model snapshots in reviewer inbox packets. Post-merge main CI [47180296901](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47180296901) passed six OS/Python jobs; CodeQL [47180293725](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47180293725) passed all three analyzers; wheel/provenance [47181699305](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47181699305) succeeded.
- Main's current `CONTINUE_HERE.md` was found stale: it still instructs a local one-file run using only `CONTINUE_HERE.md`. PR #184 is being used to correct that file and add an explicit four-file task contract. Do not execute the stale one-file instruction.

### PR #186 — exact current code head

- PR #186 remains open, unmerged and mergeable on `fix/ollama-qwen3-disable-thinking-2026-12-04` at exact head `28d6b4e9d2cb7a40329ec365372cb4dc503d8074`, based directly on main `9c41fbb...`. It is 51 commits ahead and zero behind main.
- Current exact-head CI run [47226850885](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47226850885): Ubuntu and macOS tests passed (4/6); both Windows jobs were still running at the latest read. CodeQL and Python, JavaScript/TypeScript and Actions analyses passed. Cloudflare Pages Preview remained in progress. Older run [47223281027](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223281027) is historical for a prior head and must not be cited as exact-head evidence.
- The current diff changes 17 files, including `bounded_git.py`, the local supervisor, Ollama adapter, semantic assessor and regression tests. The current head's final commit corrects WorkspaceReader documentation to say NUL-containing/non-UTF-8 data are rejected rather than claiming universal binary detection.

### PR #184 — docs branch

- PR #184 remains open, draft, documentation-only, and unmerged. Pre-refresh head was `917f3b5417ae4db99c87847f0ba6e424ccdb90a5`, 70 commits ahead and 3 behind current main. At the latest pre-refresh read, 5/6 matrix jobs passed and Windows Python 3.11 was running; CodeQL and the three analyzers passed; Pages Preview was running. New documentation commits start a new validation cycle; use live results only.
- This refresh replaces the obsolete compact handoff, appends this Addendum 51, and adds `docs/STAGE_94_FOUR_FILE_REVIEW_TASK_2026-12-04.md`. The new task contract is prepared, not executed, and is not an owner authorization.

### Railway — exact staged production state

- Read-only Railway inventory identified project `AI Business Ecosystem` (`e0ef2d48-ed08-42db-96c6-4ea4233d17fb`), production environment `de061f35-5f61-4687-955e-3a23fb001f6a`, service `ai-business-ecosystem-api` (`faa70b96-6b34-4844-ac88-3411300736e9`), and volume `ai-business-ecosystem-state` (`6c69d6ef-38d9-4987-af05-ff8a3ad44609`).
- Environment patch `132629c2-08a3-4416-808e-ff9f57cb6e7d` is STAGED, not applied. The detailed staged diff reports 25 field-level changes: service and volume are both `staged-create`; there is no live service, volume, or deployment. The compact status endpoint grouped pending work differently (12 top-level entries); reconcile the detailed diff again before any apply.
- Staged service source is `ldc902/ai-business-ecosystem` branch `main`, Dockerfile build, `/ready` healthcheck, one replica in `asia-southeast1-eqsg3a`, and 500 MB volume mounted at `/app/data`. No domains or TCP proxies are live.
- The staged variable-name list omits `OWNER_ADMIN_API_KEY` and `OWNER_APPROVER_ID`. Verified source `api.py::require_owner_admin` returns HTTP 503 if the owner-admin key is unset; `config.py::get_settings` requires an owner approver ID when that key is configured. These values must be provisioned securely before deployment, never in source or chat.
- Verified `api.py::readiness` returns HTTP 200 with `worker="disabled"` when `EMBEDDED_WORKER_ENABLED` is false. Thus `/ready` alone does not prove a background worker is running. Railway redacted the staged variable value; its exact setting remains unverified. No live worker exists because there is no deployment.
- Do not call `accept-deploy`, create a deployment, or change secrets. This is production resource creation with potential ongoing cost and remains behind separate explicit deployment approval.

### Stage 94 local evidence and next dependency

- Historical run `b687c8f7-f610-4c44-9a4a-b877297f81d7` remains blocked: zero criteria assessed, no validation evidence, 11 findings, no owner acceptance. Its input was only `CONTINUE_HERE.md`; preserve all DB/audit/message/artifact evidence and never replay it.
- The prepared four-file review task pins PR #186 head `28d6b4e...` and explicitly scopes model input to `workspace_reader.py`, `bounded_git.py`, `test_bounded_git.py`, and `test_workspace_reader_deadline.py` (18,999 bytes at the prior size check). It requires a new exact-source pytest evidence run and a second already-installed Ollama model with a distinct content digest. Validation manifests are unsigned; semantic review is advisory.
- No new local task was run or authorized. The task contract requires separate owner authorization, a clean exact-SHA named branch, preserved local state, and stop-on-failure without retry.
- One next action: re-fetch exact-head tests/security/Pages on PRs #186 and #184. If #186 is fully green, present the prepared four-file task for separate owner authorization. Keep both PRs unmerged and Railway staged until public-publication/deployment approval is explicitly resolved.

### Operating boundary

Paid-provider dispatch, generated-code execution, production worker/API deployment, product launch, buyer contact, purchases, payouts and revenue remain unverified or disabled. A repository merge/CI success, Pages Preview, staged Railway patch, queue receipt, or API `/ready` response is not proof of a live autonomous ecosystem.


## 52. PR #186 exact-head matrix completed — 4 December 2026

- PR #186 remains open/unmerged at `28d6b4e9d2cb7a40329ec365372cb4dc503d8074`, based on main `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.
- Exact-head CI [47226850885](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47226850885) has completed successfully: all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed. CodeQL [144683560116](https://github.com/ldc902/ai-business-ecosystem/runs/144683560116) passed, and Python, JavaScript/TypeScript and GitHub Actions analyzers passed in [47226840731](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47226840731).
- Cloudflare Pages Preview [144683246826](https://github.com/ldc902/ai-business-ecosystem/runs/144683246826) remained in progress at the latest read. This is not a production AI worker/API deployment.
- PR #186's description was corrected to reference current head `28d6b4e...` and this exact CI run. Older `600a394...` / [47223281027](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223281027) references are historical.
- The updated docs PR #184 head is `83a6bc3e13ec21e4ddf53de6fbe147ba8823ed9c`. Its new CI run [47228254035](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47228254035) was pending at the last read; CodeQL and all three analyzers were running in [47228244179](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47228244179), and Cloudflare Pages Preview was running. Re-fetch exact-head checks before any docs-head validation claim.
- The prepared four-file local task remains unrun and separately unauthorized. The available connected tools cannot execute commands on the owner's Windows/Ollama machine. Do not replace that required local evidence with GitHub CI, a simulated test server, or an unapproved paid Railway cloud-agent run.
- No source code was changed in this checkpoint. Both PRs remain unmerged because merging triggers public Cloudflare Pages publication without separate action-specific approval. Railway production patch remains staged and unapplied; no worker/API deployment, paid provider dispatch or generated-code execution is enabled.


## 53. Compact handoff no longer pins a stale docs-head — 4 December 2026

- The PR #184 description and compact handoff now distinguish the live docs branch from historical snapshots. The compact handoff no longer presents the pre-refresh `917f3b5...` head or its old 5/6 checks as current status.
- Current exact code head PR #186 remains `28d6b4e9d2cb7a40329ec365372cb4dc503d8074`: six-platform CI [47226850885](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47226850885) passed 6/6, CodeQL [144683560116](https://github.com/ldc902/ai-business-ecosystem/runs/144683560116) and the three analyzers [47226840731](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47226840731) passed. Cloudflare Pages Preview [144683246826](https://github.com/ldc902/ai-business-ecosystem/runs/144683246826) was still in progress at the last read.
- The latest docs branch commits triggered another exact-head workflow cycle. At the last check, its newest CI run was [47228417815](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47228417815): one Ubuntu job had been cancelled by concurrency while the other five jobs were running; CodeQL/analyzers and Pages Preview were running in [47228405476](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47228405476). This is an interim state; re-fetch the exact current head before claiming the docs branch passed.
- No local Stage 94 task was run. A new four-file contract exists but needs a separate owner authorization and real owner-machine execution with validation evidence and a distinct installed Ollama reviewer model. GitHub CI is not a substitute for that local execution.
- Railway production remains staged/unapplied: zero live service/deployment, owner-admin secrets missing from the staged variable-name list, and worker operation not established. Do not apply the patch, create a deployment, or publish externally without explicit action-specific approval.


## 54. PR #186 preview gate completed — 4 December 2026

- PR #186 remains open and unmerged at `28d6b4e9d2cb7a40329ec365372cb4dc503d8074`. Exact-head CI [47226850885](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47226850885) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs; CodeQL [144683560116](https://github.com/ldc902/ai-business-ecosystem/runs/144683560116) and Python, JavaScript/TypeScript and Actions analyzers [47226840731](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47226840731) passed.
- Cloudflare Pages Preview [144688934916](https://github.com/ldc902/ai-business-ecosystem/runs/144688934916) has now completed successfully. It is a PR preview result, not production deployment of the AI API or worker.
- PR #186 description and compact handoff have been updated to state the exact current head and completed checks. Older CI [47223281027](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223281027) is not current-head validation.
- PR #184's newest docs branch head was `7cb52c9f6e9f1811ab23344359f05c9c3c3eefe4` at last read. Its matrix run [47228494184](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47228494184) was pending; CodeQL/analyzers [47228485007](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47228485007) and Pages Preview [144688947622](https://github.com/ldc902/ai-business-ecosystem/runs/144688947622) were in progress. Subsequent checkpoint commits start new checks; re-fetch the latest docs head before claim.
- No new local owner-machine inference/review was performed. The four-file task is prepared only, requires a distinct installed Ollama semantic-review model, exact-source pytest evidence and separate owner authorization. Remote GitHub CI does not replace it.
- PR #186 is code/CI/preview-ready, but not merged because merging triggers public Cloudflare Pages publication and separate action-specific approval has not been recorded. Railway production remains staged/unapplied, with no live service/deployment and owner-admin secrets missing from the staged variable-name list.
