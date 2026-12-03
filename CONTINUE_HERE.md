# Continue the AI Business Ecosystem project

**Checkpoint:** 4 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified main:** `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af` (PR #185 merge).

## Objective

Advance the Stage 94 local supervisor through a properly evidenced reviewer cycle. Preserve all historical local records and artifacts. Never replay completed runs or silently reuse a failed task contract.

## Completed main-branch work

- PR #182: exact-work-item bootstrap correction; merged at `793632a5e2273aa4a5bde4a30c9f15e7bb8b1398`.
- PR #183: compact handoff reader correction; merged at `153addf21f599d62181faac79fb4ee633bffac46`.
- PR #185: reviewer inbox now serializes persisted provider/model snapshots; merged at `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.
- Post-#185 main CI [47180296901](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47180296901) passed 6/6; security [47180293725](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47180293725) passed all three analyzers; wheel/provenance [47181699305](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47181699305) succeeded.

## PR #186 — current code candidate, not merged

- PR: https://github.com/ldc902/ai-business-ecosystem/pull/186
- Current head: `79a452015bf90e452fb7ca0f169f19045262e6fd`.
- Adds Ollama `think: false`, fail-closed empty responses, reviewer option forwarding/preflight, local-data ignore rules, corrected Stage 94/README status, and workspace-reader limit tests.
- Current exact-head CI [47202109007](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47202109007): six-platform matrix still running. CodeQL, all three analyzers [47202095857](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47202095857), and Pages Preview passed.
- Earlier PR head `aa50fe072d027cc6ed6336a19ac3c172d40ff037` also passed its own six-platform matrix and analyzers, but it was not merged into main. PR #186 remains open/unmerged. Merge triggers Cloudflare Pages publication; separate owner approval for that side effect is not recorded. Do not merge it without that approval.
- A successful Pages Preview is not an AI API/worker production deployment.

## Stage 94 local run — exact result, do not replay

The owner ran one bounded local Ollama analysis pinned to source SHA `aa50fe072d027cc6ed6336a19ac3c172d40ff037`, branch `local-validation/pr186-qwen3-20261204`, model `qwen3:1.7b`.

- Run: `b687c8f7-f610-4c44-9a4a-b877297f81d7` (run state `awaiting_review`).
- Task-result message: `9a246a67-7d9a-4e60-89d9-484bc4fca540` (`acknowledged`).
- Reviewer message: `eaf4f96a-233c-4f24-b3d5-966d5839fa3c` (`recorded`).
- Reviewer verdict: **blocked**; 11 findings; zero acceptance criteria semantically assessed; semantic model not configured; validation evidence not supplied; owner acceptance not granted. CLI exit code was 0, which only means the bounded command completed.
- Provider/model snapshots persisted as `ollama_local` / `qwen3:1.7b`; the reviewer inbox received them.
- Result artifact: 1,836 bytes, SHA-256 `6790c804c7878c4442866375b3c4b8656269b5eb7323f4a1dac3a93fb33d4287`.
- Manifest: 555 bytes, SHA-256 `4e7ed4b33de58061e7e5fb72e950dbbea98f5511d161d25666e6c0774548c196`. Canonical manifest identity/provenance and result references matched. Byte integrity is not semantic correctness.
- Preserve the run, work item, goal, messages, SQLite records, audit events, and artifacts unchanged. Do not rerun or replay this task.

## Artifact reliability issue

The generated `result.md` did not perform the requested assessment; it repeated stale instructions to run the command again. It also incorrectly asserted that source `aa50fe0...` had been merged into main. Its cited CI/security runs [47162071430](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47162071430) and [47162081112](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47162081112) actually ran on main SHA `793632a5e2273aa4a5bde4a30c9f15e7bb8b1398`, not on `aa50fe0...`. Do not treat those statements as validated evidence.

The run exposed a supervisor wiring gap: the one-command CLI did not pass optional semantic-review or validation-evidence IDs to the reviewer. Current PR #186 head `79a4520...` adds that wiring, local-data ignore rules, and workspace-reader limit tests. Semantic assessment remains advisory; local validation evidence is unsigned and cannot approve work.

## Next safe work

1. Recheck PR #186 exact-head checks; wait for all six matrix jobs and analyzers to finish.
2. On the owner machine, verify a distinct installed Ollama reviewer model (for example, inspect `ollama list`); the semantic model must differ from the implementer model.
3. Generate and inspect local validation evidence for the exact checked-out branch/SHA using `ai-ecosystem-validation-evidence --expected-branch <branch> --expected-sha <full-SHA>`. Record its UUID; do not misrepresent it as signed CI evidence.
4. Do not run another Stage 94 task under the completed contract or reuse run `b687c8f7-...`. Any next run needs a new task/goal contract, exact source pin, and separately explicit owner authorization. Only then pass both `--semantic-model` and `--validation-run-id` through the updated supervisor.
5. Keep PR #186 unmerged until the separate Pages-publication approval is given.

## Safety boundaries

Keep `DEMO_MODE=true`, paid-provider dispatch disabled, generated-code execution disabled, and Railway staged/unapplied. No secret reads or disclosure, purchases, buyer contact, KYC, public product listings, payouts, financial commitments, or production deployment. Preserve local SQLite history and untracked local data; use supported lifecycle APIs only when explicitly authorized.


## Stage 94 task-input correction — 4 December 2026

Run `b687c8f7-f610-4c44-9a4a-b877297f81d7` used only `CONTINUE_HERE.md` as its declared `--path`. The pinned `GitWorkspaceReader` reads only explicitly allowlisted tracked Git files; it does not scan the repository. Its limits are 12 files, 8,192 bytes per file and 24,576 bytes total. The model therefore had the handoff text, not the implementation, and repeated the stale instruction embedded there. The result is not a source-code readiness analysis; do not replay the run.

At PR #186 head `79a452015bf90e452fb7ca0f169f19045262e6fd`, a bounded source analysis can include `src/ai_company/workspace_reader.py` (7,104 bytes) and `tests/test_workspace_reader.py` (5,663 bytes; 12,767 bytes total). Both fit the 8,192-byte per-file and 24,576-byte aggregate limits. Require findings tied to named source/test functions; do not use the handoff alone.

The local validation-evidence runner also rejects any non-ignored untracked files before running pytest. Preserve owner-local runtime files. Before validation, inspect `git status --short --untracked-files=all`; do not clean/reset the checkout. PR #186 now ignores root `/data/`, SQLite sidecars (`*.sqlite3-*`), and generated `*.egg-info/` metadata. This changes Git tracking only; it does not alter the owner’s local data. Inspect all remaining untracked paths before excluding them.

A new run requires a new task/goal contract and explicit owner authorization. Keep paid-provider dispatch and generated-code execution disabled.


## Live PR checkpoint — 4 December 2026

Main: `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`. PR #184 head `e6b2871bfb730e0906693bc5469d88f0256ddc67`: five of six tests passed, Windows Python 3.12 still running; CodeQL, three analyzers and Pages Preview passed. PR #186 head `79a452015bf90e452fb7ca0f169f19045262e6fd`: six-platform tests still running; CodeQL, three analyzers and Pages Preview passed. Both stay open/unmerged because merging triggers public Pages publication without separate approval. Do not repeat run `b687c8f7-...`; next step is finish exact-head checks, then checkpoint their result.
