# Stage 98 — independent human security review handoff

**Prepared:** 6 December 2026 (Asia/Ho_Chi_Minh)  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Review surface:** [Draft PR #212](https://github.com/ldc902/ai-business-ecosystem/pull/212)  
**Frozen base:** `stage-98-bootstrap-base-54cc5e0` at `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`  
**Last validated implementation snapshot at preparation:** `c4cff348d34d1e70f3591a2e85be2461049808b6`  
**Status:** Preparation packet only. No independent review has been requested or received. This document is not a vote, security approval, merge authorization or deployment authorization.

## 1. Review target and source-binding rule

The reviewer must open PR #212 and obtain its **live current head SHA** directly from GitHub immediately before starting. The SHA above is the latest validated implementation snapshot at preparation time; this handoff is a documentation addition and causes a new PR head, so it must not be used as the final review target. The immutable comparison base remains exactly `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`.

Review the complete current PR diff against that frozen base, not a hand-picked subset or an old patch. Reconfirm the PR remains open and Draft, the base SHA is unchanged, and all CI/CodeQL checks correspond to the live head. Any subsequent material push invalidates the review and requires review of the new exact head. Do not merge the PR as part of the review.

The source repository is public. The review requires no owner password, API key, private key, OTP, bank detail, customer data or other secret. Do not install a third-party GitHub App or transmit repository content to another vendor as a substitute for a human review.

## 2. Exact validation evidence at preparation time

The following runs completed successfully on exact implementation head `c4cff348d34d1e70f3591a2e85be2461049808b6`:

| Validation | Run | Result |
|---|---|---|
| Push CI, Ubuntu/macOS/Windows × Python 3.11/3.12 | [47656318774](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47656318774) | 6/6 passed |
| Pull-request CI, Ubuntu/macOS/Windows × Python 3.11/3.12 | [47656323737](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47656323737) | 6/6 passed |
| Stage 98 CodeQL: Python, JavaScript/TypeScript, GitHub Actions | [47656318809](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47656318809) | 3/3 passed; zero query results in each retained SARIF |

CodeQL artifacts retained at preparation time:
- Python: artifact `15991040449`, `stage-98-codeql-python`.
- JavaScript/TypeScript: artifact `15989814341`, `stage-98-codeql-javascript-typescript`.
- GitHub Actions: artifact `15990631416`, `stage-98-codeql-actions`.

**Code Scanning limitation:** SARIF is retained as ordinary Actions artifacts and was not uploaded to GitHub Code Scanning. The repository's default CodeQL setup is enabled, and GitHub rejected the advanced-workflow SARIF upload due to the default/advanced setup conflict. The custom scan does not change the repository's Code Scanning configuration. Treat the zero-result summaries as evidence from this custom run only; do not claim a Code Scanning alert refresh.

The dispatcher run [47656323812](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47656323812) completed with all three role jobs skipped because owner-managed `COUNCIL_REVIEW_WORKFLOWS_ENABLED` and `COUNCIL_REVIEW_API_URL` remain unset. No OIDC reviewer token, provider call or vote was generated. This skip is expected and is **not** a successful live reviewer test.

The PR had no submitted human review and no inline review threads at the preparation checkpoint. Verify this again at the live head.

## 3. Implementation areas in scope

The PR adds a source-bound Stage 98 review path, including:
1. Immutable review envelope and deterministic diff/source manifest, exact PR base/head/merge-base binding and fresh GitHub source re-verification.
2. Exact pull-request CI run/job matrix verification and an allowlisted Stage 98 CodeQL workflow profile with three language jobs, a zero-finding gate and run-scoped SARIF artifact binding.
3. Repository-scoped GitHub App installation-token broker, strict one-repository/read-only permission validation and single-call evidence loading.
4. Candidate discovery and round registration that independently re-check current source, CI/CodeQL, ruleset and deployment evidence before persisting an immutable round.
5. Authenticated OIDC reviewer identity, immutable reusable-workflow pins and PR-scoped dispatcher/run verification.
6. Three mandatory reviewer roles, assignment/registry checks, self-review/replay/freshness constraints, append-only vote and decision records, unanimous quorum and invalidation logic.
7. Provider-attempt/receipt integration through existing one-shot approval, VND reservation, owner-confirmed pricing, credential broker, one-attempt execution and usage-settlement controls.
8. Ed25519 server-attested execution-receipt verification, HTTP idempotency, no-store HTTP adapter, service graph and host-injected router construction.
9. Adversarial tests for identity/source/packet drift, replay, stale evidence, provider spend/attempt boundaries, receipt integrity, privacy and routing behavior.

The signature is a **server attestation**. It is not a provider-native signature and does not by itself prove secure production key custody or an owner-enrolled trust root.

## 4. High-priority independent review checklist

### A. Source and evidence binding
- Confirm every candidate, envelope, task packet, receipt, assignment, vote and decision is bound to the same repository identity, PR number, base/head refs and SHAs, merge base and canonical diff manifest.
- Check GitHub pagination, response bounds, duplicate/malformed JSON handling, exact workflow IDs/paths/events/refs, run attempts, job matrix names/steps and deployment/ruleset inventory completeness.
- Verify missing, stale, expired, truncated, inaccessible, rate-limited or ambiguous evidence blocks rather than being interpreted as empty or successful.
- Check the custom CodeQL profile accepts only its pinned workflow ID/path/event and exact enablement branch, and that all three SARIF artifact records bind to the same run/repository/head with digest and expiry.

### B. OIDC and reviewer identity
- Inspect issuer, audience, signature/JWKS verification, time claims, repository/owner IDs, PR association, workflow ref, reusable `job_workflow_ref`/SHA pins, role mapping and consumed-JTI replay controls.
- Confirm the three reviewers are separate enabled identities mapped to the mandatory roles; no caller-controlled body field can choose an agent, role, provider, model, source SHA or arbitrary round.
- Check author/implementer self-review, duplicated identity, registry changes, stale assignment, cross-PR replay and admission/vote races.

### C. Provider execution, budgets and receipts
- Trace an approved assignment end-to-end through rebuilt immutable task input, existing approval, VND reservation, pricing snapshot, credential claim, one-attempt execution and settlement.
- Verify provider dispatch remains off by default and cannot be enabled through HTTP input; check no duplicate/retry path can cause a second paid attempt.
- Check the receipt binds exact assignment, source, provider/model/adapter lineage, provider response identifier, settled usage, owner-confirmed cost and output digest.
- Confirm the Ed25519 signature is described only as server attestation, and identify missing production key custody, trust-root enrollment, rotation and anti-rollback safeguards.

### D. Persistence, API and deployment boundary
- Inspect append-only ledgers, transaction boundaries, compare-and-set/invalidation, idempotency collision/replay behavior, SQLite durability and single-instance limitations.
- Confirm owner endpoints require injected owner authentication; reviewer endpoints require bearer OIDC identity; routes require injected rate limiting and transport-security dependencies; response bodies/headers are no-store where appropriate.
- Confirm the router factory only constructs a router and does not mount it into `api.py`; inspect the host injection boundary and ensure no permissive fallback exists.
- Confirm no GitHub App key, receipt-signing private key, model credential, provider secret or other secret is embedded, logged, persisted or echoed.

### E. Workflow and operational gates
- Verify reusable workflows and dispatcher are pinned to immutable commits, use minimal permissions and remain disabled by default.
- Distinguish test/code-analysis success from real OIDC admission, provider execution, vote, final decision, merge, deployment and operational service health.
- Identify whether a future PR merge could trigger any deployment or external side effect. Do not deploy or change owner-controlled variables during the review.

## 5. Known non-operational conditions

These conditions are explicitly not demonstrated:
- No GitHub App installation or real private-key supplier is configured; no installation token has been retrieved.
- No receipt-signing production key custody, owner-enrolled trust root, rotation or anti-rollback mechanism has been established.
- No trusted production host has injected owner authentication, rate limiting and HTTPS/transport enforcement.
- The Council HTTP router is constructed by helper code but is not mounted in the production API.
- Role workflows are disabled by owner-managed variables and were skipped; no genuine reviewer OIDC admission or reviewer inference has happened.
- Provider execution remains default-off; no paid provider call or live receipt has been demonstrated.
- No authentic three-role votes or final Council decision exist.
- Railway infrastructure remains staged only; no production deployment, always-on worker, customer sale or revenue is evidenced.
- The current SQLite persistence design is single-instance and is not a verified multi-instance production database.

The reviewer should still assess whether these boundaries are implemented safely and whether they prevent accidental activation.

## 6. Required outcome

A qualifying review must be performed by a real independent human security reviewer who is not the implementer and who inspects the live exact PR diff. The reviewer should submit a GitHub review against the exact head and provide:
- the exact PR head SHA reviewed;
- a concise methodology/scope statement;
- concrete findings with severity and affected paths/lines, or an explicit statement that no findings were identified;
- any unreviewed or unverifiable areas;
- an explicit review outcome (approve or request changes) and rationale.

Green CI, green CodeQL, automated scanners, model consensus, vendor bots, this implementation agent or this handoff are not human review. A comment without a source-bound GitHub review submission is not the required approval.

**Current disposition: blocked on independent human review and production trust/host prerequisites. Keep PR #212 Draft and unmerged.** No external review request, App installation, secret retrieval, paid inference, production deployment, buyer contact, publication, purchase or financial action was performed in preparing this handoff.
