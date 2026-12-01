# Stage 48E — append-only proposal validation run journal

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Initial journal integration commit:** `8cac3d24e70d4fff471c0b797d0532b3613f83c6`  
**Latest service hardening commit:** `273821dd8d24fdec2b28a74796def36016d75046`  
**Status:** **Journal implementation integrated; regression tests authored but not executed. Real-host OCI acceptance remains blocked/unverified.**

## 1. Scope

Stage 48E adds durable evidence for each owner-initiated proposal validation attempt. It builds on Stage 48D's trusted snapshot materializer, fixed OCI validator, and owner-admin validation endpoint. It does not enable sandbox execution or change the false-by-default execution/attestation configuration.

## 2. Implementation

### Immutable run identity

Each attempt receives a UUID run ID and an immutable record containing:

- proposal ID;
- full artifact SHA-256;
- pinned source Git SHA;
- manifest SHA-256;
- exact validator image reference and extracted immutable image digest;
- validator version;
- SHA-256 fingerprint of the repository-owned fixed command profile;
- UTC start timestamp.

The service obtains the artifact/source/manifest identity before allocating a workspace. It inserts the run identity and initial event atomically before checking sandbox gates or creating a snapshot. A disabled or unattested request is therefore recorded as a blocked attempt without materializing a snapshot.

### Append-only event stream

The journal stores ordered events for attempt start, gate block, snapshot materialization, validator completion, failure, snapshot cleanup, and terminal status.

SQLite triggers reject UPDATE/DELETE against run identity and event rows. Each event is inserted under `BEGIN IMMEDIATE` and a per-run sequence number. A run cannot receive additional events after its terminal event. The terminal payload is validated before it is recorded.

Step records contain command IDs, timestamps, exit codes, timeout/truncation flags, per-step container cleanup status, failure codes, and SHA-256 digests/byte counts of output. Raw output, prompt content, workspace path, and secrets are not stored in the journal.

### Provenance and cleanup checks

Before returning a result, the service verifies that:

- the materialized snapshot's artifact/source/manifest identity matches the metadata captured at attempt start;
- the validator result's source SHA and manifest SHA match the snapshot;
- the validator result's image reference and version match the configured pinned image/version;
- the returned step sequence matches a prefix of the fixed command profile, and a successful result includes every expected step with successful outcomes;
- every OCI container cleanup is verified; an inconsistent success claim or unverified container cleanup is rejected;
- the disposable snapshot is removed successfully;
- the terminal journal event can be committed.

A mismatch or cleanup failure is recorded and fails closed. A journal write failure also prevents a successful validation response. Attempts that fail during snapshot materialization are recorded with cleanup status as unverified because no returned snapshot handle exists for independent verification.

## 3. Owner-readable API

The existing owner-admin POST route now returns the validation `run_id`. Two owner-admin read routes were added:

- `GET /v1/owner/proposals/{proposal_id}/validation-runs` — bounded recent attempts for one proposal;
- `GET /v1/owner/validation-runs/{run_id}` — one attempt and its ordered events.

These routes use the separate owner-admin authentication. The proposal list verifies that the proposal exists. Responses expose hashes, validator metadata, step evidence, and event status only; they do not expose snapshot workspace paths or stored proposal contents.

## 4. Tests authored

The existing validation tests were updated to inject the journal and assert:
- attempts are recorded before snapshot materialization;
- disabled/unattested attempts are persisted as blocked;
- successful validation records provenance, per-step output digest, and cleanup;
- runner exceptions and provenance mismatches produce failed attempts;
- snapshot cleanup failure produces a terminal `cleanup_failed` record;
- image/version mismatch is rejected;
- a nominally successful result with unverified OCI container cleanup is rejected and journaled as `cleanup_failed`.

A dedicated ledger test module covers persistence across reopening the database, run/event identity binding, digest validation, update/delete triggers, bounded event payloads, started/incomplete attempts, and rejection of events after finalization. The API test suite covers owner-only history access and persisted event retrieval.

**Execution status:** these tests have been written and read back from GitHub, but they have **not** been executed in this session. No passing test count is claimed. No GitHub Actions run was triggered.

## 5. Security and operational limits

