# AI Business Ecosystem — current project checkpoint

**Checkpoint date:** 6 December 2026 (Asia/Ho_Chi_Minh)  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Current `main`:** `1e614b9339c021c40894f60b0d65096fcbb1da2c`  
**Current engineering work surface:** Draft PR [#212](https://github.com/ldc902/ai-business-ecosystem/pull/212), based on the separate frozen reference `stage-98-bootstrap-base-54cc5e0` at `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`.  
**Latest validated implementation snapshot:** `c4cff348d34d1e70f3591a2e85be2461049808b6`. Exact-head push CI 6/6, pull-request CI 6/6 and Stage 98 CodeQL 3/3 passed on this snapshot. This independent-review handoff is documentation-only; its new PR head must receive fresh validation.  
**Checkpoint rule:** This is the sole current-state handoff. Stage reports are dated implementation evidence, not competing status sources.

## 1. Executive status

The repository contains a substantial governed AI orchestration prototype, existing local-first products, and a new Stage 98 source-bound review implementation in one Draft PR. It is **not yet an operational autonomous business or production service**. The source-review council has advanced from a design-only protocol to a tested implementation, but it has not completed the independent human-review, trusted-host, identity, signing-key, or deployment prerequisites needed for operation.

| Capability | Verified state |
|---|---|
| Durable agent/task infrastructure | Implemented in source; no always-on production worker verified |
| Business-opportunity council | Five-role flow exists, but its legacy provider gateway remains demo-only |
| Individual-agent provider execution | OpenAI, DeepSeek and Groq adapters exist behind common controls; all dispatch remains default-off |
| GitHub source-review council | Stage 98 services and HTTP adapter are implemented in Draft PR #212; router not mounted and no live round/admission/vote demonstrated |
| Reviewer workflows | Three pinned role-specific workflows plus dispatcher exist; owner-managed flags remain unset, so all role jobs are skipped |
| Cloud hosting | Railway resources are staged only; no live service, deployment, domain or running worker verified |
| Products | Local packages/workbenches and draft commercial materials exist; no verified customer validation, sale or revenue |

No claim of autonomous operation, consciousness, live inference, production deployment, customer contact, revenue or payout is supported by current evidence.

## 2. Exact repository baseline and validation

### Current `main`

The current main head is `1e614b9339c021c40894f60b0d65096fcbb1da2c`, a documentation-only owner-directive revision merged through PR #210. Main CI [47586329753](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47586329753) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs. Main CodeQL [47586329993](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47586329993) passed all three analyzers. Signed build attestation [47586948977](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47586948977) completed successfully. The owner directive file on main is unchanged by this checkpoint.

### Stage 98 implementation snapshot in PR #212

The latest validated implementation snapshot at this checkpoint is `c4cff348d34d1e70f3591a2e85be2461049808b6`. Its exact-head results are:
- Push CI [47656318774](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47656318774): all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed.
- Pull-request CI [47656323737](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47656323737): all six matrix jobs passed.
- Exact-head Stage 98 CodeQL [47656318809](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47656318809): Python, JavaScript/TypeScript and GitHub Actions analyzers passed (3/3). Each retained one SARIF artifact and each local summary reported zero query results.

SARIF is not uploaded to GitHub Code Scanning because the repository's default Code Scanning setup is enabled; do not describe this custom scan as a Code Scanning alert refresh. Artifacts retained at the checkpoint were Python `15991040449`, JavaScript/TypeScript `15989814341` and GitHub Actions `15990631416`.

The dispatcher run [47656323812](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47656323812) completed with all three role jobs skipped. This is expected while owner-managed `COUNCIL_REVIEW_WORKFLOWS_ENABLED` and `COUNCIL_REVIEW_API_URL` remain unset; it does not prove OIDC admission or inference. PR #212 has no submitted human review or inline review thread at the preparation checkpoint.

### PR ancestry and review status

- PR #212 is open, Draft and unmerged. Its base is the separate frozen ref `stage-98-bootstrap-base-54cc5e0` at exactly `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`.
- PR #208's own branch later advanced to `94269f07e880105839d76304441d9cd4e392fdcd`. That later branch head is **not** PR #212's base; the separate frozen reference preserves the owner-authorized baseline.
- PR #212 had no submitted review and no inline review thread at the last live check. Automated CI, CodeQL, tests, internal inspection and model agreement are not a genuine independent human security review.

## 3. Stage 98 implementation now present in PR #212

The PR builds on the frozen Stage 98 foundation without changing PR #208's branch. Its implementation includes:

- Signed execution-receipt verification with Ed25519 and bindings to the immutable reviewer assignment, round, exact source, provider attempt, owner-confirmed price snapshot and settled usage. The signature proves the configured server's attestation; it is not a provider-native signature or a substitute for secure key custody.
- Council assignment-bound provider-dispatch preparation through the existing one-shot approval, VND budget reservation, price binding, credential broker, one-attempt executor and settlement path. Live provider execution remains disabled and unexercised.
- Authenticated reviewer identity and run verification for the three mandatory roles; role-specific reusable workflows are pinned to immutable commit `0013fe04718c78e244319c2d5bff215ef7650922`.
- Exact-source, PR-event CI and custom Stage 98 CodeQL evidence verification. The CodeQL workflow is pinned to its ID/path/event/branch and requires all three language jobs, zero query results and three run-scoped retained SARIF artifacts; artifact metadata is included in the canonical check digest.
- A repository-scoped GitHub App read-token broker and a one-call evidence loader that validates repository identity, expiry and read-only permissions before sharing a short-lived token with source, check and repository-policy verifiers.
- A candidate builder that discovers the current PR, exact base/head and qualifying CI/CodeQL runs; a round-registration service independently re-verifies source, CI/CodeQL, repository ruleset and complete deployment inventory before persisting an immutable round.
- Authenticated vote submission, immutable receipt verification, deterministic mandatory-role/unanimous decision and evidence-freshness gates. These services have not yet been exercised in a live reviewer round.
- A service-graph factory that puts the council ledger, agent registry, provider policy ledger, receipt-signature store and HTTP idempotency store on one file-backed SQLite database, then wires candidate preparation, registration, admission and voting.
- A router-construction helper that injects the assembled services into the existing no-store HTTP adapter while requiring real host owner-authentication, rate-limit and HTTPS/transport-security dependencies. It returns a router only; it does not mount it into `api.py`.
- A dated independent human security review packet, [`STAGE_98_INDEPENDENT_SECURITY_REVIEW_HANDOFF_2026-12-06.md`](STAGE_98_INDEPENDENT_SECURITY_REVIEW_HANDOFF_2026-12-06.md), records the frozen base, latest validation evidence, critical review areas and non-operational boundaries. It is preparation only; no human review has been requested or received.

Do not rebuild existing queues, registries, approval controls, provider adapters, budget reservations, credential brokers, product modules or packaging boundaries.

## 4. Operational, security and commercial blockers

Stage 98 is not operational until all required prerequisites are satisfied:

1. A trusted host must be configured with the correct GitHub App ID/installation and private-key supplier. No App private key or installation token was retrieved or configured during this work.
2. A trusted receipt-signing private key must be securely held, with an independently enrolled public-key trust root, rotation and anti-rollback policy. The service factory accepts public keys from a trusted host; it does not establish that trust root.
3. The host must supply and enforce owner authentication, rate limiting and HTTPS/transport security. The Stage 98 router is deliberately not mounted into the application.
4. The owner-managed reviewer-workflow variables remain disabled. No genuine OIDC admissions, provider inference, execution receipt, vote set or final Council decision exists.
5. A qualified independent human security reviewer must inspect and approve the exact final PR #212 diff. No such review has been recorded.
6. Production hosting, an always-on worker and multi-instance persistence are not ready. Railway's API/volume resources remain staged only; the current SQLite design is single-instance.
7. Product demand and revenue are unvalidated. No buyer contact, signed pilot, customer payment, cleared revenue or payout is verified.

No credentials, paid inference, deployment, external contact, publication, purchase, KYC/legal or financial action was undertaken or authorized by this continuation.

## 5. Product and commercial status

| Product/workbench | Current truthful position |
|---|---|
| CSV Quality Starter | Local-only utility; no customer validation or revenue evidenced |
| CSV Schema Guard | Local-only schema drift tool; supported customer kit is manual CLI |
| Finance Operations Exception Auditor | Local-only invoice/payment exception review; no customer files or revenue evidenced |
| Bank & Ledger Reconciliation | Conservative local pilot candidate; no real export/customer validation or revenue evidenced |
| Creative Pack Workbench | Deterministic brief and silent procedural motion-graphics mockup; not generative footage, voice or music |
| Short-form Ad Studio materials | Draft offer, listing, fulfilment and proposal assets; not a live generative-media service or published offer |

All research, pricing and market-demand statements remain hypotheses until supported by actual customer evidence.

## 6. Active issues and open PR queue

Issue [#204](https://github.com/ldc902/ai-business-ecosystem/issues/204) remains the controlling source-bound AI-council requirement and the independent-human-review blocker. Other unresolved dependencies include provider-neutral spend enforcement (#103), crash-safe usage settlement (#109), runner/quota history (#102), Windows Task Scheduler CLI support (#104), Higgsfield API assessment (#106), and seller-demand validation (#2).

The live open-PR queue at this checkpoint is:
- [#212](https://github.com/ldc902/ai-business-ecosystem/pull/212) — Stage 98 source-bound Council enablement; Draft, based on the separate frozen baseline.
- [#211](https://github.com/ldc902/ai-business-ecosystem/pull/211) — documentation synchronization; Draft and stale relative to the current Stage 98 branch.
- [#208](https://github.com/ldc902/ai-business-ecosystem/pull/208) — original Stage 98 bootstrap; Draft, its branch head has advanced beyond the frozen baseline.
- [#203](https://github.com/ldc902/ai-business-ecosystem/pull/203) — Stage 97 runtime-readiness diagnostics; Draft.
- [#202](https://github.com/ldc902/ai-business-ecosystem/pull/202) — Stage 96 semantic-review diagnostics; Draft.

Do not merge any of these PRs without their own required evidence and owner-authorized gates. Keep PR #212 Draft until the exact final head has fresh CI/CodeQL, a genuine independent human security review, complete trusted-host wiring and all required policy checks.

## 7. Operating rules and documentation authority

- `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`: verbatim owner directive; do not rewrite it.
- `AGENTS.md`: repository-wide engineering/security rules.
- `docs/PROJECT_CHARTER.md`: mission and approval boundaries.
- `docs/PROJECT_STATE.md`: the sole current operational checkpoint.
- `CONTINUE_HERE.md`: concise resume pointer to this checkpoint.
- `docs/README.md`: documentation catalogue.
- `docs/ROADMAP.md` and `docs/DECISION_LOG.md`: stage history and architecture decisions.
- `docs/STAGE_*.md`: dated implementation evidence; status is as of each document's stated revision.

The repository is public. Never add secrets, personal data or customer-confidential information. Never equate tests, automated scanning, model consensus, skipped workflows or an advisory approval with live autonomy or a genuine human source review. Keep provider execution, spend, deployment, publication, buyer contact and financial actions behind their specific authorization gates.

## 8. Next engineering step

Revalidate the documentation-only PR head created with the independent-review packet, then secure a qualified independent human security reviewer for the live PR #212 head. The review must be submitted against that exact source revision; any later material push invalidates it. No qualifying reviewer has been secured in the current external-review assessment, and no external request has been sent.

After independent review, remaining operational work requires a trusted production host, GitHub App and receipt-signing key configuration through secure interfaces, owner-auth/rate-limit/HTTPS dependencies, a production persistence decision, and a separately authorized deployment plan. Keep reviewer workflows disabled and provider execution off until those dependencies are met.
