# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Mission:** Build a governed multi-provider AI ecosystem for research, opportunity discovery, strategy, products/services, software and non-software production, media/content, marketing/distribution, approved business operations, finance/budget control, revenue experiments and continuous improvement. Software engineering is one enabling capability, not the entire mission.

## Current source of truth

- Live `main`: `614b7ecaf3a63a17768d11a74437cbf4b18ada26`.
- Detailed checkpoint: `docs/PROJECT_STATE.md`, latest addendum 48.
- Parent Stage 109B branch: `feat/stage-109b-host-qualification-2026-12-05`.
- Stage 109B.2 parent branch: `feat/stage-109b2-attestation-envelope-contract-2026-12-05`, parser head `9a1ede6a39f2e3b687170ff94c4a14c9aa51386d`.
- Stage 109B.3 validated branch: `feat/stage-109b3-ed25519-result-signature-verifier-2026-12-05`, source/test SHA `de5bc98d57e5e3443acf18471beb8677b64e34be`, exact-head CI run #2534 green.
- Active implementation branch: `feat/stage-109b4b-pinned-trust-bundle-signature-verifier-2026-12-05`, created from exact Stage 109B.4A validated SHA `ee5368e386e1d17d735bdc36bdc0f803d5085853`. Fetch its live HEAD before CI dispatch.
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
- Initial run [#2533](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47446643638) passed on older SHA `768f4afdd3c2296a46fda5e0b34c95e0bedaf448` with 9,772 passed / 8 skipped / 12 warnings; it did not cover canonical-payload hardening.
- Exact-head run [#2534](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47448071340) completed successfully on immutable SHA `de5bc98d57e5e3443acf18471beb8677b64e34be`, all six jobs green. Ubuntu/macOS Intel Python 3.11/3.12 each reported 1,631 passed / 1 skipped / 2 warnings; Windows Python 3.11/3.12 each reported 1,630 passed / 2 skipped / 2 warnings. Aggregate: **9,784 passed / 8 skipped / 12 warnings**.
- The 12 warnings were two per job: Starlette/AnyIO `BlockingPortal` deprecation and the creative-motion `webp_anim` feature warning. The canonical JSON byte enforcement and tests for noncanonical payload bytes and duplicate keys are included in this exact-head validation.


## Stage 109B.4 — verifier trust-anchor lifecycle design

- Design: `docs/STAGE_109B4_VERIFIER_TRUST_ANCHOR_LIFECYCLE_DESIGN_2026-12-05.md`.
- This is a design-only slice. It defines authenticated trust bundles, immutable verifier/key IDs, key lifecycle states, owner-approved enrollment, bounded rotation, immediate revocation, trusted time, anti-rollback, audit and fail-closed resolution.
- Repository review found that `credential_store.py` is only a provider-secret OS-keyring wrapper; `approvals.py` records approval assertions but does not authenticate the human; governance events are stored in mutable SQLite; and no independent remote monotonic authority or hardware counter is configured.
- Next safe implementation is a typed, bounded trust-bundle schema/parser and pure lifecycle transition validation only. No key loading, signing, owner approval, persistence, network calls or host execution.
- Do not reuse provider API keyring or SQLite approval records as a cryptographic trust authority. Protected bundle authentication and anti-rollback remain blocked on separately approved owner authority and external monotonic persistence.


## Stage 109B.4A — bounded trust-bundle parser (validated)

- Design: `docs/STAGE_109B4_VERIFIER_TRUST_ANCHOR_LIFECYCLE_DESIGN_2026-12-05.md`.
- Module: `src/ai_company/verifier_trust_bundle.py`; tests: `tests/test_verifier_trust_bundle.py` (20 functions / 50 parameter-expanded cases).
- Corrected source blob: `fd15ab6a3151f478397a9cf9d912cfe4d6dc68ee`; bounded pytest-ID test blob: `9771d73034e8063c32cb960b132cdadfa1630297`.
- Exact-head workflow [#2537](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47451240892) completed successfully on SHA `ee5368e386e1d17d735bdc36bdc0f803d5085853`, all six jobs successful.
- Ubuntu and macOS Intel Python 3.11/3.12 each: 1,681 passed / 1 skipped / 2 warnings. Windows Python 3.11/3.12 each: 1,680 passed / 2 skipped / 2 warnings. Aggregate: **10,084 passed / 8 skipped / 12 warnings**.
- Windows pytest ID failure from #2536 was fixed without removing the 65,537-byte oversized-input case. Warnings were Starlette/AnyIO `BlockingPortal` deprecation and Pillow `webp_anim` feature warning.
- This validates structural parsing and pure lifecycle transitions only. `cryptographically_authenticated` stays false; no trust root or key is authenticated/enrolled.

## Stage 109B.4B — pinned trust-bundle signature verifier (validated; not integrated)

- Design: `docs/STAGE_109B4B_PINNED_TRUST_BUNDLE_SIGNATURE_VERIFICATION_2026-12-05.md`.
- Branch: `feat/stage-109b4b-pinned-trust-bundle-signature-verifier-2026-12-05`.
- Exact branch HEAD and CI-tested SHA: `7f1c7479ac50bb569319cf333d289564497152fc`.
- Module: `src/ai_company/trust_bundle_signature_verifier.py`, blob `d34db04d774407545b47f46ae5bf637919c467b0`.
- Tests: `tests/test_trust_bundle_signature_verifier.py`, blob `ed6f68a7b64b7a08204c6c03bc58efc918291794` (9 functions / 15 parameter-expanded cases).
- Exact-head workflow [#2538](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47452489358) completed with conclusion `success`; all six jobs succeeded on the exact SHA above.
- Pytest totals: Ubuntu/macOS Intel Python 3.11/3.12 each 1,696 passed / 1 skipped; Windows Python 3.11/3.12 each 1,695 passed / 2 skipped. Aggregate: **10,174 passed / 8 skipped / 12 warnings**, no failed tests. Every job also passed `python -m compileall -q src tests`.
- Warnings: Starlette/AnyIO `BlockingPortal` deprecation and Pillow `webp_anim` feature warning (two per job).
- Verifier requires one caller-supplied raw Ed25519 key and explicit expected authority ID/key ID. It verifies the exact canonical NUL-domain-separated bundle payload and reparses the complete document to reject detached fields.
- Tests use ephemeral signing keys generated in-process. No private key is stored in the repository.
- Signature verification does not prove the caller key is owner-authorized. No root provisioning, trust resolution, anti-rollback, trusted time, authenticated enrollment/revocation, TPM appraisal, host admission or execution permission exists.
- No PR is open for B4B. Cloudflare Pages Preview suppression remains unconfirmed; do not open a PR until that public-preview gate is resolved.

## Current integration divergence and next action

- Live `main`: `614b7ecaf3a63a17768d11a74437cbf4b18ada26`.
- B4B branch: `7f1c7479ac50bb569319cf333d289564497152fc`.
- GitHub compare reports `diverged`, 328 commits ahead / 1 behind, merge base `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`. Do not merge the entire branch or blindly rebase it; inspect the single missing main commit and recover only the intended changes in focused branches.
- One active next action: inspect the exact main-side commit missing from B4B and determine whether it affects B4B dependencies before any integration change.
- Keep demo mode, paid provider dispatch, and generated-code execution disabled. Do not provision trust roots or anti-rollback state without separately authenticated owner authority and external monotonic storage.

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
