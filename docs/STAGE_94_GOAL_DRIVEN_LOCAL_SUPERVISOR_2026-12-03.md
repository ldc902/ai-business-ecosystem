# Stage 94 — goal-driven local supervisor and durable queue/runtime/reviewer handoff

**Date:** 3 December 2026  
**Repository:** `ldc902/ai-business-ecosystem`  
**Baseline:** PR #176 checkpoint merge `b8c87f38c85e1ba850b6c495f6445bb745baa0da`  
**Status:** Merged via PR #180 at `c1fbf18c90ef1edf1545a3b9e320945b98ae829b`. The post-merge baseline was subsequently superseded by later mainline integrations; Stage 95 failure closure was selectively recovered and merged via PR #201. Current exact-main validation is recorded in `docs/PROJECT_STATE.md`.

## Objective

Connect the persisted owner goal planner and Stage 93 durable no-provider queue to the existing loopback Ollama implementer and independent evidence reviewer. Reuse existing ledgers and bounded CLIs. Do not create a second planner, queue, run ledger, artifact store, provider-spend ledger, or always-on service.

## Delivered in this increment

- Local bootstrap now registers the local product/work item, records an owner goal and one-task dependency plan, configures the executive planner identity, and calls the existing `GoalRunPlanner.assign_task()`.
- The planner selects the enabled capability-compatible implementer, pins the registered source branch/SHA and path allowlist, records a source-bound run and task-context message, then enqueues the existing `agent_run_no_provider` task.
- `QueueWorker` and `WorkerService` accept an optional allowlist of registered queue task types. The local supervisor invokes the existing worker service once with `--task-type agent_run_no_provider --skip-scheduler-tick`; it neither materializes unrelated due schedules nor claims the other research/autonomy handlers as part of this one-task operation. Ordinary worker invocations keep scheduler ticking enabled by default.
- The no-provider queue handler verifies the source-bound batch/context, performs the planned-to-running transition, records the status receipt and acknowledges the context message. The queue item may be `succeeded` while the agent run remains `running`; these are distinct state machines.
- `AgentRuntimeClient` now resumes a run already started by Stage 93 instead of attempting an invalid `running -> running` transition. A planned run can still be started directly for existing callers.
- The run inbox and independent review inbox accept an exact run-ID filter. The runtime and reviewer CLIs expose `--run-id`; the local supervisor passes the bootstrapped ID to both so persistent inboxes cannot cause a different task to be implemented or reviewed.
- The existing `ai-ecosystem-local-run` supervisor keeps temporary API, Ollama and child-process transports loopback-only. One-time implementer/reviewer credentials are piped over stdin, excluded from argv/environment and redacted from child output. The temporary API is stopped in a `finally` block.

## Intended bounded execution sequence

1. Verify the exact local Git branch/SHA, path allowlist, loopback Ollama endpoint and installed model tag before creating the goal/run.
2. Bootstrap the source-bound portfolio product/work item, owner goal/plan and automatic specialist assignment.
3. Start a temporary API bound to `127.0.0.1` and verify worker-aware readiness.
4. Run one task-filtered `WorkerService --once --skip-scheduler-tick` pass to consume only `agent_run_no_provider` without materializing other scheduled occurrences.
5. Run the Ollama implementer for the exact run ID; persist the result under `.agent-artifacts/<run-id>/` and hand it to the reviewer.
6. Run the independent evidence reviewer for that same run ID.
7. Stop the temporary API and report the queue receipt, model run and reviewer result.

## Lifecycle and security invariants

- The queue task status (`succeeded`) means only that the durable handoff handler validated/acknowledged its batch. It does not mean product work succeeded.
- The agent run can only move to `awaiting_review` after a linked task-result message is recorded. The reviewer cannot approve or complete the run.
- Reviewer verdict remains blocked when semantic correctness or owner approval is not established. Owner adjudication/completion remains a separate action.
- Exact source SHA, task-contract digest, linked messages, registry snapshot and artifact bytes remain part of the existing run/review checks.
- Runtime/reviewer API URLs remain loopback-only. Tokens do not enter process arguments, inherited environment variables, persistent SQLite, logs or chat.
- The local one-shot queue runner skips scheduler materialization and filters to `agent_run_no_provider`; unrelated queue task types remain pending.
- `DEMO_MODE=true`; OpenAI, DeepSeek and Groq network dispatch remain disabled. No provider credentials are read and no paid provider call is made.
- Generated code is not executed; source files and Git history are not modified by the model worker; no GitHub write, PR creation, deployment, publication, buyer contact or financial action occurs.

