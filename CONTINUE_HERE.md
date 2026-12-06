# Continue the AI Business Ecosystem project

**Checkpoint date:** 6 December 2026 (Asia/Ho_Chi_Minh)  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified main:** `1e614b9339c021c40894f60b0d65096fcbb1da2c`  
**Canonical status:** [`docs/PROJECT_STATE.md`](docs/PROJECT_STATE.md)  
**Engineering continuity rules:** [`docs/CONTINUITY_PROTOCOL.md`](docs/CONTINUITY_PROTOCOL.md)

Read `AGENTS.md`, this pointer, the complete `docs/PROJECT_STATE.md` and `docs/CONTINUITY_PROTOCOL.md` before making a change. Re-fetch live refs, PRs and exact-head checks before acting.

## Current Stage 98 surfaces

- [PR #208 — frozen bootstrap](https://github.com/ldc902/ai-business-ecosystem/pull/208) is Draft/open at head `94269f07e880105839d76304441d9cd4e392fdcd`. Its one-commit reviewer-registry transaction extension has CodeQL pass but current six-platform CI fails in nine ledger tests because test fixtures lack the shared owner-managed registry. Do not modify this branch.
- [PR #212 — owner-authorized enablement](https://github.com/ldc902/ai-business-ecosystem/pull/212) is Draft/open at head `dc6553995178ee9d81f88fa14fe75808baa1445a`, based on the immutable frozen ref `stage-98-bootstrap-base-54cc5e0` at `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`. Push CI [47645875111](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47645875111) passed all six OS/Python jobs; pull-request CI [47645879326](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47645879326) has five of six passed and Windows/Python 3.12 in progress at the latest checkpoint. No exact-head CodeQL or independent human review has been observed.
- Three role-specific reusable workflows and a PR dispatcher exist, but perform identity admission only. They are disabled by default because `COUNCIL_REVIEW_WORKFLOWS_ENABLED` and `COUNCIL_REVIEW_API_URL` are unset. The dispatcher jobs were skipped; no OIDC token, inference or vote was generated.
- The deterministic decision gate requires three exact OIDC role admissions, three matching signed/verified receipts and unanimous approve votes with fresh evidence. A final advisory decision does not merge or deploy.
- Trusted production host wiring, OIDC/JWKS/workflow binding config, live GitHub evidence/run loaders, signing-key custody/trust-root enrollment, owner-auth/TLS/rate limiting and safe API mounting remain incomplete. No real Council run or production service is operational.

PR #212 must remain Draft. Do not change the owner directive. Preserve PR #208 and the frozen base ref. Never claim model execution, vote/quorum, production deployment, sale or revenue without direct evidence.

## One next action

Finish exact-head validation for PR #212 by rechecking the pending Windows/Python 3.12 PR-event job and obtaining/verifying exact-head CodeQL. Then continue only the remaining no-paid, no-deploy host/OIDC/evidence-loader work within the existing owner authorization. A genuine independent human security review of the final exact diff is required before merge. Keep workflow enablement and the Council router off/unmounted until the trusted owner-managed runtime is ready.

## Owner-action gates

No paid provider inference, credential/secret retrieval, Railway deployment, external contact, public listing/publication, buyer contact, purchases, KYC/legal or financial actions are authorized by a generic “continue” request. Do not weaken the three-role unanimous quorum or the independent human review requirement.
