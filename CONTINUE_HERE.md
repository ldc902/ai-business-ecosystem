# Continue the AI Business Ecosystem project

**Checkpoint date:** 6 December 2026 (Asia/Ho_Chi_Minh; live audit at 02:02)  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified main tip:** `4e8c85ccfc6ffbac602fe9ecf6c7e5591e28d9c5` (documentation-only checkpoint; parent is PR #206 merge `a6a5a4d1018b994fe929a638dc6caf3944fe7e12`).    
**Active documentation branch:** PR [#207](https://github.com/ldc902/ai-business-ecosystem/pull/207), branch `docs/live-governance-checkpoint-2026-12-06`. This checkpoint records a live audit of pre-refresh head `2310a3a7f1e876590cc5a9d06bafabbbc6aa06f1`; the documentation refresh itself advances the PR head, so re-fetch before relying on these check results. The 6 December replacement directive is on this branch; `main` remains at the earlier 2 December wording until PR #207 is independently reviewed and merged.  
**Canonical status:** [`docs/PROJECT_STATE.md`](docs/PROJECT_STATE.md)  
**Documentation map:** [`docs/README.md`](docs/README.md)

## Mission and operating rules

Build the governed AI ecosystem itself. Agents own routine research, planning, engineering, tests, internal review, GitHub maintenance and durable records. Do not ask the owner to repeat completed setup or manage routine technical work.

The owner supplied a replacement directive on 6 December 2026. It now fully replaces the prior 2 December directive in `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`; the file contains only the 6 December wording. The directive is mission direction, not evidence of consciousness, live autonomy, revenue or transferred funds, and it does not bypass the project's existing security, privacy, spending, credential, publication, deployment, legal or financial approval gates.

Never claim conscious/human status, unattended operation, live provider calls, production deployment, publication, customer contact, sales, payouts or revenue without direct evidence. Never put secrets or customer/private data in this public repository. Paid inference, credential retrieval, purchases, KYC/legal actions, buyer contact, publication, production deployment and financial actions require their specific owner approval.

Source-code changes require genuine, independent, exact-source AI-council approval. CI, CodeQL, static inspection, model consensus, proposal validation or bot comments do not substitute for that decision.

## Latest main checkpoint and validation

- Current main: `4e8c85ccfc6ffbac602fe9ecf6c7e5591e28d9c5`, documentation-only, parent `a6a5a4d1018b994fe929a638dc6caf3944fe7e12`.
- Main CI [47543651955](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47543651955): 6/6 Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed on exact current SHA.
- Main CodeQL [47543651842](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47543651842): 3/3 analyzers passed on exact current SHA.
- Signed Build Attestation [47544255817](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47544255817): build-wheel and attest-wheel passed (2/2).
- PR #206 merged as `a6a5a4d1018b994fe929a638dc6caf3944fe7e12` after exact-head CI 6/6 and CodeQL 3/3. Documentation-only.

### GitHub protection now active

Ruleset [#28823231](https://github.com/ldc902/ai-business-ecosystem/rules/28823231) is active and targets `~DEFAULT_BRANCH`. It requires one approving PR review, approval of the latest push, stale-review dismissal, review-thread resolution, all nine required checks, up-to-date branches, and blocks deletion and force pushes. No bypass actors are configured; caller bypass is `never`. Branch metadata reports `protected: true`. Classic branch protection separately remains disabled; the active ruleset enforces baseline protection. This does not implement the Stage 98 AI Council.

## Current architecture truth

- Durable queue, agent/product registries, goal/run/message ledgers, approvals, VND reservations, credential broker, artifact verifier and owner adjudication/completion controls already exist in source. Reuse them.
- The individual-agent executor has OpenAI Responses and fixed-base DeepSeek/Groq adapters, all default-off. No live provider call or paid usage is verified.
- The five-role business-opportunity council still uses its demo-only legacy gateway.
- The GitHub source-review council is not implemented. Issue [#204](https://github.com/ldc902/ai-business-ecosystem/issues/204) is the controlling blocker. Railway's model catalog exposes only Anthropic `claude-sonnet-5-5`; no cloud-agent tasks or automations exist, and launching an automation incurs normal agent costs. No agent task was started; one model listing cannot prove source-bound model execution receipts or two independent lineages.
- Stage 94 safeguards were selectively recovered through PR #200; Stage 95 failure closure was selectively recovered and merged through PR #201. Stage 96 was selectively recovered into PR #202; Stage 97 readiness diagnostics are in PR #203.
- Stage 109B.4/B parser and caller-pinned Ed25519 signature verifier were selectively recovered and merged through PR #199. The verifier does not establish an owner trust root or anti-rollback authority.
- Stage 98 source-bound council protocol was merged through PR #205 as documentation only; Issue #204 remains open because the actual council is not implemented.
- Railway has one API service and a 500 MB volume staged in an unapplied 25-change patch; zero deployments, no verified live domain and no running always-on worker.
- The prior owner-machine Ollama cycle ended with a blocked semantic review and no owner acceptance. Its one-run authorization is consumed; do not replay it.

## Current PR queue

Open PRs are [#202](https://github.com/ldc902/ai-business-ecosystem/pull/202) and [#203](https://github.com/ldc902/ai-business-ecosystem/pull/203). Both remain Draft, lack genuine council decisions and must not be merged. Documentation PR [#207](https://github.com/ldc902/ai-business-ecosystem/pull/207) remains Draft and unmerged; its four-file diff is documentation-only (291 additions / 26 deletions). The owner-directive file on this branch contains only the 6 December replacement wording; main still contains the earlier 2 December directive until PR #207 is independently reviewed and merged. At the live pre-refresh head 2310a3a7f1e876590cc5a9d06bafabbbc6aa06f1, CI run [47556563478](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47556563478) had five of six matrix jobs passed; test (windows-latest, 3.12) remained in progress. All three required CodeQL analyzer checks passed (3/3) in run [47556562368](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47556562368); its aggregate CodeQL check also succeeded. The active ruleset requires nine checks (six CI plus three analyzer checks), so eight of nine had passed and one remained pending at this snapshot. Independent PR reviews: 0; review threads: 0. This documentation refresh creates a new head and therefore requires a fresh exact-head check run before merge consideration. PR #206 remains merged as a6a5a4d1018b994fe929a638dc6caf3944fe7e12 after exact-head CI 6/6 and CodeQL 3/3 passed. PR #186 and PRs #189–#198 were closed as stale review surfaces with individual explanations; their source branches and commit histories remain preserved for possible selective recovery.

Do not reopen a closed branch or merge old stacked ancestry wholesale. Compare the exact incremental diff against current main first.

## One next action

One active next action: obtain a valid, independent genesis trust authority for the Stage 98 council before any source/workflow implementation or model execution. The source audit recorded in docs/EXTERNAL_REVIEW_BOOTSTRAP_ASSESSMENT_2026-12-05.md §13.7 confirms that GitHub OIDC reusable-workflow claims are not currently mapped to the agent identities authenticated by the API; require_agent_identity accepts loopback bearer credentials, while the existing credential ledger has no OIDC exchange. The current run ledger is product-work-bound, not PR-review-bound, and the CI verifier expects only two Python-version jobs rather than the six-job OS/Python matrix. Existing artifact attestations prove the provenance of the main-branch build artifact, not model execution or the correctness of a review. These gaps mean the local-model runner remains a research candidate, not an available council. Do not invent identities, map OIDC claims without a trusted root, weaken loopback/credential controls, install/deploy/copy Stamp, use retired GitHub Models, replay the consumed local Ollama authorization, run a paid/local/cloud model, or change application/workflow source. Once a legitimate genesis authority is available, the next implementation can be scoped around the authenticated identity bridge and typed PR-review run contract.

## Do not repeat

- Do not rebuild the queue, registries, run/message ledgers, provider adapters, credential broker, approvals, budget controls, artifact verifier or existing product packages.
- Do not repeat local keyring setup or the consumed local Ollama run.
- Do not create parallel PRs for completed or already recovered work.
- Do not enable provider dispatch, spend, production deployment, publication, buyer contact, purchases, KYC or financial actions without their specific authorization.
