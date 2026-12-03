# Stage 70 — Deterministic criterion evidence index and reviewer integration (3 December 2026)

## Purpose

Provide a deterministic retrieval aid between independent artifact-byte verification and the existing optional local semantic assessor. The index locates exact ordered token anchors for each immutable task criterion and binds each excerpt to its full-artifact and excerpt SHA-256 digests.

It does **not** determine whether a criterion is supported, contradicted, completed, or approved.

## Review pipeline

For a task result to reach this stage, the existing `LocalAgentArtifactVerifier` must first verify the artifact bytes, content-addressed reference, canonical manifest, provider/model snapshot, source branch/SHA, immutable task-contract digest, and message summary.

The current `AgentReviewClient` then:
1. Constructs one bounded evidence record from the verified run-scoped artifact path, bytes, and SHA-256.
2. Calls `assess_criterion_evidence` for each immutable acceptance criterion.
3. Appends one explicitly `UNRESOLVED` finding per criterion. When an exact ordered 3–5-token anchor exists, the finding includes the exact excerpt, artifact path, artifact SHA-256, and excerpt SHA-256. When no anchor exists, it explicitly says that absence is not evidence of failure.
4. Optionally continues to the pre-existing local semantic assessor. Semantic assessments remain advisory and do not override the deterministic blocked verdict.
5. Keeps the review message verdict `blocked`, run status `awaiting_review`, and `approval_enabled=false`. No owner decision or lifecycle transition is performed.

The review idempotency namespace is versioned to distinguish the enriched lexical-review payload from older reviewer findings.

## Deterministic bounds

- 1–20 acceptance criteria; each is safe bounded UTF-8 text.
- At most 10 artifact records, 16 KiB per artifact, and 65,536 bytes total.
- Canonical relative paths only. The actual hidden run-scoped path `.agent-artifacts/<run-id>/result.md` is explicitly supported.
- A same-line candidate excerpt uses 3–5 consecutive significant tokens and is at most 100 characters.
- Longest token sequence wins; ties use stable artifact order then earliest source offset.
- Each finding is at most 1,000 characters, and the combined review payload is at most 12,000 UTF-8 bytes.
- The formatter rechecks unresolved-only state, unique complete criterion indexes, canonical artifact references, SHA-256 formats, and the candidate excerpt digest.

## Semantics and boundaries

A lexical anchor proves only that a sequence of criterion words occurs in the already verified artifact bytes. It is not proof that the excerpt logically satisfies the criterion, that the artifact is truthful or complete, that tests executed, or that a feature works. A candidate may be misleading or negated; it remains a retrieval hint only.

The existing semantic assessor is separate, optional, local-loopback only, and advisory. No paid provider inference is introduced. No filesystem traversal, URL fetch, shell, subprocess, source-code execution, automatic acceptance, run transition, merge, publication, or external action is added.

For results whose summary begins with `SIMULATED:`, the lexical findings are explicitly prefixed `SIMULATED result;`.

## Regression coverage

- Exact quote and full-artifact/excerpt SHA-256 binding.
- Longest-anchor and deterministic artifact-order selection.
- No-anchor and simulated-result handling.
- Unsafe paths, invalid hashes, byte-length mismatch, invalid UTF-8, duplicate references, and all per-artifact/aggregate limits.
- Hidden `.agent-artifacts/<run-id>/result.md` path acceptance.
- Formatter rejection of tampered quote digests and duplicate/missing criterion indexes.
- End-to-end reviewer integration proving lexical anchors remain unresolved and the verdict remains blocked, both with and without the optional local semantic assessor.
- Idempotency namespace changes when the review payload gains lexical evidence.

## Validation

Exact-head CI and CodeQL results are recorded in the append-only integration checkpoint after the new PR completes. No paid API request, external provider contact, OS-keyring access, or financial operation is part of this stage.
