# Stage 48E — local validation runbook

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Latest source/test baseline:** `96f6941f4fdb07cef4e14f8fd6ccb7a8e07e63b0`; **automated Windows/Ubuntu/full-suite workflow commit:** `5e46e6b0ab5978cb9b1a01f93df138f5145a8f8a`  
**Purpose:** execute the append-only validation journal, owner history API, and surrounding proposal/sandbox regressions without provider credentials, paid API usage, or real code execution.

This is an execution procedure, not a test result. The tests listed below have not been run against the target commit in this work session.

## 1. Safety and environment

1. Stop any manually launched local Uvicorn process with `Ctrl+C` before starting the test run. Do not run the tests in the server terminal.
2. Use the repository folder containing the target commit. The project supports Python 3.11 and later; use Python 3.11 or 3.12 for the project validation matrix.
3. Use the project's existing virtual environment. Do not edit `.env`, provider credentials, spend settings, database files, or sandbox flags for this validation.
4. No API key is needed. The selected tests use temporary SQLite databases, fake/mocked runtime boundaries, and synthetic data. They must not make provider requests or start an OCI container.
5. Keep `PROPOSAL_SANDBOX_ENABLED=false`, `PROPOSAL_SANDBOX_SECURITY_ATTESTED=false`, `DEMO_MODE=true`, and `PROVIDER_CONNECTIVITY_CANARY_ENABLED=false`.

From PowerShell, at the repository root:

```powershell
$ErrorActionPreference = "Stop"
python --version
python -m pytest --version
```

Confirm that the reported Python interpreter is from the intended project environment. If the repository is a ZIP extraction without `.git`, record the archive's source commit separately; do not claim a local Git SHA.

On Windows, if the `PYTHONPATH` environment variable points to a different checkout, clear it for the current PowerShell session before verifying imports:

```powershell
$env:PYTHONPATH = $null
python -c "import ai_company.proposal_snapshot as p; print(p.__file__)"
```

The printed path must be under the checkout being tested. Windows workspace-root test fixtures now provision explicit restricted NTFS DACLs through `tests/_windows_acl.py`, including the owner-scoped `OWNER RIGHTS` SID. Production accepts that SID only after verifying that the object's owner is the current process user; broad principals remain rejected. Do not substitute `chmod(0o700)` for ACL configuration.

If using a Git checkout, record the exact source:

```powershell
git branch --show-current
git rev-parse HEAD
```

The expected branch is `feat/ecosystem-bootstrap-integration`; the source/test fixture target is `7d61082d6d42c4880cb9ac79f5e7741f5483b494`. Later documentation-only commits do not change that source/test target; a later source or test commit requires rechecking the relevant files before treating this runbook as current.

## 2. Compile Stage 48E source and tests

```powershell
python -m compileall -q `
  src/ai_company/proposal_validation_ledger.py `
  src/ai_company/proposal_validation.py `
  src/ai_company/api.py `
  tests/test_proposal_validation_ledger.py `
  tests/test_proposal_validation.py `
  tests/test_proposal_validation_api.py
if ($LASTEXITCODE -ne 0) { throw "Stage 48E compileall failed: $LASTEXITCODE" }
```

Compilation checks syntax only. It does not demonstrate correct ledger transitions, API authentication, cleanup, or runtime isolation.

## 3. Run the Stage 48E focused tests

```powershell
$focused = @(
  "tests/test_proposal_validation_ledger.py",
  "tests/test_proposal_validation.py",
  "tests/test_proposal_validation_api.py"
)
python -m pytest -q -p no:cacheprovider @focused
if ($LASTEXITCODE -ne 0) { throw "Stage 48E focused tests failed: $LASTEXITCODE" }
```

This selection covers persistent run identity, ordered events, append-only UPDATE/DELETE rejection, invalid identity/payload rejection, incomplete attempts, terminal-state rejection, blocked requests, provenance mismatch, snapshot cleanup, validator cleanup, and owner-only history endpoints.

## 4. Run the broader proposal/security regression selection

Only after the focused selection completes successfully:

```powershell
$regression = @(
  "tests/test_api_security.py",
  "tests/test_config_security.py",
  "tests/test_proposal_validation_config.py",
  "tests/test_proposal_snapshot.py",
  "tests/test_proposal_sandbox.py",
  "tests/test_proposal_artifacts.py",
  "tests/test_proposal_handoff.py",
  "tests/test_proposal_diff.py",
  "tests/test_proposal_review_api.py",
  "tests/test_proposal_validation_ledger.py",
  "tests/test_proposal_validation.py",
  "tests/test_proposal_validation_api.py",
  "tests/test_portfolio_api.py",
  "tests/test_development_contracts.py",
  "tests/test_development_orchestrator.py"
)
python -m pytest -q -p no:cacheprovider @regression
if ($LASTEXITCODE -ne 0) { throw "Proposal/security regression tests failed: $LASTEXITCODE" }
```

Do not infer that this selection passed from the older Stage 48D result of 165 passed. Stage 48E adds new journal and history behavior, so its exact current result must be captured.

## 5. Optional full suite

After reviewing the focused and broader results, run the entire suite as a separate step:

```powershell
python -m pytest -q -p no:cacheprovider
if ($LASTEXITCODE -ne 0) { throw "Full repository suite failed: $LASTEXITCODE" }
```

A focused pass is not a full-suite pass. Record skips, xfails, warnings, and failures rather than suppressing them.

## 6. Record evidence

Capture the following in the Stage 48E report:

| Field | Required evidence |
|---|---|
| Branch/archive source | Branch name or source archive URL |
| Commit | Exact SHA, or clearly marked unavailable for ZIP |
| OS | Windows version/build |
| Python | Full `python --version` output |
| Environment | Interpreter path and whether the project venv was used |
| Compile | Exact command, exit code |
| Focused selection | Exact command, passed/failed/skipped counts, duration, exit code |
| Broader regression | Exact command, passed/failed/skipped counts, duration, exit code |
| Full suite | Run separately; do not infer from focused tests |
| Warnings | Exact warning summary |
| Operator/time | Local timestamp |

A result on an earlier commit does not verify the target commit. Do not edit the report to say “passed” until the command has actually completed and its output is available.

## 7. What this does not authorize

Even a successful offline test run does **not** prove OCI isolation. Real-host acceptance still requires a compatible runtime and independent verification of network isolation, read-only source mount, non-root execution, resource limits, timeout enforcement, container deletion, and host/snapshot cleanup.

Do not enable either sandbox flag, add a host-execution fallback, invoke any provider, configure a rate card/grant, or spend money as part of this validation. Keep generated proposal execution disabled until real-host security acceptance is separately complete.
