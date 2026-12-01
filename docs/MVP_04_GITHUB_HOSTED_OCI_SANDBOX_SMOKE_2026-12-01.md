# MVP-04 — GitHub-hosted real-Docker sandbox smoke

**Date:** 1 December 2026  
**Branch:** feat/ecosystem-bootstrap-integration  
**Status:** Hosted Docker acceptance passed. Production execution-host acceptance remains open.

## Evidence

- Workflow: [Real OCI sandbox smoke #18](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46675429606)
- Source commit: e27b27443562fa6d0061a229900d5e9f3893177d
- Disposable runner: GitHub-hosted ubuntu-24.04
- Runtime: Docker
- Immutable local validator image ID: sha256:6934cde01514d1c148d34f6d9775d03d4265b1165559f0875f3de02c6fc1b018
- Source snapshot manifest SHA-256: ff19ae7ea4c6a14f6973fc559b1124168f322769c759388979c95cb993038625

The validator image was built on the runner and used by immutable image ID. It was not published to a registry. The workflow grants only contents: read, receives no application secrets, runs only on the integration branch, and uses a disposable VM.

## Fixed-profile result

The repository-owned SANDBOX_ACCEPTANCE_PROFILE ran four separate containers:

| Step | Exit code | Output bytes | Timeout | Truncated | Container removal verified |
|---|---:|---:|---|---|---|
| Compile | 0 | 0 | No | No | Yes |
| Ruff lint | 0 | 19 | No | No | Yes |
| Ruff format | 0 | 26 | No | No | Yes |
| Focused tests | 0 | 579 | No | No | Yes |

Run result: passed; four steps; no failure code.

## Controls observed

- Container networking: --network=none
- Source bind mount: read-only
- Container identity: configured non-root UID/GID (65532:65532)
- Capabilities: dropped
- Privilege escalation: no-new-privileges
- Resource controls: bounded PID count, memory, CPU and file descriptors
- Root filesystem: read-only
- Writable scratch: size-limited /tmp tmpfs with noexec,nosuid,nodev
- Test database: fixed DATABASE_PATH under /tmp, ephemeral to each container
- Cleanup: each container's removal verified; host snapshot thawed only for cleanup and then removed

The host-side smoke copies only Git-tracked files into a temporary snapshot, excludes .git, environments, caches, local data and .env*, rejects tracked symlinks, creates a deterministic manifest, and freezes the source tree before the read-only bind mount.

## Scope of what was tested

This smoke executes only repository-controlled validation commands: compilation, focused lint/format and focused snapshot/proposal-validation tests. Fake OCI executable tests remain in the normal Windows/Ubuntu regression matrix; they are not run inside the real container because their fixtures need executable temporary files, while this profile intentionally marks /tmp noexec.

The normal Stage 48E regression workflow #45 on the same source commit passed:
- Ubuntu full repository suite: 1,734 passed
- Ubuntu proposal/security regression: 217 passed
- Windows Stage 48E focused tests: 20 passed
- Windows broader proposal/security regressions: 220 passed

## What this does not authorize

This is real-Docker evidence from a disposable GitHub-hosted Linux VM. It is not production deployment or acceptance of the owner's intended long-running execution host. It does not attest to production daemon configuration, operational monitoring, durable infrastructure cleanup or availability of an approved target host.

The owner's earlier host inventory found no Docker/Podman installation and the attempted network-namespace check was denied by the operating system. The production execution host must be selected and independently pass the same isolation, resource, timeout, cleanup and recovery checks before proposal execution can be enabled.

Keep these configuration values false:

    PROPOSAL_SANDBOX_ENABLED=false
    PROPOSAL_SANDBOX_SECURITY_ATTESTED=false

No model-generated code was executed. No host-shell fallback is permitted. No cloud deployment or paid infrastructure was created by this work.

## Follow-up hardening — effective OCI policy inspection (1 December 2026)

**Accepted source/test commit:** `fc7d469b543b32be6d88607a8151b20cc7890486`

**Hosted verification:**
- [Real OCI sandbox smoke #29](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46680308652) — passed on a disposable GitHub-hosted `ubuntu-24.04` runner.
- [Stage 48E validation #56](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46680309206) — all three jobs passed on the same source commit.

The runner now checks the Docker daemon's reported security options before image/container use. It requires a non-unconfined seccomp profile and AppArmor or SELinux. After each container is created, but before its process starts, it reads the structured `docker inspect` JSON and rejects mismatches. The checked effective configuration includes:

- Network mode `none`, read-only root filesystem, and non-privileged execution.
- Container identity `65532:65532`; all Linux capabilities dropped; no added capabilities; `no-new-privileges:true`.
- PID ceiling 64; memory and memory-swap ceilings 1 GiB; CPU quota 1.0 CPU; `nofile` soft/hard limits 1,024.
- A single 64 MiB `/tmp` tmpfs with `noexec,nosuid,nodev`, and the repository snapshot bind-mounted at `/workspace` read-only.
- No unexpected additional mounts. A mismatch prevents validator startup; cleanup is still required and independently verified.

The fixed acceptance profile passed compile, focused Ruff lint, focused Ruff format, and focused snapshot/proposal-validation tests in four separate containers. Every container removal was verified, the run result was `passed`, and the focused Ruff check reported zero findings.

The regression run #56 passed:
- Ubuntu full repository suite: **1,738 passed**.
- Ubuntu proposal/security regression: **221 passed**.
- Windows Stage 48E focused tests: **20 passed**.
- Windows local Ollama adapter tests: **37 passed**.
- Windows broader proposal/security regression: **220 passed**.

This is stronger hosted-runner evidence than the original run #18, but it still does **not** accept the owner's intended long-running production execution host. Keep:

    PROPOSAL_SANDBOX_ENABLED=false
    PROPOSAL_SANDBOX_SECURITY_ATTESTED=false

No model-generated code was executed. No host-shell fallback, provider call, public deployment, paid infrastructure or production execution authority was added.