## Validation plan

- Run the focused local-bootstrap, local-stack, goal planner, worker-service, runtime-client and review-client tests.
- Run the full six-platform Python matrix (Ubuntu/macOS/Windows × Python 3.11/3.12) and all three CodeQL analyzers on the exact PR head.
- Run the local-stack end-to-end integration test against a deterministic fake loopback Ollama HTTP server. This proves the wiring and safety barriers only; it is not evidence of inference from a real installed model.
- On the owner's machine, separately run `ai-ecosystem-local-run --model <installed-tag> --path <safe-relative-path> ...` and retain the exact source SHA, run ID, artifact digest and reviewer result. Do not claim that machine-side run until its evidence is returned.

## Not delivered / remaining gates

- A verified real Ollama inference run on the owner's machine is not available from GitHub CI.
- The reviewer is an independent deterministic evidence gate; it is not an autonomous semantic acceptance model and cannot approve work.
- Generated-code execution, repository writes, GitHub PR creation and unattended multi-task autonomy remain disabled.
- The council/`BusinessOrchestrator` provider path is still demo-only. Provider rate cards, hard caps, invoice reconciliation and cloud-host credential locality remain unresolved; keep all provider switches off.
- Railway resources remain staged only. No recurring-cost approval, Railway deployment, public domain, backup/restore proof or production operation is included.
- The user's unfinished product repositories have not yet been registered as separate portfolio products/work items. This stage proves the local supervisor path; product onboarding follows only after the owner-machine smoke test passes.

## Next dependency

Run the one-command local smoke test on the owner's machine using a real installed Ollama model against main `c1fbf18c90ef1edf1545a3b9e320945b98ae829b`. Capture the exact source SHA, run ID, durable queue receipt, artifact digest, reviewer verdict and exit code. The synthetic CI fake-Ollama test is not an operational proof. Only after the local cycle passes should the first unfinished product be registered with its exact repository branch/SHA, dependencies, acceptance criteria and narrow path allowlist.


## Owner-machine smoke-test incident and retry-safety correction — 3 December 2026

The operator verified the clean source checkout, Python 3.12 package installation and local qwen3:1.7b model availability. The initial default-README.md attempt exceeded the workspace reader's per-file limit (8,192 bytes). A read-only check confirmed that this Stage 94 document is 6,820 bytes and passes the reader preflight.

The retry using this smaller document stopped during the bootstrap subprocess with exit code 1, before the one-task worker/runtime/reviewer sequence. The local database inspection found repeated planned goals with identical task plans; only the earlier cancelled goal had an assignment. No successful model response, task-result artifact or reviewer verdict was produced. The queue receipt from the earlier attempt records only handoff validation, not task completion.

Source inspection identified a retry hazard: bootstrap creates a portfolio work item and then the planner searches globally by objective and acceptance criteria. When more than one queued/planning item has identical text, the planner correctly rejects the ambiguity. The bootstrap already has the exact newly created work-item ID, so the corrective branch passes that ID to the planner and validates its objective/criteria instead of rediscovering by text. Callers without an ID retain the existing ambiguity rejection. The local launcher now reports only a fixed allowlisted bootstrap exception type and does not echo arbitrary child stderr or credential values.

Exact-head regression/CI/security checks are pending for this correction. A successful real Ollama inference on the owner's machine remains unverified; do not onboard product repositories yet.
## Retry-safety correction validation update — 4 December 2026

