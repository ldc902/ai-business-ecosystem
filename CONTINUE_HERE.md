# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified live main at recovery start:** `614b7ecaf3a63a17768d11a74437cbf4b18ada26`

## Mission and controlling instructions

Build the real, governed, multi-provider AI ecosystem described in:
- `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`
- `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`
- `docs/PROJECT_CHARTER.md`

The AIs own routine research, architecture, planning, implementation, tests, internal review, recovery, documentation and repository work. Do not transfer routine engineering decisions to the owner. Stop only at genuine owner-identity, consent, legal, financial, paid-use, external-publication or production-deployment gates. Never claim consciousness, background execution, live provider use, production operation, customer activity or revenue without direct evidence.

## Current integration checkpoint

- Live default branch at this recovery start: `main` / `614b7ecaf3a63a17768d11a74437cbf4b18ada26`.
- Stage 109B.4A/B were developed and validated on the historical branch `feat/stage-109b4b-pinned-trust-bundle-signature-verifier-2026-12-05`.
- The original Stage 109B.4B branch is 330 commits ahead and 1 behind current main. The only missing main-side commit deletes the obsolete `docs/OWNER_PROMPT_COMMERCIAL_EXECUTION_2026-11-30.txt`; review confirmed that it does not affect the trust-bundle implementation.
- Do not merge, rebase or cherry-pick the 330-commit branch wholesale.
- A clean selective-recovery branch was created from current main: `feat/stage-109b4b-selective-mainline-recovery-2026-12-05`.
- This branch ports only the standalone trust-bundle parser, signature verifier, their focused tests, two design notes and the direct `cryptography>=44,<52` runtime dependency. Existing main dependency constraints are otherwise preserved.
- The original B4B branch's exact-head CI run [#2538](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47452489358) passed 6/6 on `7f1c7479ac50bb569319cf333d289564497152fc` (10,174 passed / 8 skipped / 12 warnings aggregate). This is historical validation of the source/test blobs being selectively ported; the clean recovery branch requires its own exact-head CI.

## Security boundary

The parser remains structural and always reports `cryptographically_authenticated=false`. The verifier proves only that one explicitly caller-supplied Ed25519 key signed the exact canonical bundle and the declared IDs match the caller's expected IDs.

No authenticated owner root, root enrollment, key rotation/revocation authority, external monotonic anti-rollback store, trusted-time source, TPM appraisal, approved Linux/KVM host, guest admission or generated-code execution is configured. Do not implement trust resolution or host admission until their independent authorities and prerequisites exist. Do not reuse provider-keyring entries or the mutable SQLite approval ledger as a root of trust.

## External side-effect gate

Cloudflare Pages PR-preview suppression has not been verified. Do not open a PR, merge, publish, deploy, spend money, dispatch a paid provider request, contact a buyer, perform KYC or move money until the required action-specific gate is satisfied. A GitHub feature branch and CI run are not a public release.

## Operational truth

No continuously running worker, hosted production API, approved sandbox host, live provider request, public product listing, buyer sale, payout or revenue is verified. Re-check Railway and other deployment state before any future deployment plan. Keep demo mode, paid dispatch and generated-code execution disabled.

## One next action

Re-fetch the exact head of `feat/stage-109b4b-selective-mainline-recovery-2026-12-05`, inspect the newly triggered full six-job CI run and its pytest/compile summaries. After that, complete internal review and update `docs/PROJECT_STATE.md`. Do not open a PR until the Cloudflare preview side effect is independently resolved.

## Required resume sequence

1. Read this file, `AGENTS.md`, `docs/PROJECT_STATE.md`, `docs/CONTINUITY_PROTOCOL.md`, and the active stage design note.
2. Re-verify live main, this branch, all relevant PR heads, workflows and deployment integrations.
3. Continue the first incomplete dependency in small, testable increments. Keep exactly one active next action.
4. Record commits, exact-head CI evidence, decisions, costs and blockers in GitHub before stopping.

**Never treat chat history or historical workflow runs as proof of current repository state.**
