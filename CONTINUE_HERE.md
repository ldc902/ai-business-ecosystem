# Continue the AI Business Ecosystem project

**Checkpoint:** 4 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified main:** `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.

## Objective and guardrails

Build the governed local-first ecosystem incrementally from verified source. Extend existing modules; avoid parallel implementations. Never replay completed runs or reuse failed task contracts. Preserve local SQLite, audit events, messages and artifacts. Keep `DEMO_MODE=true`, paid-provider dispatch off, generated-code execution off, and Railway staged/unapplied. No secrets, purchases, buyer contact, KYC, public publication, payouts or production deployment without action-specific approval.

## Integrated main

- PR #182: exact work-item bootstrap correction; merged at `793632a5e2273aa4a5bde4a30c9f15e7bb8b1398`.
- PR #183: compact handoff-reader correction; merged at `153addf21f599d62181faac79fb4ee633bffac46`.
- PR #185: reviewer inbox preserves immutable provider/model snapshots; merged at `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.
- Post-#185 main CI 6/6, security analyzers 3/3 and wheel/provenance succeeded.

## Open PRs — do not merge

**PR #186** — [Qwen3/local-supervisor and bounded workspace-reader fixes](https://github.com/ldc902/ai-business-ecosystem/pull/186)

- Exact code head: `600a39411b9902e1dd97f90cef00037dee6f6c68`, based on main `9c41fbb...`; open and unmerged.
- Fixes Ollama `think: false`/fail-closed empty output, sanitized adapter errors, validation-evidence and semantic-model options, pre-inference exact-branch/SHA checks, and content-digest reviewer independence.
- Bounded Git uses streaming stdout caps, overflow/timeout termination, normal pipe closure, five-second per-command caps, and an isolated child environment.
- `isolated_git_environment()` strips inherited `GIT_*` variables, disables replacement refs and lazy fetch, optional locks and system/global Git config. Both bounded reads and all three supervisor checkout-discovery commands use it.
- Workspace reads share a 30-second monotonic deadline across Git commands and final output processing; late results fail closed.
- Exact-head CI [47223281027](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223281027) passed **6/6** Ubuntu/macOS/Windows × Python 3.11/3.12. Each job reports **1,435 passed, 1 skipped, 2 warnings**. CodeQL reported no new alerts; Python, JavaScript/TypeScript and Actions analyzers passed.
- Cloudflare Pages Preview for PR #186 is still building at the latest check; it is the only outstanding check on that PR.
- Focused four-file model-review bundle: **18,999 bytes** — `workspace_reader.py` 7,935; `bounded_git.py` 4,280; `test_bounded_git.py` 4,096; `test_workspace_reader_deadline.py` 2,688. Each file is below 8,192 bytes and aggregate below 24,576 bytes.
- Larger `tests/test_workspace_reader.py`, `src/ai_company/local_stack_cli.py`, and `tests/test_local_stack_cli.py` were separately inspected through GitHub and excluded from the model input. The local model must not claim to have reviewed them.
- Do not merge: merge triggers public Cloudflare Pages publication; separate action-specific approval is not recorded.

**PR #184** — [documentation checkpoint](https://github.com/ldc902/ai-business-ecosystem/pull/184)

- Documentation-only, four changed paths, open/draft/unmerged. Always fetch its live PR head before continuing; compact handoff and project-state updates each trigger new validation.
- Prior docs head `5328cf4...` passed 6/6 CI, CodeQL, all three analyzers and Pages Preview.
- Prior checkpoint head `816e276...` had dynamic validation success, CodeQL and all three analyzers passed; its matrix was superseded by subsequent doc updates.
- The previous docs head `eeec583...` had dynamic validation [47225571211](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47225571211) succeed; CodeQL and all three analyzers passed. Its PR matrix was superseded by later doc commits.
- Current exact docs head `9f420a670cf626ed29db7e489ab8af4e8d6068e3`: dynamic validation [47225940607](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47225940607) succeeded; CodeQL reports no new alerts; Python, JavaScript/TypeScript and Actions analyzers passed. PR matrix [47226167896](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47226167896) was pending allocation at the latest read, with one Ubuntu job completed; the other jobs were running/queued. Pages Preview was building. This handoff refresh triggers another docs validation cycle. Always re-fetch live PR head and checks before claiming docs validation.
- The docs branch targets `main`, with base snapshot/merge base `153addf21f599d62181faac79fb4ee633bffac46`; relative to current main it is 66 commits ahead and 3 behind. Recheck before any merge.
- Do not merge: public Pages publication approval is not recorded.

Pages Preview is not an AI API/worker production deployment.

## Stage 94 local evidence — blocked, preserve and do not replay

Historical owner-machine run `b687c8f7-f610-4c44-9a4a-b877297f81d7`; result `9a246a67-7d9a-4e60-89d9-484bc4fca540`; review `eaf4f96a-233c-4f24-b3d5-d966d5839fa3`.

It was blocked: 0 criteria assessed, no validation evidence, 11 findings, no owner acceptance. Input named only `CONTINUE_HERE.md`, not implementation source, and the output made an incorrect merge claim. Exit code 0 proved only that the bounded CLI completed. Preserve the run, work item/goal, SQLite rows, messages, audit events and artifacts; never replay or re-review it.

## Next safe task — prepare only, do not run locally

Read-only four-file review inputs:
1. `src/ai_company/workspace_reader.py`
2. `src/ai_company/bounded_git.py`
3. `tests/test_bounded_git.py`
4. `tests/test_workspace_reader_deadline.py`

Use repeated CLI `--path` values. Review exact branch/SHA pinning, literal allowlist and tree modes, isolated Git environment, no-replace/no-lazy-fetch controls, bounded stdout/cleanup, five-second command cap, 30-second shared deadline and matching tests. Tie findings to named functions. Explicitly state that the three larger omitted modules were not in the model input. Note a source limitation precisely: the reader rejects NUL-containing data and invalid UTF-8, but that alone is not a universal detector for every binary format that happens to be valid UTF-8.

Any owner-local run requires a **new** goal/task contract, clean exact-SHA checkout, explicit four-file scope and separate owner authorization. Prior authorization is exhausted. Inspect `git status --short --untracked-files=all` before any authorized local action; never clean/reset/delete owner data. Local validation evidence is unsigned; semantic assessment is advisory. No new local task has been started or authorized.

## Runtime boundary

Paid-provider dispatch and generated-code execution remain disabled; Railway is staged/unapplied. No production AI worker/API, product launch, buyer contact, purchase, payout or revenue is verified. Keep both PRs open/unmerged until separate Pages publication approval exists. Never ask for API keys in chat.
