# Stage 98 — Source-bound AI-council review and decision protocol

**Date:** 5 December 2026  
**Status:** Design specification only; merged documentation-only through PR #205 at `a0c31162f6bbc9e0a46c8a1ebd90eb552495b77b`; not implemented and not a council decision  
**Repository baseline when drafted:** `main` at `ebbcdab776c0070305493575d02a25117e15a81b`. Current main is tracked in `docs/PROJECT_STATE.md`.  
**Tracking issue:** [#204 — Design and implement source-bound AI-council approval](https://github.com/ldc902/ai-business-ecosystem/issues/204)  
**Related open drafts:** [PR #202](https://github.com/ldc902/ai-business-ecosystem/pull/202) (Stage 96), [PR #203](https://github.com/ldc902/ai-business-ecosystem/pull/203) (Stage 97)

## 1. Purpose and non-goals

The owner directive requires the AI council to approve original source-code changes. The current repository contains useful but incomplete foundations: source-bound agent runs, authenticated agent credentials, durable messages, encrypted proposals, structural proposal validation, an independent reviewer client, a provider spend-reservation path and a read-only GitHub Actions verifier. It does **not** yet contain an independently authenticated, append-only council decision tied to an exact GitHub pull-request revision.

This specification defines that missing protocol before source implementation. Its goal is to make a council decision auditable, reproducible, non-replayable across source revisions and incapable of granting unrelated authority.

This stage does not:
- approve PR #202, PR #203 or any other existing source change;
- treat a deterministic policy evaluator, one reviewer model, CI, static inspection or this document as an AI-council vote;
- enable the demo-only legacy business council in live mode;
- trigger provider calls, read secrets or the OS keyring, create spend reservations, execute generated code, apply patches, merge, deploy, publish or perform financial actions;
- claim that agents are conscious or continuously running.

## 2. Verified design inputs and current limitations

Repository inspection was performed against the current main baseline and the Stage 106 branch where relevant.

| Existing component | What it actually guarantees | Reuse boundary |
|---|---|---|
| `AgentRegistry` | Nine built-in identities; role/provider/model/adapter metadata; versioned, append-only profile events | Snapshot and eligibility metadata only. Registry labels do not prove an inference occurred or identify the model that produced a vote. |
| `AgentCredentialLedger` / `require_agent_identity` | Digest-only bearer credential storage; API derives an enabled agent identity from a valid credential; agent endpoint is loopback-restricted | Derive voter identity and role from authenticated server-side state. Never accept either from a vote payload. |
| `AgentRunLedger` | Immutable run identity, role/provider/model/adapter/registry-version snapshot, branch/SHA and task-contract hash; append-only run events and message links | Reuse run and message evidence, but do not weaken `create_run`'s product branch/SHA invariant to fit a PR review. |
| `AgentMessageLedger` | Typed correlated messages and append-only message events | Transport and audit references only; `review_result` is not a GitHub council decision. |
| `AgentProposalLedger` / `AgentProposalValidator` | Encrypted bounded proposal body and deterministic validation of metadata against an immutable run contract | Preserve confidentiality and structural validation. A structurally valid proposal never means approved. |
| `AgentReviewClient` | Authenticated reviewer inbox, source/task/artifact validation and optional advisory semantic assessment | One review result remains non-authorizing; current flags keep approval and code execution disabled. |
| `ProviderDispatchCoordinator` and execution/credential broker | Exact run, registry snapshot, task contract and model-input digest; one-shot owner approval, policy, VND reservation and credential checks before provider secret access; usage receipt path | Mandatory spend and provenance route for a paid-model vote. No parallel spend ledger. |
| `GitHubActionsRunVerifier` | Read-only GitHub API verification for one CI run, but currently expects exactly two Python-version jobs | Reuse only after a versioned extension for the real six-job OS × Python matrix and a PR-level evidence envelope. It currently does not bind PR/base/diff/CodeQL/full check inventory. |

### Critical integration findings

1. `AgentRunLedger.create_run()` currently requires a queued/planning portfolio work item, a development/validation product, an explicit path allowlist and exact equality between the product branch/SHA and the run source branch/SHA. It snapshots a fixed product-work task contract. A GitHub PR review is a distinct source object. Do not change the product's active branch pointer or relax those invariants to create review runs. Add a typed council-review assignment path that can be validated by the provider coordinator, or explicitly introduce a review-specific run constructor while preserving the existing product-run contract.
2. The built-in catalog contains `architect`, `reviewer`, `test_engineer` and `implementer` identities, but identity metadata is not proof of independent model inference. Voter identity must be credential-authenticated, registry-version-pinned and tied to a provider execution receipt or a verified local execution receipt.
3. The current GitHub Actions verifier accepts exactly `test (3.11)` and `test (3.12)`. The active workflow has six jobs: Ubuntu, macOS and Windows × Python 3.11 and 3.12. It also does not verify CodeQL analyzer outcomes, PR number, base SHA, diff digest, deployment activity or the full check inventory.
4. The current CI workflow runs feature/fix pushes and pull requests with a concurrency group that omits `github.event_name`. A push run can therefore cancel a PR run for the same branch. PR #198 contains a candidate fix, but is an old stacked PR with unrelated Stage 106 work and a historical branch preview; recover only the minimal workflow increment after governance permits it.
5. The connected GitHub integration could read PR #203's complete commit check-run inventory, but a direct branch-protection read returned HTTP 403 and the deployment-list endpoint was unavailable through the current connector. Any merge eligibility decision must treat inaccessible policy/deployment evidence as blocked, not as absent or successful.

## 3. Canonical review envelope

Create one immutable `CouncilReviewEnvelope` per review round. The canonical JSON encoding is UTF-8, object keys sorted lexicographically, no insignificant whitespace, no NaN/Infinity, no duplicate keys, and schema-versioned. SHA-256 is computed over the canonical bytes.

Illustrative schema (field names are normative; exact Python types/validation belong in the implementation):

```json
{
  "schema_version": 1,
  "protocol_version": "council-pr-review/1",
  "round_id": "canonical-uuid",
  "repository": {
    "node_id": "immutable-github-repository-node-id",
    "full_name": "owner/repository",
    "html_url": "https://github.com/owner/repository"
  },
  "pull_request": {
    "number": 123,
    "html_url": "https://github.com/owner/repository/pull/123",
    "state": "open",
    "is_draft": true
  },
  "source": {
    "base_ref": "main",
    "base_sha": "40-lowercase-hex",
    "head_ref": "feature-branch",
    "head_sha": "40-lowercase-hex",
    "merge_base_sha": "40-lowercase-hex"
  },
  "diff": {
    "manifest_schema_version": 1,
    "file_count": 1,
    "total_blob_bytes": 100,
    "manifest_sha256": "64-lowercase-hex"
  },
  "checks": {
    "inventory_sha256": "64-lowercase-hex",
    "required_ci_run_ids": [123456],
    "required_codeql_run_ids": [123457]
  },
  "created_at": "UTC RFC3339 timestamp",
  "expires_at": "UTC RFC3339 timestamp"
}
```

The envelope also stores the canonical JSON bytes (or an immutable content-addressed reference to them), the envelope hash, and the verified GitHub retrieval timestamp. Do not include credentials, secret values, full model prompts, raw model responses or private owner-machine data.

### 3.1 Canonical diff manifest

Build a complete changed-file manifest from the exact base and head Git trees. Sort entries by normalized repository-relative UTF-8 path; reject path collisions after Unicode/case normalization. Bind, per entry:
- path and previous path (for a rename);
- GitHub change status / operation;
- base and head tree entry modes, object types and object IDs;
- SHA-256 of the retrieved blob bytes where available;
- binary/LFS/submodule classification and exact immutable pointer/commit identity;
- a deterministic patch/content digest where textual content exists.

The manifest hash is SHA-256 over canonical JSON, not a hash of an unpinned or potentially truncated textual PR patch. Fetch tree entries at the exact base/head commits and retrieve blob content by immutable blob object ID. Impose explicit file-count and byte limits. If a blob, mode, rename source, LFS object or submodule identity cannot be resolved unambiguously, return `blocked`; never silently omit it. Do not execute repository code while constructing the manifest.

### 3.2 Exact source and PR freshness

Before envelope creation, verify repository ID, PR number, open state, source repository (no unreviewed fork), base/head refs and full SHAs, merge-base, and diff manifest. Immediately before final decision and again before any separate merge operation, retrieve those fields again. A changed base or head, force-push, branch retarget, changed merge-base, changed diff, PR closure/merge or expiry appends a stale event and invalidates the round.

## 4. Evidence envelope

All evidence must reference the exact same PR head SHA as the review envelope. Evidence references are immutable IDs/hashes; do not copy a status string from a chat or PR description.

### 4.1 Required CI evidence

The versioned CI verifier must validate:
- the exact repository, workflow path/name/ID, workflow run ID and attempt, PR event, source branch and exact head SHA;
- exactly six required matrix jobs: Ubuntu × Python 3.11/3.12, macOS × Python 3.11/3.12, Windows × Python 3.11/3.12;
- each job completed successfully and required install, compile and pytest steps completed successfully;
- unique job IDs, correct run IDs, no omitted pages and no unrecognized required matrix dimension;
- canonical digest of normalized job IDs, names, statuses, conclusions and required-step results.

A run for an earlier commit, a push event when policy requires the PR event, partial matrix, cancelled job, inaccessible job list, duplicate job identity or incomplete step result is not success.

### 4.2 Required CodeQL evidence

Require the exact-head CodeQL workflow/run and successful Python, JavaScript/TypeScript and GitHub Actions analyzers (3/3), plus the aggregate result when emitted. Pin workflow ID/path, run ID/attempt, head SHA and every analyzer job conclusion. Missing or disabled analyzers are blocked, not skipped into success.

### 4.3 Complete check and deployment inventory

Read and canonicalize all check runs, commit statuses, workflow runs and deployment/environment activity available for the PR head and source branch. Record context/name, integration/app identity, run or check ID, event, head SHA, status, conclusion, URL host, timestamps and relevant environment. Preserve cancelled/superseded runs in the inventory.

The policy defines an explicit allowlist for required and expected optional checks. Unknown contexts, unexpected preview/production deployment checks, unreviewed environments, missing APIs/scopes, rate limits and retrieval errors block approval. A cancelled duplicate push run is not silently discarded; it may be classified as a known obsolete run only under an explicit versioned workflow policy, with its immutable run evidence retained. The event-concurrency defect should be corrected rather than normalized as standard behavior.

The deployment evidence adapter must obtain the provider's deployment inventory and target-environment statuses through an authorized read-only integration. If those endpoints cannot be read, the round is blocked. A missing check is not proof that no deployment occurred.

## 5. Voter identity, assignment and independence

### 5.1 Mandatory roles

The minimum technical panel has exactly these mandatory voting roles:
1. `architect` — reviews design, contracts, invariants, dependency impact and system-level failure modes.
2. `reviewer` — performs independent security/correctness review of the exact diff, including trust boundaries, authorization, input validation, data exposure and regressions.
3. `test_engineer` — independently checks the test strategy and exact-head CI/security evidence, test coverage, adversarial cases and untested claims.

The `implementer` is the author/contributor and cannot vote on the same round. Business-council roles (`research`, `secondary_researcher`, `strategy`, `critic`, `executive`) may provide advisory context, but they cannot replace mandatory engineering votes. An executive synthesis may summarize evidence but cannot override a blocking technical vote.

### 5.2 Authenticated assignment

Each vote is accepted only from `require_agent_identity` (or its future hardened equivalent). The service loads the current enabled registry profile and immutable version, then checks it against the round's assignment. The request body does not select `agent_id`, role, provider, model, run ID, task ID or credential identity. Those values are derived from authenticated server-side records.

Assignments bind:
- review round ID and envelope SHA-256;
- mandatory role and exact built-in agent ID;
- authenticated run ID, correlation ID, registry version and role/provider/model/adapter snapshots;
- immutable review task-contract SHA-256 and required read-only scope;
- artifact/message IDs and provider/local execution receipt IDs;
- assignment and expiry timestamps.

Use three distinct agent IDs, credentials and run identities. A disabled/paused/retired identity, revoked credential, stale registry version, missing run, wrong role, source mismatch, mismatched envelope or implementer/self-review attempt blocks the vote. Credential values and digests never enter review packets, events or public GitHub artifacts.

### 5.3 Genuine model execution evidence

A profile's declared provider/model is not enough. A provider-backed vote must reference the actual source-bound provider execution reservation and immutable receipt/usage record from the shared spend path, including provider/model/adapter versions and the exact request-input digest. The receipt must correspond to the review assignment and its envelope digest.

For local inference, bind the verified local runtime/model identity, model digest, exact task-input digest, source checkout and local execution receipt. A local model name alone is not evidence.

The panel must contain at least two independently evidenced provider/model lineages across the three reviewers. A lineage is the tuple of provider, model, adapter version and immutable execution receipt; registry labels without execution receipts do not count. If policy requires distinct providers, require different provider IDs as well as different model identities. Missing diversity or an unavailable authorized inference route blocks the round.

No generic `continue` instruction authorizes billable inference. Use the existing one-shot owner approval, VND reservation, immutable price binding, credential broker and usage receipt. Do not introduce automatic retries or another spend ledger.

## 6. Vote schema and quorum rules

An individual vote is a signed-by-authenticated-service, append-only record. The agent's message contains findings and an outcome only; the server adds authenticated identity, assignment and evidence references.

Allowed individual outcomes:
- `approve`
- `changes_requested`
- `blocked`

A vote record must bind round ID, envelope hash, reviewer assignment ID, agent/run/message IDs, role and registry version, outcome, bounded structured findings, artifact references, provider/local execution receipt, task-input digest, created-at and protocol version.

A reviewer may not vote twice for the same assignment. A correction is not an update/delete: it either appends a superseding vote event under an explicitly allowed revision sequence before closure, or requires a new round. The original record remains immutable.

**Final quorum is unanimous across the three mandatory roles.**
- All three distinct mandatory identities must submit one valid `approve`.
- Any `blocked`, `changes_requested`, missing, duplicate, expired or conflicting vote prevents approval.
- Any unresolved severity-critical/high security or data-integrity finding prevents approval regardless of vote count.
- Self-review, author/implementer overlap, identity reuse, registry-version change, invalid execution receipt, same/stale source envelope or missing provider/model diversity prevents approval.
- No bare numerical majority, executive override or owner-only adjudication can rewrite AI-council votes.

The deterministic evaluator is code, not a model vote. It returns one of `approved_for_merge_consideration`, `changes_requested`, `blocked` or `stale`, with a canonical reason list and an immutable evidence digest. Only the first outcome means the council has approved the exact source snapshot. It grants **no** repository write permission, spend, credential, code execution, publication, deployment or financial authority.

## 7. Persistence and transaction model

Add a dedicated `CouncilReviewLedger`; do not overload `OwnerAdjudicationLedger`, `AgentProposalLedger` or the existing reviewer inbox.

Minimum logical records:
- `council_review_rounds`: immutable envelope JSON/hash, current derived state, policy version and timestamps;
- `council_review_assignments`: immutable role/agent/run/task/source binding;
- `council_review_votes`: immutable individual votes with uniqueness constraints;
- `council_review_decisions`: deterministic aggregate record with envelope/evidence/policy hashes and decision;
- `council_review_events`: append-only event history for round creation, assignment, vote receipt, decision, invalidation and expiry.

Use foreign keys and SQLite constraints. Add no-update/no-delete triggers for immutable envelopes, assignments, votes, decision snapshots and events. Use `BEGIN IMMEDIATE` for state-changing transactions; ensure a vote and its audit event commit or roll back together. Use deterministic uniqueness keys for round/role/identity/vote sequence and provider receipt use. Never put proposal plaintext, prompts, raw model responses, access tokens or provider secrets in event JSON.

The ledger stores immutable facts. "Current decision" is derived by validating the original decision's envelope and evidence against live GitHub state; stale state is recorded as a new invalidation event, never by editing the old approval.

## 8. API shape and authorization

Proposed routes (names can be refined without changing the security contract):

- `POST /v1/owner/council/review-rounds` — owner-admin or internal scheduler creates a round from a read-only verified PR envelope and a bounded review policy; no model/provider call.
- `GET /v1/owner/council/review-rounds/{round_id}` — owner-admin inspection of envelope, status and evidence metadata.
- `POST /v1/agent/council/reviews/{round_id}/votes` — authenticated assigned agent submits one bounded vote; identity/role/run/evidence are resolved server-side.
- `GET /v1/owner/council/review-rounds/{round_id}/decision` — return the deterministic decision and staleness result.
- `GET /v1/owner/council/review-rounds/{round_id}/events` — append-only audit history.

All endpoints use no-store headers. Reject unknown request fields. Limit payload size and finding count. Rate-limit and idempotently handle duplicate requests. API authentication failure, unavailable database, missing provider receipt or unreadable GitHub evidence fails closed. No endpoint may accept arbitrary GitHub URLs, provider names, models, agent IDs or file paths from a voting agent without validating them against the round's immutable assignment.

## 9. Review-run construction and provider integration

A council review is not a product implementation task. Preserve the existing product-run path unchanged.

Before implementation choose and test one safe integration:
- a typed `AgentRunLedger.create_council_review_run()` path with a dedicated immutable `CouncilReviewTask` contract and explicit read-only GitHub source binding; or
- a distinct `CouncilReviewRunLedger` linked to normal agent execution and extended `ProviderDispatchCoordinator` validation.

Whichever path is selected must bind the review envelope hash into the exact provider model input and approval fingerprint. The existing `AgentRunLedger.create_run()` must continue enforcing the current product branch/SHA equality rule. Do not modify an active product pointer to satisfy a review.

Review assignments are read-only. Reviewers get no shell, patch-write, repo push, PR merge or deployment capability. The review packet contains only the exact changed source and bounded evidence necessary for the assigned role; no unrelated private runtime data.

Paid provider calls remain default-off and require the exact owner-approved one-shot authorization and VND reservation. Existing provider usage receipts are part of the vote's lineage proof. If no authorized model is available, keep the round `blocked`; never substitute simulated role-play or a fabricated vote.

## 10. Separate decision layers

Keep these concepts distinct:
1. **Structural proposal validation** — verifies shape/source binding; never means semantically correct.
2. **Artifact and test evidence verification** — verifies bytes, provenance and exact test run; self-reported claims alone are untrusted.
3. **Individual semantic review** — one model's bounded assessment; advisory until authenticated, source-bound and included in the quorum.
4. **AI-council decision** — unanimous mandatory technical votes and deterministic evidence evaluation for one exact PR revision.
5. **Merge eligibility** — separately checks current branch policy, repository permissions, all required checks and deployment side effects.
6. **Merge execution** — separate GitHub write operation after the previous layers pass.
7. **Deployment/publication** — separate action-specific owner gate; no AI-council result can grant it.

A successful GitHub `mergeable` field is not proof of required branch protection or policy compliance. If branch protection, rulesets, environment state or deployments cannot be read, merge eligibility is blocked. No PR preview is production proof.

## 11. Invalidation, replay and race safety

A decision becomes stale when any of the following changes or becomes unavailable:
- repository identity, PR number/state, base/head ref or SHA, merge-base or diff-manifest hash;
- required CI/CodeQL workflow, run ID/attempt, analyzer, matrix job or check-inventory hash;
- branch policy/ruleset, required-check configuration or relevant deployment/environment state;
- voter identity, registry version, assignment, provider/model/adapter receipt or task-input digest;
- policy/protocol version or expiry.

Re-evaluate freshness immediately before recording the aggregate decision. A decision must be pinned to the exact PR head; after a push, it cannot authorize the new head. Use transaction-level compare-and-set on the round state/version to prevent two concurrent evaluators from finalizing conflicting results. Use idempotency keys bound to the entire request/envelope hash; same key with different content is a conflict. Replayed provider receipt IDs cannot be counted across multiple votes or rounds if policy forbids reuse.

A GitHub API timeout, 403, 404, rate limit, truncated/oversized response, unavailable check list or inaccessible deployment data returns `blocked`, never a partial approval. Unknown check contexts are blocked pending a versioned policy update.

## 12. Required adversarial validation

Unit, API and integration tests must cover:
- spoofed agent ID/role/provider/model in request body;
- disabled, paused, retired, revoked, expired and foreign credentials;
- author/implementer self-review and duplicate agent or credential identities;
- registry version change between assignment, vote and finalization;
- missing run, mismatched message sender/recipient/correlation or unlinked message;
- proposal ID/source/task-contract mismatch and encrypted-store/key unavailability;
- task-input digest mismatch and absent/forged provider/local execution receipt;
- insufficient model-lineage diversity and provider-receipt replay;
- changed PR head/base/ref/merge-base/diff, force-push, renamed file, deleted file, binary/LFS/submodule and path collisions;
- missing/cancelled/failed/duplicated CI matrix job or required step;
- CodeQL missing analyzer, disabled workflow, mismatched head or failed aggregate;
- unknown check, unexpected Pages/preview/production check, absent deployment permission, API 403/429/5xx and partial inventory;
- vote replay, contradictory votes, stale round, expiry, concurrent decision race and SQLite rollback;
- branch protection unreadable, required checks changed, PR closed/merged and deployment state changed between approval and merge.

Run the focused suite, complete pytest/compileall on Ubuntu/macOS/Windows × Python 3.11/3.12 and CodeQL Python/JavaScript-TypeScript/Actions. Each result must reference the exact source head. Test doubles must not claim actual OS-vault, local Ollama or provider behavior.

## 13. Implementation order and stop conditions

1. **Contract-only source increment:** canonical envelope, diff manifest, strict schemas and exhaustive deterministic canonicalization/staleness tests.
2. **Durable ledger increment:** append-only rounds, assignments, votes, decisions and transactional audit tests.
3. **Authenticated identity increment:** credential-derived reviewer identity, exact role/run/registry binding, self-vote and replay defenses.
4. **Evidence verifier increment:** six-job CI, CodeQL 3/3, full check/deployment inventory and exact PR source binding.
5. **Provider/local receipt integration:** exact source-bound task input and existing spend/credential/usage receipt path. No paid request without action-specific approval.
6. **Deterministic quorum evaluator:** unanimous role rules, lineage diversity, blocker precedence, expiry and invalidation.
7. **Operational proof:** separate review assignments and real execution receipts; no simulated votes; all exact-head checks; prove PR head changes invalidate old decisions.
8. **Separate merge eligibility and deployment gate:** read-only revalidation first; no merge/publication until the actual authorization boundaries are satisfied.

Stop any implementation or decision round when independent identities, authorized inference, source evidence, GitHub check/deployment visibility or the provider/local execution receipt is unavailable. Keep the decision blocked; do not lower the quorum, reuse a consumed local authorization, run paid inference, read credentials, bypass protections or ask the owner to perform routine technical review.

## 14. Bootstrap blocker and current disposition

This protocol cannot honestly issue its own first council approval until a real independent inference route is available. At this checkpoint:
- the five-role business council remains connected to the demo-only legacy gateway;
- individual source-bound provider execution is not yet wired into that council;
- paid provider flags and live credentials/rate cards are not verified as enabled;
- the previous local Ollama review authorization is consumed, and no new owner-machine execution has been authorized or performed;
- no independent review submissions exist for PR #202 or PR #203;
- static inspection by the current assistant and passing CI/CodeQL do not count as votes.

Therefore this is a **design-only specification**. It prepares the next source increment but does not authorize it. The first implementation PR must remain blocked until the existing council path can produce genuine, independently authenticated votes from distinct enabled identities and source-bound execution receipts. There is no shortcut through self-review.

## 15. Current repository evidence

- Main is `ebbcdab776c0070305493575d02a25117e15a81b` (Stage 95 merge baseline).
- PR #202 head `1ac64fda408eb80e0c8fccd5a03be4ec5a1a4d41`: latest pull-request CI run [47516759578](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47516759578) passed all six OS/Python jobs. The separate exact-head CodeQL record is described in the PR body. The PR is still Draft and has no council review.
- PR #203 head `8c443db7846958664421785394229a198c12e560`: pull-request CI [47521212279](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47521212279) passed all six jobs; CodeQL [47521209072](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47521209072) passed Python, JavaScript/TypeScript and Actions analyzers. Its check-run inventory also contains the six cancelled duplicate push-run checks from concurrency collision; preserve them in the record. The check-run inventory contained no Cloudflare Pages check, but the deployment-list endpoint was not accessible through the connected GitHub tool, so the full deployment inventory remains unverified. PR #203 is still Draft and has no council review.
- Issue #204 contains the preceding architecture and source-level integration reviews.
- No source code or workflow was changed by this design artifact. PR #205 merged this protocol as documentation only; the source-review council remains unimplemented and Issue #204 remains open.

---

**One next action:** implement the smallest immutable envelope/diff-manifest contract and adversarial tests only after a real, independently authenticated council bootstrap route is available; until then, keep the source-change gate closed.
