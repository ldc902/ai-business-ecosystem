# Stage 37 — GitHub Actions recovery and CircleCI fallback (2026-11-30)

## Executive decision

Do not add a payment method, increase the GitHub Actions budget, or turn off the stop-at-limit control to unblock this repository.

Prepare CircleCI as a hosted alternative for the existing Python 3.11/3.12 test matrix. Keep GitHub Actions configured as a no-spend secondary path and retry it only after the next included-compute reset. Do not merge PR #111 until an independent CI provider actually executes the full test suite successfully.

## Root cause — confirmed account billing gate

Issue #102 records the signed-in account and repository observations from 29 November:

- Repository visibility: private.
- GitHub plan: Free.
- November 1–30 included Actions compute: $12.00, fully consumed by Actions usage.
- Actions budget: $0.00, account scope, status "Usage blocked".
- "Stop usage when budget limit is reached": enabled.
- Payment method: missing.
- Workflow configuration: Actions permitted, workflow permission read/write, standard `ubuntu-latest` runner.
- Failed job records show runner allocation did not occur and no test steps or logs exist.

The account error message mentions failed payments or the spending limit, but the account evidence identifies the relevant gate as exhausted included compute plus the configured hard stop and missing payment method. It does not establish that a card payment was declined.

GitHub's current billing documentation states that the included compute allowance resets at the start of the billing cycle, and that private-repository hosted-runner compute is charged against that allowance. GitHub-hosted runner usage for public repositories and self-hosted runner usage are free. If no valid payment method exists, usage is blocked after the included amount is consumed.

Because the account's recorded billing cycle is November 1–30, the next expected no-spend reset is December 1, 2026. The owner must verify the balance in Billing after the cycle changes before running a new workflow. This is a documented expectation, not a claim that the reset has already happened.

References:
- https://docs.github.com/en/billing/concepts/product-billing/github-actions
- https://docs.github.com/en/actions/concepts/billing-and-usage
- https://docs.github.com/en/billing/reference/product-usage-included

## Option comparison

| Route | Cost model | Can validate private PRs? | Main limitation | Decision |
|---|---|---|---|---|
| GitHub-hosted Actions after reset | Included monthly compute first; overage blocked by current $0 hard stop | Yes | Monthly allowance can be exhausted again | Keep as secondary; retry once after owner verifies reset |
| CircleCI Cloud Free | 30,000 free credits/month for personal/non-open-source use; current pricing advertises up to 6,000 small-Docker build minutes and up to five active users | Yes, after GitHub App authorization | Owner must authorize CircleCI and install/configure the app; monthly credits are finite | **Preferred immediate alternative** |
| GitHub self-hosted runner | GitHub documents self-hosted runner usage as free | Yes | Requires a host the owner controls; persistent runners can be compromised by workflow code; ephemeral isolated host is safer but needs infrastructure | Do not use a persistent desktop runner; consider only an ephemeral disposable VM/container |
| Buildkite | Free platform tier currently advertises self-hosted agents; managed hosted agents are usage-priced | Yes, once connected | Free route still requires an agent host; hosted compute is metered | Not preferred over CircleCI Free for this small test matrix |

CircleCI references:
- Free plan and current included credits/build minutes: https://circleci.com/pricing/
- Free plan credit rules for private/personal non-open-source builds: https://circleci.com/docs/guides/plans-pricing/credits/
- GitHub App project setup: https://circleci.com/docs/guides/getting-started/create-project/
- GitHub trigger event options: https://circleci.com/docs/guides/orchestrate/github-trigger-event-options/
- Draft PR trigger caveat and recommended "PR opened or pushed to, default branch and tag pushes" preset: https://support.circleci.com/en/articles/17680010-draft-pull-requests-build-when-opened-but-not-on-later-pushes-github-app-triggers

## CircleCI configuration prepared

Added `.circleci/config.yml` on `feat/persistent-product-portfolio-registry`.

The config:

- Uses CircleCI config version 2.1 and the official `cimg/python` Docker images.
- Runs two independent jobs on `resource_class: small`: Python 3.11 and Python 3.12.
- Checks out the branch, installs the repository's `.[dev]` dependencies, compiles `src` and `tests`, and runs the full `python -m pytest -q` suite.
- Defines only the `main` and current `feat/persistent-product-portfolio-registry` branch filters during this initial trial.
- Does not use API keys, deployment steps, artifact publishing, model-provider calls, repository writes or other secrets.

