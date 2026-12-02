# Stage 82 — Operator-supplied validation evidence in independent review

**Status:** CI passed on Python 3.11/3.12; implementation and test commit `d34e488915de6947c4e8401529bf8217f00be3d8` verified  
**Operator command:** `ai-ecosystem-agent-reviewer --validation-run-id <uuid>`  
**Verifier:** `LocalValidationEvidenceVerifier`  
**Input scope:** one explicitly selected UUID under the fixed local `.agent-validation/<uuid>/` directory  
**Writes:** one ordinary blocked review-result message through the existing local loopback API; no local evidence files are changed  
**Agent access:** none  
**Approval authority:** none

## Objective

Allow an operator to explicitly attach a Stage 80/81 local validation run to an independent review. The reviewer verifies the bundle locally and requires its pinned source branch and full commit SHA to match the source-bound agent run exactly before presenting its test result as supplementary evidence.

This is an operator-invoked option. The reviewer does not search for evidence automatically, infer a run ID, execute pytest, or invoke the verifier on behalf of an implementing agent.

## Operator invocation

From the same repository checkout that contains the local `.agent-validation/` directory:

```powershell
ai-ecosystem-agent-reviewer --max-reviews 1 --validation-run-id <validation-run-uuid>
```

Use the canonical UUID printed by `ai-ecosystem-validation-evidence`. Keep the normal reviewer credential entry at its hidden terminal prompt. The UUID is not a credential and is not written to the API or persisted by this feature. When this option is supplied, `--max-reviews` must be exactly `1`; this prevents one operator-selected bundle from being reused for multiple inbox runs in the same invocation.

When `--validation-run-id` is omitted, the reviewer follows its existing path and does not inspect any Stage 80/81 validation bundle.

## Verification and matching rules

1. The reviewer CLI validates that the supplied value is a canonical UUID before requesting the reviewer credential.
2. The local reviewer creates a `LocalValidationEvidenceVerifier` rooted at the current repository checkout.
3. The existing Stage 81 verifier reads only the fixed `.agent-validation/<uuid>/` directory and performs its bounded, read-only schema, path, symlink, digest, JUnit, process-policy, pinned-commit and first-parent-diff checks.
4. The reviewer compares the verified `source_branch` and full `source_sha` with the immutable branch/SHA on the agent run being reviewed.
5. Only an exact match permits the test status and counts to be displayed as supplementary evidence.
6. Invalid evidence or a source mismatch is reported as unusable; it is never presented as a passing report for that run.

The local bundle is not cryptographically signed and is not a trusted execution attestation. It may be replaced by an actor able to rewrite the local evidence directory. Therefore even a matching `passed` report is a consistency check over local records, not proof of who executed pytest or proof that the test process actually ran.

## Reviewer result statuses

The review outcome includes one of:

- `not_supplied` — no operator validation run ID was provided.
- `matched_passed` — the bundle was locally consistent, its source exactly matched, and its recorded test status is passed.
- `matched_failed` — the bundle was locally consistent and source-matched, but records failed tests.
- `matched_incomplete` — the bundle was locally consistent and source-matched, but its test evidence is incomplete.
- `source_mismatch` — local verification succeeded, but branch or commit SHA differed; the counts are not used.
- `verification_failed` — the supplied bundle could not be verified; the counts are not used.

The reviewer CLI prints the status and, only for a source-matched bundle, the test count. The durable blocked review message includes the evidence status, source identity and counts where available. Its idempotency key is scoped to the supplied validation UUID so a retry cannot silently reuse a prior review message that omitted the operator's evidence bundle.

## Safety boundaries

- The verdict remains `blocked` for every review.
- Validation evidence cannot approve acceptance criteria, change an agent-run status, mark a product complete, or authorize an owner-controlled completion gate.
- The reviewer cannot launch the Stage 80 test runner, call arbitrary commands, or select arbitrary filesystem paths.
- The implementing agent cannot invoke the verifier or choose the validation run ID.
- Only an operator who starts the local reviewer can opt in by providing the UUID.
- A branch/SHA mismatch is not downgraded to a warning that still displays test counts; the evidence is excluded.
- No API, database schema, scheduler, provider-dispatch, GitHub write, deployment, publication, outreach, purchase, payment, or payout capability is added.
- No provider call or paid inference is required by this integration.

The Stage 80 pytest runner executes repository test code with the current operating-system user's permissions; it is not an OS sandbox. Its execution remains an explicit operator action and is not triggered by this reviewer integration.

## Tests added

The test suite covers:

- Matching source branch/SHA with a passing validation bundle and supplementary findings.
- A locally consistent bundle whose source branch/SHA does not match the reviewed run; test counts are excluded.
- A tampered or unverifiable bundle; review remains blocked.
- Invalid/non-canonical UUID and unpaired verifier configuration.
- Worker preservation and validation of the supplementary evidence summary.
- CLI rejection of an invalid UUID before asking for the reviewer credential.

## Validation

[GitHub Actions run 46920428055](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46920428055) passed on the exact implementation/test commit `d34e488915de6947c4e8401529bf8217f00be3d8`:

- Python 3.11: **1,035 passed, 1 warning** in 32.84 seconds.
- Python 3.12: **1,035 passed, 1 warning** in 41.78 seconds.
- Dependency installation and `python -m compileall -q src tests` passed on both versions.
- The pytest warning is the existing Starlette/httpx TestClient deprecation notice.

An earlier CI attempt found one faulty test assertion that inspected the nested review payload instead of the outer API request containing the idempotency key. The test helper was corrected, and the exact implementation/test commit above passed both Python matrices. Subsequent changes to this document only record the results; no source or test code changed after that validated commit.

No local Windows/macOS runtime or real Ollama session is claimed by this change.

## Repository integration context

The dated branch dependency and integration-readiness findings for the outstanding PR stack are recorded in [`INTEGRATION_READINESS_AUDIT_2026-12-02.md`](INTEGRATION_READINESS_AUDIT_2026-12-02.md). Do not merge the divergent #129–#136 and #137–#145 development lines without explicit reconciliation.

## Next boundary

This stage only supplies supplementary local validation evidence to the reviewer. A future signed or trusted remote execution attestation would require a separately designed provenance authority and key-management model. Any owner completion decision must remain a distinct, explicit, source-bound action and cannot be inferred from local test counts or AI consensus.
