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

- Latest code head: `040634d825f05d81f4afd86b57e4de9b26ace346`, base main `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`; open, unmerged and mergeable.
- Changes include Ollama `think: false`, fail-closed empty output, sanitized adapter errors, reviewer/validation-evidence options, pre-inference validation and exact-SHA checks, content-digest independence checks, bounded streaming Git stdout, normal pipe closure, a five-second per-command cap, and a shared 30-second workspace-read deadline with pre-/post-command checks.
- Git subprocesses now discard inherited `GIT_*` environment overrides, set `GIT_NO_REPLACE_OBJECTS=1`, set `GIT_NO_LAZY_FETCH=1`, disable optional locks and system/global Git configuration. This prevents replacement refs from substituting pinned objects and stops partial-clone lazy fetching from causing implicit network access.
- Earlier exact-head CI [47219939423](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47219939423) for the prior deadline-test cleanup was superseded by the new environment-hardening commit. Do not reuse prior commit results for the new behavior.
- Latest exact-head CI [47222409067](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47222409067) is running. At the latest read, six platform jobs were active; CodeQL, Pages Preview, Python analysis and Actions analysis had passed; JavaScript/TypeScript analysis was still running. Re-fetch all exact-head results before claiming validation.
- The five-file source/test bundle is now 26,824 bytes and exceeds the workspace-reader aggregate cap (24,576 bytes). A focused four-file model-review bundle is 18,937 bytes: `workspace_reader.py` 7,935; `bounded_git.py` 4,218; `test_bounded_git.py` 4,096; `test_workspace_reader_deadline.py` 2,688. All four files are below 8,192 bytes. The larger `tests/test_workspace_reader.py` (7,887 bytes) was inspected separately through GitHub and is omitted from the four-file model context.
- A future local review must explicitly pass those four files with repeated `--path` flags. Do not claim that the local model reviewed the omitted test module.
- Merging triggers public Cloudflare Pages publication. No separate approval for that side effect is recorded. Keep PR #186 open/unmerged.

**PR #184** — [documentation checkpoint](https://github.com/ldc902/ai-business-ecosystem/pull/184)

- PR #184 remains documentation-only (four changed paths), open/draft/unmerged at docs head `5328cf455f6e8f87aedef35396bba48b1472ada7`.
- Exact-head CI [47221176505](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47221176505) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs. CodeQL, all three analyzers and Pages Preview also passed.
- The docs branch is 51 commits ahead and 3 behind current main, with merge base `153addf21f599d62181faac79fb4ee633bffac46`.
- The current checkpoint update will trigger a new docs validation run. Merging triggers public Pages publication; approval is not recorded. Keep PR #184 open/unmerged.

A successful Pages Preview is not an AI API/worker production deployment.

## Stage 94 run — historical and blocked; do not replay

The owner ran one local Ollama cycle with model `qwen3:1.7b`. Preserve the recorded source snapshot and run ledger as the authoritative history.

- Run: `b687c8f7-f610-4c44-9a4a-b877297f81d7`; task-result `9a246a67-7d9a-4e60-89d9-484bc4fca540`; review `eaf4f96a-233c-4f24-b3d5-d966d5839fa3`.
- Verdict: **blocked**; 11 findings; 0 criteria assessed; semantic model not configured; validation evidence not supplied; owner acceptance not granted. Exit code 0 means only that the bounded CLI completed.
- Artifact and manifest bytes/provenance match. This does not prove semantic correctness or acceptance.
- The task declared only `CONTINUE_HERE.md` as source input, not implementation files. Its result contained stale instructions and an incorrect merge claim. It is not a valid readiness assessment.
- Preserve the run, work item, goal, SQLite records, messages, audit events and artifacts. Never replay, re-review, edit or delete them.

## Next safe work

1. Re-fetch exact-head PR #186 CI [47222409067](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47222409067) for `040634d...`; verify the six-platform matrix and all security checks for the new Git-environment isolation.
2. Once CI is green, complete a read-only four-file review: workspace reader, bounded Git helper, bounded Git tests, and deadline tests. Tie findings to named functions; explicitly note the omitted larger workspace-reader test module.
3. Any owner-machine task requires a **new** goal/task contract, explicit four-file inputs, exact source SHA and separate explicit owner authorization. The prior one-run authorization is exhausted.
4. Before authorized local validation, inspect `git status --short --untracked-files=all`; never clean/reset/delete owner data. Use a distinct installed semantic-review model only if semantic review is enabled for an Ollama implementer run. Local validation evidence is unsigned; semantic assessment is advisory.
5. Do not merge either open PR unless separate action-specific approval for public Pages publication is obtained.

## Local execution boundary

GitHub source edits and GitHub Actions checks run through the repository. SQLite, `.agent-artifacts/`, `.agent-validation/`, and Ollama on the owner's Windows machine are local-only; the owner must run any task requiring those files or services. Never ask for API keys in chat. No production AI worker/API, product launch, sales or revenue is currently verified.