- `PROPOSAL_SANDBOX_ENABLED=false` and `PROPOSAL_SANDBOX_SECURITY_ATTESTED=false` remain the defaults.
- This session's recovered host previously lacked Docker/Podman/OCI runtime capability and denied network namespace creation. That is not a real-host acceptance environment.
- No OCI container was launched, no generated code was executed, and no host-shell fallback was used.
- Database triggers provide application/database-level immutability for ordinary UPDATE/DELETE operations; this is not a separately signed or externally anchored tamper-proof audit service.
- A database administrator able to alter the schema or remove triggers is outside this local SQLite trust boundary. Protect the database file and backups accordingly.

## 6. Cost and external effects

- GitHub source/documentation writes only.
- No GitHub Actions run, provider request, paid token, hosted resource, deployment, marketplace listing, customer message, advertisement, purchase, contract, payout, or account upgrade.
- No provider key, bank detail, phone number, or other secret was requested or committed.

## 7. Remaining acceptance work

1. Run focused Stage 48E tests and the broader proposal/security regression selection in a trusted Python 3.11/3.12 environment; record exact commands, exit codes, and commit SHA.
2. On a real target host with an OCI-compatible runtime, perform Stage 48B negative and positive isolation checks using the exact pinned image; verify network isolation, read-only source mount, non-root execution, limits, timeout behavior, container deletion, and host/snapshot cleanup.
3. Review the evidence independently before enabling any execution setting. Until then, keep both sandbox flags false.

The durable journal and owner history API are implemented. The real-host sandbox security acceptance and test execution remain open; Stage 48E must not be marked fully accepted or used to enable code execution yet.


## Windows permission-portability follow-up — 1 December 2026

The owner executed the three-module Stage 48E focused selection on Windows/Python 3.12. The first run reported **10 failed, 10 passed, 1 warning in 4.97 seconds**. All ten failures originated during test fixture construction, before the validation service was exercised:

`ValueError: workspace_root must be private (no group/world permissions).`

Root cause: the materializer used POSIX `stat.S_IMODE(...)` group/world bits on Windows. Windows `chmod` does not configure NTFS access-control lists, so those mode bits cannot establish whether a directory is private.

### Corrective changes

- `src/ai_company/proposal_snapshot.py`: POSIX hosts continue to require no group/world mode bits. Windows now inspects the actual NTFS DACL and fails closed unless the directory owner matches the current process user and every applicable allow ACE is limited to that owner, LocalSystem, or local Administrators. Null/absent DACLs, unknown allow principals, unsupported allow ACE types, and inspection errors are rejected. A CREATOR OWNER ACE is accepted only when inherit-only.
- `tests/test_proposal_validation.py`: the fixture no longer treats Windows `chmod` as an ACL-setting operation.
- `tests/test_proposal_snapshot.py`: private-root setup is platform-aware; the broad-permission negative test adds an explicit Everyone allow ACE on Windows; the POSIX read-only mode assertion is restricted to POSIX hosts.

Relevant commits:
- Windows DACL validation: `ea03b43c17033496e22860b7a3679728151df6f7`
- Validation fixture portability: `59b22f7fa97377a5316d2c333634c7ca74cbd8ea`
- Snapshot fixture portability: `c32d62d41f800a025da600bde500a5f55013fc77`
- DACL fail-closed and ACE bounds hardening: `22fe01b2b25bf02aa2684c047799615fd1463771`; `dd68a96b0122b598645de5c9eef991985b294624`

**Verification status:** these corrective changes have been committed and read-back from GitHub, but have **not yet been executed** on Windows. The reported 10/10 failure run is evidence for the original defect, not evidence that the fix passes. Re-run the Stage 48E focused selection and the proposal/sandbox regression selection using the updated branch head. The real OCI host-security acceptance remains separate and open; neither sandbox enablement flag may be changed.


## Windows fixture ACL follow-up — 1 December 2026

The owner reran the focused three-module selection on the corrected source checkout using Windows/Python 3.12. The result was **10 failed, 10 passed, 1 warning in 4.25 seconds**. All ten failures occurred while constructing `ProposalSnapshotMaterializer` in `tests/test_proposal_validation.py`; the workspace-root privacy check rejected the fixture directory before the validation service was exercised.

The fixture created `private-snapshots` beneath pytest's Windows `tmp_path` and relied on `mkdir(mode=0o700)`. That does not create a private NTFS DACL. The traceback confirms the DACL checker rejected the resulting directory, but it does not enumerate the exact inherited ACE or principal, so the specific inherited grant is not asserted here.

### Test-fixture correction committed

