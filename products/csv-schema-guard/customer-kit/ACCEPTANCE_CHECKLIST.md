# Acceptance checklist

Run this checklist on synthetic samples before configuring a real feed.

- [ ] Confirm the installer verifies the bundled wheel SHA-256 against `BUILD_MANIFEST.txt` before installation.
- [ ] Install the bundled wheel inside a project-local virtual environment.
- [ ] Run the no-drift sample and confirm exit code `0`.
- [ ] Run the changed sample and confirm exit code `1`.
- [ ] Run the missing-input sample and confirm exit code `2`.
- [ ] Confirm the two valid invocations create distinct report files.
- [ ] Confirm an existing report file is not overwritten.
- [ ] Confirm the bundled synthetic sample CSVs and baseline manifest remain unchanged after the smoke test.
- [ ] Confirm the source CSV and approved baseline remain unchanged during comparison.
- [ ] Confirm report and baseline directories have appropriate local permissions.
- [ ] Obtain human approval before using a real export as the baseline.
- [ ] Record who approved the baseline and when.
- [ ] Configure a human review process for exit code `1`.

Do not mark a buyer delivery complete until the buyer accepts the agreed test results and handoff.


## Buyer handoff checks

- [ ] Buyer intake confirms one supported CSV feed and excludes sensitive/confidential data.
- [ ] Buyer retains the real CSV, baseline and reports locally; no file upload or remote access is required.
- [ ] Buyer creates and approves the baseline on their own machine.
- [ ] Buyer understands Windows manual CLI versus macOS/Linux cron support in this kit.
- [ ] Buyer has a human reviewer for exit code `1` and will not auto-replace the baseline.
- [ ] Buyer has received the handoff template and accepted all scope exclusions.
