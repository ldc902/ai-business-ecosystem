# Continue the AI Business Ecosystem project

**Start here whenever a chat is interrupted, restarted, or loses context. The repository—not chat memory—is the durable project record.**

1. Read [the current project checkpoint](docs/PROJECT_STATE.md).
2. Read [the continuity protocol](docs/CONTINUITY_PROTOCOL.md) and [repository agent instructions](AGENTS.md).
3. Re-verify the live default-branch SHA, active PR heads, exact checks, deployment state and open-PR queue.
4. Continue the single current **Next action** in the checkpoint. Do not regress to completed stages or recreate an integrated component.
5. Keep each reviewable code change in one focused PR. Do not leave a coherent feature branch orphaned. Use a draft PR while exact-head CI/review is pending.
6. Before ending, update the checkpoint with the exact current SHA, PR number, checks, next action, blockers and anything that must not be repeated.

## Resume prompt

Copy this into a new chat:

> Resume the ldc902/ai-business-ecosystem project from CONTINUE_HERE.md. Read docs/PROJECT_STATE.md, docs/CONTINUITY_PROTOCOL.md and AGENTS.md first. Re-verify live GitHub refs, PRs, checks and deployment implications. Do not repeat completed work, skip dependencies, regress stages or create parallel implementations. Follow the owner's standing authorization to merge eligible in-scope PRs after dependency order, review and exact-head CI/security checks pass; do not ask again for routine merge authorization. Do not enable paid provider execution, retrieve credentials, spend money, publish, contact buyers, perform KYC, move funds or make an unapproved manual production deployment. Keep one focused PR per reviewable change and update the checkpoint before stopping.

## Current checkpoint

The most recent verified main SHA, active PR/branch/head, exact check run, and single next action are recorded in `docs/PROJECT_STATE.md`. Treat the checkpoint as a handoff, not a substitute for live verification.

## Source of truth

- `docs/PROJECT_STATE.md` — current integration baseline, merged work, active PR, exact checks, operational limitations, one next action, and historical work that must not be repeated.
- `docs/CONTINUITY_PROTOCOL.md` — rules to prevent lost context, duplicate work, stage regression and unsafe transitions.
- `AGENTS.md` — repository-wide engineering, merge and security constraints.
- `docs/SESSION_HANDOFF_TEMPLATE.md` — structure for an expanded checkpoint when needed.
- Stage documents, PRs, commits and workflow runs — evidence for specific historical/current claims.

**Never treat a chat transcript, model memory, old PR description, or old CI run as proof of current repository state.**
