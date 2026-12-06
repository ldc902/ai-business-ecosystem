# PR #208 — independent human security review handoff

**Prepared:** 6 December 2026 (Asia/Ho_Chi_Minh)  
**Status:** Prepared only. No external request has been submitted; no reviewer has accepted this scope.  
**Tracking:** [Issue #204](https://github.com/ldc902/ai-business-ecosystem/issues/204)  
**Owner authorization:** [Issue #204 comment 7444215382](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7444215382)  
**Latest verified status:** [Issue #204 comment 7460280307](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7460280307)

## 1. Exact review target

- Repository: [ldc902/ai-business-ecosystem](https://github.com/ldc902/ai-business-ecosystem), public.
- Pull request: [#208 — Stage 98 source-bound AI-Council bootstrap](https://github.com/ldc902/ai-business-ecosystem/pull/208).
- Base branch/SHA: `main` / `1e614b9339c021c40894f60b0d65096fcbb1da2c`.
- Exact head SHA: `3013c6d4eee7660d01947ec03dabe3a3acc04e81`.
- Branch: `feat/stage-98-council-bootstrap-2026-12-06`.
- Current PR scope: 31 changed paths, 15,707 additions, 1 deletion.
- State: Open, Draft, unmerged. Zero submitted reviews and zero inline review threads.

Review this exact base/head pair and the complete [PR Files changed view](https://github.com/ldc902/ai-business-ecosystem/pull/208/files), not the branch name alone. Re-fetch the live PR base/head before beginning. Any material source push changes the review target and invalidates approval of the prior head. The repository is public; no collaborator invitation or private archive is required.

### Exact-head validation

- PR-event CI [47668559137](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47668559137): **6/6 passed** (Ubuntu/macOS/Windows × Python 3.11/3.12).
- Push CI [47668551358](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47668551358): **6/6 passed** (same matrix).
- Dynamic CodeQL [47668552219](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47668552219): **3/3 passed** (Python, JavaScript/TypeScript, GitHub Actions).
- Exact-head check inventory: **16/16 passed**, zero failures, zero skipped, zero pending.

These results apply only to `3013c6d...`. They do not substitute for an independent security review, and they do not prove that the router is deployed or the Council is operational.

## 2. Independence and purpose

The owner authorized one narrowly scoped, bootstrap-only exception so this single PR can receive independent external human security review before merge. The reviewer must be a real person or independently accountable professional review organization, must not be the owner or implementation author, and must be able to inspect the full public diff and relevant security contracts.

The reviewer must publish a review under their own GitHub identity or provide a verifiable signed report with a traceable identity. CI, CodeQL, scanners, AI-generated reports, review bots, this implementation agent, and simulated model roles do not count as the independent human review.

This is not an AI-Council vote and does not authorize later source changes, provider inference, purchases, credentials, production deployment, publication or financial actions. Please disclose reviewer identity, organization, qualifications, independence/conflict statement, date and actual scope.

## 3. Files in scope

The complete PR diff currently contains these 31 paths:

**Workflow and stage documentation**
- `.github/workflows/ci.yml`
- `docs/STAGE_98_HTTP_ADAPTER_2026-12-06.md`

**Source-bound review contracts, candidate building and evidence**
- `src/ai_company/council_review_candidate_builder.py`
- `src/ai_company/council_review_envelope.py`
- `src/ai_company/council_review_evidence.py`
- `src/ai_company/council_review_round_registration.py`
- `src/ai_company/council_review_task_packet.py`

**HTTP adapter, durable idempotency and ledger**
- `src/ai_company/council_review_http.py`
- `src/ai_company/council_review_http_idempotency.py`
- `src/ai_company/council_review_ledger.py`

**Reviewer admission, OIDC and GitHub evidence verifiers**
- `src/ai_company/council_reviewer_admission.py`
- `src/ai_company/github_actions_oidc.py`
- `src/ai_company/github_actions_review_checks.py`
- `src/ai_company/github_actions_review_policy.py`
- `src/ai_company/github_actions_review_source.py`
- `src/ai_company/github_actions_reviewer_run.py`

**Tests and evidence fixtures**
- `tests/council_review_evidence_fixtures.py`
- `tests/test_council_review_candidate_builder.py`
- `tests/test_council_review_envelope.py`
- `tests/test_council_review_evidence.py`
- `tests/test_council_review_http.py`
- `tests/test_council_review_http_idempotency.py`
- `tests/test_council_review_ledger.py`
- `tests/test_council_review_round_registration.py`
- `tests/test_council_review_task_packet.py`
- `tests/test_council_reviewer_admission.py`
- `tests/test_github_actions_oidc.py`
- `tests/test_github_actions_review_checks.py`
- `tests/test_github_actions_review_policy.py`
- `tests/test_github_actions_review_source.py`
- `tests/test_github_actions_reviewer_run.py`

The latest four commits after frozen snapshot `54cc5e0fc6bd330f4cfe11ff2b98487b35665865` are fixture-only follow-up work: they change two paths and bring the exact PR head to `3013c6d...`. They do not change production vote guards or weaken registry verification. The reviewer must still inspect the entire 31-path diff from `main`, not only the latest four commits.

## 4. Security review checklist

Please inspect the whole implementation and relevant unchanged integration points. At minimum:

1. **GitHub Actions OIDC**
   - RSA/JWKS signature, key selection/refresh and fail-closed behavior.
   - Allowed issuer, audience, algorithm, timestamps/clock skew, token lifetime and claim typing.
   - Repository ID, owner ID, PR number, `pull_request` event and merge ref.
   - Caller workflow path, reusable workflow path and immutable SHA binding.
   - Workflow run ID/attempt, identity derivation, JTI replay protection and token redaction.
   - Whether any untrusted event, fork or caller-controlled field can impersonate a reviewer role.

2. **Source and GitHub evidence**
   - Current PR/base/head/merge-base and same-repository identity; fork, stale-SHA and PR-author handling.
   - Recursive tree/blob reconstruction, raw bytes versus Git object IDs, renames, symlinks, binary files, LFS pointers and submodules.
   - Canonical diff manifest, path normalization, duplicate/malformed objects, pagination, response limits and API/rate-limit failures.
   - Workflow-run association, run attempt, exact PR-event CI and CodeQL inventories; no substitution by push-only or older successful runs.
   - Required nine ruleset contexts, active ruleset identity/target, review requirements, bypass actors, strict checks, deletion/non-fast-forward guards and complete deployment/status pagination.
   - Whether deployment inventory failure is always unavailable/fail-closed rather than interpreted as empty.

3. **SQLite ledger and reviewer registry**
   - Append-only/no-delete constraints, uniqueness, transaction isolation and atomic event appends.
   - Same-database binding between Council ledger and owner-managed `agent_registry`.
   - Registry status, provider/model/adapter/version equality checked inside the same `BEGIN IMMEDIATE` transaction as vote persistence.
   - Concurrency, replay, expired rounds, stale evidence, one-time JTI, duplicate assignments/receipts/votes and rollback behavior.
   - Whether all vote and decision invariants remain immutable and blocker precedence cannot be overridden.

4. **HTTP trust boundary**
   - Router factory dependency injection for owner authentication, trusted TLS/ingress and rate limiting.
   - Request size/content-type/duplicate-key/unknown-field handling, bearer-token handling, async thread-pool execution, idempotency recovery and no-store headers.
   - Error, event, log and response redaction; no caller-supplied identity, provider, source SHA, credentials or evidence.
   - Router intentionally unmounted from `src/ai_company/api.py`; no claim of a production receiver.

5. **Execution receipts, authority and end-to-end claims**
   - Distinguish receipt persistence from cryptographic signature verification and proof of real provider/model execution.
   - Binding of a future trusted receipt to assignment, source/task digest, provider/model/adapter, runtime, one-attempt reservation and usage settlement.
   - Three distinct mandatory roles, provider/model lineage diversity, unanimous quorum, high/critical blockers and stale/freshness invalidation.
   - No path from advisory Council decision to GitHub merge, deployment, publication, spending or money movement.

6. **Supply chain and operational risks**
   - Third-party dependencies, GitHub Action pins, workflow permission scopes, concurrency grouping, SSRF/egress, denial-of-service, sensitive logs and error handling.
   - Clean-checkout build and reproducibility; test coverage gaps and assumptions not exercised by CI.
   - Missing production components and whether every unconfigured state safely blocks.

## 5. Known limitations to validate

The implementation and stage handoff explicitly identify these boundaries; verify them independently against the exact head and report any discrepancy:

- Three role-specific reusable reviewer workflows and the live dispatcher are not present in this bootstrap PR. The separate enablement implementation is PR #212, based on frozen base `54cc5e0...`.
- No genuine GitHub Actions OIDC reviewer workflow identity has been admitted in a live run.
- The router factory is deliberately not mounted in `src/ai_company/api.py`; no deployed HTTP receiver exists.
- `CouncilReviewLedger.record_receipt_verification()` is a persistence hook, **not** a cryptographic signature verifier and not proof of inference. It must not be exposed as caller-controlled API.
- No genuine signed provider/runtime execution receipt, authenticated reviewer vote, unanimous Council decision or merge-eligibility record exists.
- The API owner-authentication, TLS/trusted proxy and rate-limit implementations must be injected and independently configured before mounting the router.
- The trusted production host, owner trust root/key custody, signing-key rotation/anti-rollback and durable production database configuration are not established.
- The live connector did not produce a real deployment inventory snapshot. A missing deployment snapshot must remain unavailable, not empty.
- Railway production is not deployed: the API service and 500 MB volume remain staged-create in a 25-change patch; zero deployments are verified.

A clean test run is necessary but does not prove those external/runtime components exist.

## 6. Required report

Tie the review explicitly to:
- Repository: `ldc902/ai-business-ecosystem`
- PR: `#208`
- Base SHA: `1e614b9339c021c40894f60b0d65096fcbb1da2c`
- Head SHA: `3013c6d4eee7660d01947ec03dabe3a3acc04e81`
- Full diff: all 31 changed paths

For each finding provide:
- Severity: critical/high/medium/low/informational.
- Exact file and line or immutable source reference.
- Impact and reachable security boundary.
- Reproducer or clear exploit/abuse path where applicable.
- Remediation and whether it blocks merge.

Also provide reviewer identity/organization/qualifications and independence statement; review date; scope and exclusions; commands/tests run and results (or state none); unverified assumptions; and one final disposition: `approve`, `changes_requested`, or `blocked`.

The reviewer must be able to reject the PR or request changes. Any material source push requires fresh review of the new exact head.

## 7. No-cost reviewer routes screened

No external request, account, app installation, repository invitation, source sharing, payment or contact has occurred.

### Proof — strongest fit to ask about first, acceptance not secured

[Proof's open-source pre-release audit](https://reqproof.com/prove) offers one free, self-funded audit per week, limited to one named bounded component. It requires a maintainer to answer intended-behavior questions, a clean documented build, and agreement that requirements/findings/reproducers can be published on its public register. It states that a person reads and validates every finding. Its [scope worksheet](https://reqproof.com/scope-worksheet) can capture baseline/candidate revisions, exact revisions, commands, artifacts, exclusions, approval roles and acceptance criteria.

**Fit conditions:** Proof has not accepted this PR or promised full coverage of its 31-path diff. It must agree that the entire source-bound Council bootstrap is one bounded component and explicitly bind both base and head SHA `1e614b9...` → `3013c6d...`. A narrower subcomponent audit would be supplemental, not a substitute for the full authorized PR review.

**Provider-processing correction:** Proof's [trust policy](https://reqproof.com/trust) says model providers are allowlisted at scoping and only providers the client allows can process the engagement. It lists Anthropic, OpenAI and xAI as possible providers; it does **not** state that all three are mandatory. Any request would need written confirmation that xAI is excluded and only explicitly owner-accepted providers are allowed. The policy also says code is not used for model training, access is component-scoped/read-only for public code, work data is deleted within 30 days, and it currently has no SOC 2 report.

**Publication/disclosure condition:** the application requires public requirements/findings/reproducers, while the trust policy describes client findings as private, client naming only with written approval, and coordinated disclosure for security issues. Before any pre-fix audit, obtain written terms that explain what exactly appears in the public register, how project/client identity is anonymized, and how security findings are embargoed until a fix is available. Do not proceed if those conditions cannot be reconciled.

The form requires the public repo URL, a maintainer email and the concern. A suitable owner/maintainer contact has not been supplied or confirmed for this purpose. Do not use commit metadata as a substitute. No application or email has been sent.

### greatai Review — possible volunteer human review, no exact-head guarantee

[greatai Review](https://greatai.dev/clinic) offers a free public-repository review with an optional human expert stage. The official page says human reviewers are vetted volunteers and slots are limited; the AI team review is a separate stage and requires a maintainer GitHub sign-in. It does not publicly promise a review bound to a specified PR/base/head SHA, name the assigned human reviewer in advance, or publish complete processor/retention terms. Treat it only as a lead until it confirms exact PR #208 scope, human responsibility, code-processing providers and retention in writing.

### Yarify and FreeCodeAudit/Webisoft — real human codebase audits, not yet PR-specific

- [Yarify](https://yarify.tech/services/code-audit) advertises a free senior-engineer codebase audit, read-only access, written prioritized findings and an NDA on request. Its public offer describes a broad codebase/architecture/deployment audit, not a review of one exact PR; no exact SHA commitment is published.
- [FreeCodeAudit/Webisoft FAQ](https://freecodeaudit.com/faq) describes a free manual Webisoft engineer audit, says source is not retained/shared/used for model training and offers an NDA. It explicitly distinguishes a codebase audit from a one-change pre-merge PR review. The form needs a maintainer name/work email; no owner contact fields were provided and no form was submitted.

Either service would count only if a human agrees in writing to inspect the complete PR #208 diff at the exact base/head above and provide traceable findings and disposition.

### Other programmes

- [Striga open-source programme](https://www.striga.ai/open-source) offers free audits of a release, privately disclosed, but selects projects that many people depend on and accepts case by case. It does not promise a PR-specific review; project eligibility is unverified.
- [Anthropic OSS Scanner](https://red.anthropic.com/oss-scanner/) human-reviews vulnerability reports from periodic model-driven scans, but uses selective criteria emphasizing established projects with critical security impact and explicitly says brand-new projects do not typically qualify. It does not promise a human review of this exact PR.
- Codersarts' [PR security review](https://www.codersarts.com/tasks/pr-security-review) is a closer published exact-commit human PR review offer, but starts at approximately US$299. No quote or engagement is being pursued under the current no-risk spending constraint.

## 8. Dependency order after review

The frozen base `54cc5e0...` is a direct ancestor of current PR #208 head `3013c6d...`. The exact comparisons are:
- `main` `1e614b9...` → frozen base `54cc5e0...`: 91 commits ahead, 0 behind, 31 changed paths.
- frozen base `54cc5e0...` → PR #208 head `3013c6d...`: 4 commits ahead, 0 behind, 2 changed paths.
- `main` `1e614b9...` → PR #208 head `3013c6d...`: 95 commits ahead, 0 behind, 31 changed paths.

Therefore PR #208 is the required first integration step. After its external human review, findings, exact-head CI/CodeQL and repository ruleset are satisfied, it may be considered for merge under normal branch protection. Only after the merge should PR #212's base/merge-base, complete diff, changed paths, mergeability and overlapping test changes be re-fetched. PR #212 requires its own independent review of its exact final diff and fresh CI/CodeQL. Do not merge or retarget PR #212 directly into the current main snapshot, and do not assume no conflicts merely because its frozen base becomes an ancestor.

## 9. Completion conditions

This review is complete only when a verifiable human report/GitHub review is attached to the exact final PR #208 head, findings are resolved, exact-head CI/CodeQL remain green, and branch-protection/mergeability checks are satisfied. A material source push invalidates the prior report and requires a new review. The human security review is not an AI-Council vote and does not authorize later source changes. Keep PR #208 Draft/unmerged until every owner-authorized and repository gate passes.
