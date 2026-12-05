# Continue the AI Business Ecosystem project

**Checkpoint date:** 6 December 2026 (Asia/Ho_Chi_Minh; exact-head checks reverified)  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified main tip:** `4e8c85ccfc6ffbac602fe9ecf6c7e5591e28d9c5` (documentation-only checkpoint; parent is PR #206 merge `a6a5a4d1018b994fe929a638dc6caf3944fe7e12`).    
**Active documentation branch:** PR [#207](https://github.com/ldc902/ai-business-ecosystem/pull/207), branch `docs/live-governance-checkpoint-2026-12-06`. The last fully checked pre-refresh head was `de4db0af0d434d768bc16f5cede6c4eeda9d2e21`: CI 6/6 and CodeQL 3/3 passed, with the aggregate CodeQL check successful; independent reviews remained 0. This checkpoint refresh advances the PR head, so re-fetch the branch and exact-head checks before further merge consideration. The 6 December replacement directive is on this branch; `main` still has the earlier 2 December wording until PR #207 is independently reviewed and merged.  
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

Open PRs are [#202](https://github.com/ldc902/ai-business-ecosystem/pull/202) and [#203](https://github.com/ldc902/ai-business-ecosystem/pull/203). Both remain Draft, lack genuine council decisions and must not be merged. Documentation PR [#207](https://github.com/ldc902/ai-business-ecosystem/pull/207) remains Draft and unmerged; its four-file diff remains documentation-only. The owner-directive file on this branch contains the already revised 6 December wording (blob 2cb3618b5533fb26314556446bb6c39ea28868cc); this checkpoint does not edit it. main remains 4e8c85ccfc6ffbac602fe9ecf6c7e5591e28d9c5 until PR #207 is independently reviewed and merged. On exact head 3f7bc0e333340205fc3b97c71a83882cddf4f339, CI run 47558130660 passed 6/6 OS/Python jobs; CodeQL run 47558125711 passed 3/3 analyzers; aggregate CodeQL 145793112646 succeeded; all nine required ruleset contexts passed. Independent reviews: 0; review threads: 0. PR #207 remains Draft and is not merge-eligible until an independent approving review approves the latest push. This checkpoint commit advances the branch, so it must receive its own exact-head checks. PR #206 remains merged as a6a5a4d1018b994fe929a638dc6caf3944fe7e12; the closed historical branches remain preserved.

Do not reopen a closed branch or merge old stacked ancestry wholesale. Compare the exact incremental diff against current main first.

## One next action

One active next action: establish a legitimate, independently governed genesis trust authority for Stage 98 before any source/workflow implementation or model execution. Issue #204 comment 7443758090 records the two candidate authority routes: (A) a one-time independent external security reviewer for a narrowly scoped bootstrap-only PR, requiring explicit owner authorization as an exception to the AI-council-only source gate plus an appointed independent reviewer; or (B) an owner-controlled offline signing ceremony for a genesis trust manifest, requiring a one-time owner signature and protected root-key lifecycle. Neither route is currently authorized or configured. Fresh research is in Issue #204 comment 7443944363: OpenGradient's production LLM proxy provides enclave request/response integrity but proxies to upstream APIs; its local inference/ONNX path is alpha-testnet-only; Sigstore can sign and transparently log receipts only after workflow identity is trusted; NVIDIA's measured confidential inference stack requires self-hosted CPU/GPU, attestation and key-broker infrastructure and does not implement council identities or decisions. None resolves genesis authority. The source audit in docs/EXTERNAL_REVIEW_BOOTSTRAP_ASSESSMENT_2026-12-05.md section 13.7 still confirms the OIDC-to-agent identity gap, product-work-bound run ledger, two-job CI verifier and lack of model-execution receipts in build attestations. Do not invent identities, map OIDC claims without a trusted root, weaken loopback/credential controls, store bearer tokens in workflow secrets, install/deploy/copy Stamp, use retired GitHub Models, replay consumed local Ollama authorization, run paid/local/cloud inference, use wallets/tokens, or change application/workflow source. After the trust authority exists, scope the first source increment to a separately typed PR-review identity and run path while preserving product-run invariants.

## Do not repeat

- Do not rebuild the queue, registries, run/message ledgers, provider adapters, credential broker, approvals, budget controls, artifact verifier or existing product packages.
- Do not repeat local keyring setup or the consumed local Ollama run.
- Do not create parallel PRs for completed or already recovered work.
- Do not enable provider dispatch, spend, production deployment, publication, buyer contact, purchases, KYC or financial actions without their specific authorization.
