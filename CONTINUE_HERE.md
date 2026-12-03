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
- Latest code head: `f707c393a4c187f4f163c116a4ac6797e553c18c`, base main `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`; open, unmerged and mergeable.
- Changes include Ollama `think: false`, fail-closed empty output, sanitized adapter errors, reviewer model/validation-evidence options, pre-inference validation and exact SHA checks, content-digest independence checks, bounded streaming Git stdout and normal-path pipe closure.
- Prior exact-head PR CI [47214234383](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47214234383) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs, CodeQL, all three analyzers, and Cloudflare Pages Preview. Ubuntu Python 3.11/3.12 each reported 1,428 passed, 1 skipped.
- Latest follow-up CI [47217020695](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47217020695) is running for `f707c393...`: CodeQL and Pages Preview passed; Actions and JavaScript/TypeScript analyzers passed; Python analysis and the platform matrix are still running/queued. Do not reuse the previous commit's green results for the pipe-close follow-up.
- The prior UTF-8 fixture failure on `3e21b16...` was corrected to write actual `0xff 0xfe` bytes on `88c3d74...`; the full six-platform matrix passed on that head.
- Current task-sized review files: `workspace_reader.py` 6,892 bytes; `bounded_git.py` 3,339 bytes; `tests/test_workspace_reader.py` 7,887 bytes; `tests/test_bounded_git.py` 978 bytes. Aggregate 19,096 bytes; every file is below 8,192 bytes and aggregate below 24,576 bytes.
- Merging triggers public Cloudflare Pages publication. No separate approval for that side effect is recorded. Keep PR #186 open/unmerged.

**PR #184** — [documentation checkpoint](https://github.com/ldc902/ai-business-ecosystem/pull/184)
- PR #184 remains documentation-only (four changed paths), open/draft/unmerged at validated docs head `3fdec6c2914d25e1e4f7716bcd5399ca749e8df0`.
- Exact-head CI [47215574530](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47215574530) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs. CodeQL, all three analyzers, and Cloudflare Pages Preview passed.
- The docs branch is three commits behind current main, with merge base `153addf21f599d62181faac79fb4ee633bffac46`; check the live comparison again after this checkpoint commit.
- This checkpoint update will trigger fresh docs-branch validation. Merging triggers public Pages publication; approval is not recorded. Keep PR #184 open/unmerged.

A successful Pages Preview is not an AI API/worker production deployment.

## Stage 94 run — historical and blocked; do not replay

The owner ran one local Ollama cycle with model `qwen3:1.7b`. Preserve the recorded source snapshot and run ledger as the authoritative history.

- Run: `b687c8f7-f610-4c44-9a4a-b877297f81d7`; task-result `9a246a67-7d9a-4e60-89d9-484bc4fca540`; review `eaf4f96a-233c-4f24-b3d5-d966d5839fa3`.
- Verdict: **blocked**; 11 findings; 0 criteria assessed; semantic model not configured; validation evidence not supplied; owner acceptance not granted. Exit code 0 means only that the bounded CLI completed.
- Artifact and manifest bytes/provenance match. This does not prove semantic correctness or acceptance.
- The task declared only `CONTINUE_HERE.md` as source input, not implementation files. Its result contained stale instructions and an incorrect merge claim. It is not a valid readiness assessment.
- Preserve the run, work item, goal, SQLite records, messages, audit events and artifacts. Never replay, re-review, edit or delete them.

## Next safe work

1. Re-fetch the exact PR #186 follow-up checks for head `f707c393a4c187f4f163c116a4ac6797e553c18c`; the prior `88c3d74...` commit passed its full matrix, but the newer stdout-close change still needs validation.
2. Once the follow-up checks pass, complete a read-only review of `workspace_reader.py`, `bounded_git.py`, `test_workspace_reader.py`, and `test_bounded_git.py`. Audit branch/SHA pinning, path allowlisting, Git-object-only reads, symlink/submodule/binary/UTF-8 rejection, streaming caps, pipe lifecycle, per-command timeout, and file/byte limits. Note that the five-second timeout is per Git subprocess; an overall multi-command deadline remains a possible hardening item. Tie findings to named functions.
3. Any owner-machine task requires a **new** goal/task contract, explicit implementation-file inputs, exact source SHA and separate explicit owner authorization. The prior one-run authorization is exhausted.
4. If local validation is authorized, inspect `git status --short --untracked-files=all` first; never clean/reset/delete owner data. Use a distinct installed semantic-review model with a different digest for Ollama implementer runs. Local validation is unsigned; semantic assessment is advisory.
5. Do not merge either open PR unless separate action-specific approval for public Pages publication is obtained.

## Local execution boundary

GitHub source edits and GitHub Actions checks run through the repository. SQLite, `.agent-artifacts/`, `.agent-validation/`, and Ollama on the owner's Windows machine are local-only; the owner must run any task requiring those files or services. Never ask for API keys in chat. No production AI worker/API, product launch, sales or revenue is currently verified.
