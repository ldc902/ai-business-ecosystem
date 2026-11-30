# Stage 31 — CSV Schema Guard 0.1.0 distribution verification (2026-11-30)

## Release artifact provenance

An existing successful main-branch distribution build was recovered and independently checked.

- Product package version: `0.1.0`
- Package metadata file: `products/csv-schema-guard/pyproject.toml`
- Source commit: `0c004fd40cdcfc44e1fc873086dc82c555b5a1db`
- GitHub Actions workflow: `.github/workflows/build-csv-schema-guard.yml`
- Workflow run: [46134552929](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46134552929)
- Build job: `140946835129`, success
- Build date: 28 November 2026
- Artifact name: `csv-schema-guard-0.1.0`
- Artifact ID: `15259246677`
- Artifact size: 20,215 bytes
- Artifact retention expiry shown by GitHub: 12 December 2026
- Artifact SHA-256: `5e8f68a9f20ca86e3e55d75afe0d91cb0efde09183ec1c76b7528ca94e773652`

All seven build steps completed successfully: checkout, Python setup, wheel build, isolated install/smoke test, source bundle creation and artifact upload.

The artifact ZIP contains:
- `csv_schema_guard-0.1.0-py3-none-any.whl` (8,144 bytes; SHA-256 `0a078a18ee61a48e791c7575f09a01a29f472291b82b4ef742ae7c277126958c`);
- `csv-schema-guard-source.zip` (13,019 bytes; SHA-256 `af0b183548e670f5066c3c2fda08d890438f20a57e1422eb188c61d2b8b38ec7`).

## Reconciliation against current main

The source commit used by the build was compared to current PR base/main SHA `b89d7702d79a8d066581e72b67483c7e21ea3fb1`. GitHub reports five commits ahead and 14 changed paths; the changed paths are documentation, templates and short-form listing files. No CSV Schema Guard product, source or package metadata path changed in that comparison.

The current main package metadata still declares version `0.1.0`, and its GitHub blob SHA is `32f2a8cc50734e11394556b662ddd8e3f6c72a99`. This supports using the recovered build for a first pilot while the unmerged feature branch remains separate.

## Independent local offline verification

The downloaded outer artifact SHA-256 matched the GitHub artifact digest exactly. It was extracted, and the wheel was installed with `pip --no-index --no-deps` inside a clean Python 3.13.5 virtual environment. No network package resolution was used.

Observed outcomes:
- CLI help: success.
- Baseline creation from the included synthetic known-good CSV: success.
- Unchanged fixture comparison: exit code **0**.
- Included changed fixture comparison: exit code **1** and report status `drift_detected`.
- Invalid/missing input comparison: exit code **2**.
- The main-artifact POSIX scheduled runner, with the venv bin directory on PATH: drift exit code **1**, unchanged exit code **0**.
- Two unique JSON reports were created by the scheduled runner; prior reports were not overwritten.

These are direct smoke-test observations from this local environment. The full repository pytest suite was **not** executed in this check. Windows Task Scheduler was not executed in this Linux runtime.

## Buyer handoff package

A buyer-oriented pilot kit was assembled separately in the ChatGPT conversation using:
- the exact verified main-branch artifact ZIP;
- a start guide whose PATH instructions match the 0.1.0 artifact's current scheduled-runner behavior;
- a release manifest containing artifact, wheel and source ZIP digests and the smoke-test outcomes.

The kit is not committed to Git because it is a generated distribution bundle; it was shared as a separate file. Kit filename: `csv-schema-guard-pilot-kit-0.1.0.zip`. Kit SHA-256: `78a761b8ea8ce18e5e48fc183ebab3b3ccab3d7bca6f8842fda1e7536e350637`. Verify the SHA-256 in its release manifest before using it.

## Important distinction: main release vs unmerged branch changes

PR #111 remains Draft and unmerged. Its newer runner changes add:
- PowerShell `-ExecutablePath`;
- POSIX `CSV_SCHEMA_GUARD_BIN`;
- regression tests for the POSIX override and exit-code forwarding;
- a more extensive buyer handoff guide.

Those newer runner changes are **not** included in the verified main-branch 0.1.0 artifact. The buyer kit therefore uses the PATH-based scheduling instructions that match the released runner. Do not mix the unmerged branch's override instructions into the released artifact.

## Remaining validation and commercial boundaries

- The main artifact's wheel build and smoke-test workflow passed.
- The comprehensive GitHub Actions pytest matrix for PR #111 still fails before runner allocation because of the account-level usage/billing block recorded in issue #102. Those pytest cases remain unexecuted.
- The branch-specific virtual-environment override tests remain unexecuted.
- No Windows Task Scheduler validation has been performed in this environment.
- No customer CSV or sensitive business data has been received or processed.
- No buyer has been contacted, no listing or proposal submitted, no funded contract or revenue is claimed.
- The USD 39 first-pilot price remains an experiment hypothesis, not a market-established rate.

The next commercial milestone is one owner-approved, buyer-funded, one-export/one-baseline/one-machine pilot using non-sensitive data. The buyer retains and operates its own files and scheduled task.