The branch now adds `tests/_windows_acl.py`. On Windows, this helper obtains the current process user's SID, removes inherited ACL entries from each fresh test workspace root, then grants Full Control only to the current user, LocalSystem, and local Administrators, with CREATOR OWNER marked inherit-only. It does not alter the production ACL checker or weaken its fail-closed behavior. Both `tests/test_proposal_validation.py` and `tests/test_proposal_snapshot.py` invoke this helper after creating their private workspace roots. The existing negative test that grants Everyone modify access remains in place.

Relevant fixture commits:
- `9a8a99be9ab96d7fdeadb02917d0623bcb94f687` — add Windows ACL fixture helper
- `b715f17b9ae2b391c095212743071165d81f0386` — apply restricted ACL to validation fixture
- `7eabddaa27dea20af36b89a215b047bd93faa39b` — apply restricted ACL to snapshot fixture
- `7d61082d6d42c4880cb9ac79f5e7741f5483b494` — correct the helper's SID-format validation

**Verification status:** the fixture correction is committed and read back from GitHub, but has **not yet been executed on Windows**. The next run must first confirm that pytest imports `tests/_windows_acl.py`, then rerun the focused three-module selection. A passing result is not claimed. If the DACL reader still rejects the fixture, inspect the actual DACL and the helper's Win32 calls; do not relax the production allowlist. Real-host OCI security acceptance remains separate and open.


## Windows OWNER RIGHTS ACL follow-up — 1 December 2026

The owner inspected the exact pytest-failing workspace with PowerShell. Its owner was `DESKTOP-2QG3U3I\\ADMIN`, and the current process SID reported by `whoami /user` was the same account. The protected DACL contained explicit allow entries for the owner, SYSTEM, Administrators, and CREATOR OWNER (inherit-only), plus an `OWNER RIGHTS:(OI)(CI)(F)` entry. The earlier checker rejected the latter because it was not yet in its allowlist.

Microsoft documents SID `S-1-3-4` (`OWNER RIGHTS`) as a group representing the current owner of the object. Because the checker already requires the object's owner SID to equal the current process token user, this ACE is owner-scoped rather than a grant to an unrelated group. It is therefore accepted as an owner alias, while unknown principals and broad principals such as Everyone remain rejected. Reference: [Microsoft Learn — Security Identifiers](https://learn.microsoft.com/en-us/windows-server/identity/ad-ds/manage/understand-security-identifiers).

### Corrective changes committed

- `src/ai_company/proposal_snapshot.py`: added SID `S-1-3-4` to the trusted principal set and treats a non-inherit-only OWNER RIGHTS allow ACE as an owner-level grant, but only after verifying the object's owner matches the current process user.
- `tests/_windows_acl.py`: the Windows fixture now explicitly adds an OWNER RIGHTS ACE to exercise the exact owner-only case. The existing broad Everyone negative test remains unchanged.

Commits:
- `2580bc486f8cdff12c54b2e015fa8584b918c653` — recognize Windows OWNER RIGHTS as the current owner
- `f8944bf217d868a42da2337080226a88911f4ab4` — include the owner-scoped ACE in the Windows fixture

**Verification status:** code and fixture are committed and read back from GitHub, but have **not yet been rerun on Windows**. The next validation must run the isolated ACL preflight and the full three-module Stage 48E selection at the updated source/test commit. No pass is claimed. Real-host OCI acceptance remains separate and open.

## Windows runner-exception event-order test correction — 1 December 2026

After the OWNER RIGHTS correction, the owner reran the three focused Stage 48E modules on Windows/Python 3.12. The result was **19 passed, 1 failed, 1 warning in 4.73 seconds**. The Windows ACL preflight passed and ten earlier fixture-construction failures were resolved.

The single failure was an outdated assertion in `test_validation_cleans_snapshot_when_runner_raises`. The service's actual sequence is chronological: it records `snapshot_cleanup_verified` from the `finally` cleanup path, then records `validation_failed` with `validator_execution_error` and `snapshot_cleanup_verified=true`, then appends the terminal `attempt_finished` event. The test had incorrectly assumed cleanup was the penultimate event and ignored the explicit failure event.

The test now asserts the complete expected event sequence: `attempt_started`, `snapshot_materialized`, `snapshot_cleanup_verified`, `validation_failed`, `attempt_finished`. It also checks the failure code and verifies the failure event records snapshot cleanup as verified. Production service behavior and event semantics were not changed.

