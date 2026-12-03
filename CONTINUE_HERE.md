# Continue the AI Business Ecosystem project

**Checkpoint:** 4 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified main:** `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.

## Objective and guardrails

Build the governed local-first ecosystem incrementally from verified source. Extend existing modules; avoid parallel implementations. Never replay completed runs or silently reuse failed task contracts. Preserve local SQLite, audit events, messages and artifacts. Keep `DEMO_MODE=true`, paid-provider dispatch off, generated-code execution off, and Railway staged/unapplied. No secrets, purchases, buyer contact, KYC, public publication, payouts, or production deployment without action-specific approval.

## Integrated main

- PR #182: exact work-item bootstrap correction; merged at `793632a5e2273aa4a5bde4a30c9f15e7bb8b1398`.
- PR #183: compact handoff-reader correction; merged at `153addf21f599d62181faac79fb4ee633bffac46`.
- PR #185: reviewer inbox preserves immutable provider/model snapshots; merged at `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.
- Post-#185 main CI 6/6, security analyzers 3/3, and wheel/provenance succeeded.

## Open PRs — do not merge

**PR #186** — [Qwen3/local-supervisor and bounded workspace-reader fixes](https://github.com/ldc902/ai-business-ecosystem/pull/186)

- Exact head: `600a39411b9902e1dd97f90cef00037dee6f6c68`, based on main `9c41fbb...`; open and unmerged.
- Fixes: Ollama `think: false` and fail-closed empty output; sanitized adapter errors; validation-evidence and semantic-model options; pre-inference exact-branch/SHA and evidence checks; content-digest reviewer independence.
- Bounded Git: streaming stdout cap (retain at most limit + 1 byte), overflow/timeout termination, normal pipe closure, five-second per-command cap, sanitized Git environment.
- Workspace reads: one 30-second monotonic deadline across commands and output processing; reject any result returned after the deadline.
- `isolated_git_environment()` strips inherited `GIT_*` variables, disables replacement refs and lazy fetch, optional locks, and system/global Git config. Both bounded object reads and all three supervisor checkout-discovery commands use it.
- Exact-head CI [47223281027](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223281027) passed **6/6** Ubuntu/macOS/Windows × Python 3.11/3.12 jobs. Every job reports **1,435 passed, 1 skipped, 2 warnings**. CodeQL reported no new alerts; Python, JavaScript/TypeScript and Actions analyzers all passed. Cloudflare Pages Preview remains in progress and is the only outstanding check.
- The focused four-file local review bundle is **18,999 bytes**: `workspace_reader.py` 7,935; `bounded_git.py` 4,280; `test_bounded_git.py` 4,096; `test_workspace_reader_deadline.py` 2,688. Each is below 8,192 bytes and aggregate below 24,576 bytes.
- Larger `tests/test_workspace_reader.py`, `src/ai_company/local_stack_cli.py`, and `tests/test_local_stack_cli.py` were inspected separately through GitHub and are deliberately excluded from the local model context. The local model must not claim to have reviewed them.
- Do not merge: merge triggers public Cloudflare Pages publication; separate action-specific approval is not recorded.

**PR #184** — [documentation checkpoint](https://github.com/ldc902/ai-business-ecosystem/pull/184)

- Exact docs head: `f71c26544b48760381e2a14afcd2b44369810333`; open/draft/unmerged, four documentation paths.
- Previous docs head `5328cf4...` passed its exact-head matrix 6/6, CodeQL, all analyzers and Pages Preview.
- Dynamic validation [47224540084](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47224540084) for prior docs head `816e276...` succeeded. Current exact-head dynamic validation [47224918062](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47224918062) succeeded; CodeQL and all three analyzers passed with no new alerts.
- Current PR matrix [47224927156](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47224927156) is running: Ubuntu Python 3.11 passed; Ubuntu Python 3.12 and both Windows jobs are running; both macOS jobs are running. Cloudflare Pages Preview is building. Do not claim full docs validation until all six jobs and Pages finish.
- PR #184 targets `main`, with base snapshot/merge-base `153addf21f599d62181faac79fb4ee633bffac46`; it is 62 commits ahead and 3 behind current main. Recheck before any merge.
- Do not merge: public Pages publication approval is not recorded.

A successful Pages Preview is not an AI API/worker production deployment.

## Stage 94 local evidence — blocked, preserve and do not replay

Historical owner-machine run: `b687c8f7-f610-4c44-9a4a-b877297f81d7`; result `9a246a67-7d9a-4e60-89d9-484bc4fca540`; review `eaf4f96a-233c-4c24-b3d5-d966d5839fa3`.

It was blocked: 0 criteria assessed, no validation evidence, 11 findings, no owner acceptance. Task input named only `CONTINUE_HERE.md`, not implementation source, and the output made an incorrect merge claim. Exit code 0 proved only the bounded CLI completed. Preserve the run, work item/goal, SQLite rows, messages, audit events and artifacts; never replay or re-review it.

## Next safe task — prepare only, do not run locally

The candidate is a read-only four-file source review with these exact inputs:
1. `src/ai_company/workspace_reader.py`
2. `src/ai_company/bounded_git.py`
3. `tests/test_bounded_git.py`
4. `tests/test_workspace_reader_deadline.py`

Use repeated CLI `--path` flags. Review exact branch/SHA pinning, literal allowlist and tree modes, inherited Git environment isolation, no-replace/no-lazy-fetch controls, bounded stdout and cleanup, five-second command cap, 30-second overall deadline, and matching tests. Tie claims to named functions. Explicitly state that the three larger omitted modules were not part of the model input.

Any owner-machine run requires a **new** goal/task contract, clean exact-SHA checkout, explicit four-file scope, and separate explicit owner authorization. The previous authorization is exhausted. Inspect `git status --short --untracked-files=all` before any authorized local action; never clean/reset/delete owner data. Local validation evidence is unsigned; semantic assessment is advisory. No new local task has been started or authorized.

## Runtime boundary

Paid-provider dispatch and generated-code execution remain disabled; Railway is staged/unapplied. No production AI worker/API, product launch, buyer contact, purchase, payout or revenue is verified. Keep both PRs open/unmerged until their separate Pages publication approval exists. Never ask for API keys in chat.
