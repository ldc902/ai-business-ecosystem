# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Owner directive:** `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md` and `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md` control.

## Mission and rules

Build a real governed multi-provider ecosystem for research, strategy, product/service creation, software and media production, marketing/distribution, approved business operations and finance. The agents own routine research, planning, implementation, testing, internal review, recovery and GitHub record-keeping. Do not transfer routine engineering decisions to the owner. Never claim consciousness, background work, live provider use, production operation, sales or revenue without direct evidence.

Do not expose secrets or customer data. Keep paid provider calls, external publication, account/KYC/legal actions, purchases, buyer contact, money movement and production deployment behind their required action-specific approval. Generated code stays non-executable by default.

## Current Git baseline

- Live `main`: `614b7ecaf3a63a17768d11a74437cbf4b18ada26`.
- Active selective recovery branch: `feat/stage-109b4b-selective-mainline-recovery-2026-12-05`.
- Last fully validated code/test commit before the latest test-only hardening: `24d8436e81262af89d8139477bfaefcad69ebe1c`; CI run [47504207379](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47504207379), 6/6 successful, 8,928 passed / 6 skipped / 18 warnings.
- Latest source/test commit: `5edf8f9793343e24b4012256985a88f75acda726`; it adds four negative lifecycle-state test cases only. Later commits on this branch update checkpoint documentation only and do not change the source/test files under validation.
- Exact-head CI for that source/test commit: run [47504717295](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47504717295); five of six jobs have completed successfully, with 1,492 passed / 1 skipped / 3 warnings each; all six compileall steps passed. Windows Python 3.11 pytest remains in progress; do not claim a six-job pass yet.
- Live `main`: `614b7ecaf3a63a17768d11a74437cbf4b18ada26`; the recovery work remains isolated and has not been merged.
- Detailed chronology and exact evidence: `docs/PROJECT_STATE.md`, addenda 1–58.
- Only the parser, verifier, their focused tests, two stage documents and direct `cryptography>=44,<52` dependency were selectively recovered. No wholesale history merge/rebase.

## Security truth

The trust-bundle parser is structural and always reports `cryptographically_authenticated=false`. The signature verifier proves only that one explicit caller-supplied Ed25519 key verifies the exact canonical bundle and expected authority IDs.

There is no authenticated owner root, enrollment/revocation authority, protected installation root, independent monotonic anti-rollback store, trusted-time source, TPM appraisal, approved Linux/KVM host, guest admission or generated-code execution. Do not implement production trust resolution or host admission by substituting provider credentials or mutable SQLite approval rows.

## Cloudflare Pages publication gate

- Historical Pages checks identified project `seller-screening-research`; verify that it remains the connected project.
- Official docs: [Branch deployment controls](https://developers.cloudflare.com/pages/configuration/branch-build-controls/) and [Preview deployments](https://developers.cloudflare.com/pages/configuration/preview-deployments/).
- In Cloudflare Dashboard: **Workers & Pages → verified project → Settings → Builds & deployments → Branch control → Preview branch: None → Save**.
- Separately inspect the Production branch. If it is `main`, keep **Enable automatic production branch deployments** off until a production release is specifically approved.
- Re-open settings to verify saved values. Cloudflare preview and production controls are independent; a PR can otherwise create a public preview.
- No Cloudflare account-control integration or authorized API access is available here. Never paste API tokens into chat.

## One next action

Fetch the final result for workflow [47504717295](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47504717295), which is testing source/test commit 5edf8f9. After recording the exact six-job result, the next external gate is for the Cloudflare account owner to set **Preview branch** to **None**, inspect the production branch and confirm saved settings. Until then, keep this branch without a PR.

## Resume procedure

1. Read this file, `AGENTS.md`, `docs/PROJECT_STATE.md`, `docs/CONTINUITY_PROTOCOL.md`, and the active stage note.
2. Re-fetch current main, branch heads, PRs, exact-head checks and deployment state.
3. Continue the first incomplete dependency in small increments; keep exactly one active next action.
4. Update `docs/PROJECT_STATE.md` after every meaningful change.

**Never treat chat history or an old workflow run as proof of current repository state.**
