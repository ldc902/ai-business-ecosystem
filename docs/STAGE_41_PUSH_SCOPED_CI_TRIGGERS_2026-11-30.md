# Stage 41 — push-scoped CI triggers for temporary free allowance (2026-11-30)

## Why the trigger model changed

Stage 40 correctly expanded path coverage but initially retained both push and pull_request triggers. There is an important GitHub semantics distinction:

- A push path filter evaluates files changed by that push.
- A pull_request path filter evaluates the changed-file set for the pull request, not only the latest commit pushed to it.

Because PR #111 already contains many source/test changes, every later pull_request synchronize event can continue to match those earlier files even when the latest commit only changes documentation. That would waste the temporary included Actions allowance during an extended documentation-only period.

## Current workflow trigger

The feature-branch .github/workflows/ci.yml now uses:
- push events on all branch refs (branches: ["**"]);
- explicit path filters for source, tests, product implementation/configuration and project scripts;
- workflow_dispatch retained in the feature-branch file for future use once that workflow version is present on the default branch;
- no pull_request event.

This makes the workflow run on a relevant push to a branch, including the current PR head branch. The resulting check is attached to the commit SHA that the PR references. Documentation-only pushes whose changed files do not match the configured paths should be skipped even if older PR commits changed source files.

### Current path coverage

Both push path filters include:
- src/**, tests/**;
- products/**/*.json, products/**/*.csv, products/**/*.html, products/**/*.toml, products/**/*.sh, products/**/*.ps1, products/**/*.py;
- scripts/**/*.py, scripts/**/*.sh;
- root pyproject.toml, requirements/setup/tox/pytest configuration files;
- .github/workflows/ci.yml.

Concurrency now groups by workflow and ref, canceling superseded pushes on the same branch. The test matrix, standard Ubuntu runner, compile command, full pytest -q, and contents: read permission remain unchanged.

## Run evidence

The last two PR-event workflows after the path filter expansion were:
- https://github.com/ldc902/ai-business-ecosystem/actions/runs/46430016809
- https://github.com/ldc902/ai-business-ecosystem/actions/runs/46430124151

Both returned steps: null for Python 3.11 and 3.12, so neither allocated a runner or executed tests. This was consistent with the account-level Actions included-compute hard stop tracked in issue #102.

The current workflow-trigger refactor commit is ff67f2dbcb556b1f882b94aa6f1b9efb7635466d. The GitHub connector's fetch_commit_workflow_runs operation returns only PR-triggered workflow runs; its empty result for this push-triggered commit is therefore not sufficient evidence that no push run exists. The Actions UI or a run-listing API that includes push events must be checked by the owner. No claim is made that this new trigger has executed or that tests have passed.

## Expected post-reset behavior

After the owner verifies included compute is available, the first relevant code/test push to the feature branch should run the Python 3.11/3.12 matrix. Later documentation-only pushes should not trigger this workflow because each push is filtered on its own changed files.

The current main workflow still has its previous trigger definitions. This feature-branch workflow remains part of PR #111; it becomes the default-branch workflow only after the PR is reviewed and merged. GitHub requires workflow_dispatch to exist on the default branch for manual dispatch to be available.

## Safety and status

- Keep the repository private.
- Keep the account's Actions budget at $0 and Stop usage when budget limit is reached enabled.
- Do not add a payment method or enable overage for this temporary project period.
- Use the expected December 1 included-compute reset only after verifying actual balance in Billing.
- Do not repeatedly retry no-runner jobs.
- PR #111 remains Draft and unmerged until the full matrix actually executes and passes, plus owner-local application/database smoke checks.
- No payment setting, budget, repository visibility, external provider, runner host or credential was changed.