# Stage 107 — encrypted patch-bundle transport and verification

**Date:** 5 December 2026  
**Base:** Stage 106 audit hardening at `c0073396c5e4518846b07a07b9387e49bb58da81`  
**Scope:** transport actual UTF-8 patch file contents as an encrypted child artifact of an immutable patch manifest

## Implemented

- Add `agent_patch_bundles` as a new immutable child table referencing the existing `agent_proposals` patch manifest and the source-bound agent run. This avoids rebuilding the existing `agent_proposals` table or changing its legacy proposal-type CHECK constraint.
- Encrypt bundle JSON at rest with the existing AES-256-GCM proposal key held in an approved native OS credential vault. Nonces are fresh per bundle; source, manifest, key version, idempotency and actor metadata are authenticated as associated data.
- Add `POST /v1/agent/runs/{run_id}/patch-bundles`. Only the credential-authenticated agent assigned to the run can submit a bundle for a manifest belonging to that same run. A run accepts one immutable bundle per manifest and at most four bundles.
- Preserve idempotent replay after `awaiting_review`, while rejecting any new bundle after the review boundary. A new bundle is accepted only while the run is `running`.
- Append `patch_bundle_stored` to the run's append-only event history in the same SQLite transaction as ciphertext insertion.
- Extend reviewer inbox processing to reconcile bundle rows with exact audit event identities and metadata, including actor, manifest ID, key version, ciphertext size and encrypted-storage marker. Missing or orphan events fail closed.
- Verify the exact referenced manifest is a structurally valid `patch_manifest` for the same run, agent, source branch/SHA and task-contract digest. Verify one-to-one case-sensitive file paths, no duplicate/case-colliding paths, matching operations, strict UTF-8, byte counts and SHA-256 digests.
- Extend `AgentReviewClient` to independently validate the metadata-only bundle reports. Reviewer messages remain `blocked`; owner approval, patch application and code execution remain disabled.

## V1 transport limits

- The encrypted canonical JSON bundle is limited to 1,000,000 UTF-8 bytes, matching the existing encrypted artifact envelope limit.
- Each file is text only, limited to 1,000,000 UTF-8 bytes, and the bundle contains 1–50 changes.
- Operations remain `create` and `modify`; deletion, binary payloads, symlinks and filesystem materialization are not supported.
- Stage 103 manifests can describe up to 5 MB of proposed changes, but a single Stage 107 v1 bundle must also fit its 1 MB encrypted envelope. A larger multi-chunk transport is a separate future stage, not silently accepted here.

## Security and lifecycle semantics

- The bundle is a child artifact, not a new value in the legacy proposal-type CHECK constraint. Existing proposal rows and encrypted records are left unchanged.
- The API returns metadata only. Decrypted file contents stay inside the encrypted ledger and the deterministic validator process; reviewer inbox packets contain only metadata and bounded findings.
- Validation verifies bytes against the manifest; it does not establish semantic correctness, test execution, approval or permission to apply a patch.
- The transport and validator do not write files, create worktrees, invoke a shell, execute code, run tests, call a model provider or change run status.
- Existing owner-approval gates remain required. No PR, merge, production deployment or execution grant is created.

## Validation plan

- Test assigned-agent authorization, manifest/run binding, encrypted-at-rest storage, fresh metadata, append-only audit, idempotent replay and rejection of new bundles after review.
- Test valid UTF-8 content verification and rejection of digest/byte-count mismatch, path mismatch, duplicate/case-colliding paths, unsupported fields and malformed content.
- Test reviewer fail-closed behavior for missing or mismatched bundle audit evidence; verify that neither bundle contents nor file content appear in reviewer packets.
- Test that a database without the new child table is upgraded additively while existing proposal ciphertext remains readable.
- Test reviewer-side rejection of plaintext metadata, source mismatch and authorizing flags.
- Exact-head CI matrix: Ubuntu/macOS/Windows × Python 3.11/3.12.

## Explicit non-goals

No patch application, filesystem materialization, temporary worktree, shell command, source-code execution, generated tests, automated PR creation, merge, deployment, owner adjudication, permission grant or paid provider call is introduced.
