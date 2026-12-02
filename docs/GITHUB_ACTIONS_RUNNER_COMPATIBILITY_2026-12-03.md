# GitHub Actions Runner Compatibility and Supply-Chain Controls (2026-12-03)

## Current hosted-runner evidence

The latest pre-change CI run recorded GitHub-hosted Ubuntu with Actions runner version `2.338.2`. It completed checkout, Python setup, compilation, and the test suite. The run emitted a Node.js 20 deprecation warning for the old `actions/checkout@v4` and `actions/setup-python@v5` references, explaining that the runner was forcing them to execute on Node.js 24.

The Node.js 24 action releases require Actions runner `2.327.1` or later. The observed runner `2.338.2` satisfies that minimum by 11 minor releases.

## Immutable action pins

The workflows pin each GitHub-maintained action to a complete 40-character commit SHA instead of a mutable major tag:

| Action | Release | Immutable commit |
|---|---|---|
| `actions/checkout` | `v7.0.1` | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| `actions/setup-python` | `v7.1.0` | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` |
| `actions/upload-artifact` | `v7.0.2` | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |

All three upstream GitHub commit objects report a valid verified GitHub signature. Their `action.yml` manifests declare `runs.using: node24`.

## Credential handling

Every checkout step sets:

```yaml
with:
  persist-credentials: false
```

No workflow runs authenticated Git operations after checkout. Disabling credential persistence keeps the checkout token out of the local Git configuration for later build and test steps.

## Compatibility with repository Actions settings

- All referenced actions are created by GitHub under the `actions` organization and remain allowed by the repository's GitHub-created-actions policy.
- All workflows retain `permissions: contents: read`, matching the repository's default read-only `GITHUB_TOKEN` permission.
- No workflow requests repository write or pull-request write permissions.
- Product artifact uploads use the GitHub-maintained upload action and do not require repository-content write permissions.
- Existing artifact names, paths, workflow triggers, test matrix versions, build commands, and artifact-specific retention overrides remain unchanged.
- The 30-day repository-level artifact/log retention default remains in force where a workflow does not specify a shorter duration.

## Validation status

The pre-change Stage86 CI run passed 1,153 tests on Python 3.11 and 1,153 tests on Python 3.12. It predates these changes and does not validate the updated action pins.

The CI workflow includes a manual `workflow_dispatch` trigger for future operator-triggered runs. GitHub only exposes this trigger after the workflow file containing it is present on the default branch, so this control is not available to dispatch the current draft PR while the change is unmerged. The initial `opened` and subsequent `synchronize` events for the current PR did not produce a native GitHub Actions run; the Actions page showed no approval/restriction banner. The PR must therefore remain unvalidated until a native CI run is produced. After this trigger has reached the default branch, maintainers can select a feature branch and run the CI matrix manually.

## Upstream release references

- https://github.com/actions/checkout/releases/tag/v7.0.1
- https://github.com/actions/setup-python/releases/tag/v7.1.0
- https://github.com/actions/upload-artifact/releases/tag/v7.0.2
- https://github.com/actions/runner/releases/tag/v2.327.1