Commit:
- `e553d58921c85c7752af61bb032fb9c264cd3340` — assert validation failure after verified snapshot cleanup

**Verification status:** the assertion correction is committed and read back from GitHub, but the focused three-module suite has **not yet been rerun** against this commit. The 19-pass/1-fail result remains the actual last test outcome; no new passing result is claimed. Real-host OCI acceptance remains separate and open.

## Owner-run focused Windows/Python 3.12 validation — 1 December 2026

**Result: PASS — 20 passed, 0 failed, 1 warning in 3.67 seconds.** The run used the dedicated interpreter `D:\\Projects\\.venvs\\ai-business-ecosystem-stage48e-py312\\Scripts\\python.exe` from checkout `D:\\Projects\\ai-business-ecosystem-stage48e-verified`, at source/test commit `d27068c5ffaa485b079ac2f117236d0eaa4df5ee` on branch `feat/ecosystem-bootstrap-integration`.

Exact command:

```powershell
$focused = @(
    "tests/test_proposal_validation_ledger.py",
    "tests/test_proposal_validation.py",
    "tests/test_proposal_validation_api.py"
)
& $python -m pytest -q -p no:cacheprovider @focused
```

The only warning was `StarletteDeprecationWarning`: using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead. It did not fail the test selection. The owner separately confirmed that the production Windows workspace ACL checker accepts the fixture DACL containing the owner-scoped OWNER RIGHTS ACE.

This is focused offline test evidence only. It does not establish that the broader proposal/security regression selection or the full repository suite passes, and it does not establish real OCI isolation. No provider request, paid operation, real OCI container execution, or proposal execution was performed. Sandbox execution and security-attestation flags remain false.

## GitHub-hosted Windows CI — first automated run

A dedicated GitHub Actions workflow, `.github/workflows/stage48e-windows.yml`, was added to automate Windows/Python 3.12 compilation, focused Stage 48E tests, and the broader 15-module proposal/security regression selection on pushes to the integration branch, relevant pull requests to `main`, or manual dispatch.

