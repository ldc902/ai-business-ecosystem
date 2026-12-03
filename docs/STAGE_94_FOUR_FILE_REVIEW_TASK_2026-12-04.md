# Stage 94 — bounded four-file local source-review task

**Prepared:** 4 December 2026  
**Repository:** `ldc902/ai-business-ecosystem`  
**Target branch:** `fix/ollama-qwen3-disable-thinking-2026-12-04`  
**Pinned source SHA:** `28d6b4e9d2cb7a40329ec365372cb4dc503d8074`  
**Status:** Prepared only. Not run. Requires separate explicit owner authorization.

## Purpose

Perform a narrow, read-only source assessment of the bounded Git workspace reader and its subprocess/deadline controls. This is not a whole-project review, a production-readiness assessment, or authorization to edit source, run arbitrary commands, access the network, modify the database, create a PR, or deploy.

## Preconditions

1. Re-fetch PR #186 and confirm the branch still points to the exact pinned SHA above. If it changed, stop and prepare a new contract against the new head.
2. In the owner's existing checkout, inspect `git status --short --untracked-files=all`. Do not switch branches if there are local changes or untracked data. Do not stash, reset, clean, delete, or overwrite anything to force a clean state.
3. Use a named local branch (not detached HEAD) and verify both exact branch name and full SHA.
4. Confirm the implementer and semantic-review Ollama model tags are already installed. They must have different content digests. Do not download a model or change Ollama configuration as part of this task.
5. Run the fixed local validation-evidence command on the same exact branch/SHA. It runs the repository's fixed pytest suite and records a bounded, unsigned local manifest. Stop if it fails or times out; do not blindly retry.
6. Run this only after the owner explicitly authorizes the new task. The previous run authorization is exhausted.

## Exact model input allowlist

Pass only these four tracked files as repeated `--path` arguments:

1. `src/ai_company/workspace_reader.py`
2. `src/ai_company/bounded_git.py`
3. `tests/test_bounded_git.py`
4. `tests/test_workspace_reader_deadline.py`

The verified source bundle was 18,999 bytes in the prior read: every file below 8,192 bytes and total below 24,576 bytes. Recheck sizes at the pinned SHA before running. Do not add the larger `src/ai_company/local_stack_cli.py`, `tests/test_local_stack_cli.py`, or `tests/test_workspace_reader.py` to this model task. They were inspected separately through GitHub; they are not model inputs.

## Task objective

Review only the four allowlisted files at the pinned source revision. Explain how the reader establishes branch/SHA identity, validates literal path allowlists and tree modes, reads immutable Git objects, bounds output and execution time, isolates Git configuration, and uses regression tests to cover the safety properties. Cite concrete function and test names. Distinguish source evidence, local pytest evidence and assumptions. Identify residual limitations without making whole-project or deployment claims.

## Acceptance criteria

1. Confirm the exact branch and full commit SHA are checked before source objects are returned; describe the literal pathspec and returned-path validation.
2. Identify accepted Git tree modes and explain how symlinks, submodules, unsafe paths, missing files and duplicate paths fail closed.
3. Identify file-count, per-file and aggregate size bounds; explain the handling of NUL-containing and non-UTF-8 data without claiming universal binary-format detection.
4. Explain bounded Git stdout capture, shell-free process invocation, overflow termination, timeout handling and pipe cleanup, with exact function/test names.
5. Explain the five-second per-command cap and shared 30-second monotonic deadline, including late command/result-processing rejection.
6. Explain the isolated Git environment and which inherited overrides/configuration it removes or disables.
7. Map each conclusion to the supplied source or named tests. State that the local pytest manifest is unsigned supplementary evidence and semantic assessment is advisory.
8. Explicitly state that the model received only the four allowlisted files; it did not review the excluded modules or the whole project.
9. Make no claim that the task launched a worker, deployed a service, changed source, executed generated code, contacted a buyer, used paid providers, or achieved operational readiness.

## Owner-side command sequence

After all preconditions and separate authorization are satisfied, first create exact-source validation evidence:

```powershell
ai-ecosystem-validation-evidence `
  --expected-branch "fix/ollama-qwen3-disable-thinking-2026-12-04" `
  --expected-sha "28d6b4e9d2cb7a40329ec365372cb4dc503d8074"
```

Record the returned validation Run ID. Confirm it reports `Evidence status: passed`. This command runs the fixed repository pytest suite; its evidence is unsigned and local.

Then use the installed implementer tag (the prior run used `qwen3:1.7b`) and an already-installed semantic-review tag with a different verified digest. Do not guess the second tag:

```powershell
ai-ecosystem-local-run `
  --model "qwen3:1.7b" `
  --semantic-model "<different-installed-model-tag>" `
  --validation-run-id "<validation-run-id-from-the-previous-command>" `
  --path "src/ai_company/workspace_reader.py" `
  --path "src/ai_company/bounded_git.py" `
  --path "tests/test_bounded_git.py" `
  --path "tests/test_workspace_reader_deadline.py" `
  --objective "Review only the four pinned source/test files for bounded, source-pinned Git workspace reads. Cite exact function and test names; separate source evidence from local validation evidence; do not claim whole-project readiness or external actions." `
  --criterion "Verify exact named branch and full HEAD SHA checks before immutable Git source is returned." `
  --criterion "Verify literal path allowlisting, returned-path validation, accepted tree modes and fail-closed path/object handling." `
  --criterion "Verify the 12-file, 8192-byte-per-file and 24576-byte aggregate bounds, including the exact NUL/non-UTF-8 content policy." `
  --criterion "Verify shell-free Git execution, isolated child environment, bounded stdout, overflow termination, timeout and pipe cleanup." `
  --criterion "Verify five-second per-command and shared 30-second monotonic deadlines, including late-result rejection." `
  --criterion "Map conclusions to exact source functions and tests; state scope and unsigned/advisory evidence limitations."
```

If the distinct semantic model is not already installed, stop before invoking the local runner. Do not run without it and then treat a `not_configured` reviewer result as progress.

## Required report

Return the exact source branch/SHA, validation Run ID/status/test counts, ecosystem run ID, artifact path/digest, queue receipt, reviewer review-message ID, semantic assessment status/criteria count, reviewer findings and process exit code. Redact all credentials. Preserve SQLite, audit records, messages and artifacts. A reviewer verdict remains blocked; owner adjudication/completion is a separate explicit gate.

## Stop conditions

Stop without retrying if the checkout is dirty, the branch/SHA differs, any file is outside the allowlist, validation evidence does not pass/verify, model digests are missing or identical, the source reader rejects the bundle, inference returns empty output, or the reviewer cannot complete. Never replay run `b687c8f7-f610-4c44-9a4a-b877297f81d7`.
