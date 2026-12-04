# Stage 105 — source-bound proposal contract validation

**Date:** 5 December 2026  
**Base:** `c7b8d72243fbdd2e1ef36855ad0620a78bbefa5a` (Stage 104 / PR #196)  
**Scope:** deterministic, read-only validation of decrypted proposals against their immutable agent-run contract

## Implemented

- Add `AgentProposalValidator`, which reads a proposal through `AgentProposalLedger` so Stage 104's AES-GCM tag, key fingerprint and run binding checks execute before validation.
- Require the associated run to be in `awaiting_review`; a proposal created while work is still running cannot be treated as review-ready.
- Recompute the canonical SHA-256 digest of the run task contract and compare its source branch/SHA with the immutable run snapshot.
- Validate implementation plans without allowing the objective or acceptance criteria to be rewritten.
- Validate patch manifests against the assigned agent role and the run's immutable path allowlist by reusing Stage 103's `DevelopmentTask`, `ProposedFileChange` and `validate_patch_manifest` contracts.
- Validate test-report structure, exact source SHA, internally reconciled test counts and exit-code consistency.
- Restrict review-finding verdicts to non-approving states (`blocked`, `needs_changes`, `ready_for_owner_review`). An `approved` verdict is rejected.
- Return a typed report with explicit `owner_approval_required=true`, `execution_authorized=false` and `patch_application_enabled=false`.

## Important semantics

A `structurally_valid` report means only that the proposal schema and declared contract bindings passed deterministic checks. It does not attest to the identity of the submitter, prove a test command ran, verify proposed file bytes, establish semantic correctness, constitute independent review, or grant owner approval.

For patch manifests, file contents are not stored or materialized by this stage. The validator checks bounded path, operation, size and SHA-256 descriptors against the declared scope. It does not write repository files, create worktrees, execute commands, run tests, create Git commits/PRs, merge or deploy.

Self-reported test output is explicitly treated as untrusted. A structurally valid test report is not execution attestation; independent validation evidence is still required.

The validator is intentionally read-only: it adds no database table, event, state transition, provider call, network request or worker loop. The resulting report is returned to the caller only. Durable reviewer decisions and owner adjudication remain separate future stages.

## Validation

- Exact-head CI must pass on Ubuntu/macOS/Windows × Python 3.11/3.12.
- Tests cover owner-contract preservation, source-bound contract digests, allowed and protected paths, malformed manifest fields, test-report consistency, non-approving review verdicts, and the `awaiting_review` lifecycle boundary.
- Tests use an injected in-memory test key provider; no real OS credential vault is accessed.

## Not yet operational

Stage 105 does not expose a proposal HTTP endpoint or automatically invoke the validator from the existing reviewer worker. It does not create durable review dispositions, approval tokens, patch bytes, sandbox worktrees or execution grants. Those integrations must be separate, independently tested stages. No model inference, paid provider request, OS-keyring access or production operation is enabled.
