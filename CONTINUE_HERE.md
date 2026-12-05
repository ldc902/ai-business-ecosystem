# Continue the AI Business Ecosystem project

**Checkpoint date:** 5 December 2026 (Asia/Ho_Chi_Minh)  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified main:** `72729c87854bd7dc46f0cf41c712d9bb9ed18851`  
**Canonical status:** [`docs/PROJECT_STATE.md`](docs/PROJECT_STATE.md)  
**Documentation map:** [`docs/README.md`](docs/README.md)

## Mission and operating rules

Build the governed AI ecosystem itself. Agents own routine research, planning, engineering, tests, internal review, GitHub maintenance and durable records. Do not ask the owner to repeat completed setup or manage routine technical work.

Never claim conscious/human status, unattended operation, live provider calls, production deployment, publication, customer contact, sales, payouts or revenue without direct evidence. Never put secrets or customer/private data in this public repository. Paid inference, credential retrieval, purchases, KYC/legal actions, buyer contact, publication, production deployment and financial actions require their specific owner approval.

Source-code changes require genuine, independent, exact-source AI-council approval. CI, CodeQL, static inspection, model consensus, proposal validation or bot comments do not substitute for that decision.

## Verified main baseline

- Main: `72729c87854bd7dc46f0cf41c712d9bb9ed18851`.
- CI [47530667166](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47530667166): six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed.
- CodeQL [47530666595](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47530666595): 3/3 analyzers passed.
- Signed Build Attestation [47531361025](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47531361025): wheel build and attestation verification passed.
- No Cloudflare Pages check appeared on this main revision. No production deployment is claimed.

## Current architecture truth

- Durable queue, agent/product registries, goal/run/message ledgers, approvals, VND reservations, credential broker, artifact verifier and owner adjudication/completion controls already exist in source. Reuse them.
- The individual-agent executor has OpenAI Responses and fixed-base DeepSeek/Groq adapters, all default-off. No live provider call or paid usage is verified.
- The five-role business-opportunity council still uses its demo-only legacy gateway.
- The GitHub source-review council is not implemented. Issue [#204](https://github.com/ldc902/ai-business-ecosystem/issues/204) is the controlling blocker.
- Stage 94 safeguards were selectively recovered through PR #200; Stage 95 failure closure was selectively recovered and merged through PR #201. Stage 96 was selectively recovered into PR #202; Stage 97 readiness diagnostics are in PR #203.
- Stage 109B.4/B parser and caller-pinned Ed25519 signature verifier were selectively recovered and merged through PR #199. The verifier does not establish an owner trust root or anti-rollback authority.
- Stage 98 source-bound council protocol was merged through PR #205 as documentation only; Issue #204 remains open because the actual council is not implemented.
- Railway has one API service and a 500 MB volume staged in an unapplied 25-change patch; zero deployments, no verified live domain and no running always-on worker.
- The prior owner-machine Ollama cycle ended with a blocked semantic review and no owner acceptance. Its one-run authorization is consumed; do not replay it.

## Current PR queue

Open PRs are [#202](https://github.com/ldc902/ai-business-ecosystem/pull/202), [#203](https://github.com/ldc902/ai-business-ecosystem/pull/203) and [#206](https://github.com/ldc902/ai-business-ecosystem/pull/206). PRs #202 and #203 are Draft, lack genuine council decisions and must not be merged. PR #206 is a documentation-only consolidation pass, Draft/open/mergeable. Before the latest documentation update, exact-head CI [47539620660](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47539620660) passed 6/6 and CodeQL [47539612925](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47539612925) passed 3/3; re-fetch the new exact head and rerun checks after the latest update. PR #186 and PRs #189–#198 were closed as stale review surfaces with individual explanations; their source branches and commit histories remain preserved for possible selective recovery.

Do not reopen a closed branch or merge old stacked ancestry wholesale. Compare the exact incremental diff against current main first.

## One next action

Continue the no-source bootstrap work in Issue #204 using [the external-review bootstrap assessment](docs/EXTERNAL_REVIEW_BOOTSTRAP_ASSESSMENT_2026-12-05.md). An external bot can provide advisory findings but currently cannot prove three separate internal reviewer identities and signed per-review model receipts. Until those Stage 98 requirements are met, keep source-code changes blocked.

## Do not repeat

- Do not rebuild the queue, registries, run/message ledgers, provider adapters, credential broker, approvals, budget controls, artifact verifier or existing product packages.
- Do not repeat local keyring setup or the consumed local Ollama run.
- Do not create parallel PRs for completed or already recovered work.
- Do not enable provider dispatch, spend, production deployment, publication, buyer contact, purchases, KYC or financial actions without their specific authorization.
