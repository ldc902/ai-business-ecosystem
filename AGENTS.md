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
- Follow the current owner authorization recorded in `docs/PROJECT_STATE.md`: the owner has granted standing approval to merge in-scope repository PRs when dependency order, review, exact-head CI/security checks, and mergeability are satisfied. Do not ask again for each eligible PR. This standing approval does not authorize paid provider requests, credential retrieval, purchases, buyer contact, public publishing, KYC, financial actions, or manual deployments. If a specific merge is known to trigger a production deployment beyond the accepted scope, stop at that deployment gate and record the exact consequence; never use a PR-preview check as production proof.
- Do not spend paid tokens, publish, contact buyers, make purchases, complete KYC, move money, or perform other owner-gated actions without the required explicit approval.
- Preserve commit and branch history. Prefer selective recovery and small PRs over wholesale merges of stale monolithic branches. Close superseded PRs with an individual reason comment, preserve their branches, and never delete history merely to tidy the queue.
- Do not leave a completed/reviewable feature branch orphaned. Create one focused draft PR as soon as a coherent change set is ready for CI/review; keep the draft PR as the single review surface while checks are running. If the work is abandoned or superseded, close the PR with a reason and preserve its branch.
- If an operation may have completed before an interruption, inspect GitHub/CI/deployment evidence before retrying; never blindly repeat a non-idempotent operation.

If the checkpoint and live evidence disagree, reconcile the discrepancy and update the checkpoint before implementing. If the task cannot safely proceed, record the concrete blocker and stop at that gate.
