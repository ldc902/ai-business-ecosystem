# Continue the AI Business Ecosystem project

**Checkpoint date:** 6 December 2026 (Asia/Ho_Chi_Minh; live repository recheck)  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified main tip:** `4e8c85ccfc6ffbac602fe9ecf6c7e5591e28d9c5` (documentation-only checkpoint; parent is PR #206 merge `a6a5a4d1018b994fe929a638dc6caf3944fe7e12`).    
**Active documentation branch:** PR [#207](https://github.com/ldc902/ai-business-ecosystem/pull/207), head `a9dbd41ade2676e768a9a295caf9ebff8531206b`; the 6 December replacement directive is on this branch. `main` remains at the earlier 2 December wording until PR #207 is approved and merged.  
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

Open PRs are [#202](https://github.com/ldc902/ai-business-ecosystem/pull/202) and [#203](https://github.com/ldc902/ai-business-ecosystem/pull/203). Both are Draft, lack genuine council decisions and must not be merged. Documentation PR [#207](https://github.com/ldc902/ai-business-ecosystem/pull/207) remains Draft/unmerged at head `a9dbd41ade2676e768a9a295caf9ebff8531206b`; it contains only the verbatim 6 December replacement owner directive. The prior 2 December directive is removed on the PR branch, but still exists on `main` until that PR merges. On the last examined head `a9dbd41ade2676e768a9a295caf9ebff8531206b`, exact-head CI run [47556320755](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47556320755) had 2/6 matrix jobs passed and 4/6 still in progress; CodeQL run [47556319384](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47556319384) had all 3/3 analyzers passed. Independent reviews: 0; review threads: 0. The checkpoint refresh itself creates a new PR head; re-fetch the PR and verify all checks on that new exact SHA before any merge consideration. Documentation PR #206 has been merged as `a6a5a4d1018b994fe929a638dc6caf3944fe7e12` after exact-head CI 6/6 and CodeQL 3/3 passed. PR #186 and PRs #189–#198 were closed as stale review surfaces with individual explanations; their source branches and commit histories remain preserved for possible selective recovery.

Do not reopen a closed branch or merge old stacked ancestry wholesale. Compare the exact incremental diff against current main first.

## One next action

Continue the no-source council bootstrap investigation. Stamp 2.x remains a design reference only: its server path has one signer and one Anthropic model configuration, and its peer-agent path is explicitly non-attesting/non-gating. A fresh check also ruled out GitHub Models hosted inference: GitHub officially retired its playground, catalog, inference API and BYOK on 30 July 2026, so the Actions app's visible `models: read` permission is not usable inference access. A fresh plugin-directory search still found no callable Anthropic, Gemini, DeepSeek or Groq inference connector. A fresh CPU-feasibility review found that public standard Linux runners have 4 CPUs, 16 GB RAM and 14 GB SSD; candidate Q4_K_M weights are about 5.03 GB (Qwen3-8B), 2.49 GB (Phi-4-mini-instruct) and 4.37 GB (Mistral-7B-Instruct-v0.3). These are weight-file sizes only, not measured peak RAM or performance. No model has been downloaded or run. Under the current Stage 98 wording, separate local models can potentially create distinct provider/model lineage tuples even under one `local` provider ID, but only with distinct authenticated reviewer/workflow identities, pinned model/adapter snapshots, exact input digests and separate immutable execution receipts; this is not external multi-provider integration. Keep all source/workflow changes blocked until a non-self-authorizing bootstrap can prove three distinct credential-authenticated identities, at least two independently evidenced model/provider lineages, exact PR/diff/CI/CodeQL/deployment evidence, unanimous append-only decisions and staleness invalidation. Do not install/deploy/copy Stamp, use the retired GitHub Models API, replay the consumed local Ollama authorization, or spend on provider calls.

## Do not repeat

- Do not rebuild the queue, registries, run/message ledgers, provider adapters, credential broker, approvals, budget controls, artifact verifier or existing product packages.
- Do not repeat local keyring setup or the consumed local Ollama run.
- Do not create parallel PRs for completed or already recovered work.
- Do not enable provider dispatch, spend, production deployment, publication, buyer contact, purchases, KYC or financial actions without their specific authorization.
