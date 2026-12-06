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

[PR #211](https://github.com/ldc902/ai-business-ecosystem/pull/211) is the current Draft documentation-only review surface on branch `docs/project-state-sync-2026-12-06`. It aligns this checkpoint, root handoff and status-bearing reference documents with live repository evidence. Its initial PR head `966fcd837507c3143ac52099d08eff56f53db6f9` is superseded by this checkpoint follow-up; re-fetch the live PR head and its exact-head checks before relying on them. Do not merge it until its own six CI jobs, CodeQL 3/3, review requirements and effective repository ruleset have been verified.

### Active implementation — PR #208

[PR #208 — source-bound AI Council bootstrap](https://github.com/ldc902/ai-business-ecosystem/pull/208) remains **Draft/open/unmerged**.

- Branch: `feat/stage-98-council-bootstrap-2026-12-06`
- Recorded head: `2e9023dd1e54e0cfe25b94a4e5fc64bb7b84abe1`
- PR-event CI [47584262804](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47584262804) passed 6/6 and CodeQL [47584258657](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47584258657) passed 3/3 on that exact head.
- The branch is 84 commits ahead and 2 commits behind current main. Its predecessor-head checks must be rerun after reconciling those two newer main commits.
- The implementation adds canonical review envelopes, an immutable SQLite ledger, OIDC and GitHub source/check verifiers, policy/deployment evidence handling, candidate/registration/admission services, and a guarded HTTP adapter with durable idempotency.
- The HTTP router is deliberately not mounted. No independent reviewer has submitted a review; no role-specific reviewer workflows have executed; no genuine signed model-inference receipts or council votes exist.

This is a substantial bootstrap implementation, not an operational AI Council. Keep it Draft until its source is synchronized, all exact-head checks/evidence gates pass, and the one-time independent human security review of the final frozen head is completed. That narrow exception applies only to PR #208; it is not an AI-Council vote or a waiver for later source changes.

### Deferred source recovery — PRs #202 and #203

- [PR #202 — Stage 96 semantic-review diagnostics](https://github.com/ldc902/ai-business-ecosystem/pull/202): Draft/open; contains a bounded local reviewer diagnostic and regression tests.
- [PR #203 — Stage 97 council runtime readiness](https://github.com/ldc902/ai-business-ecosystem/pull/203): Draft/open; contains read-only council readiness diagnostics and tests.

Both branches are based on an older main and are 15 commits behind the current tip. Neither has a source-council decision. Preserve them as recovery candidates; after Stage 98, compare their incremental source/test changes with current main and recover only what is still needed. Do not merge their old stacks wholesale.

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
- Railway production contains one staged-create API service and one staged-create 500 MB volume in an unapplied patch reported as 25 changes. The deployment inventory is empty: zero deployments, no live service/domain and no always-on worker.
- SQLite is single-instance. Do not add API/worker replicas before the complete shared-state migration and concurrency design are implemented and verified.
- The repository is public. Source, branches, issues, pull requests, workflow logs and artifacts must be treated as public. Never commit credentials, customer exports, private evidence or personal data.

GitHub branch metadata currently reports `protected=true`, while the classic branch-protection object reports disabled enforcement and no required contexts. PR #207 recorded an active repository ruleset, but its details could not be independently retrieved through the current connection. Verify the effective ruleset and required checks before relying on branch protection for a merge.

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

Re-fetch the live head of documentation PR #211 and complete its exact-head validation: six PR-event CI jobs, CodeQL 3/3, required review checks and effective repository ruleset. Merge only if every repository requirement passes and no deployment side effect is triggered. After this documentation sync is safely integrated, reconcile PR #208 with its two newer main commits and rerun its exact-head checks.
