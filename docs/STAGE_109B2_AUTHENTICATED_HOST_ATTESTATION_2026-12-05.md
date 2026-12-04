# Stage 109B.2 — Authenticated host-attestation contract

**Date:** 5 December 2026  
**Repository:** ldc902/ai-business-ecosystem  
**Parent implementation:** feat/stage-109b-host-qualification-2026-12-05  
**Validated parent SHA:** 0ac4f3245313b6e8f7c327e6a87d209392e91da7  
**CI evidence:** [workflow run #2529](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47440241499), exact branch/SHA match, 6/6 jobs successful.  
**Scope:** design the evidence and appraisal boundary; no attestation verifier, host agent, TPM command, launcher, or sandbox is enabled by this document.

## 1. Decision and threat model

Use a verifier-centred remote-attestation model aligned with the IETF RATS architecture (RFC 9334). Keep these roles separate:

- **Attester:** a dedicated host-side component that obtains measured boot/runtime evidence. An agent or guest process is never an accepted attester for host security.
- **Verifier:** an independently administered service that validates hardware identity, cryptographic signatures, freshness, measurements, reference values and runtime-control evidence.
- **Relying party:** the host admission/broker control plane. It accepts only a short-lived signed appraisal result from the configured verifier.
- **Policy owner:** controls verifier trust anchors, acceptable measurements, reference-value versions, claim rules and revocation. The host and submitted evidence cannot change this policy.

A signature proves possession of a signing key; by itself it does not prove the host is secure, the key is hardware-bound, or a signed claim is true. Evidence must be appraised against protected trust anchors and policy. The verifier and reference-value policy are therefore part of the trusted computing base.

Primary reference: [IETF RFC 9334 — Remote ATtestation procedureS (RATS) Architecture](https://www.rfc-editor.org/rfc/rfc9334.html).

## 2. Required request/response protocol

### 2.1 Challenge

The verifier issues a challenge bound to one enrolled host and one policy version:

- protocol/schema version and algorithm identifiers;
- unique challenge ID;
- cryptographically random nonce (at least 256 bits);
- enrolled host identity and expected hardware/attestation-key identity;
- policy digest and required PCR/measurement profile;
- issue/expiry bounds;
- verifier identity and authenticated transport context.

The nonce is unpredictable, is used once, and is included in the signed TPM quote's qualifying data together with a domain-separated digest of the host ID, challenge ID, policy digest and manifest digest. A timestamp from the host is not a replacement for verifier-controlled freshness.

RFC 9334 §10 describes nonce-based implicit timekeeping: the appraising entity supplies an unpredictable nonce and checks that the same value is returned in signed Evidence. The verifier must retain challenge state and reject expired, unknown, host-mismatched or previously consumed challenges.

### 2.2 Evidence envelope

The host returns a bounded, canonical envelope with:

1. protocol/schema version;
2. enrolled host ID and hardware identity references;
3. challenge ID, nonce and policy digest;
4. TPM Attestation Key (AK) public identity and endorsement/certificate chain;
5. TPM quote, quote signature, selected PCR set and TPM clock/reset/restart information;
6. firmware/boot event log and the exact log digest;
7. measured software inventory and digest-bound runtime observations;
8. per-control evidence references for all mandatory host requirements;
9. collector identity/version and evidence-generation metadata.

The serialized envelope has strict maximum byte, nesting, string, array and item-count limits. Reject unknown critical fields, duplicate JSON keys, non-canonical encodings, duplicate claim IDs, digest mismatch and ambiguous algorithm identifiers. No private keys, API tokens, passwords, customer data, or raw environment dumps belong in the envelope or public repository.

### 2.3 Verification and appraisal

The verifier performs, in order:

1. Verify the request is addressed to an enrolled host and the challenge is live, unused and bound to the same host and policy digest.
2. Validate the AK/EK certificate or enrollment chain to a protected trust anchor; check revocation, key usage and key identity. Do not trust a certificate supplied by the host merely because it is present.
3. Verify the TPM quote signature, nonce-bound qualifying data, PCR selection, TPM clock/reset state and host identity.
4. Replay the event log and compare calculated PCR values with the signed quote; appraise measurements against a versioned, protected reference-value set.
5. Appraise each runtime-control claim with an evidence-specific policy. A boot-time quote alone does not prove that a firewall rule, cgroup limit, mount flag or watchdog remains effective now.
6. Run independent network/storage/resource/lifecycle probes where the claim requires observed behaviour, rather than accepting a self-reported boolean.
7. Produce a signed, short-lived Attestation Result that is bound to the challenge, host, exact manifest digest, policy digest and per-claim decisions.

The verifier must fail closed on missing evidence, unsupported algorithms, unknown measurements, unavailable revocation/reference data, expired or replayed challenges, inconsistent TPM/event-log data, or any mandatory claim assessed as `unknown` or `fail`.

## 3. Distinguish measured boot from live runtime controls

A TPM quote and measured-boot event log can support appraisal of platform measurements. They do not automatically prove the current state of dynamic runtime controls.

The Linux kernel TPM event-log documentation notes that PCR contents are difficult to interpret and that a measurement log provides context; the log itself is not trusted independently. The verifier must replay the log and bind its result to the signed PCR quote. See [Linux kernel TPM event log documentation](https://docs.kernel.org/security/tpm/tpm_event_log.html).

The following require separate, claim-specific evidence and independent appraisal:

| Claim | Minimum evidence class | What a boot quote alone cannot establish |
|---|---|---|
| Firecracker/Jailer pair | Measured binary digests, release pairing, trusted file ownership/path and runtime binary identity | That the expected binary is the one currently launched |
| Per-VM identity/scope | Broker-issued UID/GID and cgroup identity; process/VM binding | That an identity was actually applied to this guest |
| Default seccomp | Runtime policy identity and effective filter state, with launch configuration binding | That filters are active and not weakened |
| Kernel/microcode baseline | Measured boot plus vendor/platform reference values and patch inventory | That a declared patch level corresponds to accepted measurements |
| Deny-by-default egress | Host firewall/nftables state plus independent external negative reachability probes | That a ruleset is effective or has no bypass |
| Immutable guest image | Exact kernel/rootfs digests and immutable storage/launch binding | That the running guest booted those exact bytes |
| Input/output separation | Mount/device configuration and read-only/write-boundary probes | That guest writes cannot affect source or host state |
| Resource limits | Per-VM cgroup/resource attachment and adversarial limit tests | That visible controllers are delegated and limits are enforced |
| Watchdog/monitoring | Independent watchdog identity, heartbeat, timeout/kill and recovery evidence | That the kill path works when the guest or broker is unhealthy |

Runtime evidence should be collected by an independently protected host agent/broker and corroborated by external probes where practical. Any claim that relies only on a self-reported host process remains untrusted.

## 4. Verifier result and admission policy

The signed Attestation Result must contain at least:

- verifier identity and verifier signing-key identifier;
- result schema/version and exact appraisal-policy digest/version;
- host ID, challenge ID, nonce digest and manifest SHA-256;
- TPM AK identity and quote/event-log digests;
- per-claim status (`pass`, `fail`, or `unknown`), evidence digest and appraisal rule/reference version;
- overall decision (`approved`, `rejected`, or `indeterminate`);
- verifier-generated issue and expiry times plus challenge freshness result;
- explicit reason codes for rejected/unknown claims;
- signature and certificate/key reference verifiable against a relying-party-configured trust anchor.

Admission is permitted only when every mandatory claim is `pass`, the overall decision is `approved`, the verifier identity/key is trusted and not revoked, the result matches the exact host and current policy digest, and the result is still within its configured validity window. The broker must bind that admission to one task/run lease and re-check revocation/expiry before launch.

The nonce/challenge store and lease state must be durable and atomic. Mark a challenge consumed at most once; never allow a result to be replayed for a different host, task, source SHA, image digest, policy version or launch profile. Host-supplied time must not extend a challenge or result lifetime. Time windows are policy parameters, not hard-coded universal security claims.

## 5. Trust-anchor and key custody requirements

- The verifier and relying party obtain trust anchors from a protected owner-controlled configuration channel, not from the host, task artifact, repository branch or evidence payload.
- TPM AK/EK identity must be bound to the enrolled physical/virtual host through a documented endorsement/enrollment chain. A copied software signing key is not an acceptable substitute for a hardware-backed attestation identity.
- Verifier signing keys are isolated from the host and execution guest; verifier results are signed only after successful appraisal.
- Key rotation, revocation, recovery, verifier-policy rollback protection and reference-value updates are explicit procedures with auditable versions.
- No private key, endorsement secret or long-lived credential is committed to Git, CI artifacts, logs or chat.
- Host replacement, motherboard/TPM replacement, Secure Boot changes, firmware upgrades and policy changes require re-enrollment or re-appraisal; identity continuity is never inferred from hostname alone.

## 6. Failure semantics

All failures are non-authorizing:

- missing/unavailable evidence -> `unknown`;
- cryptographic, identity, replay or measurement mismatch -> `fail`;
- verifier/API/reference data unavailable -> `indeterminate` and no launch;
- expired result or revoked key/reference value -> reject and require a fresh challenge;
- malformed/oversized evidence -> reject before expensive parsing;
- verifier crash or persistence failure -> no admission lease;
- audit/nonce-store failure -> fail closed.

There is no emergency "accept unsigned", "accept stale", "ignore unknown", or agent override mode. Recovery means collecting new evidence under the same protected policy, not downgrading the policy.

## 7. Implementation sequence

1. **Schema and parser:** versioned challenge, bounded envelope and signed-result schemas; canonicalization and duplicate-key rejection; no host access or code execution.
2. **Verifier adapter:** verify a real TPM quote, AK chain, nonce binding, event-log replay and signed reference values using a maintained TPM/attestation implementation. Do not invent cryptography or hand-roll TPM binary parsing.
3. **Runtime evidence adapters:** separate measured/runtime claim collectors and independent network/storage/resource probes; each adapter has explicit provenance and freshness.
4. **Durable replay/lease store:** atomic challenge consumption, per-host enrollment/revocation, policy digest binding and one-task admission lease.
5. **Adversarial verification:** mutated quotes/logs, replay, wrong host, wrong nonce, duplicate keys, stale policy, revoked AK, unknown PCRs, collector compromise assumptions, firewall bypass and cgroup non-enforcement.
6. **Only after a dedicated Linux/KVM host exists:** run the full verifier against that host's actual hardware and configuration. Do not provision paid hardware or create host identity credentials without the owner's separate approval.

## 8. Existing repository components and non-duplication

- `github_artifact_attestations.py` verifies signed GitHub/SLSA build artifacts and a Sigstore/Rekor proof. It does not appraise a TPM quote, host measurements, runtime network policy or a host's live security state.
- `github_actions_provenance.py` verifies public GitHub Actions metadata against a narrow CI policy. It does not establish the trustworthiness of a runtime host.
- `artifact_evidence.py`, `source_evidence.py` and `claim_ledger.py` provide bounded artifact/source evidence and claim tracking. They can store references or appraisal records later, but their current semantics do not equal hardware-backed host attestation.

Reuse those modules for artifact hashes, source snapshots, audit references and durable claim history where appropriate. Do not conflate source provenance, build provenance, a signed document, a TPM quote, runtime probes and a verifier's final appraisal.

## 9. Structural parser implementation slice

The first code slice for this contract is now present on dependent branch
`feat/stage-109b2-attestation-envelope-contract-2026-12-05`:

- `src/ai_company/host_attestation_contract.py` defines strict parsers for challenge, evidence-envelope and verifier-result v1 documents.
- `tests/test_host_attestation_contract.py` currently defines 30 test functions, including parametrization for 33 parameter-expanded cases.
- The JSON parser rejects duplicate keys, oversized input, excessive nesting/node counts, overlong strings, invalid UTF-8 and non-finite values. Objects reject missing/unknown fields.
- Challenge parsing validates the 32-byte canonical base64url nonce, exact mandatory-claim set/order, stable IDs, policy digest and UTC issue/expiry ordering.
- Evidence parsing binds host/challenge/nonce/policy, verifies the canonical manifest digest, enforces the TPM quote/event-log/AK-chain artifact references, validates every claim's mandatory evidence kinds, rejects orphaned/duplicate artifacts and applies per-artifact/aggregate size limits.
- Result parsing validates the fixed Ed25519 signature encoding/length, verifier/key identifiers, all nine claim appraisals, evidence digests and consistent overall decision. The canonical signed payload is exposed for a future dedicated verifier.
- Cross-document binding requires matching host, challenge, nonce digest, policy, manifest, configured verifier identity, exact per-claim artifact digests, result issuance within the challenge window, and result expiry no later than the challenge deadline.

**Important trust boundary:** this slice validates structure and cross-document consistency only. It does not verify the challenge issuer, Ed25519 signature, certificate chain, TPM quote, AK/EK identity, event-log replay, measurement reference values, runtime probes, clock freshness against current time, or revocation. The parsed result's `cryptographically_verified` property always returns `false`. A parsed `approved` result is not authorization and cannot enable a guest.

The v1 manifest digest uses sorted-key compact JSON with ASCII escaping and non-finite numbers forbidden. This is a serialization contract, not a cryptographic trust claim. A future signer/verifier must use exactly this serialization and independently verify every signature and evidence artifact.

The source and tests are statically checked for the repository's 100-character line limit. Initial CI run [#2530](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47443356215) was dispatched on the older SHA `a8ec3239e817311dcacbbb68c5e21c92a494764f`; the two completed Ubuntu jobs exposed the over-escaped UTC timestamp regex (23 failing tests per Ubuntu job). That regex was corrected in `a5509549f19adf031d61c0470136f015a908fd31`, and three timestamp regression cases were added in `8cd33aed34353e37f20a613077b5f6ff8a994b10`. Follow-up CI run [#2531](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47444128654) completed successfully (6/6 jobs) on SHA `1437311fcf8c4db742074e01479c8ab1ee5cc7d0`, which predates the current branch head. Ubuntu and macOS Intel on Python 3.11/3.12 each reported 1,613 passed, 1 skipped and 2 warnings; Windows on Python 3.11/3.12 each reported 1,612 passed, 2 skipped and 2 warnings. Aggregate: 9,676 passed, 8 skipped and 12 warnings. A separate review then found that an appraisal result's expiry could exceed the challenge expiry even when its issuance was inside the challenge window. The check was added in commit `a0154007223006a240a18c351856a8e04b825cdc` and two boundary tests in `6bccea5da3d03def0ef0b116c1f81fe02086d1a1`. Therefore, run #2531 validates the timestamp correction and earlier parser code only; it does not validate the new expiry-boundary fix. Dispatch CI on the latest branch head and do not report the current parser tests as passed until that exact-head run completes successfully.

### Exact-head CI follow-up — run #2532

The required follow-up [run #2532](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47445547827)
completed successfully on the exact Stage 109B.2 branch SHA
`9a1ede6a39f2e3b687170ff94c4a14c9aa51386d`, including the challenge-bounded result-expiry check
and its regression tests.

All six Ubuntu/macOS Intel/Windows × Python 3.11/3.12 jobs succeeded. Ubuntu and macOS Intel
each reported 1,615 passed / 1 skipped / 2 warnings; Windows each reported 1,614 passed /
2 skipped / 2 warnings. Aggregate: 9,688 passed / 8 skipped / 12 warnings. The warnings were
the repeated Starlette/AnyIO `BlockingPortal` deprecation and creative-motion `webp_anim`
feature warning. No job or test failed.

This exact-head result supersedes the pending-CI statement above and validates Stage 109B.2
source/tests on this branch SHA. It remains CI evidence only, not a host-qualification,
TPM-attestation or runtime-isolation result. The dependent Stage 109B.3 branch requires its
own exact-head workflow run.

## 10. Current status and explicit blockers

- Stage 109B read-only preflight code and eight focused unit tests were validated in full CI run [#2529](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47440241499) on exact SHA `0ac4f3245313b6e8f7c327e6a87d209392e91da7`.
- Run #2529: all six Ubuntu/macOS Intel/Windows × Python 3.11/3.12 jobs succeeded. Test totals: Ubuntu 3.11/3.12 and macOS 3.11/3.12 each 1,582 passed / 1 skipped; Windows 3.11/3.12 each 1,581 passed / 2 skipped. Each job had two warnings (Starlette/AnyIO deprecation and the WebP feature warning in the creative-motion test).
- This is source/test CI evidence only. It is not a host-qualification result, TPM-attestation result, sandbox deployment or proof of runtime isolation.
- No dedicated Linux/KVM host is identified or approved; no TPM identity was enrolled; no attestation verifier, host agent, Firecracker/Jailer, guest or constrained launcher has been installed or run.
- Paid infrastructure, production deployment, generated-code execution and provider dispatch remain disabled. Cloudflare Pages preview suppression remains unconfirmed; this branch remains without a PR.

## 11. References

- [IETF RFC 9334 — RATS Architecture](https://www.rfc-editor.org/rfc/rfc9334.html)
- [Linux kernel TPM event log documentation](https://docs.kernel.org/security/tpm/tpm_event_log.html)
- [Firecracker production host setup](https://github.com/firecracker-microvm/firecracker/blob/main/docs/prod-host-setup.md)
- [Firecracker Jailer](https://github.com/firecracker-microvm/firecracker/blob/main/docs/jailer.md)
- [Firecracker seccomp](https://github.com/firecracker-microvm/firecracker/blob/main/docs/seccomp.md)
