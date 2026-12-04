# Stage 101 — Enforce Source Preflight at the Bootstrap Boundary

Date: 2026-12-04

## Problem

Stage 100 added a source-scope preflight to `ai-ecosystem-local-run` before model checks,
database creation, bootstrap, and durable work creation. However,
`ai-ecosystem-local-bootstrap` is also an independently installed CLI entry point.

A caller could invoke the bootstrap CLI directly with a syntactically valid but incorrect
branch/SHA or an unavailable source path. Before this stage, the bootstrap command configured
agents and credentials and created a product, work item, owner goal, assignment, durable
queue item, and planned run without independently proving that the declared source scope
existed at the exact current checkout.

## Changes

- Discover the Git repository root from the current working directory while stripping all inherited `GIT_*` environment overrides (`GIT_DIR`, `GIT_WORK_TREE`, alternate config injection, and related redirection).
- Reuse `GitWorkspaceReader` to verify the exact current branch and full commit SHA and
  read the selected source paths from pinned Git objects.
- Reuse Stage 186's `isolated_git_environment()` for bootstrap's initial Git discovery, so
  the root/branch/SHA lookup cannot be redirected by inherited Git environment variables.
- Accept the same bounded line selectors as Stage 100:
  `src/module.py#L20-L85`.
- Enforce the local CLI limit of 1–10 selectors and a 240-character selector limit.
- Perform preflight before `get_settings`, database initialization, agent configuration,
  credential rotation/issuance, product/work-item/goal creation, assignments, or queue writes.
- Fail closed with a credential-free diagnostic if the checkout, source path, selector,
  provenance, encoding, or reader limits are invalid.
- Report only selected file count and excerpt byte count; never print source contents.

The existing `local-run` preflight remains in place because it runs even earlier, before
Ollama model identity checks and database-directory creation. The bootstrap preflight is a
second trust-boundary check for direct callers, not a replacement for the outer preflight.

## Validation plan

- Successful direct bootstrap with a bounded selector against a real temporary Git repository.
- Rejection of a mismatched branch before database creation or credentials are printed.
- Rejection of a missing tracked source path before database creation or credentials are printed.
- Rejection of `GIT_DIR`/`GIT_WORK_TREE` redirection when resolving the current checkout root and identity.
- Retain existing exact work-item binding, credential hashing, and durable queue assertions.
- Run focused local bootstrap, workspace reader, and local stack tests, then full validation.

## Resource and safety considerations

This adds one bounded local Git read when the bootstrap command is called directly. Under
`local-run`, the same scope is read by the outer preflight, bootstrap preflight, and later
runtime source reader. These reads are intentional: each boundary independently validates
the exact source rather than trusting a mutable preflight result or persisting source bytes
in the durable queue.

All Stage 100 limits remain in force: 8 KiB per complete file or excerpt, 256 KiB maximum
blob inspected for a ranged selector, 500 selected lines, 24 KiB aggregate excerpt bytes,
12 expanded files maximum, and the 30-second shared Git-read deadline.

This stage does not call Ollama, invoke provider dispatch, execute generated code, change
production state, publish content, create public releases, merge PRs, or deploy services.
