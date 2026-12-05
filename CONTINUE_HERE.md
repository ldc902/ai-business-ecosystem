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
- Recovery head: `76432347072c124e9aedeac52814a654a59cf849` (one commit ahead, zero behind main).
- Exact-head CI: [run 47502499973](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47502499973), 6/6 jobs successful, 8,844 passed / 6 skipped / 18 warnings aggregate; compileall passed in every job.
- Detailed history and exact evidence: `docs/PROJECT_STATE.md`, addenda 1–56.
- The original B4B branch was 330 commits ahead / 1 behind main; only its missing main commit deletes an obsolete commercial prompt. No wholesale merge/rebase was performed.
- Only the parser, verifier, their focused tests, two stage documents and the direct `cryptography>=44,<52` dependency were selectively recovered. Main's FastAPI pin and unrelated code were preserved.

## Security truth

The trust-bundle parser is structural and always reports `cryptographically_authenticated=false`. The signature verifier proves only that one explicit caller-supplied Ed25519 key verifies the exact canonical bundle and expected authority IDs.

There is no authenticated owner root, enrollment/revocation authority, protected installation root, independent monotonic anti-rollback store, trusted-time source, TPM appraisal, approved Linux/KVM host, guest admission or generated-code execution. Do not implement production trust resolution or host admission by substituting provider credentials or mutable SQLite approval rows.

## Integration and publication gate

- The recovery branch is validated but not merged and has no PR.
- Cloudflare Pages automatic PR preview/publication remains unverified. Plugin discovery did not surface a Cloudflare control integration. Do not create a PR or merge while doing so may publish an unapproved public preview.
- Current main is unchanged. No public deployment, paid provider request, spending, buyer contact, sale, payout or revenue is verified.
- Keep demo mode, paid provider dispatch and generated-code execution disabled.

## One next action

Verify or decouple the Cloudflare Pages PR-preview side effect through an authorized Cloudflare project control. Until that is independently confirmed, preserve the validated branch and continue only reversible, non-publishing work.

## Resume procedure

1. Read this file, `AGENTS.md`, `docs/PROJECT_STATE.md`, `docs/CONTINUITY_PROTOCOL.md`, and the active stage note.
2. Re-fetch current main, branch heads, PRs, exact-head checks and deployment state.
3. Continue the first incomplete dependency in small increments; keep exactly one active next action.
4. Update `docs/PROJECT_STATE.md` after every meaningful change.

**Never treat chat history or an old workflow run as proof of current repository state.**
