# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Mission:** Build a governed multi-provider AI ecosystem for research, opportunity discovery, strategy, products/services, software and non-software production, media/content, marketing/distribution, approved business operations, finance/budget control, revenue experiments and continuous improvement. Software engineering is one enabling capability, not the entire mission.

## Current source of truth

- Live `main`: `614b7ecaf3a63a17768d11a74437cbf4b18ada26`.
- Detailed checkpoint: `docs/PROJECT_STATE.md`, latest addendum 45.
- Parent Stage 109B branch: `feat/stage-109b-host-qualification-2026-12-05`.
- Stage 109B.2 parent branch: `feat/stage-109b2-attestation-envelope-contract-2026-12-05`, parser head `9a1ede6a39f2e3b687170ff94c4a14c9aa51386d`.
- Active implementation branch: `feat/stage-109b3-ed25519-result-signature-verifier-2026-12-05`, current source/test checkpoint `d54f78c43ee2630d4dc3568a80b6e3a216f9d9f1`, based on the Stage 109B.2 parser head. Fetch the live branch HEAD before dispatch because documentation commits follow that checkpoint.
- Authenticated host-attestation design: `docs/STAGE_109B2_AUTHENTICATED_HOST_ATTESTATION_2026-12-05.md`.

## Stage 109B — source/test CI passed

