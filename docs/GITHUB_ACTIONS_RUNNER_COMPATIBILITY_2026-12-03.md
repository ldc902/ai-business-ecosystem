# GitHub Actions Runner Compatibility (2026-12-03)

## Scope

This maintenance change keeps the repository's current GitHub-hosted runner model and build behavior while moving workflow actions off the deprecated Node.js 20 action runtime.

## Runtime evidence

The latest recorded CI run used GitHub-hosted Ubuntu and runner version `2.338.2`. The run completed checkout, Python setup, compilation, and tests successfully, but the runner emitted a warning that `actions/checkout@v4` and `actions/setup-python@v5` were being forced from Node.js 20 to Node.js 24.

The Node.js 24 action releases require runner version `2.327.1` or later. The observed runner version is above that minimum.

## Workflow updates

- `actions/checkout@v4` → `actions/checkout@v7`
- `actions/setup-python@v5` → `actions/setup-python@v7`
- `actions/upload-artifact@v4` → `actions/upload-artifact@v7`

The SHA-pinned GitHub-owned `actions/upload-artifact` reference already used by `static-site-package.yml` is preserved.

Python test versions, build commands, trigger conditions, artifact names, and upload paths are unchanged.

## Security compatibility

- Existing workflows use GitHub-maintained actions under the `actions` organization; the repository's Actions policy permits GitHub-created actions.
- Current workflows declare `permissions: contents: read`. This matches the repository-wide read-only `GITHUB_TOKEN` default.
- The build steps upload workflow artifacts through `actions/upload-artifact`; no repository-content write permission or pull-request write permission is added.
- Product-package artifacts with an explicit `retention-days: 14` remain 14-day artifacts. The repository-wide artifact/log retention default is 30 days for workflows that do not set a shorter value.
- The workflow approval requirement for first-time contributors remains unchanged.

## Validation

The pull request targets `main` so GitHub Actions can run the CI matrix and the affected product-package smoke-test workflows. No runner, secret, deployment, or repository visibility settings are changed by this PR.

## Upstream references

- https://github.com/actions/checkout/releases
- https://github.com/actions/setup-python/releases
- https://github.com/actions/upload-artifact/releases
- https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository
