# Repository instructions for AI agents

Before making any change in this repository, read these files in order:

1. `CONTINUE_HERE.md`
2. `docs/PROJECT_STATE.md`
3. `docs/CONTINUITY_PROTOCOL.md`
4. The stage-specific requirements and source evidence relevant to the requested task

## Mandatory working rules

- Treat `docs/PROJECT_STATE.md` as the durable current handoff. Chat history and model memory are not the source of truth.
- Re-verify the live default-branch SHA, relevant PR head SHAs, mergeability, required checks, and deployment state before acting. A checkpoint is a snapshot and can become stale.
- Resume the first incomplete dependency. Do not repeat completed work, regress to a completed stage, infer stage from PR number, or create parallel implementations without checking existing/abandoned work.
- Keep one active next action and work in small, testable increments.
- After any meaningful milestone, branch/PR/commit change, check result, owner decision, or blocker, update `docs/PROJECT_STATE.md` with exact evidence and the next action.
- Before ending or handing work to another agent/chat, leave a complete checkpoint using `docs/SESSION_HANDOFF_TEMPLATE.md`.
- Never claim tests passed unless they passed on the exact current revision. Distinguish merged, open, pending, historical, blocked, unverified, deployed, operational, and revenue evidence.
- Never put secrets, credentials, customer data, or private execution evidence in this public repository.
- Do not merge or perform an action that may deploy production without explicit owner approval for that consequence. A general request to continue is not deployment approval.
- Do not spend paid tokens, publish, contact buyers, make purchases, complete KYC, move money, or perform other owner-gated actions without the required explicit approval.
- Preserve commit and branch history. Prefer selective recovery and small PRs over wholesale merges of stale monolithic branches.
- If an operation may have completed before an interruption, inspect GitHub/CI/deployment evidence before retrying; never blindly repeat a non-idempotent operation.

If the checkpoint and live evidence disagree, reconcile the discrepancy and update the checkpoint before implementing. If the task cannot safely proceed, record the concrete blocker and stop at that gate.
