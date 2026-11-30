# Stage 47.4a — read-only source-bound proposal diff engine

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** implemented, locally validated, committed, and verified by GitHub blob read-back.

## Scope

This substage adds a local review engine that compares immutable proposal content with the exact Git source commit recorded in the proposal artifact. It returns bounded unified-diff text and does not alter the configured checkout.

The repository checkout mapping is supplied to the class by trusted server-side configuration and keyed by the repository URL stored in the proposal. The caller cannot choose a filesystem path. The engine does not clone, fetch, checkout, create a worktree, or write into a repository.

## Read-only source resolution

The engine uses only Git object-inspection commands:

- `git rev-parse --show-toplevel` to verify that the configured directory is the worktree root;
- `git rev-parse --verify <full-sha>^{commit}` to verify that the exact stored source commit exists;
- `git ls-tree` with a literal pathspec to resolve the path at that commit;
- `git cat-file -s` and `git cat-file blob` to inspect regular-file blobs.

The subprocess environment removes inherited `GIT_*` variables that could redirect object or worktree lookup, disables replace refs and optional locks, and uses a bounded command timeout. It does not invoke Git network operations.

## Fail-closed boundaries

- The source SHA must be a full lowercase 40-character commit SHA and must resolve to itself.
- A missing trusted checkout or missing source commit fails closed.
- `create` must target a path absent from the pinned source tree; `modify` must target a path present there.
- Only regular file blobs are accepted. Symlinks, submodules, binary/non-UTF-8 files, and text containing NUL bytes are rejected.
- Source files are limited to 1 MB. Proposed files are independently limited by the existing development contract to 1 MB.
- Proposal paths are revalidated, must be unique, and cannot contain control characters.
- Proposed bytes, UTF-8 lengths, operation, and manifest hashes are checked before comparison.
- The returned diff body is capped at 65,536 bytes by default, with explicit total/returned byte counts and truncation flags.
- Unsupported operations, including deletion, are rejected.

The diff builder is not connected to the API in this substage. There is no patch-apply function, repository writer, test runner for proposed code, shell authority, provider dispatch, or deployment path.

## Local validation

Executed against the project workspace:

- `python -m pytest -q tests/test_proposal_diff.py`: **9 passed**.
- `python -m compileall -q src/ai_company/proposal_diff.py tests/test_proposal_diff.py`: **exit 0**.

The tests cover exact source-SHA binding, creation and modification semantics, unchanged checkout/worktree state, missing trusted checkout, stale source commit, symlink/submodule rejection, binary and NUL-byte rejection, bounded output, Git environment redirection, literal Git pathspec handling, and control characters in paths.

## Exact GitHub read-back

After committing, both files were fetched from the integration branch. Their Git blob hashes match the locally tested files exactly:

| File | Git blob SHA |
|---|---|
| `src/ai_company/proposal_diff.py` | `c5837ea8131029911cfcb07728f022bbae321a9c` |
| `tests/test_proposal_diff.py` | `b00795eb5669865bf29c5cc7b36d3920c8edc8e0` |

The two commits are:

- Source: `66993c91d64e85bc26abff73a7aa980c1cfde02e` (final formatting/hardening commit)
- Tests: `123b7440155d8fbebab1de078c8f9648802fb7c9`

## Limitations and next step

This is a local diff engine, not yet an owner-facing feature. It requires the application to supply a trusted mapping from repository URL to an existing local Git checkout containing the exact commit. There is no automatic clone/fetch, checkout provisioning, or API wiring yet. The 65,536-byte cap limits returned preview data; this substage does not claim OS-level resource isolation.

**Next: Stage 47.4b — owner-only diff review API and server-side checkout configuration.** The route must reuse the existing owner-admin authentication, must not accept a caller-selected checkout path, and must expose only the bounded diff result. It must remain read-only. Stage 48's OS-enforced networkless sandbox is still required before any proposal can be executed or validated as code.
