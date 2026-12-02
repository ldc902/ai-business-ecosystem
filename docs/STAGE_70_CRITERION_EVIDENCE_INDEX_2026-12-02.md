# Stage 70 — Criterion evidence index (2026-12-02)

## Objective

Connect independently verified artifact bytes to the immutable acceptance criteria in a source-bound agent run, without treating lexical similarity as semantic support or enabling approval.

## Implemented

- Added `src/ai_company/criterion_evidence.py`.
- The index validates between 1 and 20 bounded acceptance criteria and up to 10 unique artifact records.
- It independently re-checks each artifact's UTF-8 byte length and SHA-256 digest, enforces the 16 KiB per-artifact and 65,536-byte combined limits, and rejects non-canonical relative paths.
- For each acceptance criterion, the index searches verified artifact text for an exact ordered sequence of at least three meaningful tokens. It uses deterministic tokenization and stop-word filtering, chooses the longest anchor, and breaks ties by artifact order and source offset.
- A candidate quote is an exact same-line excerpt of at most 100 characters. Its SHA-256 digest is computed separately from the full artifact digest.
- The reviewer emits exactly one `UNRESOLVED` finding per criterion. Each finding includes the immutable task-contract SHA-256 and criterion index. When a candidate exists, it also includes the exact artifact path, artifact SHA-256, excerpt SHA-256 and quoted excerpt.
- Criteria with no lexical anchor remain unresolved. The finding explicitly states that absence of a lexical anchor is not proof of failure.
- Simulated task results remain explicitly labelled `SIMULATED`.
- Updated `AgentReviewClient` to return candidate-quote count, unresolved-criterion count and `semantic_review_performed=false`.
- Pre-indexes bounded token sequences once per artifact to avoid rescanning each file for every criterion.
- Uses review idempotency key version `v2` because the review-finding payload format changed; any interrupted legacy `v1` review should be inspected manually rather than silently replayed with a different payload.
- Updated the local reviewer CLI and README to describe the actual scope.

## Evidence semantics

A lexical anchor only answers: “Can this criterion's words be located in this verified artifact?”

It does not answer whether:
- the excerpt logically supports the criterion;
- the artifact is correct, complete, current or actually executed;
- the task result is truthful or authored by the assigned agent;
- tests pass or product behavior is acceptable.

Therefore:
- every criterion remains `unresolved`;
- every review message retains verdict `blocked`;
- run status remains `awaiting_review`;
- no acceptance, merge, publication or product-completion transition is introduced;
- no model/provider inference is called.

The contract digest ties each finding to the exact immutable criteria snapshot. Artifact and excerpt digests support later independent retrieval and comparison. SHA-256 proves byte identity for the bytes hashed; it does not prove authorship or semantic validity.

## Bounds and safety

- Dedicated reviewer identity and existing source-bound inbox checks remain required.
- Artifact access remains read-only, exact-path allowlisted and limited to the assigned task's declared artifact references.
- No recursive listing, arbitrary filesystem read, URL fetch, shell, subprocess, code execution, import, Git command or file modification is added.
- The indexer receives only verified artifact text returned by the existing reviewer-only endpoint.
- It performs no network request except the pre-existing loopback API calls.
- No provider API, paid inference, external contact, public deployment, purchase or financial action is performed.
- Every review remains blocked; no automatic approval path exists.

## Tests

Added `tests/test_criterion_evidence.py` for:
- exact quote and artifact/excerpt SHA-256 binding;
- unresolved-only behavior with and without lexical anchors;
- deterministic longest-anchor and tie selection;
- explicit simulated-result marking;
- invalid criteria, artifact metadata, content hashes and path traversal;
- duplicate artifact references and per-review limits;
- same-line quote requirement and control-character rejection;
- bounded finding length.

Updated the end-to-end reviewer tests to verify a two-criterion review, exact candidate quotes, immutable contract digest references, artifact digests, unresolved status and unchanged run lifecycle.

## Validation

GitHub Actions [run 46867971646](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46867971646) completed successfully for exact source/test commit `72bae4f189e11a60cf412000691d56e392b8ab80`:

- Python 3.11: **968 passed, 1 non-failing warning**.
- Python 3.12: **968 passed, 1 non-failing warning**.
- Both jobs completed dependency installation, `python -m compileall -q src tests`, and the full `pytest -q` suite.
- The remaining warning is the existing Starlette/httpx TestClient deprecation notice; it is non-failing.
- Earlier runs on intermediate commits exposed test-only issues after the contract-digest formatter change and finding-case adjustment. Those assertions/labels were corrected; the successful run above validates the exact complete source/test head.
- The final report-only documentation head `b7b97e37ce8daf360e3ff3ab32c51dbba4c33d55` also passed [CI run 46868208729](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46868208729): Python 3.11 and 3.12 each reported **968 passed, 1 non-failing warning**. This follow-up includes the finalized Stage 70 validation report and does not change application source or tests.

## Next stage

A true semantic reviewer requires an explicitly governed reasoning adapter and a separately authorized decision boundary. That stage must:
1. receive only the exact bounded evidence packet and immutable task contract;
2. cite exact excerpts for every claim;
3. classify support, contradiction, insufficiency and missing evidence separately;
4. treat ungrounded model statements as untrusted suggestions;
5. preserve a human/trusted-authority decision before any approval or lifecycle transition;
6. require explicit owner authorization before any paid provider call or external service is used.

Until those controls exist, this deterministic evidence index is a retrieval aid only.
