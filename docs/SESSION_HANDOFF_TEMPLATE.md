# Session handoff template

Use this structure when updating `docs/PROJECT_STATE.md`. Replace bracketed text; remove sections only when they genuinely do not apply.

## Checkpoint metadata

- Date/time (UTC or include timezone): [timestamp]
- Repository and default branch: [owner/repo, branch]
- Default branch SHA verified now: [full SHA + link]
- Active branch/PR/head SHA: [exact values or none]
- Current stage: [verified stage and its source document; do not infer from PR number]

## Completed in this session

- [Action] — [PR/commit/test evidence]
- [Action] — [PR/commit/test evidence]

## Current active task

- Objective: [one objective]
- Branch/PR/head SHA: [exact values]
- Dependencies: [completed prerequisites]
- Acceptance criteria: [testable checks]
- Current checks: [exact workflow runs and status]
- Blockers: [none or precise blocker]

## Next action — exactly one

[Write the next concrete operation, including the file/PR/commit or check to inspect.]

## Owner decisions and approvals

- [Decision needed, options/consequence, current authorization status]
- State explicitly whether production deployment, spending, publication, buyer contact, purchases, or money movement is authorized.

## Do not repeat

- [Completed action and evidence]
- [Closed/replaced PR and its successor]

## Deferred recovery candidates

- [Candidate] — [source branch/PR] — [why useful] — [required security/tests/owner gate]

## Verification and uncertainty

- Tests run on exact revision: [commands, OS/Python, results]
- Deployment verified: [environment/revision/evidence, or not verified]
- Live provider/operational/revenue evidence: [facts only]
- Facts not re-verified: [list]
- Potential external side effects: [none or exact uncertainty]

## Recovery note

[If an operation may have been interrupted, state how to determine whether it completed before retrying.]
