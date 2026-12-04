# Stage 103 — governed development task and patch contracts

**Date:** 5 December 2026  
**Base:** `f41ab9e47a211de42d4bad2605eb21d41cab0a36` (Stage 102 / PR #194)  
**Scope:** pure task, dependency, write-scope and patch-manifest contracts only

## Purpose

Restore a small, reviewable part of the previously developed four-role engineering foundation without importing the obsolete integration branch or activating any provider. This stage establishes the contract that later coordinator, implementer, test-engineer and reviewer stages must obey.

## Implemented

- Four explicit roles: `architect`, `implementer`, `test_engineer` and `reviewer`.
- Architect/reviewer are read-only; implementers can propose only create/modify changes inside an explicit allowlist; test engineers can propose only under `tests/`.
- Deterministic dependency DAG layering with missing-dependency, duplicate-ID and cycle rejection.
- Path rules block traversal, secrets, private keys, database/runtime state and backups, dependency/repository-control files, provider/runtime/credential/approval/worker/validation control-plane files, owner directives/checkpoints and protected regression suites.
- Portable path validation rejects control characters, non-NFC Unicode aliases, Windows-incompatible names and reserved Windows device names to prevent cross-platform path aliasing.
- Writable roles require an explicit allowlist. Immutable file-manifest records are bounded to 1 MB per file, 5 MB total and 50 files; case-folded path collisions and file/directory prefix collisions are rejected.

## Safety boundary

This stage is a pure validation library. It has no provider client, credentials, prompt dispatch, filesystem writer, shell, test executor, GitHub mutation, merge or deployment capability. A valid patch manifest is **not** an applied patch, successful test, review approval or permission to modify the live repository.

The new development package is itself protected from model-agent write scopes. Changes to this package, provider controls, runtime, credentials, workspace reader, provenance verifier or other control-plane modules remain owner-maintained code and require ordinary independent engineering review.

## Acceptance for this stage

- Exact-head CI must pass on Ubuntu/macOS/Windows with Python 3.11/3.12.
- Contract tests must reject path traversal, protected paths, control characters, Unicode aliases, Windows reserved names, broad write scopes, duplicate/case-colliding paths, file/directory prefix collisions, missing allowlists, protected owner documents, database/private-key files, invalid roles and cyclic task graphs.
- No model/provider/network call or durable task was created by this change.

## Not yet operational

This stage does not implement an orchestrator, durable proposal store, provider routing, disposable worktree, OCI sandbox, test execution, GitHub PR automation or autonomous repository writes. Those are separate stages and remain gated until their own security and operational acceptance evidence exists.


## CI compatibility correction

The 2026-12-05 CI run resolved FastAPI 0.165.1 from the prior open-ended dependency range. Its new telemetry middleware called the installed OpenTelemetry API with an incompatible `get_logger` signature, causing widespread API-test failures and a loopback startup timeout. The runtime dependency is now constrained to the FastAPI 0.115 minor line pending a deliberate telemetry compatibility upgrade. This avoids accepting an unverified future major/minor behavior in the control-plane API.

The same run also exposed two Stage 103 contract-test defects: the requirements/constraints filename regex was over-escaped, and the owner-document assertion expected a narrower error message than the validator's actual fail-closed response. Both are corrected in the source/test changes.
