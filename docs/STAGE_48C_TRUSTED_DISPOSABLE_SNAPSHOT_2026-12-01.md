# Stage 48C — trusted disposable proposal snapshot materializer

**Date:** 1 December 2026  
**Branch:** feat/ecosystem-bootstrap-integration  
**Status:** source and test files are restored as ordinary Python modules on the integration branch (commit `42a8b43d120ad9f2e380af18ebcc21311feb3bb0`) with Git blob IDs identical to the archived/local originals. Compilation and the focused nine-module selection pass locally (102 tests). The materializer is not yet wired into the validator API/worker.

## Purpose

Build a trusted, allowlist-only snapshot from the exact product source commit and an immutable proposal artifact. The snapshot is disposable: it must never be copied back into the source checkout. It is the handoff boundary between proposal review and the Stage 48B OCI validator.

## Implemented prototype

`ProposalSnapshotMaterializer`:

- Uses an owner-configured map from canonical repository URL to an absolute trusted local checkout; refuses missing checkout, symlink checkout, non-worktree root, stale source commit, or product branch/head mismatch.
- Reads the exact pinned Git commit via read-only Git object/tree commands; does not copy the live working tree or untracked files.
- Copies only tracked regular files beneath `src/`, `tests/`, `scripts/`, plus `pyproject.toml`. It excludes `.git`, GitHub metadata, virtual environments, caches, build outputs, secrets, credentials, local databases, and host artifacts.
- Rejects traversal/absolute/Windows-unsafe paths, reserved/generated segments, secret-like names/suffixes, case-folding collisions, symlinks, submodules, non-regular entries, non-UTF-8 paths, per-file overages, and total file/byte overages.
- Revalidates proposal task/path allowlist and manifest/content SHA-256 plus byte counts before creating files.
- Enforces create-versus-modify semantics against the exact source tree and rejects path-prefix collisions, binary or non-UTF-8 modified sources, and NUL-containing source text.
- Writes into a fresh private `0700` temporary directory beneath an owner-configured private root, uses exclusive/no-follow file creation, freezes the completed tree to read-only permissions for the non-root validator UID, and removes it on failure or explicit cleanup.

Limits in this prototype: 10,000 tracked files; 10 MiB maximum per source file; 50 MiB aggregate source/snapshot bytes; modified source text capped at 1 MiB. These are conservative software bounds, not proof of OS isolation.

## Validation evidence

Recovered workspace: Linux, Python 3.13.5.

- `python -m compileall -q src/ai_company/proposal_snapshot.py tests/test_proposal_snapshot.py`: **exit 0**.
- Focused nine-module regression selection: **102 passed in 6.20 seconds**:
  - `test_proposal_snapshot.py`
  - `test_proposal_sandbox.py`
  - `test_proposal_artifacts.py`
  - `test_proposal_handoff.py`
  - `test_proposal_diff.py`
  - `test_proposal_review_api.py`
  - `test_portfolio_api.py`
  - `test_development_contracts.py`
  - `test_development_orchestrator.py`


- After restoration, GitHub read-back verified the exact source/test blob IDs: `c4f3011d65a91b82d27231709e96c68df1c85b21` and `6064a47b52f17248acc9432c9d733a1af237add5`.
- The recovered workspace's nine test modules and nine directly relevant implementation modules were each compared with GitHub blob IDs; all 18 matched the integration branch. This supports the focused local run, but is not a full repository or hosted CI run.

These tests use temporary Git repositories and local fixtures. They do not validate a live product checkout, invoke Docker/Podman, prove a network boundary, or run a proposal through the worker.

## Durable archive and hash evidence

The exact source and test files are preserved in:

`artifacts/stage48c-snapshot-materializer-source-tests.zip`

- ZIP size: 10,195 bytes.
- ZIP SHA-256: `fc3c431d20207018e1ce8ad926c4a73db0702b2428d12638c13c8d7dc43e1962`.
- ZIP Git blob SHA: `330e0d099e8ed4d0747cec0223effad98ad2a723`.
- Source file: 25,201 bytes; local Git blob SHA `c4f3011d65a91b82d27231709e96c68df1c85b21`.
- Test file: 14,726 bytes; local Git blob SHA `6064a47b52f17248acc9432c9d733a1af237add5`.
- Archive was added in commit `53e718f86ea824b23c720281b76962261ca54ae9`; tree read-back confirms the archive path, blob SHA, and 10,195-byte size.

An incomplete Python file transfer was removed from the branch in commit `463b8e846e70f0a6a976e0e98583abe4672c0b29`. The complete source/test pair has now been restored as normal tracked files in commit `42a8b43d120ad9f2e380af18ebcc21311feb3bb0`; GitHub read-back confirms both original blob IDs exactly.

## Boundaries and remaining work

- This stage does not execute proposals, modify product repositories, apply patches, or copy files back.
- No API route, worker transition, or Stage 48B OCI command invokes this materializer yet.
- The workspace contains other unrelated uncommitted local changes. They were not included in the archive or GitHub commits.
- Real OCI isolation remains blocked as recorded in Stage 48A: no Docker/Podman runtime on this engineering host, and `unshare -n` is denied. The materializer does not change that status.

## Next

**Stage 48D:** implement a narrow owner-only orchestration boundary that materializes the snapshot, invokes only the fixed Stage 48B validator profile, records source/artifact/manifest/validator identity and output hashes, and guarantees cleanup. Keep the default disabled and fail closed; real OCI execution remains blocked until real-host security acceptance is complete.
