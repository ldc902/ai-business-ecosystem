# MVP-04B — owner target-host OCI acceptance runbook

**Date:** 1 December 2026  
**Branch:** feat/ecosystem-bootstrap-integration  
**Status:** Harness implemented; target-host execution has not been performed.  
**Script:** `scripts/smoke_test_oci_sandbox.py`

## Purpose

Reuse the real-Docker acceptance profile on the intended, owner-approved Linux execution host. The harness derives the source revision from Git, refuses a dirty checkout, and checks any supplied `GITHUB_SHA` against the actual HEAD. It supports two explicit report scopes:

- `github-hosted` — default scope used by the GitHub Actions workflow.
- `owner-target-host` — explicit scope for the dedicated target host.

A target-host run still exercises only repository-controlled compile, Ruff, format and focused snapshot/proposal-validation tests. It does not run a model-generated proposal, call a provider, start the application worker, deploy a service, or enable production sandbox settings.

## Host boundary and prerequisites

Use a dedicated Linux VM/host selected and approved by the owner. Do not run this on the owner's everyday Windows workstation, a shared multi-tenant application service, or a host that holds unrelated production secrets.

Required:

1. Linux with Python 3.12, Git and Docker Engine/CLI.
2. Docker daemon security options showing an active non-unconfined seccomp profile and AppArmor or SELinux.
3. Capacity for the fixed validator limits (1 GiB memory, 1 CPU, 64 PIDs, 64 MiB scratch tmpfs) plus the host application/daemon overhead.
4. A clean checkout of the exact integration revision being accepted.
5. An owner-approved cost review for the host, storage, image downloads and any recurring charge.

**Trust boundary:** the process invoking Docker has daemon-control authority. Access to a Docker daemon/socket is highly privileged and can affect the host. Keep the acceptance host isolated from the API/worker and unrelated credentials. Do not mount the host Docker socket into a general-purpose application container. Do not run this profile for untrusted public pull-request code.

The host must remain separately paused from any worker/provider deployment. Passing this script does not grant the application access to the Docker daemon.

## Owner-run procedure

Run from the repository root on the dedicated Linux target host. Use an isolated Python virtual environment.

```bash
git status --short
git rev-parse HEAD
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
docker version
docker info --format 'server={{.ServerVersion}}; driver={{.Driver}}; security={{json .SecurityOptions}}'
docker build --pull --file Dockerfile.validator --tag ai-ecosystem-validator:owner-target-host .
export PROPOSAL_SANDBOX_IMAGE_REF="$(docker image inspect --format '{{.Id}}' ai-ecosystem-validator:owner-target-host)"
export OCI_ACCEPTANCE_SCOPE=owner-target-host
python scripts/smoke_test_oci_sandbox.py
```

The script independently refuses modified, staged, or untracked checkout files. It uses the Git HEAD commit as the source identity and, when `GITHUB_SHA` is present, requires it to match. Ignored generated files such as `*.egg-info/` remain allowed.

The Docker build downloads the base image and build dependencies when they are not cached; this phase may require network access. The actual validator containers use `--network=none`. The validator image is built locally and is not pushed to a registry. The image remains in the host's local Docker cache after the run; the script removes only its temporary containers and snapshot.

## Expected evidence

The JSON output must report:

- `acceptance_scope: owner-target-host`
- `source_tree_clean: true` and the exact 40-character Git source SHA
- immutable local image ID and snapshot manifest SHA-256
- four fixed steps: compile, lint, format and focused tests
- exit code 0 for each step, no timeout/truncation, and `cleanup_verified: true` for every container
- `result: passed`, `failure_code: null`, `network_disabled: true`, and `source_mount_read_only: true`
- `production_sandbox_flags_changed: false`

Retain the redacted JSON and exact commit SHA as acceptance evidence. Do not publish hostnames, IP addresses, credentials, environment dumps or private infrastructure identifiers.

## Failure handling

Any daemon security mismatch, source-tree change, image digest mismatch, container-policy mismatch, command failure, timeout, output overflow or uncertain cleanup is a failed acceptance. Do not bypass it by running commands on the host. Inspect the stable failure code, correct the host/configuration, and rerun against a clean checkout.

If the script reports a cleanup failure, treat the host as not accepted until all generated containers are accounted for. Do not reuse the runtime for proposal execution.

## What a pass does not authorize

A pass is evidence that this fixed validator profile ran inside correctly constrained, disposable Docker containers on this particular host. It does not prove production uptime, restart/recovery, long-running queue behavior, multi-tenant isolation, provider connectivity, or end-to-end task execution. It does not enable the proposal-validation service.

Keep:

```text
PROPOSAL_SANDBOX_ENABLED=false
PROPOSAL_SANDBOX_SECURITY_ATTESTED=false
DEMO_MODE=true
PROVIDER_CONNECTIVITY_CANARY_ENABLED=false
```

The API/worker deployment and a separate owner-approved cost/network/security review remain required before any production service or agent-generated code can run.

## Hosted CI validation (1 December 2026)

- [Real OCI sandbox smoke #31](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46683158729) on source commit `93c32fac3f1d01c8f4663d4ea5c09259e2605ab6`: **passed**. The report recorded `acceptance_scope=github-hosted`, `source_tree_clean=true`, `result=passed`, `failure_code=null`, four exit-code-0 steps, and cleanup verified for all four containers. Focused Ruff findings: **0**.
- [Stage 48E validation #59](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46683641247) on commit `9f0e2241`: all three jobs passed. Ubuntu full suite **1,743 passed**; Ubuntu proposal/security **221 passed**; Windows Stage 48E focused **20 passed**; Windows Ollama adapter **37 passed**; Windows broader proposal/security **225 passed**. One non-failing Starlette/httpx TestClient deprecation warning remained in each pytest job.

The five new source-provenance tests cover a clean HEAD matching the declared SHA, modified tracked files, untracked files, a mismatched CI SHA, and ignored generated `*.egg-info/` artifacts. The script itself is additionally checked by the real-Docker fixed format/lint steps.

These runs validate the reusable harness and its source provenance controls on hosted runners. They do **not** constitute acceptance of the owner's future execution host; that host has not been selected or tested.
