# Stage 81 — Independent local validation evidence verifier

**Status:** CI passed on Python 3.11/3.12 (1,025 tests per version); awaiting owner review  
**Command:** `ai-ecosystem-validation-verify`  
**Input:** one UUID under the fixed `.agent-validation/<run-id>/` directory  
**Writes:** none  
**Agent/reviewer access:** none  
**Approval authority:** none

## Purpose

Stage 80 creates an operator-invoked pytest execution bundle. Stage 81 adds a separate read-only verifier that checks whether the bundle is internally consistent with its declared source commit and recorded process/test results.

The verifier does not execute pytest, load an AI model, write files, update run state, send messages, authorize completion or remove the reviewer's blocked verdict.

## Invocation

From the repository root, after installing the project development extra:

```powershell
ai-ecosystem-validation-verify --run-id <run-uuid>
```

Use the UUID printed by `ai-ecosystem-validation-evidence`. The verifier accepts no path, command, shell fragment or alternate evidence directory from the caller.

## Checks performed

1. Validates the canonical UUID and reads only the fixed run-scoped manifest and evidence filenames.
2. Rejects a symlinked evidence root, run directory or evidence file; opens evidence files as bounded regular files without following file symlinks.
3. Requires the exact v1 manifest schema, rejects duplicate JSON keys, non-finite JSON values, unknown/missing fields and non-canonical JSON serialization.
4. Verifies the pinned commit exists in the local Git object database and that its actual first parent matches the manifest.
5. Recomputes the binary-safe first-parent Git diff with external diff and text conversion disabled, then compares the complete bytes with the saved diff.
6. Recomputes SHA-256 and byte counts for source diff, stdout log and JUnit report.
7. Requires the recorded process argv to match the fixed pytest invocation and the JUnit output path to resolve to the run directory.
8. Parses the JUnit XML independently, rejects DTD/entity declarations, recomputes test/pass/failure/error/skipped counts and compares them with the manifest.
9. Checks timestamps, runtime metadata, timeout/output-capture flags and post-test checkout booleans.
10. Re-derives the expected `passed`, `failed` or `incomplete` label. An internally valid failed run remains failed; verification never promotes it.

The verifier can inspect a pinned commit even if the checkout later changes branches, because it reads the Git commit and first-parent diff from Git objects rather than trusting current working-tree files.

## Meaning of a successful verification

A successful command prints:

- `Verification: locally_consistent`
- `Recorded test status: passed|failed|incomplete`
- the source branch and commit
- the verified JUnit counts, when a valid report exists
- the set of files whose structure/content was checked

`locally_consistent` means only that the local files match the verifier's schema, recorded hashes/counts and pinned Git diff. It is **not** proof that pytest actually ran, proof of process identity, a digital signature, trusted CI attestation or proof that the tests are comprehensive. An actor who can replace the whole unsigned local bundle can forge internally consistent records. A future cryptographic signature or trusted remote attestation would be required to establish provenance beyond this local consistency boundary.

## Failure behavior

Malformed, altered, oversized, missing-required or source-inconsistent files raise a verification error and return a non-zero exit code. A valid failed or incomplete test run is still a successfully verified bundle, but its recorded test status remains failed or incomplete. This separation prevents confusing integrity verification with test success.

A missing or malformed JUnit report is accepted only as an incomplete Stage 80 run when its manifest explicitly records the corresponding report error and missing/null metadata. It can never yield a passed result.

## Limitations and next boundary

Stage 82's operator-supplied reviewer integration is documented in `docs/STAGE_82_OPERATOR_SUPPLIED_VALIDATION_EVIDENCE_REVIEW_2026-12-02.md`.

- Stage 82 adds an operator-only integration with `AgentReviewClient` and `LocalAgentReviewWorker`. The reviewer consumes a bundle only when the operator explicitly supplies its UUID and its verified source branch/SHA exactly match the reviewed run. Agents still cannot invoke the verifier; the result remains unsigned supplementary evidence and cannot approve work.
- No evidence is uploaded to GitHub or a cloud provider; no AI provider is contacted and no paid usage is created.
- No source files, local artifacts or run lifecycle states are modified.
- The local manifest has no signature and cannot establish trusted execution identity.
- A locally consistent pytest report still does not prove acceptance criteria, external facts, business outcomes, buyer contact, publication, revenue or payout.
- The final review remains blocked. Owner approval must remain a distinct, explicit step.

## Validation plan

CI covers a successful bundle, a failed-but-valid bundle, tampered log and JUnit content, a modified source diff with rewritten self-declared digest, non-canonical JSON, a forged arbitrary command, symlink rejection, invalid run IDs and missing run directories. Fixtures use temporary local Git repositories and the existing Stage 80 operator runner; no model or external service is contacted.
