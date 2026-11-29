# Acceptance checklist

Run this checklist on synthetic samples before configuring a real feed.

- [ ] Install the bundled wheel inside a project-local virtual environment.
- [ ] Run the no-drift sample and confirm exit code `0`.
- [ ] Run the changed sample and confirm exit code `1`.
- [ ] Run the missing-input sample and confirm exit code `2`.
- [ ] Confirm the two valid invocations create distinct report files.
- [ ] Confirm an existing report file is not overwritten.
- [ ] Confirm the source CSV and approved baseline remain unchanged.
- [ ] Confirm report and baseline directories have appropriate local permissions.
- [ ] Obtain human approval before using a real export as the baseline.
- [ ] Record who approved the baseline and when.
- [ ] Configure a human review process for exit code `1`.

Do not mark a buyer delivery complete until the buyer accepts the agreed test results and handoff.
