# Stage 39 — temporary free CI plan until project completion (2026-11-30)

## Owner direction

The requirement is temporary, no-cost CI until the current project work is finished. After completion, the owner may choose to move to a paid GitHub plan / paid Actions usage.

This supersedes the active architecture choices proposed in Stages 37 and 38. There is no need to operate another CI provider, deploy a permanent CI server, or build a dedicated self-hosted VM for this temporary period.

## Chosen bridge: use the GitHub Free included allowance

The repository is private and the connected account is currently on GitHub Free.

GitHub's current published allowance for GitHub Free is:
- $12 USD included compute usage per billing cycle;
- 500 MB shared artifact / GitHub Packages storage;
- 10 GB Actions cache storage per repository.

The compute allowance is a monetary pool, not a guaranteed number of minutes. GitHub's currently published standard Linux 2-core x64 runner rate is $0.006/minute. If all $12 were available for this one runner SKU, the mathematical equivalent would be about 2,000 minutes:
`$12 ÷ $0.006/minute = 2,000 minutes`.

This is an upper-bound illustration only. Eligible cloud sandbox compute/memory can draw from the same included pool, rates can vary by runner OS/class, and storage has separate limits. The owner's account usage page is authoritative for remaining balance.

GitHub states that included compute resets at the start of each billing cycle. Issue #102 records the account's November 1–30, 2026 cycle, so the next expected reset is December 1, 2026. The owner must confirm the new balance in Billing before retrying; the reset is expected from the recorded cycle, not yet observed at the time of this document.

If the included amount is exhausted and no valid payment method is present, GitHub blocks additional private-repository hosted compute. The account's current Actions budget is $0 and "Stop usage when budget limit is reached" is enabled. Keep both protections intact throughout the temporary period. No payment method or positive budget is needed.

Official references:
- https://docs.github.com/en/billing/concepts/product-billing/github-actions
- https://docs.github.com/en/billing/reference/product-usage-included
- https://docs.github.com/en/actions/concepts/billing-and-usage
- https://docs.github.com/en/billing/how-tos/set-up-budgets

## Practical operating policy

1. Use the existing GitHub Actions workflow. Do not activate CircleCI, Buildkite, Azure Pipelines, Woodpecker or a self-hosted runner for this temporary period.
2. Keep standard Ubuntu Linux hosted runners. Avoid Windows/macOS hosted runners unless a project requirement specifically needs them.
3. Keep the feature-branch CI path filters: run for source, tests, relevant product fixtures, dependency/config and workflow changes; skip documentation-only and unrelated asset edits.
4. Keep per-PR concurrency cancellation so a newer commit cancels the superseded validation run.
5. Do not rerun a failed job until its failure mode is checked. A runner-allocation block with no steps will not be fixed by repeatedly retrying it before the billing cycle refresh.
6. Avoid separate workflow runs for documentation, market research, formatting-only changes, or product listing edits.
7. Run the full Python 3.11 and 3.12 validation matrix only after a meaningful code/test change or when the owner explicitly wants a final validation.
8. Avoid large, unnecessary Actions artifacts and excessive retention. Keep the test job read-only and do not add provider, deployment, signing, publishing or customer-data secrets.
9. While GitHub-hosted allowance is unavailable, use local Python environments to run the same compile and pytest commands. Local runs are free but must be honestly labelled local, not GitHub CI.

## Immediate recovery procedure on the next included-compute cycle

1. Open https://github.com/settings/billing and confirm that the billing cycle has rolled over and included compute is available again.
2. Check the Actions usage chart to ensure the new allowance has not already been consumed by other repositories or GitHub products.
3. Keep the existing Actions budget at $0, keep stop-at-limit enabled, and do not add a payment method.
4. Re-run failed jobs for the latest relevant PR workflow run [46424338573](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46424338573), or create one relevant source/test/workflow commit if a fresh run is required. The current `main` workflow does not yet include `workflow_dispatch`; the feature-branch copy does, but GitHub requires a workflow-dispatch definition on the default branch before manual dispatch is available. Do not assume the Run workflow button is available yet.
5. Confirm GitHub actually allocates a runner, then verify both Python 3.11 and 3.12 jobs have real steps, logs, and terminal results.
6. If the free allowance is depleted again before completion, stop hosted attempts and continue with local checks until the next billing-cycle refresh. Do not bypass the hard stop.

## CI efficiency already prepared on PR #111

The feature-branch `.github/workflows/ci.yml` contains:
- path filters for source/tests/relevant product fixtures/dependencies/workflow changes;
- concurrency cancellation for superseded runs;
- a Python 3.11/3.12 matrix;
- least-privilege `contents: read`.

The current `main` copy does not yet contain these optimizations because PR #111 is still Draft and unmerged. No merge is proposed simply to activate the cost controls; the branch workflow is expected to apply to its pull-request runs once the account's allowance is available.

## Completion and later paid migration

After the project reaches its agreed completion/release state, the owner may switch to a paid GitHub plan or authorize additional GitHub Actions usage. GitHub's billing model is metered: plan-level included compute is separate from additional usage. The exact plan, budget and stop-at-limit setting should be reviewed at that time.

No paid upgrade, payment method, budget increase, or account setting is authorized by this document.

## CircleCI and self-hosted alternatives

A CircleCI config was briefly prepared during alternatives research, but it was not activated. It has been removed from the PR branch to avoid unnecessary provider configuration and future maintenance. Stages 37 and 38 remain as historical research; this Stage 39 is the current owner-directed decision.

No persistent self-hosted runner, VM, second CI account, external app authorization or paid infrastructure is needed for the temporary plan.

## Current validation and merge gate

- Latest relevant account-blocked run: [46424338573](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46424338573); Python 3.11 and 3.12 job responses had `steps: null`, so neither suite executed.
- Local test evidence remains limited to the dedicated POSIX runner tests (3/3) and targeted CLI/runner smoke checks recorded in Stage 32.
- The full repository pytest suite is not yet verified on Python 3.11 and 3.12.
- PR #111 remains Draft and unmerged until both hosted jobs execute and pass and the owner-local registry/API smoke tests are completed.
- This document and the configuration decision do not claim a test pass.

No buyer messages, listings, spend, billing modifications, payment-method changes or deployments occurred.
