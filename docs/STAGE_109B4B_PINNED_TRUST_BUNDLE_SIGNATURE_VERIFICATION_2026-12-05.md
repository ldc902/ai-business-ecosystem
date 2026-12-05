# Stage 109B.4B — Pinned trust-bundle signature verification

**Date:** 5 December 2026  
**Repository:** ldc902/ai-business-ecosystem  
**Parent:** Stage 109B.4A corrected parser, exact-head CI run #2537  
**Implementation branch:** feat/stage-109b4b-pinned-trust-bundle-signature-verifier-2026-12-05  
**Scope:** verify the canonical trust-bundle signature against one caller-supplied Ed25519 public key and exact caller-supplied authority identifiers.  
**Current integration status:** selectively recovered and merged through PR #199 at `34ec683f29417a986e936d417a335bb9195f3a1a`; exact-head CI [47505356315](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47505356315) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs (1,492 passed / 1 skipped / 3 warnings per job).

## 1. Dependency and rationale

Stage 109B.4A provides bounded structural parsing and a domain-separated canonical unsigned payload. It deliberately leaves `ParsedVerifierTrustBundle.cryptographically_authenticated` false.

The next narrow dependency is to verify the bundle signature using a key that the caller supplies from an independently authenticated, protected configuration source. The candidate bundle must never select the key that authenticates itself.

The repository already pins `cryptography>=44,<52` in `pyproject.toml`; this slice adds no dependency and uses the maintained Ed25519 verifier.

## 2. Public contract

Module: `src/ai_company/trust_bundle_signature_verifier.py`.

Entry point:

```python
verify_trust_bundle_signature(
    bundle=parsed_bundle,
    trusted_authority_id=owner_configured_authority_id,
    trusted_authority_key_id=owner_configured_root_key_id,
    trusted_ed25519_public_key=owner_configured_raw_public_key,
)
```

The verifier:

1. Accepts only a `ParsedVerifierTrustBundle` returned by the strict parser.
2. Requires the exact authority ID and root-key ID supplied by the caller to match the parsed bundle metadata.
3. Requires exactly 32 raw Ed25519 public-key bytes from the caller.
4. Requires a canonical unpadded base64url Ed25519 signature with exactly 64 decoded bytes.
5. Requires the signed payload to start with the exact Stage 109B.4A context plus real NUL byte.
6. Re-parses the canonical unsigned payload and reconstructs the complete signed bundle, including signature. It requires exact dataclass equality to prevent detached/in-memory field substitution.
7. Verifies the signature over the exact domain-separated payload with `cryptography` Ed25519.

A success record contains the pinned authority identifiers, generation, environment and content digests. It is signature-level evidence only.

## 3. What success does and does not mean

Success proves that the single caller-supplied Ed25519 public key verifies the signature over the exact parsed trust-bundle payload, and that the payload's declared authority IDs match the caller's expected IDs.

Success does **not** prove that:
- the caller's public key is an owner-authorized root;
- the key was enrolled through an authenticated owner workflow;
- the key is current, unrevoked or hardware protected;
- the trust bundle is the latest generation or resistant to rollback;
- the caller's configuration source is authenticated or protected;
- the bundle records are individually approved or usable;
- trusted time, audit persistence or a remote monotonic authority is available;
- any verifier result, TPM evidence, host claim or runtime control is valid;
- a host or guest may be admitted or execute generated code.

Do not set `cryptographically_authenticated=True` on the parser result. Do not add a resolver, trust cache, key iteration, fallback, persistence, environment-variable lookup, provider keyring access or owner-enrollment path in this slice.

## 4. Tests

New test file: `tests/test_trust_bundle_signature_verifier.py`.

The tests use ephemeral Ed25519 keys generated in-process and cover:
- successful verification with the exact pinned caller key;
- authority ID and authority-key ID mismatch;
- invalid public-key lengths;
- signature from a different key;
- modified signature bytes;
- detached parsed fields that disagree with the signed payload;
- domain-separator/payload tampering;
- malformed caller authority identifiers;
- wrong input type.

No private key is stored in source, fixtures, logs or CI artifacts. The test bundle's record public key is not the authority verification key; this keeps the signing authority and delegated verifier record distinct.

## 5. Security and integration boundaries

- The verifier has no default root, no trust-on-first-use and no implicit key discovery.
- The public key and both IDs are explicit required arguments.
- The verifier performs no disk/network/SQLite/keyring operation.
- Signature verification does not implement anti-rollback or current-time validation.
- The parsed bundle remains structurally parsed and unauthenticated; callers must preserve this distinction.
- No trust resolver, admission token, TPM integration, execution lease or guest launcher is added.
- No account, production deployment, paid provider request, buyer contact, public publishing or money movement is performed.

## 6. Acceptance criteria

- Exact caller-supplied authority IDs must match.
- Only Ed25519 raw 32-byte public keys and canonical 64-byte signatures are accepted.
- The exact NUL-domain-separated payload must be the one verified.
- Reconstructed canonical bundle must exactly equal the supplied parsed dataclass.
- All negative tests fail closed.
- Six-job Ubuntu/macOS Intel/Windows Python 3.11/3.12 CI must pass on the exact current branch head.
- The design remains signature-only and does not claim owner root authorization or anti-rollback.

## 7. Next dependency

The signature primitive is merged and validated, but only verifies against the single public key explicitly supplied by the caller. Review how a real pinned root public key could be supplied by a separately authenticated installation/deployment authority. No such authority is currently configured. Until one exists, do not implement production trust resolution, enrollment, durable accepted-generation state, anti-rollback, TPM appraisal or host admission.