The configuration is intentionally a test runner only. It does not replace the existing GitHub Actions file or alter application runtime behavior.

### Static configuration check performed

The file was parsed locally with PyYAML and structural assertions confirmed:
- YAML syntax is valid.
- CircleCI config version is 2.1.
- The reusable test job has one string Python-version parameter.
- The workflow invokes the test job twice, with Python versions 3.11 and 3.12.

The CircleCI CLI/schema validator was not available in the current environment, and no CircleCI account/project has been connected. Therefore this is **static YAML/structure validation only**, not a CircleCI validator pass or an executed pipeline.

## Owner-only activation — required before the first CircleCI run

1. Open https://app.circleci.com/ and sign in using the GitHub account that administers `ldc902/ai-business-ecosystem`.
2. Choose the GitHub App integration when creating the CircleCI project. Install/authorize the CircleCI GitHub App with access to **only** `ldc902/ai-business-ecosystem`, not every private repository by default. Review the exact permissions GitHub displays before approval; CircleCI's project setup may create a deploy key and webhook.
3. Create the project using repository `ldc902/ai-business-ecosystem` and config source `.circleci/config.yml`.
4. Configure a GitHub App trigger with the preset **"PR opened or pushed to, default branch and tag pushes"** (`only-build-prs`). Do not leave a "PR opened" only trigger: CircleCI documents that draft PRs may build on opening but not on subsequent pushes with separate PR event triggers.
5. Confirm the pipeline checks out head `feat/persistent-product-portfolio-registry` and executes both test jobs.
6. Read both job logs and record the exact commit SHA, Python version, test count, exit status and any skipped integration tests. Do not mark the PR validated unless both jobs finish green.
7. Keep CircleCI usage within the free credit allowance. The Free plan blocks personal builds after monthly credits reach zero; do not add a paid plan or credits without a separate owner decision.

No CircleCI account was created, no GitHub App was installed, and no external service permissions were granted by this change. Those steps require the repository owner's explicit action.

## GitHub Actions no-spend recovery

After December 1, the owner may inspect Billing and, if the included compute has reset, manually dispatch the existing CI workflow once. The workflow already has source/test path filters and concurrency cancellation to reduce redundant runs.

Before dispatch:
- confirm the billing period and remaining included compute;
- confirm Actions budget remains $0 and stop-at-limit remains enabled;
- confirm no unexpected other compute usage has consumed the reset allowance.

A successful CircleCI run is sufficient independent evidence for the Python test matrix. GitHub Actions can remain a secondary path when included compute is available; do not repeatedly dispatch it while the account-level blocker persists.

## Self-hosted runner security note

GitHub states that self-hosted runners are free, but warns that workflow code can compromise persistent runner machines. GitHub recommends ephemeral runners for autoscaling and says persistent runners are not recommended for autoscaling. This repository executes code from feature branches, so do not register a long-lived runner on a personal Windows workstation containing credentials, browser sessions, customer data or SSH keys. A self-hosted fallback should be a disposable, unprivileged, network-restricted VM with one-job/ephemeral registration and teardown; setting that up requires a separately approved host.

Reference:
- https://docs.github.com/en/actions/reference/runners/self-hosted-runners
- https://docs.github.com/en/actions/reference/security/secure-use

## Current state and merge gate

At the time of this stage:
- GitHub issue #102 still records the Actions account-level block.
- PR #111 remains Draft and unmerged.
- The latest relevant run on the previous source/test head `251cc572579e56c896d92548cb8cf5ac3ada6e12` is [46424338573](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46424338573). Python 3.11 and Python 3.12 both returned `steps: null`; no test step executed.
- Adding CircleCI configuration is not evidence that a CircleCI pipeline ran.
- The full repository suite remains unverified on Python 3.11 and 3.12 until the alternative provider is authorized and the two jobs pass.

No payment method, GitHub budget, Actions setting, CircleCI plan, repository visibility, deployment, buyer communication or publication was changed.
