# Stage 106 — authenticated proposal submission and reviewer integration

**Date:** 5 December 2026  
**Base:** Stage 105 / PR #197 at `9054ed61d398f6c678c730dfeabf0852d35a4bea`  
**Scope:** connect encrypted, source-bound proposals to the existing authenticated agent and independent-review flow

## Implemented

- Add `POST /v1/agent/runs/{run_id}/proposals`. The sender identity comes only from the agent credential; the sender must be the agent assigned to that exact run.
- Restrict proposal types and request fields with a strict Pydantic contract. Apply the existing provider-data safety screen before encrypted persistence.
- Persist proposals through Stage 104's AES-256-GCM ledger. Enforce a maximum of four immutable proposals per run on the authenticated API path inside the ledger transaction, while preserving idempotent replay. Trusted internal callers retain the underlying ledger's existing concurrency semantics. Return metadata only and expose no plaintext proposal body.
- Initialize the OS-keyring-backed proposal service lazily. Importing the API and reviewing a run with no proposals do not probe or require a host credential vault; a proposal operation fails closed with a service-unavailable response when an approved native vault cannot be initialized.
- Extend the dedicated reviewer inbox with per-proposal metadata and Stage 105 validation reports for each exact run. The endpoint counts stored proposal rows without initializing the OS keyring and fails closed if rows do not match audit events (including missing/orphan events), history reaches the 500-event scan limit, the four-proposal bound is exceeded, or proposal IDs/actors/types/key versions/ciphertext sizes do not exactly match immutable audit events; it never returns decrypted proposal contents.
- Close the proposal lifecycle at `awaiting_review`: the transaction allows an exact idempotent replay of a proposal already stored before review, but rejects any new idempotency key once review has been requested.
- Validate proposal metadata and reports again inside `AgentReviewClient`: proposal/run identity, role, source branch/SHA, task-contract digest, allowed type, at most four proposals, at most five bounded findings per report, and non-authorizing flags must all match. This keeps composed reviewer messages inside the existing 12 KB message-ledger limit.
- Add deterministic proposal-validation findings to the existing reviewer message. The reviewer outcome remains `blocked`; the run lifecycle is unchanged, and owner adjudication remains a separate human-only operation.

## Security and lifecycle semantics

- Only an authenticated agent assigned to a source-bound run may submit a proposal for that run.
- The proposal ledger encrypts content at rest and keeps the encryption key in an approved native operating-system credential vault. Tests use an in-memory key provider only.
- The reviewer inbox carries metadata and deterministic reports, not plaintext proposal payloads.
- A `structurally_valid` report is not a semantic review, proof of patch bytes, test-execution attestation, approval, or permission to apply or execute a patch.
- The reviewer can only produce the existing non-approving blocked review result. This stage does not alter owner-adjudication requirements, agent-run status, portfolio status, or work-item status.

## Explicit non-goals

No patch materialization, worktree creation, shell invocation, source-code execution, test execution, automatic semantic model call, provider dispatch, public network delivery, GitHub PR creation, merge, deployment, owner adjudication, or execution grant is added. The API remains a local loopback agent API. No real OS keyring or paid provider is accessed by tests.

## Validation plan

- Test authenticated assigned-agent submission, foreign-agent denial, idempotent replay, conflicting replay, encrypted-at-rest storage, and immutable audit event creation.
- Test that reviewer inbox packets contain exact source-bound validation reports but no decrypted proposal content.
- Test exact idempotent replay versus rejection of new submissions after the run enters `awaiting_review`.
- Test fail-closed reviewer behavior for a truncated 500-event history and an audit event whose proposal identity does not match stored encrypted metadata.
- Test reviewer-side rejection of source mismatch, malformed reports, plaintext metadata, and authorizing flags.
- Exact-head CI matrix: Ubuntu/macOS/Windows × Python 3.11/3.12.

## Not yet operational

Proposal exchange and deterministic structural validation are now connected to the reviewer path, but there is still no patch-byte transport, sandboxed patch application, independently attested execution, or continuously running multi-agent supervisor. A successful structural report cannot complete a work item or make the ecosystem operational.
