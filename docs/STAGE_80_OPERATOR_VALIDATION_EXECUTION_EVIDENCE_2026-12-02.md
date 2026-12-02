# Stage 80 — Operator-pinned validation execution evidence

**Status:** CI passed on Python 3.11/3.12 (1,013 tests per version); awaiting owner review  
**Command:** `ai-ecosystem-validation-evidence`  
**Scope:** one explicit local `pytest` run against an exact clean Git branch and commit  
**Agent access:** none  
**Cloud dispatch and paid usage:** disabled

## Purpose

Stages 78 and 79 verify the bytes and provenance of an agent's result and optionally classify artifact text against acceptance criteria. Neither establishes that tests actually ran. Stage 80 adds a separate operator-started command that records a bounded test-process result and the exact source diff associated with the pinned commit.

The command deliberately sits outside the agent runtime and reviewer. Neither agent receives an execution tool, shell access, a callable validation endpoint or permission to invoke this command.

## Invocation

Run from the repository root after installing the development extra:

```powershell
python -m pip install -e ".[dev]"
$branch = git branch --show-current
$sha = git rev-parse HEAD
ai-ecosystem-validation-evidence --expected-branch $branch --expected-sha $sha
```

The branch and full SHA are required explicitly. The runner refuses a branch/SHA mismatch, detached HEAD, dirty checkout, missing tests directory, a symbolic-link output directory or a commit without a first parent. It does not accept an arbitrary command, test path, shell fragment or output path.

The command runs only this fixed argument sequence, substituting the current Python executable and the run-scoped JUnit path:

```text
python -m pytest -q -p no:cacheprovider --junitxml <run-directory>/junit.xml tests
```

The default timeout is 300 seconds and the maximum is 600 seconds. Captured combined process output is limited to 1 MiB. The JUnit report and source diff are each limited to 2 MiB. Timeout, output overflow, missing/malformed JUnit or inconsistent counts produce an `incomplete` status rather than a pass.

## Evidence bundle

The runner writes only under the fixed, git-ignored `.agent-validation/<run-id>/` directory. Each run has:

- `source-diff.patch`: binary-safe Git diff between the exact commit and its first parent, with SHA-256 and byte count.
- `junit.xml`: pytest's machine-readable JUnit report, parsed for test, pass, failure, error and skipped counts.
- `stdout.log`: bounded combined process output, hashed and size-counted.
- `manifest.json`: schema version, UUID, branch, commit and parent SHA, exact process argv, Python/platform and pytest versions, timestamps, elapsed duration, timeout and exit status, report/log/diff digests, post-run checkout checks and evidence limitations.

The runner verifies the branch, HEAD SHA and clean working tree again after pytest exits. A passing process with test failures, a changed branch/HEAD or a dirty post-run checkout cannot be recorded as `passed`.

## Evidence status

- `passed`: pytest returned zero, a bounded JUnit report was parsed, it reports no failures or errors and at least one passing test, no timeout/output limit/capture interruption occurred, and branch/HEAD/working-tree checks remain valid.
- `failed`: pytest completed but failed, or the checkout changed during test execution.
- `incomplete`: the process timed out, exceeded output limits, or did not produce a valid bounded JUnit report.

A nonzero test exit can never be converted into a pass by a model's summary. A local report is an execution record, not a digital signature, trusted build attestation or independent third-party statement. Stage 81 adds a separate read-only local consistency verifier for this bundle. Neither the runner nor verifier passes evidence into the independent reviewer; owner-gated integration remains later work.

## Security boundaries and limitations

- This command must be invoked by an operator. It is not launched automatically by the agent, semantic assessor, reviewer, API, scheduler or GitHub workflow.
- The runner uses a fixed Python/pytest command, no shell, no user-supplied arguments to pytest, a bounded timeout and bounded captured output.
- Pytest runs repository test code as the current operating-system user. This is **not** an OS sandbox. Tests can read or modify files accessible to that user, spawn child processes, or access the network. Only run a checkout and its test dependencies that you trust.
- The child environment is reduced to platform essentials and a temporary HOME/TEMP area; user API keys, proxy variables, inherited Python paths and automatic third-party pytest plugin loading are excluded. This reduces accidental secret exposure but is not a substitute for OS isolation.
- A test can potentially tamper with files in its own process context. Review the diff, JUnit, log and manifest before relying on them. Hashes detect later changes only when the expected hashes are retained independently; the manifest itself is not signed.
- This stage does not execute model-generated code, change tracked source, create a commit, open a PR, call a cloud model, deploy, publish or spend money.
- A passing test suite is not proof that acceptance criteria are met, that tests are complete, or that business outcomes and external actions occurred.
- The independent review verdict remains `blocked`. No completion, merge or external-action authority is introduced.

## Validation plan

CI should test success, failure, timeout, dirty checkout, wrong/malformed source pins, symlink rejection, source diff/report persistence and detection of tests that modify the checkout. These tests use temporary Git repositories and small fixture test suites; they do not run a live Ollama model or external action.
