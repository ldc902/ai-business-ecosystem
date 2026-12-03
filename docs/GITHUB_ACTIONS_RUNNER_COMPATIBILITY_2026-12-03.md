# GitHub Actions Runner Compatibility and Supply-Chain Controls (2026-12-03)

## Hosted-runner evidence

The pre-update CI recorded GitHub-hosted runner version `2.338.2`. It emitted a Node.js 20 deprecation warning for older `actions/checkout@v4` and `actions/setup-python@v5` references and explained that GitHub was forcing them to run on Node.js 24. The Node 24 releases require Actions runner `2.327.1` or later; the observed hosted runner exceeded that minimum.

## Immutable action references

This PR updates six workflow files to use the verified immutable GitHub action commit references below:

| Action | Release | Immutable commit |
|---|---|---|
| `actions/checkout` | `v7.0.1` | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| `actions/setup-python` | `v7.1.0` | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` |
| `actions/upload-artifact` | `v7.0.2` | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |

Each commit object was checked against its corresponding upstream release tag; the tag resolves directly to the same commit, and GitHub reports a valid verified signature. Each corresponding `action.yml` manifest declares Node 24.

The six updated workflow files are:

- `.github/workflows/build-bank-ledger-reconciliation.yml`
- `.github/workflows/build-csv-quality-starter.yml`
- `.github/workflows/build-csv-schema-guard.yml`
- `.github/workflows/build-finance-ops-audit.yml`
- `.github/workflows/static-site-package.yml`
- `.github/workflows/verify-screening-deployment.yml`

The current-main CI workflow already used pinned checkout/setup-python/upload-artifact SHAs and `persist-credentials: false`; it also gained `workflow_dispatch` and the six-platform matrix through the creative-pack integration. This PR deliberately preserves that newer CI file rather than replacing it with the older branch copy.

## Checkout credential handling

Every checkout step in the six updated workflow files explicitly sets:

```yaml
with:
  persist-credentials: false
```

This prevents the checkout token from being persisted in the local Git configuration for subsequent build/test commands. The changes do not add authenticated Git commands.

## Permissions and workflow behavior

- Each of the six updated product/verification workflows retains its existing workflow-level `permissions: contents: read`.
- This patch adds no repository-content-write or pull-request-write permission.
- Existing build commands, product artifact contents, artifact names and retention periods are retained.
- The CI workflow's existing `workflow_dispatch`, platform matrix, procedural creative-pack render step and PR triggers remain unchanged.
- The separate signed-artifact attestation workflow keeps its independently scoped OIDC and attestation permissions; this PR does not modify that trust boundary.
- GitHub-hosted artifact upload remains conditional or scoped exactly as in each current workflow.

## Validation status

The historical pre-update CI result (1,153 passed on Python 3.11 and 1,153 on Python 3.12) predates this six-file reconciliation and is not evidence for the new head. A fresh PR run against the current `main` merge base must pass the six-platform Python matrix and CodeQL before merge. The CI workflow now includes `workflow_dispatch` on the default branch, so an operator can also dispatch the matrix against a selected branch when needed.

## Upstream release references

- https://github.com/actions/checkout/releases/tag/v7.0.1
- https://github.com/actions/setup-python/releases/tag/v7.1.0
- https://github.com/actions/upload-artifact/releases/tag/v7.0.2
- https://github.com/actions/runner/releases/tag/v2.327.1

## Integration checkpoint

This document was reconciled against current `main` after Stage 88–90, product recoveries #156/#158, consolidation audit #157 and creative-pack PR #153 were integrated. It intentionally does not overwrite the newer six-platform CI workflow or the existing signed-build attestation pipeline.