The bootstrap identity correction is under PR [#182](https://github.com/ldc902/ai-business-ecosystem/pull/182). On implementation head eb0293ff1c556303d436550736a4ea95a7d9f143, CodeQL passed all three analyzers and five of six OS/Python CI jobs passed. The sixth job, macos-latest / Python 3.12, remained queued with no runner allocated (runner ID 0, no name, no steps); it had not begun executing tests. The documentation checkpoint that records this finding is being committed separately and advances the PR head, so only fresh checks on the resulting exact head may be used for merge approval.

GitHub's official status history records a December 2, 2026 Webhooks and Actions incident with delayed/paused background Actions processing. This is context only, not a proven cause of this specific queued job. No job log exists before a runner starts. PR #182 remains draft/unmerged; do not repeat the owner-machine smoke test until the correction passes exact-head CI/security validation and merges.

## Superseding post-merge handoff — 4 December 2026

PR #182 is merged as `793632a5e2273aa4a5bde4a30c9f15e7bb8b1398`. The exact PR-head six-platform CI and three CodeQL analyzers passed. The remaining gate is the post-merge main CI run [47162071430](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47162071430), followed by one controlled owner-machine Ollama run.

Important input correction: this detail document now measures 10,025 bytes, above the local workspace reader's 8,192-byte per-file limit. The earlier 6,820-byte preflight was performed before the incident addenda were appended and is no longer valid. Use the refreshed compact `CONTINUE_HERE.md` as the one-task source after the post-merge main CI passes. Do not repeat the old command against this detail document. Preserve the local SQLite audit history and stop after one attempt if the runtime fails.


## Final post-merge CI validation — 4 December 2026

The post-merge main CI run [47162071430](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47162071430) completed successfully on merge commit `793632a5e2273aa4a5bde4a30c9f15e7bb8b1398`: all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed. Main CodeQL [47162081112](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47162081112) passed 3/3 analyzers; wheel build and attestation checks also passed.

The cited main CI and security runs above apply to main commit `793632a5e2273aa4a5bde4a30c9f15e7bb8b1398`; they are not checks for the later pinned local source `aa50fe072d027cc6ed6336a19ac3c172d40ff037`. The owner-machine run has since been executed once; see the result and limitations below. Do not repeat or replay it.

The local run's declared input scope was only `CONTINUE_HERE.md`. The source-bound `GitWorkspaceReader` reads only explicitly allowlisted tracked Git files; it does not scan the repository. Limits are 12 files, 8,192 bytes per file, and 24,576 bytes total. Consequently the model received handoff instructions but no implementation source, then repeated a stale next-step instruction. Its output is not an operational-readiness or source-code analysis.

A future separately authorized task must name actual source and test files as repeated `--path` arguments and require file-specific findings. At PR #186 head `5de0f6d4970d8c18bdf309a15e996acf24539424`, `src/ai_company/workspace_reader.py` (7,104 bytes) and `tests/test_workspace_reader.py` (3,928 bytes) form one bounded example scope within the reader limits. This would assess only the workspace reader, not whole-project readiness.

## Owner-machine Qwen3 run and reviewer configuration — 4 December 2026

A real Ollama run on the PR #186 source completed model inference, handed one task to the independent reviewer, and verified the result artifact bytes. The reviewer correctly remained `blocked`: the one-command supervisor invoked the reviewer without its optional `--semantic-model` or `--validation-run-id` parameters. Thus semantic assessment was `not_configured`, zero acceptance criteria were assessed, and operator validation evidence was `not_supplied`. The task-result was acknowledged by the reviewer; do not attempt to replay/re-review that same inbox message. Preserve the run and review records.

The supervisor now accepts two optional reviewer inputs:
- `--semantic-model <installed-distinct-model>`: a separate loopback Ollama model for advisory per-criterion assessment. It must differ from the implementer model and be installed locally. It does not grant acceptance.
- `--validation-run-id <uuid>`: a UUID returned by `ai-ecosystem-validation-evidence`. The evidence must pin the exact same branch and full source SHA as the new run. It is unsigned, supplementary local evidence only.

Example preparation on the exact intended checkout:

```powershell
git rev-parse --abbrev-ref HEAD
git rev-parse HEAD
ollama list
ai-ecosystem-validation-evidence --expected-branch <exact-branch> --expected-sha <exact-40-character-sha>
```

Then pass the returned validation UUID and an installed *different* model tag to `ai-ecosystem-local-run`:

```powershell
ai-ecosystem-local-run --model <implementer-model> --semantic-model <different-installed-model> --validation-run-id <validation-run-uuid> --path CONTINUE_HERE.md
```

Both options are optional and are passed only to the reviewer. The semantic model's result remains advisory; the validation bundle is unsigned and cannot prove who executed tests; the reviewer verdict remains blocked and owner acceptance remains a separate explicit gate. Paid provider dispatch and generated-code execution remain disabled.

## Current status clarification — 5 December 2026

The Stage 94 code remains an operator-started, one-task local path, not an always-on worker. The historical owner-machine run recorded in this document was not accepted: the independent semantic review returned `blocked`. Its one-run authorization is consumed and must not be replayed. Stage 95 is now merged via PR #201; see `docs/STAGE_95_OLLAMA_RESULT_BOUNDS_AND_FAILURE_CLOSURE_2026-12-05.md`. No current-main local inference or production operation is claimed.
