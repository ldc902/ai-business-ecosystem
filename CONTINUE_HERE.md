# Continue the AI Business Ecosystem project

**Checkpoint:** 4 December 2026
**Repository:** https://github.com/ldc902/ai-business-ecosystem
**Verified main:** `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.

## Objective and guardrails

Build the governed local-first ecosystem in small, source-verified increments. Avoid parallel implementations; extend or consolidate existing modules. Never replay completed runs or silently reuse a failed task contract. Preserve local SQLite, audit events, messages and artifacts. Keep `DEMO_MODE=true`, paid-provider dispatch off, generated-code execution off, and Railway staged/unapplied. No secret exposure, purchases, buyer contact, KYC, public publication, payouts, or production deployment without action-specific approval.

## Integrated main-branch work

- PR #182: exact work-item bootstrap correction; merged at `793632a5e2273aa4a5bde4a30c9f15e7bb8b1398`.
- PR #183: compact handoff-reader correction; merged at `153addf21f599d62181faac79fb4ee633bffac46`.
- PR #185: reviewer inbox preserves immutable provider/model snapshots; merged at `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.
- Post-#185 main CI [47180296901](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47180296901) passed 6/6; security [47180293725](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47180293725) passed all three analyzers; wheel/provenance [47181699305](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47181699305) succeeded.

## Open PRs — do not merge yet

**PR #186** — [Qwen3/local-supervisor and bounded workspace-reader fixes](https://github.com/ldc902/ai-business-ecosystem/pull/186)
- Latest code head: `59310b812e6e4d1ed62d3df01c53244332870a6d`, base main `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`; open, unmerged and mergeable.
- Changes include Ollama `think: false`, fail-closed empty output, sanitized adapter errors, reviewer/validation-evidence options, pre-inference validation and exact-SHA checks, content-digest independence checks, bounded streaming Git stdout, normal pipe closure, a five-second per-command cap and a shared 30-second workspace-read deadline with pre- and post-command checks.
- Prior exact-head PR CI [47217926063](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47217926063) passed **6/6** Ubuntu/macOS/Windows × Python 3.11/3.12 jobs; all six logs reported 1,431 passed and 1 skipped. CodeQL, all three analyzers and Cloudflare Pages Preview passed on that prior head.
- Intermediate head `a8667c9...` added a between-command deadline regression, but its CI matrix was superseded/cancelled before completion. Do not reuse it as validation.
- Current exact-head CI [47219985617](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47219985617) is running for `59310b8...`: all six matrix jobs are in progress, no failures are reported; CodeQL and all three analyzers passed, and Pages Preview passed. Re-fetch exact-head matrix results before claiming validation.
- Current task-sized review files: `workspace_reader.py` 7,779 bytes; `bounded_git.py` 3,641 bytes; `tests/test_workspace_reader.py` 7,887 bytes; `tests/test_bounded_git.py` 2,197 bytes; `tests/test_workspace_reader_deadline.py` 2,526 bytes; its three tests cover expiry before Git, between Git commands, and after a Git result returns beyond the deadline. Aggregate 24,030 bytes; each file is below 8,192 bytes and aggregate below 24,576 bytes.
- Merging triggers public Cloudflare Pages publication. No separate approval for that side effect is recorded. Keep PR #186 open/unmerged.

**PR #184** — [documentation checkpoint](https://github.com/ldc902/ai-business-ecosystem/pull/184)
- PR #184 remains documentation-only (four changed paths), open/draft/unmerged at docs head `264aa374a001bd6680e6db57f183b003b7480665`.
- Previous docs head `98bd1ec...` passed exact-head CI [47217307008](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47217307008) 6/6, CodeQL, all three analyzers and Pages Preview. This newer checkpoint commit has fresh CI [47219293195](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47219293195) pending and dynamic validation [47219283795](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47219283795) in progress; re-fetch before claiming this docs head passed.
- The docs branch is 43 commits ahead and 3 behind current main, with merge base `153addf21f599d62181faac79fb4ee633bffac46`.
- Merging triggers public Pages publication; approval is not recorded. Keep PR #184 open/unmerged.

A successful Pages Preview is not an AI API/worker production deployment.

## Stage 94 run — historical and blocked; do not replay

The owner ran one local Ollama cycle with model `qwen3:1.7b`. Preserve the recorded source snapshot and run ledger as the authoritative history.

- Run: `b687c8f7-f610-4c44-9a4a-b877297f81d7`; task-result `9a246a67-7d9a-4e60-89d9-484bc4fca540`; review `eaf4f96a-233c-4f24-b3d5-d966d5839fa3`.
- Verdict: **blocked**; 11 findings; 0 criteria assessed; semantic model not configured; validation evidence not supplied; owner acceptance not granted. Exit code 0 means only that the bounded CLI completed.
- Artifact and manifest bytes/provenance match. This does not prove semantic correctness or acceptance.
- The task declared only `CONTINUE_HERE.md` as source input, not implementation files. Its result contained stale instructions and an incorrect merge claim. It is not a valid readiness assessment.
- Preserve the run, work item, goal, SQLite records, messages, audit events and artifacts. Never replay, re-review, edit or delete them.

## Next safe work

1. PR #186 exact head `59310b812e6e4d1ed62d3df01c53244332870a6d` has passed all six CI jobs, CodeQL and all three analyzers.
2. PR #184 docs head `1b124caa3c6671f9f216288ec6520809410db103` is still in fresh validation [47220460424](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47220460424): the two Ubuntu jobs passed, both Windows jobs are running, and macOS jobs are queued. After refreshing this checkpoint, re-fetch docs checks for the new head.
3. After the five-file source review, tie findings to named source/test functions: branch/SHA pinning, literal allowlists, immutable Git reads, unsafe entry/content rejection, output caps, stdout closure, five-second command and 30-second total deadlines, and file/byte bounds.
4. A future owner-machine task requires a **new** goal/task contract, explicit implementation-file inputs for all five files, exact source SHA and separate explicit owner authorization. The prior one-run authorization is exhausted.
5. The CLI accepts repeated `--path` flags (up to 10). Do not repeat the old `CONTINUE_HERE.md`-only task mistake. Before authorized local validation, inspect `git status --short --untracked-files=all`; never clean/reset/delete owner data. Semantic review is optional and advisory; use a distinct locally installed reviewer model if enabled.
6. Do not merge either open PR unless separate action-specific approval for public Pages publication is obtained.

## Local execution boundary

GitHub source edits and GitHub Actions checks run through the repository. SQLite, `.agent-artifacts/`, `.agent-validation/`, and Ollama on the owner's Windows machine are local-only; the owner must run any task requiring those files or services. Never ask for API keys in chat. No production AI worker/API, product launch, sales or revenue is currently verified.
