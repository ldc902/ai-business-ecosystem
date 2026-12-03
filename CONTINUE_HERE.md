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
- Latest exact head: `3e21b16d3ba279995422b9740d479156eefaab47`, base main `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`; open and mergeable.
- Changes: Ollama `think: false` and fail-closed empty output; sanitized errors; reviewer model/validation-evidence options; validation and exact source SHA preflight before bootstrap/credentials/inference; digest independence checks; streaming Git stdout with a strict output cap in `bounded_git.py`.
- Current exact-head PR CI [47213853622](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47213853622) is running the six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs. CodeQL is currently neutral because GitHub reports the Python default configuration on main was not found for this PR; Python and JavaScript/TypeScript analysis are still running, Actions analysis succeeded, and Cloudflare Pages Preview succeeded. Re-fetch CodeQL and all checks before readiness claims.
- The immediately preceding head `1f5d278149bf6d9db63dbc362838983bb9ec85ba` passed all six matrix jobs, CodeQL, all three analyzers and Pages Preview, but that does not validate the newer workspace-reader implementation.
- The older exact-head CI runs on intermediate commits were superseded/cancelled; use run 47213468399 as the current authoritative PR CI run.
- Current source-bounded review files: `workspace_reader.py` 6,892 bytes; `bounded_git.py` 3,125 bytes; `tests/test_workspace_reader.py` 7,889 bytes. The focused workspace-reader suite has 13 tests. Aggregate 17,906 bytes. Every file is below 8,192 bytes and aggregate below 24,576 bytes.
- Merging triggers public Cloudflare Pages publication. No separate approval for that side effect is recorded. Keep PR #186 open/unmerged.

**PR #184** — [documentation checkpoint](https://github.com/ldc902/ai-business-ecosystem/pull/184)
- Current head before this checkpoint update: `676a12ca346eff69f1640e3b54cbb9f253347344`; open/draft/unmerged.
- Exact-head CI [47205560911](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47205560911), CodeQL [144608926462](https://github.com/ldc902/ai-business-ecosystem/runs/144608926462), all three analyzers [47205550876](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47205550876), and Pages Preview passed.
- It is documentation-only (four changed files). Compared with current main, the branch is 35 commits ahead and 3 behind; merge base is `153addf21f599d62181faac79fb4ee633bffac46`. Recheck branch/base and mergeability before any future merge.
- Merging also triggers public Pages publication; approval is not recorded. Keep PR #184 open/unmerged.

A successful Pages Preview is not an AI API/worker production deployment.

## Stage 94 run — historical and blocked; do not replay

The owner ran one local Ollama cycle with model `qwen3:1.7b`. Preserve the recorded source snapshot and run ledger as the authoritative history.

- Run: `b687c8f7-f610-4c44-9a4a-b877297f81d7`; task-result `9a246a67-7d9a-4e60-89d9-484bc4fca540`; review `eaf4f96a-233c-4f24-b3d5-d966d5839fa3`.
- Verdict: **blocked**; 11 findings; 0 criteria assessed; semantic model not configured; validation evidence not supplied; owner acceptance not granted. Exit code 0 means only that the bounded CLI completed.
- Artifact and manifest bytes/provenance match. This does not prove semantic correctness or acceptance.
- The task declared only `CONTINUE_HERE.md` as source input, not implementation files. Its result contained stale instructions and an incorrect merge claim. It is not a valid readiness assessment.
- Preserve the run, work item, goal, SQLite records, messages, audit events and artifacts. Never replay, re-review, edit or delete them.

## Next safe work

1. Re-fetch all checks for exact PR #186 head `f90cd9561a6a51664c60a6dc8f5de56c12361eae`; inspect failures against that SHA. Do not infer readiness from an earlier commit.
2. After CI and security checks are green, perform a narrowly scoped, read-only review of `workspace_reader.py`, `bounded_git.py` and `test_workspace_reader.py`. Audit branch/SHA pinning, allowlisted path safety, Git-object-only reads, symlink/submodule/binary/UTF-8 rejection, streaming stdout cap, timeout, and file/byte limits. Tie findings to named functions.
3. Any owner-machine task requires a **new** goal/task contract, explicit implementation-file inputs, exact source SHA and separate explicit owner authorization. The prior one-run authorization is exhausted.
4. If local validation is authorized, inspect `git status --short --untracked-files=all` first; never clean/reset/delete owner data. Use a distinct installed semantic-review model with a different digest for Ollama implementer runs. Local validation is unsigned; semantic assessment is advisory.
5. Do not merge either open PR unless separate action-specific approval for public Pages publication is obtained.

## Local execution boundary

GitHub source edits and GitHub Actions checks run through the repository. SQLite, `.agent-artifacts/`, `.agent-validation/`, and Ollama on the owner's Windows machine are local-only; the owner must run any task requiring those files or services. Never ask for API keys in chat. No production AI worker/API, product launch, sales or revenue is currently verified.
