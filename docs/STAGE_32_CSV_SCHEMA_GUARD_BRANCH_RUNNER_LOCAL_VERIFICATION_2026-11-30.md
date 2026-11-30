# Stage 32 — CSV Schema Guard branch runner local verification (2026-11-30)

## Scope

This is a targeted local verification of the branch-only POSIX scheduled-runner change introduced in PR #111. It does not replace the hosted Python 3.11/3.12 CI matrix, and it does not validate the PowerShell runner on Windows.

The tested source and test files were fetched from the PR branch in this verification session:

- Branch: `feat/persistent-product-portfolio-registry`
- POSIX runner blob SHA: `c388e17a63254849e140f72538dcd7fdc0180eac`
- POSIX runner SHA-256 of fetched bytes: `125f36d83b656a42bc774e0e8f79321a5f27a3d79d7db9028645cfdef38fe888`
- Test file blob SHA: `6ce315e422f9ec39ea2c4226d734acfc3809166c`
- Test file SHA-256 of fetched bytes: `1560473c7e190d7f0788657faf5a3663f1ab2dab3458d1b14bfda5fbee3bc520`

## Test execution

Environment:

- Linux x86_64
- Python 3.13.5
- pytest 9.0.2
- GNU Bash 5.2.37

The exact branch test file was placed at `tests/test_csv_schema_guard_runners.py`, and the exact branch POSIX runner was placed at `products/csv-schema-guard/run_csv_schema_guard.sh` in an isolated scratch test tree. Command:

```bash
python -m pytest -q tests/test_csv_schema_guard_runners.py
```

Observed result: **3 passed in 0.05s**.

The three tests cover:

1. The explicit `CSV_SCHEMA_GUARD_BIN` virtual-environment executable is selected, arguments are forwarded, and CLI exit code 1 is preserved.
2. A non-executable override returns exit code 2 with a controlled diagnostic.
3. An incorrect argument count returns exit code 2 with usage guidance.

This confirms those three test definitions pass under Python 3.13.5/Linux. It does not establish compatibility on every POSIX operating system or execute any other repository test module.

## Integration smoke test against the released CLI

The same branch POSIX runner was then executed against the `csv-schema-guard` CLI installed in the previously verified clean virtual environment from the main-branch 0.1.0 wheel. Inputs were only the committed synthetic fixtures:

- Unchanged: `sample_baseline.csv` compared with `sample_baseline.schema.json`
- Drift: `sample_changed.csv` compared with `sample_baseline.schema.json`

Observed results:

| Case | Exit code | Report status |
|---|---:|---|
| Synthetic drift fixture | 1 | `drift_detected` |
| Unchanged synthetic fixture | 0 | `no_material_drift` |
| Non-existent executable override | 2 | No report; rejected before CLI execution |

The runner created two distinct report files without overwriting either one:

- Drift report SHA-256: `e9866d475e8f12481a8f0d7ed28ef5ea071507a5792fcdf5c71b07e48a43b925`
- Unchanged report SHA-256: `c6ee2add368e49852f3e060fed37a61b74495fbcd4fc4f8b4c3364870a1e97c0`

Both reports contain only the synthetic fixture names and aggregate schema findings. No buyer data was used.

## What remains unverified

- The PowerShell runner's `-ExecutablePath` behavior was not executed: neither `pwsh` nor Windows PowerShell is installed in this Linux environment.
- The full repository pytest suite was not run.
- Hosted GitHub Actions PR jobs still stop before runner allocation under the account-level Actions issue tracked in #102. That is not a code-level test failure, and no hosted test pass is claimed.
- No Windows Task Scheduler job was created or run.
- No customer CSV, credentials, remote machine or paid service was used.

## Release and branch boundary

The tested CLI was the already verified main-branch `0.1.0` build. The `-ExecutablePath` and `CSV_SCHEMA_GUARD_BIN` overrides are changes on PR #111 and are not included in the main-branch release artifact. Do not advertise those override options as part of 0.1.0 or mix branch scripts with a different product version without retesting the complete package.

PR #111 remains Draft and unmerged. The local runner tests add useful evidence but do not remove the hosted-CI, Windows validation, review or owner-approval gates. No buyer contact, proposal submission, contract or revenue is claimed.
