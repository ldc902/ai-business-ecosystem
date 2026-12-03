# Stage 94 — goal-driven local supervisor and durable queue/runtime/reviewer handoff

**Date:** 3 December 2026  
**Repository:** `ldc902/ai-business-ecosystem`  
**Baseline:** PR #176 checkpoint merge `b8c87f38c85e1ba850b6c495f6445bb745baa0da`  
**Status:** Merged via PR #180 at `c1fbf18c90ef1edf1545a3b9e320945b98ae829b`. Exact PR-head CI passed 6/6 OS/Python jobs, CodeQL passed 3/3 analyzers, and the Cloudflare Pages preview passed. Post-merge main CI/CodeQL verification was still pending at checkpoint creation.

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

The owner-machine one-task local run is now the next acceptance gate, after the small documentation handoff PR merges. Use `CONTINUE_HERE.md` (4,181 bytes on the checkpoint branch) as the input file. This stage detail document remains above the 8,192-byte reader limit and must not be used as the local-run input. Do not run more than one attempt without first inspecting the result.


## Superseding owner-machine inference update — 4 December 2026

The owner has now completed one real local Ollama request on `main@153addf21f599d62181faac79fb4ee633bffac46` using `qwen3:1.7b`. Run ID: `7b94efb8-d5dc-4641-98c9-f8e830f0ea26`. The run reported `Simulated only: False`, one task handed to review, and run status `awaiting_review`. The queue handoff succeeded. This supersedes the earlier statement in this document that no owner-machine local inference had been demonstrated.

The deterministic reviewer recorded one blocked review. Artifact bytes were not verified (`artifact_bytes_verified=False`), semantic assessment was not run, no separate operator validation bundle was supplied, and one finding was recorded. The reviewer-result message ID is `9f4dfc06-5664-484a-bb94-c156528ef7b3`; the task-result message ID is `e85cfe03-1e6b-40ae-821d-ed25bb403927`. The single finding with a non-empty artifact reference corresponds in the current code to one concrete artifact verifier exception; the CLI prints only the finding count, so inspect the exact persisted review payload.

Next action: read-only inspect `.agent-artifacts/7b94efb8-d5dc-4641-98c9-f8e830f0ea26/result.md`, its `manifest.json`, and the exact task/review message rows in the existing SQLite database. Do not repeat the task or reviewer, modify artifacts/messages, delete `data/`, clean the checkout, or overwrite SQLite. Preserve the previously observed untracked `data/` and `src/ai_business_ecosystem.egg-info/` directories. Once the precise verifier error is known, fix only the demonstrated cause.

The run maintained `provider dispatch disabled`, `code execution disabled`, and loopback-only temporary API behavior. This proves local inference and handoff only; artifact integrity, semantic correctness, owner acceptance and product onboarding remain gated.


## Exact artifact-review root cause confirmed — 4 December 2026

Read-only diagnostics from the owner machine confirm the artifact files are internally consistent: result.md is 151 bytes; its SHA-256 matches the task-result reference, manifest digest and exact task-result summary; manifest.json is canonical and all run/source metadata match the persisted run row.

The persisted reviewer finding is: `Artifact integrity verification failed: The run provider_name metadata is invalid.`

Root cause: `POST /v1/agent/reviews/inbox` omitted `provider_snapshot` and `model_snapshot` from the reduced serialized run packet. The artifact verifier requires both fields. The persisted SQLite run row and artifact manifest already have the correct values. The whitespace-normalization hypothesis is disproved by the byte-for-byte matching output.

PR [#185](https://github.com/ldc902/ai-business-ecosystem/pull/185) adds the two immutable snapshot fields to the API response and a regression test. Preserve the existing acknowledged task-result and blocked review message; do not replay, rewrite, or delete them. No local database or artifact file was changed.


## Reviewer-inbox fix validation and current merge gate — 4 December 2026

PR [#185](https://github.com/ldc902/ai-business-ecosystem/pull/185) now passes exact-head CI 6/6, CodeQL, all three analyzers, and its Cloudflare Pages PR preview on head `9cc738a1480bf040ff016e29db6e361780267269`. CI run [47173147274](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47173147274) completed successfully on retry attempt 2. The retry resolved the transient Windows Python 3.11 test-fixture timeout without a source change; the final Windows suite reported 1,409 passed, 1 skipped, 2 warnings.

The regression test verifies that the reviewer inbox serializes the immutable `provider_snapshot` and `model_snapshot` values from the persisted run row. The code fix is ready, but PR #185 remains open and unmerged.

**Merge stop condition:** the repository charter says Cloudflare Pages automatically deploys on PR merges and requires separate owner approval for that public publication action, unless an authorized administrator decouples the automatic deployment. Do not merge PR #185 or the docs checkpoint PR #184 until that condition is resolved. Their Pages checks are branch previews, not AI API/worker production deployments.

After approval/decoupling and merge, use a new controlled owner-machine Ollama/reviewer run to verify the corrected end-to-end artifact path. Preserve the original blocked run and audit messages. Do not onboard the unfinished product repositories before the new run's artifact and review evidence is verified.


## PR #185 merge and corrected reviewer path — 4 December 2026

PR [#185](https://github.com/ldc902/ai-business-ecosystem/pull/185) merged at main commit `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`. Its two-file source change passes exact PR-head six-platform CI, CodeQL and all three analyzers. The Windows Python 3.11 retry passed with 1,409 tests passed, 1 skipped and 2 warnings. The reviewer-inbox serializer now passes the immutable provider/model snapshots required by `LocalAgentArtifactVerifier`.

The Pages check on the merge commit reports deployment success and returns the preview URL `https://eda03a64.seller-screening-research.pages.dev`. This is not proof that the AI API, durable worker or production alias is running.

Post-merge CI run [47180296901](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47180296901) and security run [47180293725](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47180293725) remain in progress at this checkpoint. Once they are green, perform one new local Ollama/reviewer run on the corrected main SHA. Preserve the historical blocked run and the local SQLite/artifact state. PR #184 remains an open docs checkpoint; its merge would trigger its own Pages publication side effect and is not covered by the specific approval for PR #185.
