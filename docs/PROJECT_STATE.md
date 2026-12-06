# AI Business Ecosystem — current project checkpoint

**Checkpoint date:** 6 December 2026 (Asia/Ho_Chi_Minh)  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified main:** `1e614b9339c021c40894f60b0d65096fcbb1da2c` ([commit](https://github.com/ldc902/ai-business-ecosystem/commit/1e614b9339c021c40894f60b0d65096fcbb1da2c)).  
**Authority:** This is the only current operational checkpoint. `CONTINUE_HERE.md` is a pointer; dated stage and audit reports are historical evidence.

## 1. Executive status

The repository contains a governed AI orchestration prototype, durable control-plane foundations, provider adapters and local-first product packages. It is **not yet an operational autonomous business or production service**. The source-review council and production runtime remain critical dependencies.

| Area | Verified state |
|---|---|
| Durable task/agent/control-plane foundations | Implemented in source; no always-on production worker verified |
| Business-opportunity council | Five-role workflow exists; legacy `LLMGateway` remains demo-only |
| Individual-agent provider execution | OpenAI, DeepSeek and Groq adapters exist behind shared controls; dispatch remains disabled |
| GitHub source-review council | Stage 98 bootstrap is on Draft PR #208; not operational |
| Local Ollama runtime | Bounded operator-started path exists; historical review was blocked and its authorization is consumed |
| Hosting | Railway API service and 500 MB volume are staged, not deployed |
| Products | Local packages/workbenches exist; no verified customer validation, sale or revenue |

## 2. Exact current-main validation

Main is at `1e614b9339c021c40894f60b0d65096fcbb1da2c`, the merge commit for PR #210.

- Main CI [47586329753](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47586329753): six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed (6/6).
- Main CodeQL [47586329993](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47586329993): Python, JavaScript/TypeScript and GitHub Actions passed (3/3).
- PR #210 PR-event CI [47585465953](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47585465953) passed 6/6; its CodeQL [47585458938](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47585458938) passed 3/3.
- PR #210 merged the 6 December owner-instruction revision. It changed one documentation file only; it did not change application code or infrastructure.

These checks validate the exact main commit above. They do not prove deployment, live provider access, reviewer execution, customer demand or revenue.

## 3. Current pull requests and recovery surfaces

### Documentation synchronization — PR #211

[PR #211](https://github.com/ldc902/ai-business-ecosystem/pull/211) is a Draft documentation-only review surface on branch `docs/project-state-sync-2026-12-06`, based directly on current `main` `1e614b9339c021c40894f60b0d65096fcbb1da2c`. The initial branch head `b6034e7af582a990ef3d3da934ba5a66ec0df9e3` and follow-up checkpoint `0478638406ca77e66b1b0786902bcf3bd7390fb4` both received their own passing six-job CI and three-analyzer CodeQL runs. The subsequent exact checkpoint head `3c36f3ba1ccb14e429e09b07940c43ba113d9ef1` also passed CI [47592107708](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47592107708) 6/6 and CodeQL [47592103844](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47592103844) 3/3. This self-updating checkpoint intentionally records validation history rather than predicting the SHA of the commit that updates it; always read the live PR head and latest PR conversation before relying on checks. The previous recorded head `0f1f52cc02953557727a9b6775f69ae916e78a84` passed PR-event CI [47598295418](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47598295418) 6/6 and CodeQL [47598289863](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47598289863) 3/3. The latest recorded head before this session's handoff corrections was `b224b86325640e78b373fd204fee28389f5ab062`; its exact-head PR-event CI [47632149946](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47632149946) passed 6/6 and CodeQL [47632147382](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47632147382) passed 3/3. Follow-on head `b03f61714f3977ab0a25c236b091e06fa2fcb2ae` also passed PR-event CI [47633276420](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47633276420) 6/6 and CodeQL [47633272204](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47633272204) 3/3. The current handoff-only head is `2865570ec5217a03973324debd34efcbb4c6f516`; exact-head PR-event CI [47633660336](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47633660336) and dynamic CodeQL [47633656926](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47633656926) are still running, so no passing result is claimed for this latest head. No review has been submitted; PR #211 remains Draft/unmerged. The active ruleset requires one approving review, so mergeability metadata alone is not merge authorization. Every new head needs fresh checks.

### Active implementation — PR #208

[PR #208 — source-bound AI Council bootstrap](https://github.com/ldc902/ai-business-ecosystem/pull/208) remains **Draft/open/unmerged**.

- Branch: `feat/stage-98-council-bootstrap-2026-12-06`
- Current exact head: `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`; base: current `main` `1e614b9339c021c40894f60b0d65096fcbb1da2c`; 91 PR commits and 31 changed files.
- Previous exact head `7eae162b064d6a5fcfda96280d4ad9ef211ea1ee` passed PR-event CI [47589995634](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47589995634) 6/6 (1,925 passed, 1 skipped, 2 warnings per matrix job) and CodeQL [47589991707](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47589991707) 3/3. These results are historical for that predecessor only.
- A test-only follow-up at intermediate head `5aecdb823f627177395cd4924c6660b9e5a0f3d6` strengthened the registry-version digest test but used a non-canonical timestamp. PR CI exposed one failure in that test; the fixture was corrected to canonical six-digit UTC fractional seconds in current head `54cc5e0...`. No production logic changed in these two test-only commits.
- Fresh current-head PR-event CI [47590937791](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47590937791) completed successfully: all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed (6/6). Current-head CodeQL [47590933369](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47590933369) passed all three analyzers (3/3). Both runs bind to exact head `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`.
- Implemented in this bootstrap branch: immutable Git-object-based source patch capture with per-patch SHA-256 validation; complete canonical role-scoped reviewer packet bound to the exact diff, CI/CodeQL inventory, ruleset/deployment evidence and reviewer registry; 16,000-byte packet limit; explicit refusal of binary/LFS/symlink/submodule/incomplete/oversized diffs; assignment `task_input_sha256` bound to packet SHA; authenticated one-time OIDC admission returns only the assigned role's packet.
- Packet bytes are deterministically reconstructed from verified evidence; the ledger stores assignment/task digests, not a separate immutable packet-blob column. This remains a persistence/recovery consideration before provider execution.
- The HTTP router is deliberately not mounted. No role-specific reviewer workflow has executed, no signed provider/local model execution receipt exists, and no AI-council vote or decision has been recorded. All vote/model/merge/deployment authority flags remain false.
- The next distinct engineering dependency is a typed council-review run context that binds the exact packet to the existing provider one-shot approval, VND reservation, price binding, credential broker, one-attempt executor and usage settlement. Do not weaken `AgentRunLedger.create_run()`, create a dummy product work item, or add a parallel spend ledger. No provider request or credential read is authorized.

This is a validated bootstrap foundation, not an operational AI Council. Keep it Draft. The one-time independent human security review authorized for this bootstrap has not occurred. The active ruleset's stale-review invalidation requirement is now satisfied (`dismiss_stale_reviews_on_push=true`), but no role workflow has executed, no signed inference receipt or authenticated vote exists, and no Council quorum or merge-eligibility decision has been recorded. Do not claim source approval, reviewer execution, Council quorum or merge eligibility.

### Deferred source recovery — PRs #202 and #203

- [PR #202 — Stage 96 semantic-review diagnostics](https://github.com/ldc902/ai-business-ecosystem/pull/202): Draft/open; contains a bounded local reviewer diagnostic and regression tests.
- [PR #203 — Stage 97 council runtime readiness](https://github.com/ldc902/ai-business-ecosystem/pull/203): Draft/open; contains read-only council readiness diagnostics and tests.

Both branches are based on older main commit `ebbcdab776c0070305493575d02a25117e15a81b`, not current main `1e614b9339c021c40894f60b0d65096fcbb1da2c`. Neither has a source-council decision. Preserve them as recovery candidates; after Stage 98, compare their incremental source/test changes with current main and recover only what is still needed. Do not merge their old stacks wholesale.

### Closed documentation surface — PR #207

[PR #207](https://github.com/ldc902/ai-business-ecosystem/pull/207) was closed as a stale documentation review surface after PR #210 superseded its owner-instruction edit and its checkpoint was found behind main. Its branch was preserved. Its expanded external-review research was not merged or deleted; review it separately before any selective recovery.

## 4. Integrated architecture — reuse existing work

Current main already contains the FastAPI control plane and browser console; SQLite-backed queue, scheduler, agent/product registries and run/message ledgers; owner approvals, VND reservations, provider pricing, credential broker and usage/settlement foundations; OpenAI Responses and DeepSeek/Groq adapters; local Ollama and artifact/review tooling; provenance/evidence/adjudication controls; and six local-first product/workbench areas.

**Do not rebuild** these queues, registries, ledgers, provider adapters, pricing/reservation controls, credential boundaries, evidence tooling or product packages.

The business-opportunity council and GitHub source-review council are separate systems. The former still uses the demo-only legacy gateway; the latter is not operational. Individual-agent adapters do not make the business council live.

The four standalone product modules for CSV Quality, CSV Schema Guard, Finance Operations and Bank & Ledger Reconciliation are intentionally byte-identical to their application modules. Preserve packaging boundaries and parity tests; do not consolidate them as cosmetic cleanup.

## 5. Provider, runtime and deployment reality

- `DEMO_MODE=true`; OpenAI, DeepSeek and Groq dispatch switches remain false. Live billing-limit and data-sharing attestations remain false.
- No real provider request, paid inference or provider usage settlement is verified. Anthropic and Gemini adapters are not implemented in the governed executor.
- Live Railway inventory for project `AI Business Ecosystem`, production environment `de061f35-5f61-4687-955e-3a23fb001f6a`: no live services and no deployments. One API service (`ai-business-ecosystem-api`) and one 500 MB volume (`ai-business-ecosystem-state`, mount `/app/data`) are both `staged-create` only in patch `132629c2-08a3-4416-808e-ff9f57cb6e7d` (25 staged changes; service 22, volume 3). No domain or running always-on worker is verified. No variable values or secret values were read.
- The staged configuration names `DEMO_MODE`, worker and provider-dispatch/billing/data-sharing controls, but the environment is not live. No provider dispatch, spend, credential retrieval or production deployment has been authorized by this continuation.
- SQLite is single-instance. Do not add API/worker replicas before the complete shared-state migration and concurrency design are implemented and verified.
- The repository is public. Source, branches, issues, pull requests, workflow logs and artifacts must be treated as public. Never commit credentials, customer exports, private evidence or personal data.

The sole active main ruleset is ID `28840062` (`main`). A live GitHub read on 6 December 2026 confirms it enforces one approving review, latest-push approval, review-thread resolution, `dismiss_stale_reviews_on_push=true`, strict status checks for all six CI matrix jobs plus three CodeQL analyzers, branch deletion/non-fast-forward restrictions and no bypass actors. The stale-approval requirement used by Stage 98 is now satisfied. Classic branch-protection enforcement is disabled; the active repository ruleset is authoritative.

## 6. Product and commercial status

| Product/workbench | Verified position |
|---|---|
| CSV Quality Starter | Local-only utility; no customer validation or revenue evidenced |
| CSV Schema Guard | Local-only schema-drift tool; supported customer kit is manual CLI use |
| Finance Operations Exception Auditor | Local-only exception review; no customer financial files or revenue evidenced |
| Bank & Ledger Reconciliation | Conservative local pilot candidate; no real export/customer validation evidenced |
| Creative Pack Workbench | Deterministic brief/asset preparation and silent procedural mockup; not generative footage, voice or music |
| Short-form Ad Studio | Draft offer, listing and fulfillment collateral; not a live generative-media service or published offer |

Research, offer copy, interview guides and proposal drafts are not evidence of customer contact, consent, a signed pilot, payment or cleared revenue. No buyer contact, signed pilot, sale, payout or revenue is verified.

## 7. Open dependencies

1. **Issue #204 — source-bound AI-Council approval:** finish and independently verify the Stage 98 bootstrap. This is the current source-change gate.
2. **Issue #103 — provider-neutral spend enforcement for the business council:** reuse the existing executor, owner approval, VND reservation, pricing, credential and settlement foundations; do not build a parallel spend system.
3. **Issue #109 — durable provider usage receipts and crash-safe settlement recovery:** retain uncertain reservations; never replay a paid provider request to recover missing usage.
4. **Issue #102 — GitHub Actions runner allocation:** historical account/quota issue; current main CI has allocated runners and passed.
5. **Issue #104 — Windows scheduled runner:** deferred; do not advertise scheduler automation beyond the verified manual CLI kit.
6. **Issue #106 — Higgsfield integration:** deferred until spend controls, provider/account access, cost/rights checks and explicit authorization are satisfied.
7. **Issue #2 — seller-demand validation:** unresolved; no interviews, sanitized export validations, paid pilots or revenue may be claimed.

## 8. Documentation authority and anti-duplication rules

- `AGENTS.md`: repository-wide engineering and security rules.
- `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`: latest owner-supplied project instruction, revised and merged on 6 December 2026. Its historical filename is retained for continuity; do not revise its contents without a new owner instruction.
- `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`: earlier 2 December owner wording and operational interpretation; read consistently with the later owner instruction.
- `docs/PROJECT_CHARTER.md`: mission, architecture and approval boundaries.
- `docs/PROJECT_STATE.md`: sole current operational checkpoint.
- `CONTINUE_HERE.md`: concise resume pointer, not another chronology.
- `docs/README.md`: documentation catalogue and report navigation.
- `docs/ROADMAP.md`: stage map; stage reports remain historical evidence.
- `docs/DECISION_LOG.md`: chronological architecture decisions.
- `docs/STAGE_*.md`: immutable dated implementation evidence; never assume a historical status is current.

Do not create another current-status report. Preserve historical reports and useful branches. Close stale review surfaces with an explanation; do not delete branches or rewrite history. Update this checkpoint and the short root handoff after material changes.

## 9. Do not repeat

- Do not recreate Stage 11A, queue/scheduler/agent ledgers, provider executor/adapters, credential broker, budget/pricing controls, artifact verification or existing product modules.
- Do not merge PRs #202/#203 or the old PR #195–#198 stack wholesale.
- Do not repeat the consumed owner-machine Ollama run or local keyring setup.
- Do not treat demo council output, static inspection, CI, CodeQL, bot feedback or an HTTP adapter as genuine council approval or proof of inference.
- Do not deploy Railway's staged patch, enable paid provider dispatch, retrieve credentials, publish, contact buyers, purchase services, complete KYC or move money without the required action-specific authorization.

## 10. One next action

PR #208 remains at exact head `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`; its exact-head CI is green 6/6 and CodeQL is green 3/3. The one-time independent human security review authorized for this bootstrap is still outstanding; the review handoff package is prepared in `STAGE_98_HUMAN_REVIEW_REQUEST_2026-12-06.md`, but no request has been submitted and no reviewer has accepted the exact-head scope. The stale-approval policy mismatch is resolved: live ruleset `28840062` now reports `dismiss_stale_reviews_on_push=true`. No-cost route screening also ruled out CodeCR, Veridical.dev and ReviewRouter as AI/automated review tools, not the required human reviewer; see [Issue #204 comment 7455128091](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7455128091). A further check found Anthropic OSS Scanner has human-reviewed vulnerability-disclosure reports but targets established critical projects and does not promise an exact-head PR security review; Snyk offers tooling/support rather than an independent manual audit; and OpenSSF security-reviews is a collection of reviews already performed, not a reviewer assignment service. Details and sources are in [Issue #204 comment 7455194271](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7455194271). FreeCodeAudit/Webisoft remains the only identified direct manual-engineer audit route, but its request has not been submitted because truthful owner contact fields are not available and its FAQ distinguishes a codebase audit from a PR review. Keep PR #208 Draft/unmerged until a reviewer agrees to inspect the exact frozen head and supplies a traceable human-authored report, any findings are resolved, exact-head checks are rerun if needed, and all other merge conditions are complete. This review is not an AI-Council vote and does not approve subsequent source changes. Separately, the source review path is not yet operational: role-specific workflows are absent, the HTTP router is unmounted, receipt-verification is only a persistence hook, and there are no genuine execution receipts or authenticated votes. PR #211 remains Draft/unmerged; its latest exact head and checks are recorded above and must be re-fetched after this checkpoint commit.
