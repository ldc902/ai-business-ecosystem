# Stage 109B.3 — Pinned Ed25519 attestation-result signature verification

**Date:** 5 December 2026  
**Repository:** ldc902/ai-business-ecosystem  
**Parent parser branch:** feat/stage-109b2-attestation-envelope-contract-2026-12-05  
**Parent parser base SHA:** 9a1ede6a39f2e3b687170ff94c4a14c9aa51386d  
**Branch:** feat/stage-109b3-ed25519-result-signature-verifier-2026-12-05  
**Scope:** verify the Ed25519 signature on an already parsed appraisal-result envelope against one caller-supplied, pinned public key. This is not a host-attestation verifier or admission service.

## 1. Why this slice is separate

Stage 109B.2 established the structural contract for challenge, evidence and appraisal-result documents. Its parser intentionally does not claim to authenticate signatures. The next narrow step is to verify one result signature without introducing a network client, trust-store loader, TPM parser, host agent, runtime probe or execution path.

The repository already declares `cryptography>=44,<52` as a required dependency in `pyproject.toml`; this slice adds no package dependency. The implementation uses the library's Ed25519 public-key loading and `verify(signature, data)` interface. RFC 8032 defines Ed25519's 32-octet public key and 64-octet signature encodings. See:

- [RFC 8032 — Edwards-Curve Digital Signature Algorithm (EdDSA)](https://www.rfc-editor.org/rfc/rfc8032.html)
- [Cryptography 44.0.2 — Ed25519 signing and verification](https://cryptography.io/en/44.0.2/hazmat/primitives/asymmetric/ed25519/)

## 2. Implemented boundary

New module: `src/ai_company/host_attestation_signature_verifier.py`.

Public entry point:

```python
verify_attestation_result_signature(
    result=parsed_result,
    trusted_verifier_id=owner_configured_verifier_id,
    trusted_verifier_key_id=owner_configured_key_id,
    trusted_ed25519_public_key=owner_configured_raw_public_key,
)
```

The caller must supply the trust anchor from an owner-controlled, authenticated configuration source. The function never reads a key or key identifier from an environment variable, file, network response or untrusted result field to decide which key to trust.

Before performing the cryptographic operation, the function:

1. Requires a value produced as a `ParsedHostAttestationResult`.
2. Requires the configured verifier ID and key ID to match the parsed result.
3. Requires exactly 32 raw public-key bytes.
4. Enforces the existing result-payload size bound.
5. Requires Ed25519, 64 decoded signature bytes and canonical unpadded base64url whose decoded bytes exactly match the parser's signature bytes.
6. Reconstructs the complete result envelope from the signed payload and signature, reparses it through the strict Stage 109B.2 parser, and requires exact dataclass equality. This prevents callers from pairing valid signed bytes with separately altered in-memory fields such as `decision` or `host_id`.
7. Calls the maintained Ed25519 implementation to verify the signature over the exact canonical signed-payload bytes.

Only then does it return `VerifiedAttestationResultSignature`, containing the verifier/key identity, bound host/challenge metadata, decision label and SHA-256 digests of the signed payload and signature.

The function fails closed for a wrong trust identity, malformed key/signature encoding, mismatched parsed fields, invalid signature, invalid raw key length or unavailable Ed25519 backend.

## 3. What this does not establish

A valid Ed25519 signature proves that the corresponding private key signed the payload. It does **not** prove that:

- the public key was enrolled or provisioned securely;
- the verifier key is hardware-backed, current or unrevoked;
- the challenge was authenticated, fresh, unused or issued by the trusted verifier;
- the TPM AK/EK chain or TPM quote is valid;
- the event log replays to the quoted PCR values;
- measured values match protected reference values;
- any runtime-control claim is true or remains effective;
- the verifier's appraisal policy is correct;
- the result has not expired according to the current wall clock;
- a host is eligible to receive an execution lease.

The returned object is signature-level evidence only. It must not be interpreted as a host-admission token. There is no guest launcher, broker integration, execution permission, provider dispatch or production behavior in this slice.

The challenge-authentication gap remains explicit: Stage 109B.2's challenge parser checks structure and consistency but does not authenticate the challenge issuer. This stage does not silently fill that gap.

## 4. Tests

New file: `tests/test_host_attestation_signature_verifier.py`.

The tests use ephemeral Ed25519 keys generated inside the test process. No private key is stored in the repository or emitted in test output. They cover:

- valid signature with the explicitly configured public key;
- signature from a different public key;
- modified signature bytes;
- verifier ID and key ID mismatch;
- detached in-memory fields that disagree with signed bytes;
- invalid public-key lengths;
- unsupported signature algorithm;
- non-canonical/inconsistent signature representations;
- oversized signed payload;
- malformed trusted identifier;
- wrong input type.

The file now contains 13 test functions and 16 parameter-expanded cases. In addition to the initial cases, commits `caa5a94ef3c852199bdc93c69a5a9a903be6e75e` and `d54f78c43ee2630d4dc3568a80b6e3a216f9d9f1` require the signed bytes to be exactly canonical JSON and add negative tests for noncanonical bytes and duplicate object keys. These two newer commits are not covered by run #2533, which was dispatched earlier on SHA `768f4afdd3c2296a46fda5e0b34c95e0bedaf448`.

## 5. CI and integration status

- Stage 109B.2 exact-head CI run [#2532](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47445547827) completed successfully on SHA `9a1ede6a39f2e3b687170ff94c4a14c9aa51386d`, with all six jobs successful: 9,688 passed / 8 skipped / 12 warnings aggregate. This CI evidence validates the parent parser/expiry-boundary code only.
- Stage 109B.3 initial run [#2533](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47446643638) completed successfully on older SHA `768f4afdd3c2296a46fda5e0b34c95e0bedaf448`, with 9,772 passed / 8 skipped / 12 warnings. It did not cover canonical-payload hardening.
- Exact-head run [#2534](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47448071340) completed with conclusion `success`, all six jobs successful, on branch HEAD `de5bc98d57e5e3443acf18471beb8677b64e34be`.
- Per-job pytest summaries: Ubuntu Python 3.11/3.12 and macOS Intel Python 3.11/3.12 each reported 1,631 passed / 1 skipped / 2 warnings; Windows Python 3.11/3.12 each reported 1,630 passed / 2 skipped / 2 warnings. Aggregate: 9,784 passed / 8 skipped / 12 warnings. No test or job failed.
- The 12 warnings are two per job: Starlette/AnyIO `BlockingPortal` deprecation and the creative-motion `webp_anim` feature warning. This exact-head run validates the canonical-payload enforcement and duplicate-key/noncanonical-byte regression tests.
- No PR was opened because the repository's public preview/deployment behavior has not been confirmed safe.
- No PR was opened because the repository's public preview/deployment behavior has not been confirmed safe.
- No actual trust anchor has been configured and no production verifier has been connected.

## 6. Next safe increments

1. Treat Stage 109B.3 source/tests as exact-head CI validated by run #2534. Do not interpret the green CI result as production host attestation.
2. Design an owner-controlled trust-anchor lifecycle contract covering key identity/version, activation and expiry windows, revocation, rotation/overlap, audit history and fail-closed behavior. Do not add a default or self-enrolling trust anchor.
3. Add authenticated challenge issuance/verification and durable one-time challenge consumption.
4. Only then consider TPM quote verification and event-log appraisal using maintained TPM tooling and protected reference values.
5. Keep runtime host claims unknown until collected and independently checked on an approved Linux/KVM host.

No infrastructure spending, account changes, KYC, public publishing, production deployment, guest execution or paid provider dispatch is requested or enabled by this stage.
