# Continue the AI Business Ecosystem project

**Checkpoint date:** 6 December 2026 (Asia/Ho_Chi_Minh; exact-head checks reverified)  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified main tip:** `4e8c85ccfc6ffbac602fe9ecf6c7e5591e28d9c5` (documentation-only checkpoint; parent is PR #206 merge `a6a5a4d1018b994fe929a638dc6caf3944fe7e12`).    
**Active documentation branch:** PR [#207](https://github.com/ldc902/ai-business-ecosystem/pull/207), branch `docs/live-governance-checkpoint-2026-12-06`. Before this refresh its exact head was `f839a20cfcafa442a692e8371030ca011e628a95`; this checkpoint refresh advances the docs branch and the resulting head needs fresh PR-event CI and CodeQL. The revised owner directive is present but must not be edited again. `main` remains at `4e8c85ccfc6ffbac602fe9ecf6c7e5591e28d9c5`.
**Canonical status:** [`docs/PROJECT_STATE.md`](docs/PROJECT_STATE.md)  
**Documentation map:** [`docs/README.md`](docs/README.md)

## Mission and operating rules

Build the governed AI ecosystem itself. Agents own routine research, planning, engineering, tests, internal review, GitHub maintenance and durable records. Do not ask the owner to repeat completed setup or manage routine technical work.

The owner supplied a replacement directive on 6 December 2026. It now fully replaces the prior 2 December directive in `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`; the file contains only the 6 December wording. The directive is mission direction, not evidence of consciousness, live autonomy, revenue or transferred funds, and it does not bypass the project's existing security, privacy, spending, credential, publication, deployment, legal or financial approval gates.

Never claim conscious/human status, unattended operation, live provider calls, production deployment, publication, customer contact, sales, payouts or revenue without direct evidence. Never put secrets or customer/private data in this public repository. Paid inference, credential retrieval, purchases, KYC/legal actions, buyer contact, publication, production deployment and financial actions require their specific owner approval.

Source-code changes require genuine, independent, exact-source AI-council approval. The owner has authorized one narrowly scoped bootstrap-only exception for PR #208: a genuine independent external human security review of that exact PR's final head is required before merge. It is not an AI-council vote and cannot be reused for later source changes. CI, CodeQL, static inspection, model consensus, proposal validation or bot comments do not substitute for the required decision.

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
- The GitHub source-review council is not operational yet. Draft PR #208 current head `179d86f6000d7cadd1821de3b6ec9920c4608d3a` contains the source envelope/ledger, pinned OIDC identity, run/PR binding, immutable tree/blob source verifier and exact CI/CodeQL inventory verifier. New PR-event CI [47568604650](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47568604650) and CodeQL [47568601060](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47568601060) are still in progress; push CI [47568600528](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47568600528) is separate. Previous head `c42a748...` failed two happy-path digest tests because test timestamps were not in canonical normalized form; current head corrects that fixture. No success is claimed until exact-head checks pass. Still missing: deployment/ruleset/required-check evidence, verified provider/runtime receipts, server-side authorization, reviewer workflows, global replay protection, immutable unanimous decision recording and merge gate. No external independent human security review or live vote exists.
- Stage 94 safeguards were selectively recovered through PR #200; Stage 95 failure closure was selectively recovered and merged through PR #201. Stage 96 was selectively recovered into PR #202; Stage 97 readiness diagnostics are in PR #203.
- Stage 109B.4/B parser and caller-pinned Ed25519 signature verifier were selectively recovered and merged through PR #199. The verifier does not establish an owner trust root or anti-rollback authority.
- Stage 98 source-bound council protocol was merged through PR #205 as documentation only; Issue #204 remains open because the actual council is not implemented.
- Railway has one API service and a 500 MB volume staged in an unapplied 25-change patch; zero deployments, no verified live domain and no running always-on worker.
- The prior owner-machine Ollama cycle ended with a blocked semantic review and no owner acceptance. Its one-run authorization is consumed; do not replay it.

## Current PR queue

PR [#202](https://github.com/ldc902/ai-business-ecosystem/pull/202) and [#203](https://github.com/ldc902/ai-business-ecosystem/pull/203) remain Draft and must not be merged; they have no source-council decisions. Documentation PR [#207](https://github.com/ldc902/ai-business-ecosystem/pull/207) remains Draft/unmerged and includes the already revised owner directive, which must not be edited again. Its last checked pre-refresh head was dac79c76621a4935f28f46708ef3e04c7d2abf23 (CI 6/6, CodeQL 3/3); the current docs checkpoint update advances the branch and needs fresh checks. The single bootstrap source PR is [#208](https://github.com/ldc902/ai-business-ecosystem/pull/208), branch `feat/stage-98-council-bootstrap-2026-12-06`, current exact head `b4357ba89eb13246c0b3717085026930cac6a8eb` (25 commits, 11 files). It remains Draft/unmerged. Its immutable source verifier rechecks PR author/base/head/merge-base, complete Git trees, blob-object SHA and the canonical diff manifest. CodeQL [47567805533](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47567805533) passed 3/3; pull_request CI [47567808655](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47567808655) is still in progress on this exact head. Push CI [47567803865](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47567803865) is separate. Still missing are exact CI/CodeQL inventory verification, deployment/ruleset/required-check evidence, signed model-execution receipts, API authorization, deterministic decision writer and merge gate. No reviewer workflows or votes exist. No independent external human reviewer has been appointed; any source PR merge is blocked until that reviewer examines the exact final PR #208 head. PR #208 must remain Draft/unmerged until all ordinary Stage 98 gates pass. PR #206 remains merged; closed historical branch history is preserved.

## One next action

Continue only on the single bootstrap branch for PR #208. Its exact-source and exact CI/CodeQL inventory verifiers are implemented on head `179d86f...`; first confirm the current six-job PR-event CI and three CodeQL analyzers pass on that immutable head. Then add current required-check/deployment/ruleset evidence and freshness invalidation, followed by genuine signed provider/runtime receipts, server-side OIDC/registry/ledger authorization, global JTI replay prevention, deterministic unanimous decision persistence and a separate merge gate. Never use push CI as PR validation. Keep reviewer workflows disabled until the receiver/authorization path is complete; keep PR #208 Draft/unmerged until the one-time independent human review and all Stage 98 gates are met.

The owner's one-time external-review exception is recorded in Issue #204 comment 7444215382 and applies only to PR #208. It does not waive the AI Council requirement for later source changes. The independent human reviewer remains unappointed. PR #208 must remain Draft/unmerged until full Stage 98 implementation, exact-head CI 6/6, CodeQL 3/3, independent human review of the exact frozen SHA, and current ruleset/check/deployment evidence all pass. Do not spend, run paid inference, read credentials, enable reviewer workflows before the verifier route is complete, deploy, publish, contact buyers or change the owner directive.