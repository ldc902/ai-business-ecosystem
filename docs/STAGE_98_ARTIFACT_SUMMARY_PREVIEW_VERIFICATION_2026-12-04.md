# Stage 98 — Verify bounded task-result summary previews

**Date:** 4 December 2026  
**Base:** PR #189 head `98a4060332103297ec2db6a8a8f73a8cd402a709`  
**Branch:** `fix/artifact-summary-preview-verification-2026-12-04`  
**Status:** Focused verifier correction; exact-head validation pending.

## Observed failure

The authorized local run `69fe505a-13a8-402e-bf40-19ee51dea8a7` completed implementer inference and durable review handoff, but the independent reviewer returned `blocked` with:

`The artifact content does not exactly match the authenticated task-result summary.`

The review therefore recorded `artifact_bytes_verified=false`, skipped semantic assessment, and assessed zero acceptance criteria. The supplied validation evidence independently matched the pinned PR #189 source and reported 1,442 tests, but that does not resolve the artifact gate.

## Root cause

The source-bound runtime has two intentional representations of a model result:

1. `LocalAgentArtifactWriter` stores the complete original `result.text` in the immutable run-scoped `result.md`, and records its SHA-256 in the manifest and content-addressed artifact reference.
2. `AgentRuntimeClient` sends a bounded message summary. Results over 2,000 characters are represented by the first 1,700 characters plus the fixed suffix ` — Full result is stored in the attached immutable artifact.`
3. `AgentMessageLedger._clean_text` strips leading/trailing whitespace from the summary before persisting it.

The verifier incorrectly required the complete artifact text to equal this bounded, normalized message summary. A long result or a result with boundary whitespace can therefore fail the verifier despite valid artifact bytes, manifest, and content-addressed reference.

## Correction

The verifier now derives the only permitted summary representation from the verified artifact bytes using the same truncation and whitespace-normalization rules as the runtime and message ledger. It requires exact equality with that deterministic summary preview.

The full artifact is still independently verified against:
- the immutable run, agent, provider/model, branch, commit SHA and task-contract digest;
- the canonical manifest and fixed regular-file paths;
- the content-addressed artifact reference and manifest SHA-256;
- the exact artifact byte count, UTF-8 decoding and non-empty text policy.

The verifier returns the full artifact content to the semantic assessor. The summary preview is not treated as the full review input. Arbitrary or modified summaries remain rejected.

## Regression coverage

- A short result ending in a newline is persisted with a message summary normalized as the API does; verification must retain the original full artifact bytes.
- A result above the 2,000-character message limit is written in full and represented by the bounded 1,700-character preview plus the exact suffix; verification must succeed and return the full content.
- A modified summary preview must fail verification.
- Existing run/source provenance, digest, symlink, manifest-canonicalization and artifact-tampering tests remain in place.

## Safety boundaries

This correction does not change reviewer verdict semantics, acceptance criteria, owner adjudication, run state, validation evidence, provider dispatch, generated-code execution, file-write capabilities, publication, merge or deployment permissions. Byte/provenance verification is still not semantic correctness or owner approval.

The blocked run and its messages/artifacts remain immutable historical evidence. No replay, re-review, or artifact repair of that run is performed by this change.

## Validation status

- Source correction and regression tests committed to this branch.
- Owner-machine focused and full test validation: pending.
- Exact-head GitHub Actions matrix: pending.
- No new model inference was performed as part of this code change.
