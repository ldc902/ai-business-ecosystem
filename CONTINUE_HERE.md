# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Controlling directives:** `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`, `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`, and `docs/PROJECT_CHARTER.md`.

## Mission and operating boundaries

Build a real, governed multi-agent ecosystem in which the agents own routine research, planning, implementation, tests, internal review, GitHub operations, product work and durable record-keeping. Do not transfer routine engineering choices or ordinary code review to the owner.

Never claim unattended/background operation, real provider calls, production deployment, publication, buyer contact, sales, payouts or revenue without direct evidence. No secrets in chat or source. Paid provider calls, production deployment, external publication, KYC/legal acts, purchases, buyer contact and financial actions keep their specific owner-authorization gates. Generated code remains non-executable by default.

## Verified main

- `main`: `ebbcdab776c0070305493575d02a25117e15a81b` (PR #201 Stage 95 merge).
- PR #201 exact-head CI [47509725987](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47509725987): six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed; each run reported 1,523 passed, 1 skipped, 3 warnings.
- PR #201 exact-head CodeQL [47509721834](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47509721834): all three analyzers passed.
- Post-merge main CI [47510343568](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47510343568): all six jobs passed on `ebbcdab776c0070305493575d02a25117e15a81b`; same pytest summary on all jobs.
- Post-merge CodeQL [47510343443](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47510343443): all three analyzers passed.
- PR #201 had no Cloudflare Pages preview/deployment check.
- Stage 95's bounded Ollama result contract and transactional assigned-run failure closure are merged. Real owner-machine Ollama inference/reviewer acceptance remains separate and unverified.

## Active engineering branch — Stage 96

- Branch: `feat/stage-96-semantic-review-diagnostics-recovery-2026-12-05`
- Base: `ebbcdab776c0070305493575d02a25117e15a81b`
- Next PR number will be assigned by GitHub; no Stage 96 PR has been opened yet.
- Only the Stage 96 increment from stale PR #188 is being recovered: bounded/single-line semantic failure diagnostics in `AgentReviewClient`, focused no-raw-output/blocking regression tests, and stage/handoff documentation.
- The old PR #188 ancestry is stale; do not merge it wholesale.
- Semantic failure diagnostics are drawn from code-authored validation errors, normalized, control-filtered and limited to 240 characters. Raw model output, prompts and review packets are not persisted.
- The earlier owner-machine run recorded in the Stage 96 historical note must not be replayed; its one-run authorization is consumed.
- Run exact-head CI and CodeQL after opening the PR; do not mark ready or merge until all six CI jobs and all three analyzers pass and no unexpected deployment/preview check appears.

## Remaining dependency order

- PR #186 superseded by merged Stage 94 PR #200.
- PR #187 superseded by merged Stage 95 PR #201.
- PRs #188–#198 remain stacked on the obsolete chain. Recover one increment at a time onto current main after its predecessor merges; never merge the old stack wholesale.
- Stage 109B.5 TUF adoption remains deferred until the runtime dependency chain is reconciled.

## Security and operational truth

- No owner-authenticated production trust root, independent monotonic anti-rollback authority, trusted-time source, TPM appraisal or host admission exists.
- SQLite is single-instance; no multi-replica worker/API topology is verified.
- No continuously running cloud worker or production API has been verified. The Railway service and volume previously observed were staged, not deployed.
- No paid provider request, public deployment/publication, customer sale, payout or revenue is verified.
- Owner confirmed Cloudflare Pages Preview branch = None and automatic production deployment disabled. Re-check actual PR checks for every new PR.
- Main branch protection was previously reported disabled; re-check before relying on it.

## One next action

Finish exact-head CI and CodeQL for Stage 96 PR after its creation, inspect its final diff/check inventory, mark it ready and merge only if all required gates pass. Verify post-merge main again, then selectively recover the Stage 97 increment from old PR #189 onto the new main.

## Resume procedure

1. Read `AGENTS.md`, this file, `docs/PROJECT_STATE.md`, `docs/CONTINUITY_PROTOCOL.md`, the controlling owner directives, and the active stage note.
2. Re-fetch live `main`, open PRs, their current bases/heads, CI/CodeQL and deployment checks.
3. Continue the first incomplete dependency in small increments; preserve history and keep one active recovery PR.
4. Update `docs/PROJECT_STATE.md` after meaningful changes and refresh this handoff.

**Never treat an old chat response, stale branch or predecessor workflow run as evidence for the current main or PR head.**
