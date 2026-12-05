# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Controlling directives:** `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`, `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`, and `docs/PROJECT_CHARTER.md`.

## Mission and operating boundaries

Build a real, governed multi-agent ecosystem with source control, persistent state, provider adapters, bounded execution, independent review, budget and approval controls, auditability and recovery. The ecosystem should own routine research, planning, code, tests, internal review, GitHub operations and record-keeping. Do not transfer ordinary engineering choices back to the owner.

Never claim unattended/background operation, real provider calls, production deployment, publication, buyer contact, sales, payouts or revenue without direct evidence. No secrets in chat or source. Paid provider calls, external publication, KYC/legal acts, purchases, buyer contact and financial actions keep their action-specific approval gates. Generated code remains non-executable by default.

## Verified main

- `main`: `34ec683f29417a986e936d417a335bb9195f3a1a` (PR #199 merge commit, 5 December 2026).
- PR #199 merged after exact-head six-platform CI and CodeQL 3/3 passed. Post-merge main CI [47506636795](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47506636795) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs, including compileall and pytest.
- Stage 109B.4B is on main: bounded trust-bundle parser plus caller-key Ed25519 signature verification. It does **not** authenticate the caller-supplied key as an owner root and does not establish trusted time, external anti-rollback, TPM appraisal, host admission or code execution authority.
- Detailed evidence and chronology: `docs/PROJECT_STATE.md`, especially addenda 55–59.

## Active change — PR #200

- Draft PR: https://github.com/ldc902/ai-business-ecosystem/pull/200
- Branch: `feat/stage-94-selective-mainline-recovery-2026-12-05`.
- Source change was selectively recovered from original PR #186 head `28d6b4e9d2cb7a40329ec365372cb4dc503d8074`, not merged from that stale 51-commit branch. Recovery commit before the documentation update: `c7d6f6cd5fc2d767dd0c633280d710e0a5c601f9`, parent `34ec683f29417a986e936d417a335bb9195f3a1a`; this checkpoint update adds a follow-up docs-only commit, so re-fetch the actual latest PR head.
- The 17 recovered paths cover Ollama final-answer behavior and safe errors, independent reviewer model digest checks, optional source-matched unsigned validation evidence, bounded Git process/output/deadline controls, isolated Git environment and workspace reader hardening, plus regression tests.
- Exact-head pull-request CI [47507102096](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47507102096) and CodeQL [47507098988](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47507098988) belonged to the predecessor SHA and must not be treated as final after the checkpoint update. Fresh exact-head CI and CodeQL are required.
- PR #200 had no Cloudflare Pages check or preview URL at the last observation. The owner explicitly confirmed Preview branch = None and automatic production deployment disabled. Recheck actual PR checks after the latest head update; no production deployment is intended or authorized here.
- No local inference was run. The prior owner-machine Stage 94 reviewer outcome remains blocked historical evidence and must not be replayed.

## Existing dependency stack

- Original PR #186 is open but stale/diverged; PR #200 is the focused replacement. Do not merge #186.
- PRs #187–#198 remain stacked on the old #186–#197 branch chain. After PR #200 merges, selectively recover PR #187's incremental changes onto the then-current main, run exact-head checks, and continue sequentially. Do not merge the 164-commit PR #198 branch or any parent chain wholesale.
- PR #184 is an old docs-only branch with a stale base; recover only still-relevant facts, not its full history.
- Stage 109B.5 TUF trust/distribution integration remains a later candidate and is deferred behind this dependency chain.

## Security and operational truth

- No owner-authenticated production root or independent anti-rollback authority exists. Do not fabricate one from provider credentials, OS keyring state or mutable SQLite rows.
- SQLite remains single-instance; no multi-replica worker/API topology is verified.
- No production worker/API is verified as deployed. No paid provider call, customer publication, sale, payout or revenue is verified.
- Owner has confirmed Cloudflare Pages Preview branch = None and automatic production deployment disabled. PRs #199 and #200 showed no Pages preview check or URL in the observations recorded in addendum 59; this is not a claim that the complete Cloudflare deployment inventory was queried.
- Main branch protection is still disabled unless rechecked and changed by an authorized GitHub administrator.

## One next action

Fetch PR #200's actual current head after the checkpoint commit, inspect its new exact-head CI and CodeQL results, confirm the Pages check remains absent, and complete the final review. Mark ready and merge only when all required checks pass. Then selectively recover PR #187 onto current main.

## Resume procedure

1. Read `AGENTS.md`, this file, `docs/PROJECT_STATE.md`, `docs/CONTINUITY_PROTOCOL.md`, the controlling owner directives, and the active stage note.
2. Re-fetch live `main`, open PRs, their current bases/heads, CI/CodeQL, and deployment checks.
3. Continue the first incomplete dependency in small increments. Preserve history and keep one active recovery PR.
4. Update `docs/PROJECT_STATE.md` after meaningful changes and refresh this handoff.

**Never treat an old chat response, stale branch or predecessor workflow run as evidence for the current main or PR head.**
