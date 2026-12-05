# AI Business Ecosystem — current project checkpoint

**Checkpoint date:** 6 December 2026 (Asia/Ho_Chi_Minh; live audit at 02:02)  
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
| GitHub source-review council | Not implemented; Issue #204 is the controlling blocker |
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
3. The GitHub source-review council has no authenticated PR/diff assignment, immutable vote ledger or aggregate approval decision yet.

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
- PR #202 (Stage 96) and PR #203 (Stage 97) remain the two open source-code PRs; both remain Draft, have no submitted reviews, and lack genuine source-council decisions. Do not merge them.
- PR #207 is the active documentation-only review surface on docs/live-governance-checkpoint-2026-12-06. Its four-file diff contains 291 additions / 26 deletions and changes documentation only. The owner-directive file contains only the 6 December replacement wording on this PR branch; main still has the previous 2 December directive until PR #207 is independently reviewed and merged. At the live pre-refresh head 2310a3a7f1e876590cc5a9d06bafabbbc6aa06f1, CI run [47556563478](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47556563478) had five of six matrix jobs passed; Windows / Python 3.12 remained in progress. All three required CodeQL analyzer checks passed (3/3) in run [47556562368](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47556562368), and its aggregate CodeQL check succeeded. Thus eight of the nine required ruleset contexts had passed and one remained pending at this snapshot. Independent PR reviews: 0; review threads: 0. This checkpoint edit advances the PR head; re-fetch and verify all checks on the new exact SHA. Keep the PR Draft until exact-head checks pass and the independent review required by active ruleset #28823231 is satisfied.

Keep only focused, reviewable work surfaces. Before reopening or recovering any historical branch, compare it with live `main`, identify the exact incremental files, check dependency order, and create one new PR on current main. Never merge stale stacked ancestry wholesale.

The source-code gate remains closed until Issue #204 provides a genuine independent source-review path. The 6 December source-level audit also found no existing bridge from GitHub OIDC reusable-workflow identity claims to the bearer-credential identities authenticated by require_agent_identity; the latter is loopback-only. The product-bound AgentRunLedger.create_run() does not create a PR review assignment, the CI verifier expects two jobs rather than the required six, and the existing main-branch artifact attestation verifies a build artifact rather than a model review receipt. CI, CodeQL, static inspection, proposal validation, artifact provenance and this checkpoint are not AI-council votes. Draft PRs without that decision are not merge-ready.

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

Continue the no-source council bootstrap investigation. Stamp 2.x remains a design reference, not an eligible council: its server path has one signer and one Anthropic model configuration, while peer-agent reviews are non-attesting/non-gating. GitHub Models hosted inference is retired and cannot be used despite the visible `models: read` GitHub App permission. Current connected-plugin discovery did not expose callable Anthropic, Gemini, DeepSeek or Groq inference. The only remaining no-cost avenue identified in this pass is a local open-weight model runner on public GitHub Actions. Current public Linux runners list 4 CPUs, 16 GB RAM and 14 GB SSD; plausible Q4_K_M weight files include Qwen3-8B (5.03 GB), Phi-4-mini-instruct (2.49 GB) and Mistral-7B-Instruct-v0.3 (4.37 GB). These are weight sizes only; no model was downloaded or run, and peak memory, speed, context handling, accuracy and receipt integrity remain unmeasured. Under the current Stage 98 wording, distinct local model identities can potentially provide two distinct provider/model lineage tuples even under one `local` provider ID, but only when each is separately authenticated and has its own model/adapter snapshot, exact input digest and immutable execution receipt. This is not evidence of two external AI providers. Keep source/workflow changes blocked until a non-self-authorizing bootstrap proves three distinct credential-authenticated identities, at least two independently evidenced provider/model lineages, exact PR/base/head/diff/CI/CodeQL/deployment evidence, unanimous append-only decisions and staleness invalidation. Do not install/deploy/copy Stamp, use the retired GitHub Models API, replay the consumed local Ollama authorization, or spend on provider calls.
