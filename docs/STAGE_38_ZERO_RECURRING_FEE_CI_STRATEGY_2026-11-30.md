# Stage 38 — zero-recurring-fee CI strategy and runner options (2026-11-30)

## Decision

Do not treat CircleCI, Buildkite, Azure-hosted pipelines or another capped hosted free plan as the long-term primary CI dependency. They can be backups, but their free tiers all have monthly limits or trial conditions.

Preferred long-term direction:

1. Keep GitHub as the source-control and status platform.
2. Run a **repository-scoped GitHub Actions self-hosted runner** on owner-controlled compute. GitHub documents self-hosted runner usage as free independently of the private-repository included compute allowance; the owner remains responsible for the host machine's cost and maintenance.
3. Use a dedicated, disposable Ubuntu VM rather than the owner's normal Windows desktop environment.
4. Register the runner in **ephemeral mode** (`--ephemeral`) so GitHub automatically deregisters it after one job.
5. Run a single workflow job that checks Python 3.11 and Python 3.12 sequentially. This allows one ephemeral runner to execute the complete matrix without requiring two simultaneous machines.
6. Use a manual, owner-triggered workflow initially. Do not run untrusted pull-request code automatically on a persistent self-hosted machine.
7. After each run, preserve the minimal job logs outside the VM, then revert/destroy the VM snapshot before the next run.

This gives us GitHub commit/PR status integration without another monthly CI-credit subscription. Its costs are local hardware, electricity, network and maintenance, not GitHub Actions hosted-runner compute.

## Why an isolated ephemeral VM is mandatory

A self-hosted runner executes workflow code from the repository. GitHub warns that self-hosted runners are not guaranteed to be clean, ephemeral VMs and can be persistently compromised by untrusted workflow code. GitHub specifically warns that people with read access to a private repository can often fork the repository and submit pull requests that compromise the self-hosted environment.

Therefore:
- Do not install a persistent runner directly in the ordinary Windows user session.
- Do not give the runner Windows administrator privileges.
- Do not mount the user's normal Windows home directory, browser profiles, SSH directory, cloud credentials, password stores, private project directories or personal documents into the runner VM.
- Do not expose deployment/API/payment secrets to this test job.
- Keep workflow permissions to `contents: read`.
- Restrict the runner to this repository only; do not share it with unrelated repositories.
- Use a dedicated unprivileged VM user and a disposable VM snapshot/base image.
- Register the runner with `--ephemeral`; after the job, power down and restore/recreate the VM from its clean snapshot. Ephemeral registration deregisters the runner after one job, but it does not itself wipe the VM disk.
- Begin with `workflow_dispatch` only, and manually select the exact PR branch after reviewing its head SHA. Do not add automatic `pull_request` triggers to the self-hosted job until the repository's contributor/trust model has been reviewed.

Docker containers are useful for repeatable Python environments, but a container using the host Docker socket or broad host mounts is not the same security boundary as a disposable VM. Prefer VM snapshot rollback for the runner host.

Official references:
- GitHub Actions usage: self-hosted runners are free independently of included compute: https://docs.github.com/en/actions/concepts/billing-and-usage
- Self-hosted runner setup and cost responsibility: https://docs.github.com/en/actions/concepts/runners/self-hosted-runners
- Ephemeral runners and `--ephemeral`: https://docs.github.com/en/actions/reference/runners/self-hosted-runners
- Self-hosted runner security warnings: https://docs.github.com/en/actions/reference/security/secure-use

## Alternative inventory

