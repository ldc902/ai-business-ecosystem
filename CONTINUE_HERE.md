# Continue the AI Business Ecosystem project

**Start here whenever a chat is interrupted, restarted, or loses context. Do not rely on chat history as the project record.**

1. Read [the current project checkpoint](docs/PROJECT_STATE.md).
2. Read [the continuity protocol](docs/CONTINUITY_PROTOCOL.md).
3. Re-verify live GitHub facts (default branch SHA, open PRs, exact PR head SHAs, checks, and deployment implications). The checkpoint is a handoff, not a substitute for verification.
4. Continue only the single **Next action** recorded in the checkpoint, unless new evidence or an owner decision changes it.
5. Before ending or switching tasks, update `docs/PROJECT_STATE.md` and leave the next exact action, blockers, approvals, and evidence.

## Resume prompt

Copy this into a new chat:

> Resume the ldc902/ai-business-ecosystem project from CONTINUE_HERE.md. Read docs/PROJECT_STATE.md and docs/CONTINUITY_PROTOCOL.md first. Re-verify the repository and exact PR/check states before acting. Do not repeat completed work, skip dependencies, move backwards in stages, merge PRs, or trigger deployment without the required owner approval. Continue the recorded next action and update the checkpoint before stopping.

## AI agent instructions

Repository-wide instructions for coding agents are in [AGENTS.md](AGENTS.md). They require reading the checkpoint before changing code and updating it after meaningful work.

## Source of truth

- `docs/PROJECT_STATE.md` — compact, current handoff state; update this after meaningful work.
- `docs/CONTINUITY_PROTOCOL.md` — rules that prevent lost context, duplicate work, stage regression, and unsafe transitions.
- `docs/SESSION_HANDOFF_TEMPLATE.md` — required structure for each checkpoint update.
- Existing stage documents, PRs, commits, tests, and audit records — evidence for claims. When records disagree, prefer verified repository evidence and record the discrepancy.

**Do not treat a chat transcript, model memory, old PR description, or old CI run as proof of current repository state.**
