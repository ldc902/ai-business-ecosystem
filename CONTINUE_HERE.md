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

- Latest code head: `600a39411b9902e1dd97f90cef00037dee6f6c68`, base main `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`; open, unmerged and mergeable.
- Changes include Ollama `think: false`, fail-closed empty output, sanitized adapter errors, reviewer/validation-evidence options, pre-inference validation and exact-SHA checks, content-digest independence checks, bounded streaming Git stdout, normal pipe closure, a five-second per-command cap, and a shared 30-second workspace-read deadline with pre-/post-command checks.
- `isolated_git_environment()` strips inherited `GIT_*` variables, disables replacement refs and lazy fetches, disables optional locks, and excludes system/global Git config. Both bounded Git reads and the supervisor's initial `--show-toplevel`, branch, and HEAD identity checks use this helper.
- Earlier exact-head CI [47219985617](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47219985617) passed 6/6 on the earlier deadline source, with 1,433 passed and 1 skipped per job. It does not validate the Git environment or checkout-discovery updates.
- Exact-head CI [47223281027](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223281027) is running for `600a394...`. At the latest read, four of six jobs passed (Ubuntu Python 3.11/3.12 and macOS Python 3.11/3.12); both Windows jobs remained active. CodeQL, all three analyzers passed; Pages Preview was still building. Re-fetch all exact-head results before claiming validation.
- The five-file workspace-reader bundle totals 26,886 bytes and exceeds the 24,576-byte aggregate cap. The focused four-file model-review bundle totals **18,999 bytes**: `workspace_reader.py` 7,935; `bounded_git.py` 4,280; `test_bounded_git.py` 4,096; `test_workspace_reader_deadline.py` 2,688. All four files are below 8,192 bytes.
- The larger `tests/test_workspace_reader.py`, `src/ai_company/local_stack_cli.py`, and `tests/test_local_stack_cli.py` were inspected separately through GitHub and deliberately excluded from the local model bundle. A local model must not claim to have reviewed those files.
- A future local task must explicitly pass the four files above with repeated `--path` values. Merging triggers public Cloudflare Pages publication; no separate approval for that side effect is recorded. Keep PR #186 open/unmerged.

**PR #184** — [documentation checkpoint](https://github.com/ldc902/ai-business-ecosystem/pull/184)

- PR #184 remains documentation-only (four changed paths), open/draft/unmerged at docs head `39b022c8b0f7356ca952f659a69d1d1cc9fc482a`.
- Previous docs head `5328cf4...` passed exact-head CI [47221176505](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47221176505) 6/6, CodeQL, all three analyzers and Pages Preview.
- Current docs workflow [47223576033](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223576033) is pending; dynamic validation [47223564150](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223564150) is running. At the latest read, CodeQL was neutral with a warning that the Python default setup configuration on main was not found on the PR ref; Actions and JavaScript/TypeScript analyzers passed, Python analysis and Pages Preview were still running, and the six test jobs were not yet allocated.
- The docs branch is 53 commits ahead and 3 behind main, with merge base `153addf21f599d62181faac79fb4ee633bffac46`. Recheck live comparison before any merge.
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

1. Re-fetch exact-head PR #186 CI [47223281027](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47223281027) for `600a394...`; verify the six-platform matrix and security checks for the shared Git environment helper and supervisor-discovery call site.
2. Re-fetch PR #184 exact-head checks for `39b022c...`; investigate/report the CodeQL neutral configuration warning separately from test/analyzer results.
3. Once code CI is green, complete a read-only four-file review: workspace reader, bounded Git helper, bounded Git tests, and deadline tests. Tie findings to named functions; do not claim the three omitted full-size modules were reviewed by the local model.
4. Any owner-machine task requires a **new** goal/task contract, explicit four-file inputs, exact source SHA and separate explicit owner authorization. The prior one-run authorization is exhausted.
5. Before authorized local validation, inspect `git status --short --untracked-files=all`; never clean/reset/delete owner data. Semantic review is optional and advisory; use a distinct locally installed reviewer model if enabled.
6. Do not merge either open PR unless separate action-specific approval for public Pages publication is obtained.

## Local execution boundary

GitHub source edits and GitHub Actions checks run through the repository. SQLite, `.agent-artifacts/`, `.agent-validation/`, and Ollama on the owner's Windows machine are local-only; the owner must run any task requiring those files or services. Never ask for API keys in chat. No production AI worker/API, product launch, sales or revenue is currently verified.
