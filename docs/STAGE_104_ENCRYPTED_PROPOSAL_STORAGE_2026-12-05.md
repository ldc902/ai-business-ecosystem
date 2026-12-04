# Stage 104 — encrypted source-bound proposal storage

**Date:** 5 December 2026  
**Base:** \`43bf23bc638cddd9fa50c1eff4e152d99883b58f\` (Stage 103 / PR #195)  
**Scope:** authenticated-encryption persistence for proposals already associated with an existing agent run

## Implemented

- Add \`AgentProposalLedger\` in a separate module; existing run and message ledgers remain the owners of run lifecycle, message delivery, and their existing audit histories.
- Store a bounded JSON proposal object (maximum 1,000,000 UTF-8 bytes) in the same SQLite database as \`AgentRunLedger\`, but persist only AES-256-GCM ciphertext, a fresh 96-bit nonce, and immutable source/provenance metadata.
- Bind the ciphertext to the proposal ID, run ID, assigned agent, proposal type, source branch/SHA, task-contract digest, idempotency key, creator, timestamps, schema version and key version through AES-GCM associated data.
- Store the 256-bit key only in an approved native OS credential-vault backend via \`keyring\`: Windows Credential Locker, macOS Keychain, Freedesktop Secret Service or KDE KWallet. Null, file-backed, alternate and unrecognized backends are rejected.
- Derive a database-specific credential name from the canonical database path. Do not put the key, proposal body, plaintext digest, or content in SQLite metadata, audit events, logs, repository files, or environment variables. A non-secret SHA-256 fingerprint of the random key is persisted in immutable key metadata so an unexpected key replacement is detected before new writes or reads.
- Provision a key only on the first new proposal. Verify it by reading it back before committing key metadata. Store only a non-secret SHA-256 key fingerprint, not key material. On every use, compare the current OS-vault key with that fingerprint. A missing or replaced key is a hard failure; the implementation will not silently generate or accept a replacement that would make prior proposals unreadable.
- Reuse the current \`agent_run_events\` append-only ledger by writing metadata-only \`proposal_stored\` events in the same SQLite transaction as the ciphertext. Proposal rows and key metadata are immutable and cannot be deleted through normal SQL operations.
- Support idempotent replay only when the canonical proposal bytes and proposal type exactly match the existing authenticated record. Conflicting reuse of an idempotency key fails.
- Read/decrypt operations verify the run binding and AES-GCM authentication tag before returning plaintext.

## Key management and failure behavior

The application uses the selected \`keyring\` backend only when its concrete backend class is one of the allowlisted native vault implementations and its priority is positive. A null backend, an alternate/file backend, a missing OS service, a locked vault, an unreadable credential or an invalid key causes a fail-closed error. There is no plaintext, environment-variable, SQLite, local-file or in-memory fallback in production.

The key is provisioned lazily, inside the SQLite \`BEGIN IMMEDIATE\` transaction that serializes first-use provisioning for this database. If a process writes the key to the OS vault but the database transaction later rolls back, the next attempt reuses that existing OS-vault key rather than generating another one.

If the OS credential is lost, the encrypted proposal rows remain preserved but cannot be decrypted. The key state is immutable, so the code refuses to replace a missing key. There is no automatic key export, migration or rotation in v1. Moving the database to another machine therefore requires an owner-managed secure migration of the corresponding OS credential; copying only the SQLite file is insufficient.

The keyring project documents native backends for Windows Credential Locker, macOS Keychain, Freedesktop Secret Service and KWallet, and separately identifies third-party alternate backends. It also notes that backend security properties differ; for example, macOS Keychain entries may be accessible to scripts using the same Python executable unless the Keychain item's access-control settings are tightened. This stage does not claim process isolation or hardware-backed key custody. See the [keyring documentation](https://keyring.readthedocs.io/en/stable/) and its [security considerations](https://keyring.readthedocs.io/en/stable/#security-considerations).

AES-GCM supplies authenticated encryption. Each proposal uses a fresh random 12-byte nonce and the full 128-bit authentication tag; nonce reuse with the same key is forbidden. Associated data is authenticated but not encrypted. See the [cryptography AES-GCM API documentation](https://cryptography.io/en/stable/hazmat/primitives/aead/#cryptography.hazmat.primitives.ciphers.aead.AESGCM).

## API and lifecycle boundaries

\`AgentProposalLedger.store_proposal(...)\` accepts only an existing run in \`running\` or \`awaiting_review\` state. It cannot create a run or work item, change run status, deliver messages, invoke a model/provider, execute a shell/test, apply a patch, write repository source, publish, merge or deploy.

The proposal database table is a content store, not another work queue or state machine. Run status and audit history remain in the pre-existing agent-run ledger. Proposal events contain only the proposal ID/type, ciphertext byte count, key version and an encryption marker; they never contain the proposal body.

The proposal is plaintext in process memory while an authorized caller submits or reads it. AES-GCM protects the persisted bytes and authenticates the envelope; it does not prevent a privileged process or user account that can access the OS credential vault from reading decrypted content.

## Validation required for acceptance

- Exact-head CI must pass on Ubuntu/macOS/Windows with Python 3.11/3.12.
- Tests cover encryption-at-rest, source-bound authenticated metadata, idempotency, size/type validation, immutable rows, append-only event linkage, ciphertext tampering, metadata tampering, missing-key behavior and rejection of unsafe keyring backends.
- No provider/model/network call, durable run creation, external message delivery, patch application or production deployment is part of this stage.

## Not yet operational

This stage adds a proposal storage primitive only. It does not add proposal approval, review verdict enforcement, patch materialization, sandboxed test execution, worktree isolation, provider dispatch, multi-agent orchestration or automatic GitHub PR creation. Those capabilities require separate security boundaries, owner approval gates and their own acceptance evidence.
