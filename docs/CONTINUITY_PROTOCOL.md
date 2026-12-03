# Project continuity protocol

**Purpose:** Keep the AI Business Ecosystem project coherent across interrupted prompts, context-window limits, memory loss, model changes, and separate chat sessions.

The repository is the durable project record. Chat history is only a temporary working surface.

## 1. Required resume sequence

At the start of every session:

1. Read `CONTINUE_HERE.md`.
2. Read all of `docs/PROJECT_STATE.md`.
3. Read this protocol and any linked stage/PR documents needed for the immediate task.
4. Query GitHub for the current default-branch commit, relevant open/closed PRs, exact head SHAs, mergeability, required checks, and the latest workflow results.
5. Compare live facts with the checkpoint. Correct stale facts before taking action.
6. Identify the last completed stage and the first incomplete dependency. Do not infer this from chat memory or PR number alone.
7. Resume the recorded **Next action**. Do not restart completed stages or open a parallel implementation just because prior context is unavailable.

If the checkpoint conflicts with GitHub, tests, or a newer owner instruction, stop relying on the conflicting field, reconcile the evidence, and update the checkpoint.

## 2. One canonical project checkpoint

Keep `docs/PROJECT_STATE.md` as the single compact current-state handoff. It must contain:

- timestamp and commit/branch references used;
- current integration baseline and last verified stage;
- completed work with exact PR/commit evidence;
- active work with exact PR number, branch, head SHA, and check status;
- one next action, written as a concrete operation;
- open owner decisions and approval gates;
- blockers and risks;
- completed/closed work that must not be repeated;
- candidates worth recovering, with their merge/test/security gates;
- what has **not** been demonstrated (deployment, live provider calls, sales, payouts, unattended execution, etc.).

Do not make a second competing “current status” document. Stage-specific documents remain detailed evidence; the checkpoint links to them.

## 3. Checkpoint cadence

Update `docs/PROJECT_STATE.md`:

- before a potentially long or risky sequence;
- immediately after creating or updating a branch/PR;
- immediately after a merge, close, revert, release, or deployment-related action;
- after each meaningful test result or blocker;
- whenever an owner makes a decision or changes priorities;
- before stopping, changing tasks, or handing work to another chat/model.

Do not wait until the end of a long stage. A partial but accurate checkpoint is better than losing the entire sequence.

Use `docs/SESSION_HANDOFF_TEMPLATE.md`. Preserve previous evidence links and exact SHAs when replacing a state snapshot. If work is incomplete, label it **in progress** rather than implying completion.

## 4. Task and stage discipline

- Maintain one active next action. Additional work is a queued backlog, not a second active implementation.
- Derive stage progression from the roadmap, dependency chain, current main, and PR contents. Never guess a stage from its number or from a chat message alone.
- Never regress to an already completed stage without a specific failing acceptance criterion or owner request.
- Before implementing, search the repository, merged PRs, open PRs, closed branches, and audit records for existing or abandoned work.
- Prefer selective recovery and consolidation over parallel implementations.
- Do not close branches or delete history merely to tidy the PR list.
- Do not repeat a completed action unless fresh evidence shows it failed, became stale, or needs a documented correction.
- Each active task must state its inputs, output, acceptance criteria, dependencies, exact branch/PR, and stop condition.

## 5. Evidence and status vocabulary

Use these labels consistently:

- **Merged:** confirmed in the default branch with merge commit/SHA.
- **Open — checks green:** exact current PR head has required checks completed successfully.
- **Open — checks pending:** exact current PR head still has running or missing required checks.
- **Blocked:** a specific external condition or failed acceptance criterion prevents progress.
- **Historical:** evidence applies to an old commit/head and is not proof for current code.
- **Unverified:** no reliable current evidence is available.
- **Deployed:** only when the deployment platform confirms the relevant environment and revision.
- **Operational:** only when the service is observed running and its health/monitoring evidence is available.
- **Revenue:** only when a real buyer payment/payout is evidenced; an offer, listing, proposal, or simulated transaction is not revenue.

Never describe an old green workflow as a green current head. Never equate a branch preview with production deployment.

## 6. Safety and owner-approval gates

- Follow the owner's standing authorization recorded in `docs/PROJECT_STATE.md` for eligible in-scope repository PR merges once dependency order, review, exact-head CI/security checks and mergeability are satisfied; do not ask again for routine merges. If a particular merge is known to trigger a public production deployment outside the scope already approved by the owner, pause at that specific deployment gate. A PR branch-preview check is not production approval.
- Do not create accounts, complete KYC, publish listings, contact buyers, make purchases, spend paid-provider tokens, move money, or configure production secrets without the owner approvals required by the project charter.
- Never put API keys, access tokens, passwords, customer files, private buyer information, or sensitive runtime data in this public repository.
- Do not weaken security, branch protection, workflow permissions, approval gates, or privacy boundaries to make a task proceed.
- Use least privilege and preserve audit trails.
- A request to “continue” authorizes ordinary project work within existing permissions; it does **not** silently authorize a production deployment, a purchase, a paid action, or another owner-gated action.

## 7. Handling interruptions and lost context

When a response is cut off, the prompt disconnects, the chat is restarted, or memory is unavailable:

1. Do not reconstruct the project from guesswork.
2. Open `CONTINUE_HERE.md` and follow the resume sequence.
3. Re-check GitHub because the checkpoint may have become stale while the chat was disconnected.
4. Find the first incomplete task and its exact current head; do not redo the last completed task.
5. If an operation may have completed before disconnection, inspect its result (commit, PR, workflow, or deployment) before retrying. Make retries idempotent where possible.
6. Record the outcome and next action in `docs/PROJECT_STATE.md`.

If the prior session ended mid-operation, first determine whether the operation committed, partially succeeded, or failed. Never blindly repeat a non-idempotent operation.

## 8. Required end-of-session handoff

Before stopping, the checkpoint must answer these questions without requiring the old chat:

1. What is the project and what is the current verified baseline?
2. What exactly was completed in this session?
3. What is currently in progress, on which branch/PR/head SHA?
4. What is the **one next action**?
5. What must not be repeated?
6. What is waiting for the owner?
7. What is blocked or unverified?
8. Which tests/checks were run on which exact revision?
9. Could any completed action have triggered a production deployment?

Do not write speculative future plans as completed work. Do not promise background execution. The next session must be able to resume from the repository alone.
