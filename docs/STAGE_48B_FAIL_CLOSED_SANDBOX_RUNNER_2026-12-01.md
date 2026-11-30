# Stage 48B — fail-closed OCI proposal validation launcher

**Date:** 1 December 2026  
**Branch:** feat/ecosystem-bootstrap-integration  
**Status:** launcher implemented and committed; mocked launcher tests and focused regression selection pass; real-host sandbox acceptance remains blocked.

## Scope

This substage adds a host-side runner for the fixed, repository-owned validation profile. It is not connected to the proposal API, worker, or queue, and it does not prepare or materialize a proposal workspace. The caller must supply a disposable, allowlisted snapshot from a separate trusted materializer.

### Fixed validator profile

1. Python compile check: `python -m compileall -q src tests scripts`
2. Ruff lint: `python -m ruff check src tests scripts`
3. Ruff format check: `python -m ruff format --check src tests scripts`
4. Pytest: `python -m pytest -q -p no:cacheprovider`

The model cannot select commands, arguments, shell strings, environment variables, mounts, runtime flags, or image references. Every command runs in a new container. Execution stops after the first failed step.

### Runtime restrictions requested by the launcher

- Immutable SHA-256 image reference; the local runtime image inspect response must contain the exact repository digest before container creation.
- `--network=none`; no host network or network namespace sharing.
- Read-only container root and read-only bind mount of the supplied workspace.
- Non-root numeric UID/GID; all Linux capabilities dropped; no-new-privileges.
- Runtime default seccomp profile (no custom unreviewed profile supplied).
- Cgroup/runtime limits for memory, swap, CPU, PIDs, file descriptors, tmpfs, wall time, and output bytes.
- A bounded `/tmp` tmpfs with `noexec,nosuid,nodev`; minimal environment without inherited host secrets or runtime variables.
- Argument-array subprocess invocation with no shell; per-control and per-step timeouts; whole CLI process-group termination on timeout/output overflow.
- Unique container names and explicit force-remove plus a second visibility check. Cleanup uncertainty overrides any successful command result.

Execution is disabled by default and separately requires a trusted `security_attested` configuration flag. This flag is an operator-controlled deployment gate, not proof that the current host passed acceptance. The runner must not be enabled until real-host tests verify the exact runtime and image.

## Validation evidence

On the recovered local Linux/Python 3.13.5 workspace:

- `python -m compileall -q src/ai_company/proposal_sandbox.py tests/test_proposal_sandbox.py`: **exit 0**.
- `python -m pytest -q tests/test_proposal_sandbox.py`: **20 passed** (fake OCI CLI only).
- Focused proposal/security integration selection across eight test modules: **106 passed**.

The mocked tests exercise disabled-by-default and attestation gates, digest mismatch, fixed command profile, create arguments, cleanup, malformed container IDs, command failure, output overflow, timeouts, invalid workspace/hash inputs, and runtime-control failures. They do not execute a container and do not prove network, cgroup, seccomp, filesystem, or process isolation.

Ruff was not run because its executable is unavailable in this workspace. GitHub Actions was not triggered.

## Exact GitHub read-back

The implementation and its dedicated mocked test file were fetched back from the integration branch:

| File | Git blob SHA |
|---|---|
| `src/ai_company/proposal_sandbox.py` | `e519c3f6b8dcb2d8c529f61bb71581c0d917b928` |
| `tests/test_proposal_sandbox.py` | `501bb8d74d0f61f06ce43fab1ceca8ef7e119c49` |

These hashes match the local Git blob hashes for the exact files that were tested.

## Verified blocker and non-capabilities

The current engineering host has no Docker, Podman, or alternate OCI/container runtime available. Its network namespace probe fails: `unshare -n true` exits 1 with `Operation not permitted`. Consequently, no real container execution or isolation acceptance test was performed.

This substage does **not** include:

- A trusted Git source-to-workspace materializer or allowlist copier.
- An image build pipeline, provenance attestation, or signed validator image.
- Proof of network denial, seccomp/cgroup enforcement, filesystem isolation, escape resistance, or cleanup against a real runtime.
- API/queue/worker integration, proposal state transitions, owner acceptance, or validation report signing.
- Applying patches or copying changes back into a product repository.

No proposal was run on the host, no provider was called, no CI workflow was started, and no paid service was provisioned.

## Next

**Stage 48C — trusted disposable snapshot materializer.** Build an allowlist-only workspace from the exact proposal source commit and verified proposal manifest. Reject symlinks, hard links, path traversal, case collisions, protected/secret/control-plane paths, binary files, and size/count overages. The snapshot must exclude `.git`, credentials, local databases, caches, and host artifacts. It must be disposable and never copied back.

After 48C, real sandbox acceptance still requires a target host with an installed runtime, an owner-maintained immutable image, and independent proof of network denial, cgroup limits, seccomp, read-only mounts, non-root identity, escape resistance, and cleanup. Until then execution must remain disabled.