| Option | Provider compute fee | What remains to pay/maintain | Fit |
|---|---|---|---|
| GitHub Actions + owner's ephemeral self-hosted VM | $0 GitHub self-hosted runner compute | Existing PC resources, electricity, internet and VM upkeep | **Best long-term choice** |
| Direct local PowerShell/Python test script | $0 CI provider fee | Local machine and manual test/evidence collection | Best immediate fallback; no GitHub CI status |
| `act` local GitHub Actions emulator | Free/open source | Docker-compatible local runtime; some GitHub-hosted environment differences | Useful pre-push check, not a definitive hosted-run result |
| Woodpecker CI | Open-source/free software | Owner must host and update server, agent, storage and webhook connectivity | Good only if we later want to operate our own CI service |
| Azure Pipelines hosted free tier | Private projects: one hosted parallel job, up to 60 minutes per run and 1,800 minutes/month | Quota and external service integration | Another capped allowance, not a permanent unlimited answer |
| Buildkite Free | Currently advertises 2,000 Linux vCPU minutes/month, up to five users and ten concurrent agents/jobs | Monthly compute cap; host/agent operations still apply | Useful limited hosted backup |
| CircleCI Free | Current published free credits are finite each month | Monthly credits and provider/app dependency | Keep as an optional fallback, not the core architecture |
| Public GitHub repository + standard GitHub-hosted runner | Standard hosted compute is free for public repositories | Public source disclosure and public-repository governance | Not recommended for this private project |

References:
- `act` runs existing GitHub Actions workflows locally using Docker: https://github.com/nektos/act
- Woodpecker CI describes itself as open-source and free, with Docker-based execution: https://woodpecker-ci.org/
- Azure private hosted free tier and self-hosted parallel job details: https://learn.microsoft.com/en-us/azure/devops/pipelines/licensing/concurrent-jobs
- Buildkite Free plan quotas: https://buildkite.com/pricing/
- CircleCI Free pricing/credits: https://circleci.com/pricing/
- Public/self-hosted GitHub Actions billing distinction: https://docs.github.com/en/actions/concepts/billing-and-usage

## Immediate low-friction path

Before building or registering a runner, we can use the existing local workstation:

- Install/confirm CPython 3.11 and 3.12.
- Run `python -m pip install -e '.[dev]'` in a separate virtual environment for each version.
- Run `python -m compileall -q src tests`.
- Run `python -m pytest -q` under each interpreter.
- Preserve the exact commit SHA, interpreter version, dependency installation result, pytest count, exit code and skipped integration tests.

This yields real local test execution evidence. It does not create a GitHub Actions check, but it is better than leaving the tests unexecuted while waiting for a hosted quota reset.

`act` is an additional option for locally exercising the existing workflow definition. It runs workflow steps through Docker and can accelerate feedback, but because it is an emulator, any compatibility difference must be recorded; it does not prove that a native GitHub-hosted runner would behave identically.

## Phased implementation proposal

### Phase A — zero-spend proof

1. Run the full suite locally under Python 3.11 and 3.12.
2. Resolve any actual source/test failures discovered.
3. Save a machine-readable validation record that ties results to the exact commit SHA.
4. Keep PR #111 Draft and unmerged.

### Phase B — owner-controlled runner

1. Verify the host has virtualization support and enough free disk/RAM.
2. Create a dedicated Ubuntu VM with no personal data and no credentials.
3. Install the GitHub Actions runner in that VM and register it for this repository only with the custom label `ai-ecosystem-ephemeral` and `--ephemeral`.
4. Do not leave a long-lived service/runner online. Start the runner only for a planned owner-approved manual test.
5. Use a single-job workflow to test Python 3.11 and 3.12 sequentially.
6. After the job, preserve logs and roll back the VM to its clean snapshot.

### Phase C — optional hosted backup

Keep the existing `.circleci/config.yml` as an optional backup. Do not connect CircleCI's GitHub App or incur/authorize any paid plan unless the owner explicitly chooses it. GitHub Actions hosted-runner recovery after the December 1 expected reset may also be tested once, while the account's $0 stop-at-limit remains enabled.

## Current state and guardrails

- This stage is a strategy/architecture decision, not a claim that the self-hosted runner has been installed.
- No VM, CI account, webhook, GitHub App or external service authorization was created.
- No billing method, Actions budget or payment setting was changed.
- No existing workflow was switched to self-hosted.
- The CircleCI config remains optional and has only static YAML/structure validation; CircleCI has not executed it.
- GitHub Actions run [46424338573](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46424338573) still has `steps: null` for Python 3.11 and 3.12.
- PR #111 remains Draft/unmerged until the complete test suite runs and passes on a trusted environment, and owner-local startup/API smoke checks are complete.
