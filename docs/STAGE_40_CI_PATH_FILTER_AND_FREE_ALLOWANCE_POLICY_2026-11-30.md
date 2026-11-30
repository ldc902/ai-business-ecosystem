# Stage 40 — CI path-filter completeness and allowance-efficient run policy (2026-11-30)

## Change made

Updated both the `push` and `pull_request` path-filter lists in `.github/workflows/ci.yml` to include source/configuration and runner entry points that can affect project behavior:

- `scripts/**/*.py`
- `scripts/**/*.sh`
- `products/**/*.toml`
- `products/**/*.sh`
- `products/**/*.ps1`

The existing filters already cover:
- `src/**`
- `tests/**`
- product JSON/CSV/HTML/Python files
- root dependency/package/pytest configuration
- the CI workflow itself

The purpose is to avoid a false sense of coverage where a changed product package manifest, shell/PowerShell wrapper or project script does not start the pytest suite. Markdown-only documentation, listing drafts and market-research notes remain outside the CI filter, which is intentional for free-allowance conservation.

## Preserved workflow properties

The latest workflow still:
- uses only standard `ubuntu-latest` hosted compute;
- runs Python 3.11 and 3.12;
- installs the project's `.[dev]` optional dependencies;
- compiles `src` and `tests`;
- executes `pytest -q`;
- grants only `contents: read`;
- cancels superseded runs by PR/branch concurrency group.

No self-hosted runner, CircleCI, third-party integration, deployment, publish step, model API key or secret was introduced.

## Validation of the workflow change

Commit: `a4d092887d67c30463bb14217fdf5e60fef57422`.

The push to the PR branch triggered workflow run [46430016809](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46430016809). GitHub returned the following for its latest job attempt:

- `test (3.11)`: completed, failure, `steps: null`.
- `test (3.12)`: completed, failure, `steps: null`.

Neither job allocated a runner or executed a step. This is the already documented account-level included-compute / billing hard-stop condition in issue #102. It is **not** a YAML parsing failure, pytest failure or test pass. The attempt provides no evidence about whether the Python tests pass.

The repository contents API readback confirmed the new filters were added in both the push and pull-request blocks. This is a source-level readback, not a GitHub Actions run validation.

## Next-run discipline

Given the owner's temporary-free requirement:
1. Do not make more workflow-triggering commits while the included compute is exhausted unless a material correctness/security problem requires a fix.
2. Continue to use local validation for targeted changes while waiting for the next billing-cycle reset.
3. Before the first post-reset run, inspect account Billing and confirm included compute is actually available.
4. Preserve the $0 Actions budget and "Stop usage when budget limit is reached" control; do not add a payment method or enable overage.
5. Run the current branch's Python 3.11/3.12 matrix only after the balance is confirmed.
6. If no runner is allocated, stop rather than repeatedly retrying the same blocked run.
7. If both jobs execute, record commit SHA, actual test count, skipped tests, exit status and exact run URL. Only then treat hosted validation as established.

The current `main` workflow does not have `workflow_dispatch`; that event exists only on the feature-branch workflow. GitHub requires `workflow_dispatch` to be present on the default branch for manual dispatch, so the immediate post-reset validation should rely on the existing PR synchronization run or a manual rerun of that run's failed jobs. Do not assume the dispatch UI is available until the default branch is updated.

## Current release gate

- Full repository test suite remains unverified on Python 3.11 and 3.12.
- Targeted local evidence remains the three POSIX runner tests (3/3) plus CSV CLI/runner smoke tests documented in Stage 32 and earlier release verification.
- Windows PowerShell/Task Scheduler behavior remains untested.
- PR #111 remains Draft and unmerged.
- No billing method, budget, stop-at-limit setting, payment instrument, paid plan or repository visibility changed.
- No CircleCI service was activated; its unused config was removed in Stage 39.
