# Stage 47.3 — owner-only proposal review surface

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** implemented and committed; local focused validation passed; all four changed GitHub blobs match the locally tested files.

## Scope

This substage adds a read-only proposal review API protected by the separate owner-admin authentication dependency. It returns proposal metadata and audit events separately from bounded proposed-content previews. It does not modify proposal state or authorize any downstream action.

## Owner-only endpoints

Every endpoint uses `Depends(require_owner_admin)`, including the separate owner-admin bearer key and the existing HTTPS-or-loopback policy.

| Method | Endpoint | Returned information |
|---|---|---|
| GET | `/v1/owner/proposals?work_item_id=…&limit=…` | Metadata-only proposal list |
| GET | `/v1/owner/proposals/{proposal_id}` | One proposal's immutable metadata and path manifest |
| GET | `/v1/owner/proposals/{proposal_id}/events` | Append-only storage/audit events |
| GET | `/v1/owner/proposals/{proposal_id}/preview?max_bytes=…` | Bounded preview of proposed file contents |

List limits are capped at 100. Content preview is capped at 65,536 bytes across the complete proposal, including multi-file proposals. The response reports the total content size, returned size, per-file original SHA-256 and byte count, and truncation flags.

Before previewing, the store recalculates each file's SHA-256 and UTF-8 byte count. A mismatch fails closed rather than returning unverified content. The normal metadata, events, task, and queue status routes do not select or return `content_json`.

Missing proposal IDs return a sanitized 404; malformed identifiers and invalid filters return 422; unavailable or corrupt SQLite state returns a sanitized 503 without raw database paths or SQL details.

## Important distinction: preview is not yet a unified diff

This endpoint shows the proposed content itself, bounded and read-only. It does **not** claim to be a source-relative unified diff: the original files from the exact product source SHA have not yet been loaded into a verified read-only workspace. For a `create` operation the preview is the new file content; for a `modify` operation it is the proposed replacement content, not an old/new line comparison.

A later source-comparison step must load the exact pinned source revision read-only, verify the commit SHA, and build the diff without allowing the proposal store or API to write to that checkout. Until then, owner review should compare the proposal manifest/content preview with the bound source revision independently. No approval or accept action is included here.

## Local validation

Executed on the local Linux/Python 3.13.5 validation copy:

- `python -m compileall -q src/ai_company/proposal_artifacts.py src/ai_company/api.py tests/test_proposal_artifacts.py tests/test_proposal_review_api.py`: **exit 0**.
- `python -m pytest -q tests/test_proposal_artifacts.py tests/test_proposal_review_api.py tests/test_portfolio_api.py tests/test_api_security.py tests/test_proposal_handoff.py`: **55 passed**.

Coverage includes separate owner authentication (ordinary app key rejected), metadata and events without full content, bounded preview, maximum-preview-size enforcement, no mutation after viewing, sanitized not-found/validation responses, metadata-only listing, integrity checking before preview, and the existing proposal/handoff/security regression groups.

## Exact GitHub read-back

All four changed file blobs were fetched back from the integration branch and matched the local validated Git object hashes:

| File | Git blob SHA |
|---|---|
| `src/ai_company/api.py` | `4d0f1918a8b7af35ce2196b76fa990be0ddff6d1` |
| `src/ai_company/proposal_artifacts.py` | `d709e38324b89e79024827b5ba3ace0c370d7af9` |
| `tests/test_proposal_artifacts.py` | `5776d5475521b76c04e49e451ade38a3302d03cb` |
| `tests/test_proposal_review_api.py` | `6673fc98e9aac9e64e82812099786abfc1c43b64` |

The review surface is read-only. No file materialization, repository checkout, source modification, command execution, tests on proposed code, owner acceptance, provider call, public post, CI workflow, deployment, or financial transaction was triggered.

## Safety limitations

- The proposal store still uses the existing local SQLite database; encryption at rest and cryptographic tamper evidence are not implemented in Stage 47.
- The API displays potentially proprietary proposal text only after owner authentication. Do not place secrets or credentials in proposal content.
- The owner key and server actor identity remain server configuration, not request-body fields.
- An owner viewing a proposal is not an approval. No route in this stage accepts an approval, applies a proposal, creates a commit, or publishes a change.
- A source-relative unified diff and verified checkout are pending. Execution remains blocked until Stage 48's OS-enforced isolation is complete.

## Next

**Stage 47.4 — source-bound, read-only diff.** Load the exact product revision into a read-only workspace, verify the full source SHA, compare each manifest path with its current file, and return bounded unified diffs only. No materialization into a writable project, patch apply, shell, or test execution in this stage.
