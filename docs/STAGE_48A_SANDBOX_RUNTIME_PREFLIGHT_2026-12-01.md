# Stage 48A — sandbox runtime capability preflight

**Date:** 1 December 2026  
**Branch:** feat/ecosystem-bootstrap-integration  
**Status:** preflight completed; execution remains blocked in the current engineering environment.

## Purpose

Before implementing an execution adapter, verify that this environment can enforce the isolation required by Stage 45. A Python subprocess timeout alone is not a security boundary and must not be substituted for a networkless OS/container sandbox.

## Observed environment

The local engineering workspace reports:

- OS/kernel: Linux 6.18.57 x86_64.
- Available: unshare.
- Unavailable: docker, podman, nerdctl, bwrap, nsjail, and firejail.
- Network namespace probe: unshare -n true exits **1** with “unshare failed: Operation not permitted”.
- Visible cgroup v2 controllers include CPU, memory, and PIDs, but there is no available container runtime to apply and verify limits.

This describes only the environment used for this engineering session. It does not establish the capabilities of a future user-controlled or production host.

## Decision

**Do not execute a proposal in this environment.** There is no verified mechanism here to enforce network isolation, resource limits, a read-only container root, non-root identity, capabilities/seccomp, or whole-container cleanup.

In particular:

- Do not fall back to host Python, shell, or subprocess execution.
- Do not treat the existing source-relative diff reader as an execution sandbox.
- Do not claim that a fake CLI or mocked test proves OS isolation.
- Do not download or build a validator image during a proposal run.
- Keep proposal execution and validation disabled.

The Stage 47.4 diff API remains useful for read-only review and is independent of this blocker.

## Next implementation step

**Stage 48B — fail-closed OCI runner contract and launcher.** Implement the host-side adapter around an explicitly configured Docker/Podman-compatible runtime and an immutable owner-maintained image digest. Use a fixed repository-owned command profile, no network, read-only source mount, non-root identity, dropped capabilities, no-new-privileges, default/reviewed seccomp, resource and output limits, strict timeout, and verified container cleanup.

Unit tests may use a fake runtime executable to verify argument construction, input validation, timeout/error handling, output caps, and cleanup requests. Those tests must be labeled as mocked launcher tests, not sandbox security acceptance. Enablement requires a separate integration test on a host with an actual runtime, image digest, cgroup enforcement, network-denial proof, escape tests, and cleanup verification.

No owner action or paid infrastructure was initiated by this preflight.
