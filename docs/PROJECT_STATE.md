# AI Business Ecosystem — current project checkpoint

**Checkpoint date:** 6 December 2026 (Asia/Ho_Chi_Minh; exact-head checks reverified)  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified main tip:** [`4e8c85ccfc6ffbac602fe9ecf6c7e5591e28d9c5`](https://github.com/ldc902/ai-business-ecosystem/commit/4e8c85ccfc6ffbac602fe9ecf6c7e5591e28d9c5), parent `a6a5a4d1018b994fe929a638dc6caf3944fe7e12`; the tip changes only `CONTINUE_HERE.md` and `docs/PROJECT_STATE.md`.  
**Checkpoint rule:** This is the only current-state handoff. Stage reports and older audit documents are historical evidence, not competing status sources.

## 1. Executive status

The repository contains a governed AI orchestration prototype and six local-first product/workbench areas. It is **not yet an operational autonomous business or production service**. The source-review council is the main blocker to further source-code changes under the owner's directive.

| Capability | Verified state |
|---|---|
| Durable agent/task infrastructure | Implemented in source; no always-on service verified |
| Business-opportunity council | Five-role workflow exists, but its legacy provider gateway remains demo-only |
| Individual-agent provider execution | OpenAI, DeepSeek and Groq adapters exist behind common controls; all dispatch remains disabled |
| GitHub source-review council | Partial bootstrap on Draft PR #208: canonical envelope/ledger, pinned OIDC identity, PR/run binding and immutable Git-tree/blob diff verifier exist; CI/CodeQL inventory, policy/deployment evidence, signed execution receipts, API and decision gate remain incomplete |
| GitHub `main` protection | Active repository ruleset #28823231 targets `~DEFAULT_BRANCH`; see §4 for exact rules |
| Local Ollama runtime | Bounded operator-started path exists; prior local review ended blocked and was not accepted |
| Cloud hosting | Railway resources are staged only; no live deployment or running worker verified |
| Products | Local packages/workbenches and draft commercial materials exist; no verified customer revenue |

## 2. Exact latest validation on current `main`

The latest verified `main` tip is `4e8c85ccfc6ffbac602fe9ecf6c7e5591e28d9c5`, a documentation-only checkpoint commit whose parent is the documentation consolidation merge `a6a5a4d1018b994fe929a638dc6caf3944fe7e12`. Its changed paths are `CONTINUE_HERE.md` and `docs/PROJECT_STATE.md`.

- Main CI [47543651955](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47543651955): all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed (6/6) on exact SHA `4e8c85c...`.
- Main CodeQL [47543651842](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47543651842): Python, JavaScript/TypeScript and GitHub Actions analyzers passed (3/3) on exact SHA `4e8c85c...`.
- Signed Build Attestation [47544255817](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47544255817): `build-wheel` and `attest-wheel` both passed (2/2) on exact SHA `4e8c85c...`.
- PR #206 documentation merge `a6a5a4d...` passed exact-head CI 6/6 and CodeQL 3/3 before merge. It changed documentation only and did not change application or infrastructure behavior.
- The owner previously disabled Cloudflare Preview and automatic production deployment. No production deployment was manually triggered. Railway still has no live deployment; see §4.

These checks are current-main evidence, not proof that the ecosystem is deployed, that live provider inference works, or that the business council is operational.

## 3. Integrated architecture — reuse, do not rebuild

The current source already includes:

- Stage 94 local-runtime safeguards were selectively recovered through PR #200 at `9d4b5cad05da4cb4b9450bfa0502d2020fd7a2b6`; Stage 95 assigned-run failure closure was selectively recovered and merged through PR #201 at `ebbcdab776c0070305493575d02a25117e15a81b`. The historical owner-machine Ollama run remains blocked and unaccepted; its one-run authorization is consumed.
- Stage 109B.4 structural trust-bundle parsing and the Stage 109B.4B caller-pinned Ed25519 verifier were selectively recovered through PR #199 at `34ec683f29417a986e936d417a335bb9195f3a1a`. Exact-head CI [47505356315](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47505356315) passed all six OS/Python jobs (1,492 passed / 1 skipped per job). This is signature verification against an explicitly supplied key only; no authenticated owner root, trust enrollment, anti-rollback authority or host admission is configured.
- Stage 98 source-review council protocol was merged as documentation only through PR #205 at `a0c31162f6bbc9e0a46c8a1ebd90eb552495b77b`. It is a design specification, not an implemented council or approval decision. Issue #204 remains open.

- FastAPI control plane and browser console.
- SQLite-backed queue, scheduler, agent registry, owner goals, product portfolio, agent runs, messages and append-only audit records.
- Source-bound run contracts, authenticated agent messaging, artifact writer/verifier, independent reviewer, owner adjudication/completion records and GitHub Actions provenance verification.
- Owner-scoped approvals, VND budget reservations, immutable provider price bindings, a credential broker and usage receipts.
- A shared one-attempt provider executor with OpenAI Responses and fixed-base DeepSeek/Groq adapters.
- A bounded local Ollama runtime and source-workspace reader.
- Local product modules and standalone packages for CSV Quality, CSV Schema Guard, Finance Operations Exception Auditor, Bank & Ledger Reconciliation and Creative Pack.

Important separation:

1. The five-role business-opportunity council still uses the demo-only legacy `LLMGateway`; it is not the GitHub source-review council. The current Railway model catalogue exposes only Anthropic `claude-sonnet-5-5`; read-only task and automation inventories are empty. No task was launched because it would incur costs and no operation-specific spend approval exists.
2. The individual-agent provider executor supports OpenAI, DeepSeek and Groq, but does not turn the business council into a live provider council.
3. The GitHub source-review council is not operational. Draft PR #208 additionally contains `github_actions_review_source.py`, a read-only live verifier that rechecks the open PR/author/base/head/merge-base, fetches exact commit/tree/blob objects, rejects truncated or ambiguous trees/forks, hashes retrieved blob bytes against Git object IDs, recognizes only exact-object renames, and reproduces the canonical diff manifest. On current head `b4357ba89eb13246c0b3717085026930cac6a8eb`, CodeQL passed 3/3; the six PR-event CI jobs remain in progress. Still missing: exact six-job CI and three-analyzer CodeQL run/context verification, required-check/deployment/ruleset evidence, cryptographic model-execution receipts, server-authorized API routes, deterministic unanimous decision persistence, reviewer workflows, and a separate merge gate. The source verifier binds LFS pointer metadata but does not fetch external LFS object payloads; treat any required unresolved external object as blocked. No authenticated council vote or independent external human review has occurred.

**Do not recreate** existing queues, ledgers, provider adapters, credential controls, budget controls, artifact verification or product modules. The intentional standalone copies of product modules are packaging boundaries; existing parity tests must be kept.

## 4. Operational and provider reality

- `DEMO_MODE=true` remains the default. OpenAI, DeepSeek and Groq agent-dispatch switches remain false; live billing-limit and data-sharing confirmations remain false.
- No current-main evidence establishes a real cloud-provider request or paid usage. A local Windows OpenAI keyring status is owner-reported and is not permission or remote-worker credential availability. Current connector discovery did not expose callable Anthropic, Gemini, DeepSeek or Groq inference tools. GitHub Models hosted inference (including its API and BYOK) was retired on 30 July 2026; the Actions app's visible `models: read` permission is not usable inference access. See [the external-review assessment](EXTERNAL_REVIEW_BOOTSTRAP_ASSESSMENT_2026-12-05.md#12-6-december-2026--github-models-inference-retirement).
- The historical owner-machine Ollama run used an earlier PR source. Artifact bytes/provenance were checked, but semantic review returned `blocked`; no owner acceptance was recorded. That one-run authorization is consumed. Do not replay it.
- Railway has one API service and one 500 MB volume staged in an unapplied 25-change production patch. There are zero verified deployments, no live domain and no running always-on worker. Do not apply the patch or inspect secret values under a generic continuation instruction.
- SQLite is single-instance. Do not add API/worker replicas until the complete shared-state migration and concurrency plan are implemented and verified.
- The repository is public. Source, branches, PRs, issues, logs and workflow artifacts must be treated as public. GitHub repository ruleset #28823231 (name `main`) is now `active` and explicitly targets `~DEFAULT_BRANCH`. It requires one approving PR review, approval of the latest push, dismissal of stale approvals, resolution of review threads, all nine required CI/CodeQL checks, up-to-date branches, and blocks deletion/non-fast-forward updates. Bypass actors are empty and the connected account's `current_user_can_bypass` is `never`. GitHub's branch object reports `protected: true`. The separate classic branch-protection block still reports `enabled: false`; the active ruleset is the enforcement mechanism. This baseline GitHub review is not a substitute for the Stage 98 AI-council decision.

## 5. Product and commercial status

| Product/workbench | Current truthful position |
|---|---|
| CSV Quality Starter | Local-only utility; no real customer validation or revenue evidenced |
| CSV Schema Guard | Local-only schema drift tool; customer kit supports manual CLI use; do not promise Windows Task Scheduler automation |
| Finance Operations Exception Auditor | Local-only invoice/payment exception review; no real customer financial files or revenue evidenced |
| Bank & Ledger Reconciliation | Conservative local pilot candidate; no real export/customer validation or revenue evidenced |
| Creative Pack Workbench | Deterministic creative brief and silent procedural motion-graphics mockup; not generative footage, voice or music |
| Short-form Ad Studio materials | Draft offer, listing, fulfilment and proposal assets; not a live generative-video service or published offer |

Research files under `docs/` are hypotheses and dated evidence. Interview guides and outreach/proposal drafts have not been sent. No buyer contact, signed pilot, payment, cleared revenue or payout is verified.

## 6. Active issues and dependency order

1. **Issue #204 — source-bound AI-council approval:** critical prerequisite. It defines exact repository/base/head/diff/check binding, independent authenticated reviewer roles, blocker precedence, staleness invalidation and non-authorizing merge eligibility.
2. **Issue #103 — provider-neutral spend enforcement for the multi-provider business council:** keep live council execution locked; reuse the existing provider and budget path.
3. **Issue #109 — durable provider usage receipts and crash-safe settlement recovery:** retain uncertain holds; never repeat a paid provider request to recover missing usage.
4. **Issue #102 — GitHub Actions runner allocation:** historical account/quota incident. Current main CI has runners and is green; account billing limits are not inferred from this run.
5. **Issue #104 — Windows Task Scheduler CLI path:** deferred; the currently supported CSV Schema Guard customer kit is manual CLI use.
6. **Issue #106 — Higgsfield API integration:** deferred until spend guard, provider account, cost/rights and explicit authorization gates exist.
7. **Issue #2 — seller-demand validation:** unresolved; no interviews, sanitized export validations, paid pilots or revenue may be claimed.

## 7. Pull-request policy and current queue

- PR #206 — documentation consolidation — **merged** as `a6a5a4d1018b994fe929a638dc6caf3944fe7e12` from exact branch head `d722884cfaa22161e3ce36adb6ed963ae960e96f`. It changed 21 root/docs paths only. Exact-head CI [47542752681](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47542752681) passed 6/6 and CodeQL [47542747526](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47542747526) passed 3/3. This PR did not change application or infrastructure behavior.
- PR #202 (Stage 96) and PR #203 (Stage 97) remain Draft, based on old stacked ancestry, and lack genuine source-council decisions. Do not merge or recover them wholesale.
- PR #207 is the active documentation-only review surface on `docs/live-governance-checkpoint-2026-12-06`. Its four-file diff remains documentation-only. The owner-directive file on this branch contains the already revised 6 December wording (blob `2cb3618b5533fb26314556446bb6c39ea28868cc`); this checkpoint does not edit or revise it. Before this refresh, its exact head was `dc48ce47b49414bc653996d8b277f789c6fc4f3a`; this status refresh advances the docs branch, so checks for its resulting head must be re-run. Independent GitHub PR reviews and review threads were last observed as 0; recheck before any merge consideration.
- PR #208 is the **single bootstrap-only source PR** authorized by the owner in [Issue #204 comment 7444215382](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7444215382). Branch: `feat/stage-98-council-bootstrap-2026-12-06`. Current exact head: `b4357ba89eb13246c0b3717085026930cac6a8eb` (25 commits, 11 changed files). It contains the canonical envelope and typed diff manifest, append-only SQLite council ledger, GitHub RS256 OIDC identity verifier, live Actions run/current-PR binding, and the new immutable Git-tree/blob source verifier plus adversarial tests. Source verification checks exact PR author/base/head/merge-base identity, fetches complete base/head trees, validates Git blob object IDs against retrieved bytes, blocks truncated/ambiguous trees and fork sources, and compares the recreated manifest digest/size to the envelope. CodeQL [47567805533](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47567805533) passed all three analyzers (3/3). Pull-request CI [47567808655](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47567808655) is still in progress on this exact head; do not claim 6/6 until all six jobs complete. Push CI [47567803865](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47567803865) is separate and cannot substitute for PR-event CI. PR #208 remains Draft/unmerged. No reviewer workflows are enabled, no genuine model-execution receipt is verified, no council vote has occurred and no independent external human reviewer has been appointed. Still missing are exact CI/CodeQL inventory verification, required-check/deployment/ruleset evidence, signed provider/runtime receipt verification, server-side API authorization, immutable deterministic decision persistence and a separate merge-eligibility gate. The LFS pointer SHA/size is bound, but the external LFS payload itself is not retrieved; require its separate resolution if the reviewed diff depends on it. The ledger's receipt-verification method remains a persistence hook only and must not be exposed to untrusted callers.
- The owner explicitly authorized one independent external security-review exception for PR #208 only. It is not an AI-council vote, does not permit merge without an actual independent reviewer of the exact final head, and does not waive Stage 98 for any subsequent source change. The reviewer search and inability to create an issue in the unrelated OpenSSF repository are recorded in [Issue #204 comments 7444248422 and 7444335665](https://github.com/ldc902/ai-business-ecosystem/issues/204). No person has been contacted/appointed and no paid engagement or external service was initiated.

Keep only focused, reviewable work surfaces. Before reopening or recovering any historical branch, compare it with live `main`, identify the exact incremental files, check dependency order, and create one new PR on current main. Never merge stale stacked ancestry wholesale.

The owner has explicitly authorized the first route as a **single bootstrap-only external security-review exception**, recorded in Issue #204 comment 7444215382. PR #208 is the only source PR covered by that exception. It must receive a genuine independent human security review of its exact final head before merge; the exception is not an AI-council vote and cannot be reused. The council implementation must still establish the full Stage 98 three-role identities, source-bound runs/receipts, minimum two evidenced model lineages, unanimous append-only ledger, deterministic evaluator, stale-decision invalidation and separate merge gate. All later source changes remain subject to genuine AI-council approval. The code audit findings remain: no GitHub OIDC-to-agent identity bridge exists, the product-bound AgentRunLedger cannot be reused unchanged, the CI verifier expects two jobs rather than six, and the main artifact attestation is not a model-review receipt. No external human reviewer is currently appointed; see Issue #204 comments 7444248422 and 7444335665.

Branches and closed PR history are preserved; closing a stale PR is not permission to delete its branch.

## 8. Documentation authority and anti-duplication rules

- `AGENTS.md`: repository-wide engineering and security rules.
- `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`: the owner's current 6 December replacement directive, saved verbatim; the superseded 2 December directive is no longer in this file.
- `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`: current verbatim owner deployment directive and its operational interpretation.
- `docs/PROJECT_CHARTER.md`: mission and approval boundaries.
The 6 December replacement directive reinforces the ecosystem vision, AI-led routine work and the owner's preference to avoid routine intervention. Its aspirations do not establish that AI systems are human/conscious, do not prove autonomous operation or revenue, and do not supersede the approval, privacy, security, legal, provider-spend and deployment gates in `AGENTS.md`, `docs/PROJECT_CHARTER.md` and the deployment directive. The stated possible funding amount remains an offer to provide funds, not proof of transfer or blanket authority to spend.
- `docs/PROJECT_STATE.md`: sole current operational checkpoint.
- `CONTINUE_HERE.md`: concise resume pointer to this checkpoint.
- `docs/README.md`: documentation catalogue, classifications and report navigation.
- `docs/ROADMAP.md`: dependency/stage history and high-level sequence.
- `docs/DECISION_LOG.md`: chronological architecture decisions.
- `docs/STAGE_*.md`: immutable, dated implementation evidence; their status is as-of the document's date, not necessarily current.

Never add a second "current status" report. Update this checkpoint and the root handoff after a material state change. Preserve old detailed records in `docs/archive/` or their existing stage reports; do not duplicate them into new reports.

## 9. Do not repeat

- Do not rebuild Stage 11A, the durable queue, run/message ledgers, provider executor, OpenAI/DeepSeek/Groq adapters, price/reservation controls, credential broker or product modules.
- Do not reopen old monolithic stacks or merge stacked PR ancestry wholesale.
- Do not repeat local keyring setup or the consumed local Ollama run.
- Do not attempt GitHub Models hosted inference: its playground, catalog, inference API and BYOK were retired on 30 July 2026; `models: read` is not a working inference route.
- Do not treat demo council output, structural validation, CI, or bot comments as source-review approval.
- Do not enable live provider calls, spend, credentials, deployments, publication, buyer contact, purchases, KYC or money movement without their specific gates.

## 10. One next action

Continue the complete Stage 98 source-review council **within the single authorized Draft PR #208**. The immutable PR/tree/diff verifier has now been added. After the current exact-head CI completes, build the live CI/CodeQL evidence verifier: require one PR-event CI run bound to the exact PR/base/head with exactly six successful OS/Python jobs and required test steps, plus one dynamic CodeQL run bound to that same head with exactly three successful analyzers. Keep the separate push-event run from satisfying PR checks. Then snapshot and fail closed on current required-check/deployment/ruleset evidence. After this evidence boundary, implement genuine signed provider/runtime execution-receipt verification, server-authorized OIDC/registry/ledger API routes, global JTI replay prevention, deterministic unanimous decision persistence, stale-evidence invalidation and a separately enforced merge-eligibility gate. Never let request bodies select identity/provider/model; do not weaken product AgentRunLedger invariants, fabricate votes, treat the receipt persistence hook as verification, or enable review workflows before the verifier receiver is complete. The external human reviewer remains unappointed and must review the exact final PR #208 head before merge. Keep the PR Draft/unmerged until every Stage 98 gate is met. Do not edit the owner directive, run paid inference, read credentials, deploy, publish, contact buyers, or perform financial actions.