First run: [GitHub Actions run #1](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46631359735), commit `a31796b784fe21d4438d89f0fe7460d1ed4a0639`. Dependency installation and compile completed successfully. The focused test step failed with **10 failed, 10 passed, 1 warning in 2.88 seconds**, all ten failures being the Windows private-workspace DACL check in `tests/test_proposal_validation.py`. The broader regression step was skipped by the workflow because the focused step failed.

This is distinct from the owner's local Windows/Python 3.12 focused result of 20 passed at source/test commit `d27068c5ffaa485b079ac2f117236d0eaa4df5ee`. The hosted runner uses a different Windows account/security configuration; the local pass does not establish hosted-runner acceptance.

A follow-up workflow commit `e671c1b7bc6e52525af00f2acc478b6d1bf93a4a` adds an explicit Windows ACL diagnostic before compilation and tests. It prints the runner identity, test directory ACL, and production checker result. The diagnostic run is in progress; its output and any necessary correction must be recorded before claiming automated CI acceptance.

## Hosted Windows ACL diagnostic and fixture-owner follow-up

The second automated run, [run #2](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46632226108), stopped in the new ACL diagnostic before compilation/tests. It reported the process identity as `runnervmop6rv\\runneradmin` with SID `S-1-5-21-2315611937-1800655502-2561009274-500`. The helper applied a protected DACL containing OWNER RIGHTS, CREATOR OWNER (inherit-only), the runner account, SYSTEM, and local Administrators, but the production checker still returned `False`.

The diagnostic did not yet print the actual directory owner, so an owner-SID mismatch is a working hypothesis rather than a confirmed root cause. The fixture helper was updated to explicitly set the newly created test directory's owner to the current process SID using `icacls /setowner` before applying its restricted DACL. A further diagnostic now prints the actual owner; the next run must establish whether the owner matches the token user and whether the checker accepts the directory.

Relevant follow-up commits:
- `7dfdb4b2d9ff34e1cedf9492a2c96fd1660f5741` — explicitly set the test fixture directory owner
- `587b314b78a9e410dbdaf418a622fa74caf5ce85` — clarify the helper's owner invariant
- `518d48b665914f765bf10938f9977c73c4bd3e3a` — include actual Windows directory-owner reporting in the workflow diagnostic

**Status:** hosted-runner Windows validation remains blocked pending the current run's ACL diagnostic result. The owner's local focused tests remain 20 passed; they do not substitute for hosted-runner validation. The production ACL allowlist has not been weakened.

## Hosted regression run — platform split and observed portability failures

[GitHub Actions run #5](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46632551540), commit `518d48b665914f765bf10938f9977c73c4bd3e3a`, passed the Windows ACL diagnostic, Stage 48E compilation, and focused Stage 48E tests. The broader 15-module proposal/security selection then reported **25 failed, 150 passed, 1 warning in 18.40 seconds**.

Failure groups from the hosted Windows log:
- Snapshot cleanup: two tests could not unlink frozen read-only files (`PermissionError: [WinError 5]`); the cleanup code made directories writable but did not clear Windows read-only attributes on files.
- Filesystem-dependent fixtures: the case-collision test attempted to create `Case.py` and `case.py` on a case-insensitive filesystem; the nonportable-path test attempted to create the reserved Windows device name `CON.py`.
- Proposal diff fixtures: eight tests failed at setup because `wild*.py` is not a legal Windows filename.
- POSIX sandbox process tests: twelve tests used a fake executable with a Unix shebang and relied on POSIX process-group behavior, so the runner could not start that fake runtime natively on Windows.

### Corrections now committed
- `8331d8970c02a9d038d4bd73f23def81e0066f77` — Windows snapshot cleanup clears read-only attributes on files and directories before removal.
- `48e48e391d64d50eccc89c2513e3c20f442da65b`, `29f4f76f949820d8f1bea5afd533aa5ac12d2e9b`, `659dd16e892f38e02eadc3aec701234438b1c1de`, and `4e029df7af9d0806cbabd768b87585a59fd95e17` — make the snapshot case-collision fixture operate on synthetic Git tree records, validate reserved Windows device names directly, and supply valid synthetic Git blob responses.
- `fa996be425b22d53021c382794fafaffee2554cd` — change the proposal diff fixture to a Windows-valid bracket glob character (`wild[1].py`) with a competing `wild1.py` entry.
- `360416c3307b7737a9214b5587c0b6c157203003` — split CI: Windows runs the platform-compatible regression selection; Ubuntu runs the full selection including POSIX OCI runtime tests.
- `18344bdc07dfca155f12c52491dc8116b0e0cf86` — narrow Ubuntu compileall to the actual regression selection after it encountered an unrelated syntax error in `tests/test_provider_data_sharing_admin_api.py` outside that selection.

**Verification status:** these corrections have been committed and read back, but have **not yet passed the next automated run**. The earlier hosted Windows focused Stage 48E pass remains valid for the source/test commit it ran. Real OCI host acceptance remains open; fake-runtime tests do not authorize sandbox execution or security attestation.

## Platform-split automated regression — Ubuntu result

[GitHub Actions run #13](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46633369504), source/test/workflow commit `18344bdc07dfca155f12c52491dc8116b0e0cf86`, has now passed the Ubuntu/Python 3.12 broader proposal/security regression job: **175 passed, 0 failed, 1 Starlette/httpx deprecation warning in 7.99 seconds**. The selected module compilation also passed. This job includes `tests/test_proposal_sandbox.py`, whose fake runtime exercises POSIX process-group behavior.

In the same run, the Windows/Python 3.12 ACL diagnostic, targeted compilation, and focused Stage 48E tests have passed. The Windows broader proposal/security regression step is still running at the time of this update; its final result will be recorded separately. No full-repository suite or real OCI runtime acceptance is implied.

## Automated platform regression acceptance — 1 December 2026

[GitHub Actions run #14](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46633833774) completed successfully on source/test/workflow commit `e6554bb8a2bc93f64606f76169454c20799909a0`.

**Windows / Python 3.12 (`windows-latest`): PASS.** The runner identity/ACL diagnostic passed; targeted Stage 48E compilation passed; the focused three-module Stage 48E test step passed; and the broader Windows-compatible proposal/security selection passed **155 tests, 0 failures, 1 Starlette/httpx deprecation warning in 34.45 seconds**.

**Ubuntu / Python 3.12 (`ubuntu-latest`): PASS.** The selected source/test modules compiled successfully and the broader 15-module proposal/security selection, including POSIX fake OCI runtime tests, passed **175 tests, 0 failures, 1 Starlette/httpx deprecation warning in 9.19 seconds**.

The Windows broad selection excludes `tests/test_proposal_sandbox.py` because its fake runtime specifically uses POSIX shebang/process-group semantics. That module is included in the Ubuntu selection. Windows path-specific fixtures now avoid reserved `NUL` device names; the NUL-byte test still stores actual NUL bytes in a validly named source file. Windows snapshot cleanup clears read-only attributes before deleting frozen snapshots.

The Windows selection contains 14 modules and the Ubuntu selection contains 15 modules. Their counts must not be added and reported as a unique test-case total because they overlap. Both platform jobs, including their compile steps, completed successfully.

**Scope boundary:** this is platform regression evidence, not a full-repository test-suite result and not real OCI isolation acceptance. No real OCI image/container was launched by these tests, no generated code was executed, and no provider or paid API operation occurred. Real-host network isolation, read-only mount, non-root execution, resource limits, timeout, and container/host cleanup acceptance remain open. Keep `PROPOSAL_SANDBOX_ENABLED=false` and `PROPOSAL_SANDBOX_SECURITY_ATTESTED=false`.

## Automated regression matrix passed — Windows and Ubuntu

[GitHub Actions run #14](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46633833774) completed successfully at commit `e6554bb8a2bc93f64606f76169454c20799909a0`.

- **Windows / Python 3.12:** ACL diagnostic passed; Stage 48E compile passed; focused Stage 48E three-module selection passed; broader Windows-compatible proposal/security selection passed **155 passed, 0 failed, 1 warning in 34.45 seconds**.
- **Ubuntu / Python 3.12:** targeted compilation and broader 15-module proposal/security selection passed **175 passed, 0 failed, 1 warning in 9.19 seconds**. This includes the POSIX fake OCI runtime tests.

The remaining Windows-only failure from the previous run was traced to a fixture named `nul.py`, which is a reserved Windows device name even with an extension. Commit `e6554bb8a2bc93f64606f76169454c20799909a0` renames it to `nul-byte-data.py`; the file's test content still contains actual NUL bytes. The run #14 matrix passed both platform jobs after that correction.

### Full repository suite preparation

While preparing a full-repository compile, an unrelated existing syntax error was found in `tests/test_provider_data_sharing_admin_api.py`: the `expires_at` fixture field lacked a comma before `max_uses`. It was corrected without changing the fixture values or production code in commit `96f6941f4fdb07cef4e14f8fd6ccb7a8e07e63b0`. A dedicated Ubuntu full-repository compile + pytest workflow job is being added. Its result will be recorded independently; the 155/175 regression counts above are not full-suite evidence.

## Full repository automated validation — 1 December 2026

[GitHub Actions run #16](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46634434397) completed successfully at workflow commit `5e46e6b0ab5978cb9b1a01f93df138f5145a8f8a`, including the full-suite workflow job.

**Full repository / Ubuntu / Python 3.12:** `python -m compileall -q src tests scripts` passed, followed by `python -m pytest -q -p no:cacheprovider`: **1,664 passed, 0 failed, 1 Starlette/httpx TestClient deprecation warning in 29.60 seconds**.

**Windows / Python 3.12 in the same run:** ACL diagnostic and targeted Stage 48E compilation passed; focused Stage 48E tests passed **20 passed, 0 failed, 1 warning in 7.76 seconds**; broader Windows-compatible proposal/security regressions passed **155 passed, 0 failed, 1 warning in 41.96 seconds**.

**Ubuntu broader proposal/security regression:** **175 passed, 0 failed, 1 warning in 9.19 seconds**. This overlaps the full suite and is reported separately as its regression subset, not added to the 1,664 full-suite count.

All three jobs in run #16 completed successfully. The only Python test warning is the existing Starlette/httpx TestClient deprecation notice. The editable package build also emits a setuptools deprecation warning for the table-form `project.license` field; this is a packaging metadata maintenance item, not a test failure.

**Acceptance boundary:** all automated source compilation and test suites in this workflow now pass. This still does not prove real OCI isolation on the eventual target host. The suite does not launch the production pinned validator image as a real proposal-execution acceptance test, and no generated code/provider request/paid operation was performed. Both proposal sandbox execution and security-attestation flags remain false until independent real-host acceptance is complete.

## Full repository suite and final platform matrix — 1 December 2026

[GitHub Actions run #16](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46634434397) completed successfully at workflow commit `5e46e6b0ab5978cb9b1a01f93df138f5145a8f8a`, including the full-suite job.

**Full repository / Ubuntu / Python 3.12:** `python -m compileall -q src tests scripts` passed, followed by `python -m pytest -q -p no:cacheprovider`: **1,664 passed, 0 failed, 1 Starlette/httpx TestClient deprecation warning in 29.60 seconds**.

**Windows / Python 3.12 in the same run:** ACL diagnostic and targeted Stage 48E compilation passed; focused Stage 48E tests passed **20 passed, 0 failed, 1 warning in 7.76 seconds**; broader Windows-compatible proposal/security regressions passed **155 passed, 0 failed, 1 warning in 41.96 seconds**.

**Ubuntu broader proposal/security regression:** **175 passed, 0 failed, 1 warning in 9.19 seconds**. This overlaps the full suite and is reported separately as a regression subset, not added to the 1,664 full-suite count.

All three jobs in run #16 completed successfully. The only Python test warning is the existing Starlette/httpx TestClient deprecation notice. Pip also reports a setuptools metadata deprecation for the table-form `project.license` field; it does not affect tests or the current build.

The full-suite run included the correction for the missing comma in `tests/test_provider_data_sharing_admin_api.py` (commit `96f6941f4fdb07cef4e14f8fd6ccb7a8e07e63b0`).

**Final validation scope:** the complete repository pytest suite passes on Ubuntu, and the focused plus Windows-compatible broad selection passes on Windows. The full suite has not been run on Windows because the fake OCI runtime tests in `tests/test_proposal_sandbox.py` exercise POSIX shebang/process-group behavior and are intentionally executed on Ubuntu. This is an explicit platform split, not a skipped security check.

**Remaining acceptance:** the separate GitHub-hosted OCI smoke now launches the repository-owned fixed validator profile inside real Docker containers on a disposable ubuntu-24.04 runner. Run #18 verifies source compilation, focused Ruff lint/format, focused snapshot/proposal-validation tests, network-disabled containers, read-only source mounting, non-root container identity, resource limits, dropped capabilities, no-new-privileges, bounded execution, and per-step container removal. The fake-runtime unit tests remain in the normal Windows/Ubuntu CI matrix; they are intentionally excluded from the real-container profile because the profile's /tmp tmpfs is noexec. This proves the fixed validator boundary on a GitHub-hosted disposable VM, not on the owner's intended production execution host. Target-host daemon configuration, isolation and host cleanup still require independent acceptance. No model-generated code was executed, and both sandbox flags remain false.


## Workflow reliability follow-up — 1 December 2026

The dedicated workflow was hardened after reviewing repeated cancelled runs and the action-runtime warnings in run #16.

- Commit: `f724bcc3a9956b5baccee6f50cb98f688ea97ffa`
- `actions/checkout` updated from v4 to v7. The verified current release at implementation time was v7.0.1.
- `actions/setup-python` updated from v5 to v7. The verified current release at implementation time was v7.1.0.
- Removed the workflow-level concurrency group that used `cancel-in-progress: true`. A later push no longer automatically cancels an in-progress Stage 48E run. GitHub-hosted runner availability, job timeouts, manual cancellation and platform-level failures remain possible; this change does not make execution unlimited.
- The action-runtime deprecation warning about forcing Node.js 20 actions to Node.js 24 no longer appeared in the new run logs.

[GitHub Actions run #17](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46641772559) completed successfully on commit `f724bcc3a9956b5baccee6f50cb98f688ea97ffa`.

Observed results:
- **Windows / Python 3.12:** ACL diagnostic and compilation passed; focused Stage 48E tests **20 passed, 0 failed, 1 non-failing Starlette/httpx deprecation warning in 5.21 seconds**; broader Windows-compatible proposal/security regressions **155 passed, 0 failed, 1 warning in 31.46 seconds**.
- **Ubuntu / Python 3.12 security regression:** **175 passed, 0 failed, 1 non-failing warning in 7.62 seconds**.
- **Ubuntu / Python 3.12 full repository suite:** compilation passed; **1,664 passed, 0 failed, 1 non-failing warning in 28.90 seconds**.
- All three jobs were assigned distinct GitHub-hosted runners and completed successfully.

The single pytest warning in each job remains the existing Starlette/httpx TestClient deprecation notice. No application source or test files changed in commit #17; it revalidated the existing source/test tree with the updated workflow actions and scheduling behavior. Real-host OCI isolation acceptance is still outstanding and no proposal execution was enabled.


## Owner-local PowerShell helper syntax validation — 1 December 2026

The Windows job was extended to parse, but not execute, the two PowerShell scripts needed for the next owner-side local-model inventory step and the existing process-scoped API launcher:

- `scripts/inspect_local_model_host.ps1`
- `scripts/start_mvp_03d_4_local_review.ps1`

The new PowerShell parser step passed for both files in GitHub Actions run #18. This establishes syntactic validity on the hosted Windows PowerShell runtime only; it does not execute the hardware inventory on the owner's computer and does not verify that the owner-local API process has exited or that its environment has been restored.

[GitHub Actions run #18](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46642282070) completed successfully on commit `7fcf48587f48cb9e7070f9b4945c4914137e5f87`.

Observed results:
- **Windows / Python 3.12:** ACL diagnostic passed; both owner-local PowerShell scripts parsed successfully; Stage 48E compilation passed; focused Stage 48E tests **20 passed, 0 failed, 1 non-failing warning in 8.20 seconds**; broader Windows-compatible proposal/security regressions **155 passed, 0 failed, 1 warning in 49.23 seconds**.
- **Ubuntu / Python 3.12 security regression:** **175 passed, 0 failed, 1 warning in 7.30 seconds**.
- **Ubuntu / Python 3.12 full repository suite:** full compilation passed; **1,664 passed, 0 failed, 1 warning in 30.64 seconds**.
- All three jobs completed successfully on distinct GitHub-hosted runners.
- The action-runtime warning about Node.js 20 actions being forced to Node.js 24 was absent. The only pytest warning in each job remains the Starlette/httpx TestClient deprecation notice.

No production proposal execution was enabled. Real-host OCI acceptance remains an independent, open gate.


## GitHub-hosted real-Docker sandbox smoke — 1 December 2026

**Status:** passed on the integration branch; production execution-host acceptance remains open.

- Workflow: [Real OCI sandbox smoke #18](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46675429606)
- Source commit: e27b27443562fa6d0061a229900d5e9f3893177d
- Runner: disposable GitHub-hosted ubuntu-24.04
- Runtime: Docker, with a validator image built locally in the job and referenced by its immutable local image ID sha256:6934cde01514d1c148d34f6d9775d03d4265b1165559f0875f3de02c6fc1b018; the image was not pushed to a registry.
- Snapshot manifest SHA-256: ff19ae7ea4c6a14f6973fc559b1124168f322769c759388979c95cb993038625.

The fixed repository-owned SANDBOX_ACCEPTANCE_PROFILE ran four separate containers:

| Step | Exit code | Output bytes | Timed out | Truncated | Cleanup verified |
|---|---:|---:|---|---|---|
| Compile | 0 | 0 | No | No | Yes |
| Ruff lint | 0 | 19 | No | No | Yes |
| Ruff format | 0 | 26 | No | No | Yes |
| Focused tests | 0 | 579 | No | No | Yes |

The container source bind mount was read-only, networking was disabled, containers ran as the configured non-root UID/GID, and the fixed command profile applied the existing resource, capability and no-new-privileges restrictions. A size-limited /tmp tmpfs is the only writable container filesystem; it carries ephemeral test SQLite state and remains noexec,nosuid,nodev. The temporary source snapshot was thawed only for host-side deletion and then removed by its temporary-directory scope.

The real-container profile includes compilation, focused lint/format, and snapshot/proposal-validation tests. Fake OCI executable tests in tests/test_proposal_sandbox.py remain in the normal hosted regression matrix; they are not run in the real container because their fixtures deliberately execute temporary fake binaries, which conflicts with the real profile's noexec temporary filesystem.

The ordinary regression workflow #45 on the same source commit passed:
- Ubuntu full repository suite: 1,734 passed
- Ubuntu proposal/security regression: 217 passed
- Windows Stage 48E focused tests: 20 passed
- Windows broader proposal/security regressions: 220 passed

**Important boundary:** this smoke proves the repository's fixed validator profile works inside actual Docker containers on a disposable GitHub-hosted VM. It does not configure or approve a production execution host, deploy the ecosystem, authorize a business-agent task, or execute model-generated code. The owner's earlier host inventory found no Docker/Podman installation and the attempted network-namespace check was denied by the operating system. A separately selected target host must pass the same acceptance before proposal execution can be enabled. No host-shell fallback is permitted.