- Stage 109B code/test SHA: `0ac4f3245313b6e8f7c327e6a87d209392e91da7`.
- Exact-head CI: [workflow run #2529](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47440241499), completed success, 6/6 jobs and exact branch/SHA match.
- Test summaries: Ubuntu and macOS Intel on Python 3.11/3.12 each 1,582 passed / 1 skipped; Windows on Python 3.11/3.12 each 1,581 passed / 2 skipped. Aggregate: 9,490 passed / 8 skipped / 12 warnings across six jobs.
- This validates source/test code only. It does not qualify or provision a Linux/KVM host, verify a TPM quote, prove runtime enforcement or deploy a sandbox.
- Read-only host preflight CLI: `ai-ecosystem-sandbox-host-check [--json]`. Nine security controls intentionally remain unknown until separate authenticated host evidence exists.

## Stage 109B.2 — structural host-attestation parser (fresh exact-head CI required)

- Branch: `feat/stage-109b2-attestation-envelope-contract-2026-12-05`.
- Design: `docs/STAGE_109B2_AUTHENTICATED_HOST_ATTESTATION_2026-12-05.md`.
- Module: `src/ai_company/host_attestation_contract.py`.
- Tests: `tests/test_host_attestation_contract.py`, currently 30 test functions / 33 parameter-expanded cases.
- Three strict v1 schemas: verifier challenge, host evidence envelope and verifier appraisal result.
- Structural controls: bounded UTF-8 JSON, duplicate-key rejection, bounded depth/node/string sizes, non-finite number rejection, exact required fields, canonical UUID/base64url/SHA-256 fields, manifest digest, required claim/evidence links, artifact size limits and challenge/result cross-binding.
- The result issuance must fall inside the challenge window, and the appraisal result expiry cannot exceed the challenge expiry. Equality at the challenge expiry boundary is accepted.
- Result parser checks Ed25519 signature encoding and length only. It does not verify that signature, authenticate the verifier, check TPM/AK/EK/PCR/event logs, inspect evidence bytes or authorize a host. The parsed result's `cryptographically_verified` property always returns `false`.
- Source and test files have no lines over 100 characters. No new dependency or CLI command was added.
- The timestamp regex correction is in commits `a5509549f19adf031d61c0470136f015a908fd31` and `8cd33aed34353e37f20a613077b5f6ff8a994b10` (fix plus fractional/invalid-calendar/offset regression tests).
- A second review found and fixed the result-lifetime gap: source commit `a0154007223006a240a18c351856a8e04b825cdc`, two boundary tests `6bccea5da3d03def0ef0b116c1f81fe02086d1a1`.
- Follow-up CI [run #2531](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47444128654) completed successfully 6/6 on older SHA `1437311fcf8c4db742074e01479c8ab1ee5cc7d0`: Ubuntu/macOS Intel Python 3.11/3.12 each 1,613 passed / 1 skipped / 2 warnings; Windows Python 3.11/3.12 each 1,612 passed / 2 skipped / 2 warnings. Aggregate 9,676 passed / 8 skipped / 12 warnings. It does not validate the newer expiry-boundary fix.
- **Exact-head Stage 109B.2 CI is now green:** run [#2532](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47445547827) succeeded on SHA `9a1ede6a39f2e3b687170ff94c4a14c9aa51386d`, with all six matrix jobs successful.
- Per-job totals: Ubuntu and macOS Intel Python 3.11/3.12 each 1,615 passed / 1 skipped / 2 warnings; Windows Python 3.11/3.12 each 1,614 passed / 2 skipped / 2 warnings. Aggregate 9,688 passed / 8 skipped / 12 warnings. Warnings were the repeated Starlette/AnyIO deprecation and creative-motion `webp_anim` feature warning.
- This validates the Stage 109B.2 parser and expiry-boundary change only. It does not validate the newer Stage 109B.3 signature verifier.


## Stage 109B.3 — pinned Ed25519 result-signature verification

- Branch: `feat/stage-109b3-ed25519-result-signature-verifier-2026-12-05`.
- Design note: `docs/STAGE_109B3_ED25519_RESULT_SIGNATURE_VERIFICATION_2026-12-05.md`.
- Module: `src/ai_company/host_attestation_signature_verifier.py`.
- Tests: `tests/test_host_attestation_signature_verifier.py`, 13 test functions / 16 parameter-expanded cases.
- Reuses the existing `cryptography>=44,<52` dependency; no additional package or CLI was added.
- Verifies one parsed result signature with an explicitly supplied verifier ID, key ID and raw Ed25519 public key. It does not select trust anchors from the result envelope.
- Requires the signed payload bytes to exactly equal the canonical JSON serialization, rejects duplicate object keys and reparses the full envelope to require exact parsed-object equality before signature verification. This prevents noncanonical or ambiguous signed bytes and detached in-memory fields.
- This proves only that the configured Ed25519 key signed the exact result payload. It does not authenticate the challenge, verify TPM evidence, assess runtime claims, check current-time expiry/revocation, or authorize host/guest admission.
- Run [#2533](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47446643638) was dispatched on earlier SHA `768f4afdd3c2296a46fda5e0b34c95e0bedaf448`. Run #2533 completed successfully with all six jobs green on immutable SHA `768f4afdd3c2296a46fda5e0b34c95e0bedaf448`. Ubuntu and macOS Intel Python 3.11/3.12 each reported 1,629 passed / 1 skipped; Windows Python 3.11/3.12 each reported 1,628 passed / 2 skipped. Aggregate: 9,772 passed / 8 skipped / 12 warnings. The warnings were the known Starlette/AnyIO `BlockingPortal` deprecation and `webp_anim` feature warning. This run does not cover the two later canonical-payload commits.
- Commits `caa5a94ef3c852199bdc93c69a5a9a903be6e75e` and `d54f78c43ee2630d4dc3568a80b6e3a216f9d9f1` add exact canonical-payload enforcement and two regression tests after run #2533's SHA. They are not covered by that run. Current source/test checkpoint before documentation updates: `d54f78c43ee2630d4dc3568a80b6e3a216f9d9f1`.

## Next actions — in order

1. Stage 109B.2 is validated on exact SHA `9a1ede6a39f2e3b687170ff94c4a14c9aa51386d` by run #2532 (6/6 jobs successful; 9,688 passed / 8 skipped / 12 warnings). Preserve that evidence for Stage 109B.2 only.
2. Run #2533 is now complete: 6/6 jobs passed on the earlier Stage 109B.3 SHA `768f4afdd3c2296a46fda5e0b34c95e0bedaf448`, with 9,772 passed / 8 skipped / 12 warnings. This validates the initial signature verifier, not the later canonical-payload hardening.
3. Fetch the live Stage 109B.3 branch SHA after the latest documentation commit, dispatch `ci.yml` from the owner's authenticated GitHub CLI on that exact branch, and verify the new run's immutable `head_sha` matches.
4. Inspect all six jobs and pytest summaries for canonical-payload hardening. Only after exact-head CI succeeds should Stage 109B.3 be marked validated.
5. Continue with owner-controlled trust-anchor configuration and authenticated challenge lifecycle only after their separate design/review. Do not implement TPM binary parsing or admission/guest execution in this increment.

Do not open a PR while Cloudflare Pages Preview suppression is unconfirmed.

## Stage 109B.2 implementation boundaries

- No TPM binary parsing, crypto implementation, certificate validation, AK/EK enrollment or verifier-side key custody is implemented.
- Do not hand-roll TPM cryptography. A later stage must use a maintained verifier implementation and protected enrollment/reference-value policy.
- Do not treat signatures as proof the underlying host claims are true. Runtime firewall, cgroup, mount, resource and watchdog claims require independent, fresh evidence/probes.
- Do not store private keys, host credentials, secrets or customer data in the public repository, CI artifacts, logs or chat.
- No dedicated Linux/KVM host is approved or identified; no TPM identity, Firecracker/Jailer, broker, guest or sandbox exists.

## Operational, integration and approval boundaries

- Keep demo mode, paid provider dispatch and generated-code execution disabled.
- Live main remains `614b7ecaf3a63a17768d11a74437cbf4b18ada26`; Stage 109A/109B/109B.2 remain unmerged.
- Cloudflare Pages Preview suppression is not confirmed saved. Do not open a PR that may cause unapproved public Preview or merge to production.
- Main retains a known FastAPI/Starlette dependency regression; isolated repair `0ce1ab510e46fd99cb9ab76c2a84e13cc3f08179` passed its own CI but is not merged.
- No hosted AI worker/API, live provider use, production product launch, buyer contact, sale, payout or revenue is verified. Railway remains staged/unapplied.
- Explicit owner approval is required for spending, paid provider calls, account/KYC/legal commitments, purchases, buyer contact, publication, production deployment and money movement.

## Resume procedure

1. Read this file, `AGENTS.md`, `docs/PROJECT_STATE.md`, `docs/CONTINUITY_PROTOCOL.md` and the active stage document.
2. Re-fetch main, exact branch/PR heads, checks and deployment state.
3. Continue the first incomplete dependency in small, reviewable increments and update `docs/PROJECT_STATE.md`.
4. Never equate a branch, green CI, signature shape, Pages preview or local queue receipt with a production-operational AI ecosystem.

**Never treat chat history or an old workflow run as proof of current repository state.**
