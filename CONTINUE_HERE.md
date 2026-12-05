# Continue the AI Business Ecosystem project

**Checkpoint date:** 6 December 2026 (Asia/Ho_Chi_Minh; exact-head checks reverified)  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified main tip:** `4e8c85ccfc6ffbac602fe9ecf6c7e5591e28d9c5` (documentation-only checkpoint; parent is PR #206 merge `a6a5a4d1018b994fe929a638dc6caf3944fe7e12`).    
**Active documentation branch:** PR [#207](https://github.com/ldc902/ai-business-ecosystem/pull/207), branch `docs/live-governance-checkpoint-2026-12-06`. The last exact-head checked pre-refresh revision was `dac79c76621a4935f28f46708ef3e04c7d2abf23`: CI run [47559487841](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47559487841) passed 6/6 and CodeQL [47559481033](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47559481033) passed 3/3; independent reviews remained 0 and review threads 0. This checkpoint refresh advances the branch and its new head must receive fresh checks. The already revised 6 December owner directive is on this branch; do not edit it again. `main` remains at `4e8c85ccfc6ffbac602fe9ecf6c7e5591e28d9c5` until PR #207 is independently reviewed and merged.  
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
- The GitHub source-review council is not operational yet. The single bootstrap-only Draft PR [#208](https://github.com/ldc902/ai-business-ecosystem/pull/208) now contains the canonical envelope/diff-manifest contract, the append-only SQLite review ledger, adversarial tests and CI event isolation. Current head is `3ce23559caf4db9a7f83f37804babc57ac325ff9`. CodeQL passed all 3 analyzers; the exact-head pull_request CI run is still in progress. No OIDC-to-agent identity bridge, live GitHub source/check/deployment evidence verifier, signed provider/model execution receipts, API authorization, deterministic decision writer or merge gate exists yet. The ledger's receipt-verification method is a storage hook, not a verifier. Issue [#204](https://github.com/ldc902/ai-business-ecosystem/issues/204) remains the controlling implementation/review tracker. Railway's model catalog exposes only Anthropic `claude-sonnet-5-5`; no cloud-agent tasks or automations exist, and no task was started.
- Stage 94 safeguards were selectively recovered through PR #200; Stage 95 failure closure was selectively recovered and merged through PR #201. Stage 96 was selectively recovered into PR #202; Stage 97 readiness diagnostics are in PR #203.
- Stage 109B.4/B parser and caller-pinned Ed25519 signature verifier were selectively recovered and merged through PR #199. The verifier does not establish an owner trust root or anti-rollback authority.
- Stage 98 source-bound council protocol was merged through PR #205 as documentation only; Issue #204 remains open because the actual council is not implemented.
- Railway has one API service and a 500 MB volume staged in an unapplied 25-change patch; zero deployments, no verified live domain and no running always-on worker.
- The prior owner-machine Ollama cycle ended with a blocked semantic review and no owner acceptance. Its one-run authorization is consumed; do not replay it.

## Current PR queue

PR [#202](https://github.com/ldc902/ai-business-ecosystem/pull/202) and [#203](https://github.com/ldc902/ai-business-ecosystem/pull/203) remain Draft and must not be merged; their source-council approval is not available. Documentation PR [#207](https://github.com/ldc902/ai-business-ecosystem/pull/207) remains Draft/unmerged and includes the already revised owner directive, which must not be edited again. Its last checked pre-refresh head was dac79c76621a4935f28f46708ef3e04c7d2abf23 (CI 6/6 and CodeQL 3/3); the checkpoint refresh advances the docs branch and needs fresh checks. The single bootstrap source PR is [#208](https://github.com/ldc902/ai-business-ecosystem/pull/208), branch `feat/stage-98-council-bootstrap-2026-12-06`, current exact head `3ce23559caf4db9a7f83f37804babc57ac325ff9` (16 commits, 5 files). It remains Draft/unmerged. CodeQL [47563787320](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47563787320) passed 3/3; pull_request CI [47563792502](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47563792502) is still in progress on the exact head, and push CI [47563786846](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47563786846) is separately running. The ledger and envelope are implemented, but OIDC identity, live GitHub evidence, signed model receipts, API routes, decision persistence and merge gate are still missing. No independent external human reviewer has been appointed; see Issue #204 comments 7444215382, 7444335665 and 7444610698. PR #208 cannot merge until implementation, exact-head checks, independent human review, active ruleset and all normal gates are satisfied. PR #206 remains merged as a6a5a4d1018b994fe929a638dc6caf3944fe7e12; closed historical branches are preserved.

## One next action

Continue only on the single bootstrap branch for PR #208. The envelope and immutable SQLite vote ledger now exist, but the council is not operational. Implement trusted GitHub Actions OIDC verification and role identity mapping next; follow with live exact-source/diff/check/deployment/ruleset evidence verification, cryptographic provider/runtime receipts, deterministic unanimous decision recording, freshness/stale invalidation, API authorization, and an independently enforced merge-eligibility gate. Do not create any fake vote or treat the ledger receipt-persistence hook as a verifier.

The owner's one-time external-review exception is recorded in Issue #204 comment 7444215382 and applies only to PR #208. It does not waive the later AI Council gate. The external human reviewer remains unappointed; the GitHub connector could not create an OpenSSF volunteer-review request (403), as recorded in Issue #204 comment 7444335665. PR #208 must stay Draft/unmerged until the complete bootstrap is tested, a real independent human reviews the exact final SHA, all six CI matrix jobs and three CodeQL analyzers pass, and the active ruleset/check/deployment inventory is freshly verified. Do not spend, run paid inference, read credentials, deploy, publish, contact buyers, or change the owner directive.