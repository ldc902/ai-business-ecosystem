# Stage 109B.4 — Verifier trust-anchor lifecycle design

**Date:** 5 December 2026  
**Repository:** ldc902/ai-business-ecosystem  
**Parent:** Stage 109B.3 pinned Ed25519 result-signature verifier  
**Validated parent source/test SHA:** de5bc98d57e5e3443acf18471beb8677b64e34be  
**CI evidence:** [run #2534](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47448071340), exact-head match, 6/6 jobs successful.  
**Scope:** design an owner-controlled trust-anchor lifecycle. This document does not create keys, configure a trust store, enable a verifier, or authorize host execution.

## 1. Objective

Stage 109B.3 verifies a result signature only when the caller supplies a raw Ed25519 public key and the expected verifier/key identifiers. The result envelope cannot nominate its own trust anchor.

The next problem is deciding where that key comes from, who may add or replace it, how active/retiring/expired/revoked keys are distinguished, and how older trust configuration is prevented from being replayed.

The trust-anchor subsystem answers only:

> Is this exact verifier signing key currently authorized by an owner-controlled policy to sign this class of attestation result in this environment?

It does not decide whether a host is secure. Signature verification, trust-anchor authorization, evidence appraisal and host admission remain separate decisions.

## 2. Threat model and trust boundaries

Assume an attacker may control or influence the host submitting evidence, fields in a result envelope, repository branches, task artifacts, local workspace files, ordinary application configuration, copied trust bundles, mutable database snapshots, and previously valid signatures or cached verification results.

The design must prevent:
- A result from selecting its own key or verifier identity.
- Enrollment of an untrusted key merely because it is syntactically valid.
- Use of revoked, expired, not-yet-active or wrong-environment keys.
- Fallback to unknown keys, algorithms or previous keys after verification failure.
- Silent key replacement under a reused key ID.
- Rollback to an older but once-valid trust bundle.
- Cached signature results from bypassing later revocation or expiry.

The owner-controlled trust policy is part of the trusted computing base. A repository file, host-provided certificate, .env value, environment variable, task artifact or ordinary database row is not, by itself, an authenticated trust source.

Keep identities distinct:
- Verifier identity: stable logical identity of the appraisal service.
- Verifier key identity: immutable identifier for one signing key/version.
- Host identity: enrolled attester identity, never inferred from hostname alone.
- Policy authority: owner-controlled authority allowed to approve trust-bundle changes.
- Relying party: component that verifies a result and later decides whether it is eligible for a specific operation.

IDs inside a result are claims to compare with trusted records, not authority to create those records.

## 3. Authenticated trust bundle

Represent the authorized key set as a versioned, canonical, bounded trust bundle containing:
- Schema identifier/version and deployment/environment scope.
- Monotonically increasing bundle generation.
- Policy-authority identifier and signing-key identifier.
- Issue time and optional maximum acceptance time.
- Verifier records and immutable key records.
- Digest over the canonical unsigned bundle.
- Owner-authority signature over a domain-separated canonical payload.

The bundle-signing root must be provisioned independently of the bundle it authenticates. Its public verification key (or equivalent authority) must be pinned through a protected installation/deployment process. The private root signing key must remain outside this repository, CI, runtime host, attester and guest.

No root key exists or is configured by this stage. Do not generate one, commit one, or treat a GitHub account as a cryptographic signing key. Root provisioning requires a separate owner-approved operational procedure and documented recovery path.

### 3.1 Canonical parsing

Require UTF-8, bounded total bytes/depth/arrays/strings, duplicate-key rejection, exact required fields, rejection of unknown critical fields, strict UTC timestamps, fixed algorithm identifiers, canonical unpadded base64url, and non-finite-number rejection.

For Ed25519, accept exactly 32 raw public-key bytes. Compute the SHA-256 fingerprint over those exact bytes. The signed bytes must equal the canonical serialization exactly; do not permissively parse and silently normalize before signature verification.

### 3.2 Immutable key record

Each record should contain:
- verifier_id and unique immutable key_id (never reused);
- algorithm, exactly Ed25519 for this stage;
- canonical public-key encoding and SHA-256 fingerprint;
- purpose restricted to attestation-result signing;
- exact environment scope, with no implicit wildcard;
- owner-approved not_before and not_after UTC times;
- lifecycle state;
- bundle generation that introduced/changed authorization;
- non-secret reference to the owner's approval.

Public keys are not secret, but their integrity and provenance are security-critical. Reject mismatched fingerprints, duplicate IDs, invalid time windows, unsupported purposes and ambiguous records.

## 4. Lifecycle state machine

Allowed transitions:

    PENDING -> ACTIVE -> RETIRING -> RETIRED
        |         |          |
        +---------+----------+----> REVOKED

- PENDING: recorded in an authenticated bundle but cannot verify results.
- ACTIVE: may verify only inside its time window and exact environment/purpose scope.
- RETIRING: may verify only during a bounded, owner-approved overlap window. It cannot sign new results after the retirement cutoff.
- RETIRED: no longer accepted; terminal.
- REVOKED: rejected immediately regardless of time window or earlier successful verification; terminal.

A retired or revoked key ID must never be reactivated. A replacement receives a new key ID and fingerprint. Unknown states and illegal transitions fail closed. Every state change creates a new signed bundle generation and an audit event; history is never rewritten.

## 5. Enrollment and custody

Enrollment is an explicit owner-authorized operation:
1. Obtain the candidate public key through an authenticated out-of-band channel from the verifier operator.
2. Validate algorithm, raw length, encoding and fingerprint.
3. Independently confirm verifier identity, purpose, environment and validity period.
4. Add the key as PENDING to a proposed bundle.
5. Require explicit owner approval of the exact bundle digest and key fingerprint.
6. Authenticate and publish the new bundle through the protected policy-authority process.
7. Activate only at or after not_before, after bundle-authentication and anti-rollback checks.

The result envelope, host, branch, PR, generated task or candidate key cannot approve enrollment. No trust-on-first-use is allowed.

The verifier's Ed25519 private signing key belongs in a separately administered signing service or protected key store, not on the attester or guest. This stage does not select an HSM/KMS or hardware product. That is an operational decision requiring owner approval and threat-model review.

## 6. Rotation, overlap and revocation

Rotation uses two immutable key IDs:
1. Enroll the replacement as PENDING.
2. Validate it through an authenticated verifier-operator channel.
3. Owner-approve a signed bundle containing old and new records.
4. Activate the new key at a specified UTC instant.
5. Move the old key to RETIRING with an explicit cutoff and bounded overlap.
6. Reject the old key after cutoff, then mark it RETIRED.

Overlap is for continuity, not fallback. Resolve exactly one key by verifier ID, key ID, environment, purpose and trusted time. A bad signature must not trigger trying every other key.

Emergency compromise uses REVOKED, not RETIRING. Revocation has no grace period. Any future admission decision must re-check current trust state instead of relying only on a cached signature result.

Unknown, revoked, retired, not-yet-active or expired keys are rejected. An unavailable or unauthenticated current trust bundle means no authorization. Stale caches may be used for diagnostics only. Host-supplied timestamps never establish current time; clock rollback, excessive uncertainty or missing trusted-time status fail closed.

A valid key does not make a stale result fresh. Result freshness and trust-anchor validity are independent checks.

## 7. Anti-rollback and audit

A monotonically increasing generation is insufficient if its only stored value can be rolled back with a database snapshot.

Require:
- Authenticated bundle signature and canonical digest.
- Strict generation monotonicity.
- Rejection of lower generations and different digests at an already accepted generation.
- Durable recording of the highest accepted generation and bundle digest.
- An anti-rollback anchor outside the ordinary mutable application database, such as a protected remote append-only authority or hardware-backed monotonic facility.
- Fail-closed behavior if that anchor is unavailable.

A local hash-chained audit log can detect edits but cannot alone prevent restoration of an older database and chain head. Do not claim rollback resistance until the external monotonic anchor is implemented and tested.

Audit events should record event type, bundle generation/digest, verifier ID, key ID/fingerprint, previous event digest, actor/authority, approval reference, trusted timestamp and reason code. Never record private keys, credentials, raw attestation evidence or secret material. Audit persistence failure blocks enrollment, rotation, revocation changes and authorization depending on unrecorded state.

## 8. Future trust-resolution interface

A future resolver receives the result's claimed verifier/key IDs plus a separately loaded authenticated trust snapshot. It must:
1. Authenticate the trust bundle and anti-rollback generation.
2. Resolve exactly one record by verifier ID, key ID, environment and purpose.
3. Enforce lifecycle state and trusted-time window.
4. Check algorithm and exact public-key fingerprint.
5. Pass that raw key into the existing Stage 109B.3 signature-verification primitive.
6. Return a trust decision distinct from evidence appraisal and admission.

No key iteration, TOFU, result-supplied key, environment-variable fallback or "try old key if new key fails" is permitted.

| Condition | Required outcome |
|---|---|
| Unknown verifier/key ID or ambiguous record | Reject |
| Invalid bundle signature | Reject |
| Generation rollback or same-generation equivocation | Reject and alert |
| PENDING, RETIRED or REVOKED key | Reject |
| Outside validity/overlap window | Reject |
| Wrong environment, purpose or algorithm | Reject |
| Trusted time unavailable/uncertain | Indeterminate; no authorization |
| Trust bundle or anti-rollback service unavailable | Indeterminate; no authorization |
| Audit persistence unavailable | Fail closed |
| Invalid result signature | Reject; no alternate-key fallback |

A successful trust decision means only that the signature used a key currently authorized by authenticated owner policy. It does not authenticate the challenge, validate TPM evidence, prove host security or authorize a guest.

## 9. Required adversarial tests

Before implementation can be accepted, test:
- Valid authenticated bundle and one active matching key.
- Tampered bundle, invalid signature, duplicate keys and noncanonical serialization.
- Wrong root authority, environment or purpose.
- Unknown/duplicate verifier and key IDs; fingerprint mismatch and key-ID reuse.
- Invalid public-key length and algorithm.
- Every legal and illegal lifecycle transition.
- Activation, expiry and retirement boundaries; trusted-clock uncertainty.
- Rotation overlap, old-key rejection after cutoff and no fallback after signature failure.
- Immediate revocation after an earlier successful signature check.
- Lower generation, same-generation equivocation and database-snapshot rollback.
- Unavailable anti-rollback anchor and audit store.
- Cached result re-evaluation after revocation or expiry.
- Concurrent bundle update/verification race and atomic generation advancement.

Use ephemeral test keys only. No real owner root or verifier private key belongs in fixtures.

## 10. Implementation sequence and non-goals

1. Review this contract against existing owner-approval, keyring, audit and durable-state boundaries.
2. Define a typed schema/parser for authenticated trust bundles without loading private keys or making network calls.
3. Define a trust-resolution interface accepting a caller-supplied authenticated snapshot; keep it separate from the Stage 109B.3 cryptographic primitive.
4. Add a deterministic lifecycle state machine and adversarial tests.
5. Only after owner approval of an operational trust authority and anti-rollback mechanism, implement protected bundle verification and durable state.
6. Keep authenticated challenge issuance/replay prevention separate. TPM quote verification, event-log appraisal, runtime probes and host admission remain later independent gates.

This design does not create a trust root, enroll a key, contact a provider, access a TPM, provision hardware, spend money, publish a PR, deploy a service, enable guest execution or authorize a production host. No trust anchor is currently configured.


## 11. Repository-fit review — existing components are not a trust authority

The following existing components were inspected on this branch:

- src/ai_company/credential_store.py implements KeyringSecretStore for provider API secrets. It accepts only an allowlist of operating-system keyring backends and deliberately has no filesystem/environment fallback. Its provider-specific secret namespace and secret read/write semantics do not authenticate an owner-signed trust bundle. Do not reuse provider API credentials as trust roots or broaden this component to treat arbitrary public keys as owner-approved.
- src/ai_company/approvals.py implements an SQLite approval/budget ledger. Its own security boundary explicitly says the ledger records an approval assertion but does not authenticate the human who made it; a separate owner-authenticated interface must call its admin API. Therefore, an approval row alone cannot authorize trust-anchor enrollment or bundle signing.
- The approval ledger's governance events and approval rows are stored in the same mutable SQLite database. A hash chain or event history in that database would not independently prevent restoration of an older database snapshot.
- src/ai_company/database.py supports PostgreSQL URL construction but explicitly states production configuration remains SQLite-only until all durable stores have migrated and passed PostgreSQL concurrency tests. Do not assume a production-grade remote monotonic store exists.

Consequences:
1. Do not implement trust enrollment by inserting a key into the existing provider keyring or approval database.
2. Do not treat a local owner ID, approval reference, CLI prompt, or approval ledger row as cryptographic proof of owner authorization.
3. No external anti-rollback authority, hardware monotonic counter, authenticated trust-bundle signer or protected deployment root was found in the inspected components.
4. A future parser can validate bundle structure and canonical bytes without granting trust. A future resolver can operate only on a caller-supplied already-authenticated snapshot. Bundle authentication, owner authorization, protected persistence and anti-rollback must remain unimplemented until their independent authorities are identified and approved.

This review narrows the next implementation to a typed, bounded trust-bundle schema/parser plus pure lifecycle transition validation. It must not load keys from the provider keyring, write approvals, sign bundles, persist generations, or make network calls.


## 12. First implementation slice — structural parser and pure state transitions

The first bounded code slice is now present on this feature branch:

- Module: src/ai_company/verifier_trust_bundle.py.
- Tests: tests/test_verifier_trust_bundle.py, 20 test functions / 50 parameter-expanded cases.
- The parser enforces bounded UTF-8 JSON, duplicate-key rejection, exact fields, canonical whole-document bytes, strict UTC timestamps, exact Ed25519 public-key/signature lengths and canonical base64url, SHA-256 key fingerprints, unique key IDs/fingerprints, exact environment/purpose binding and lifecycle metadata.
- The signature payload is domain-separated with the fixed context AI-COMPANY-VERIFIER-TRUST-BUNDLE-V1 followed by a NUL byte and canonical unsigned JSON.
- The parsed object exposes the signature bytes and signed payload but always reports cryptographically_authenticated as false. No policy-authority signature is verified and no record is trusted by this parser.
- The pure transition validator permits only PENDING to ACTIVE/REVOKED, ACTIVE to RETIRING/REVOKED, and RETIRING to RETIRED/REVOKED. RETIRED and REVOKED are terminal.
- The module does not load a trust root, read provider keyring entries, sign bundles, authenticate owner approval, persist generations, call the network, access a TPM or authorize execution.
- Source and test files were checked for the 100-character line limit; no over-limit lines remain.
- The parser and pinned signature verifier were selectively recovered through PR #199, merged at `34ec683f29417a986e936d417a335bb9195f3a1a`; exact-head CI [47505356315](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47505356315) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs (1,492 passed / 1 skipped / 3 warnings per job).

The next review must inspect parser edge cases and state invariants before any trust resolver is implemented. Bundle authentication and anti-rollback remain blocked on independently approved authorities.

## 13. Current integration status — 5 December 2026

The Stage 109B.4A structural parser/lifecycle checks and Stage 109B.4B pinned Ed25519 verifier were selectively recovered and merged through PR #199. The verifier is deliberately caller-pinned and signature-only. It does not establish an owner-authorized root, trusted key enrollment, current/revoked status, authenticated configuration storage, durable accepted-generation state, anti-rollback, trusted time, TPM appraisal or host admission. No production trust authority is configured.

Do not implement those later gates by reusing provider API credentials or mutable SQLite approval records. A future authority must be independently authenticated and protected before trust can be granted.
