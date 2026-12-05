# Stage 96 — Local source-review result and semantic diagnostic follow-up

**Date:** 4 December 2026  
**Reviewed run:** `256fb2f6-d529-42b2-aee3-cd26b4d0364c`  
**Source:** `fix/ollama-result-bound-run-failure-2026-12-04` @ `d04c23cdca90e7cd95ded7a5b0c971c99cb5d939`  
**Validation evidence:** `20114a8b-9f2e-4e33-be74-861e0ac93e60` — locally consistent; 1,440 total, 1,439 passed, 0 failed, 0 errors, 1 skipped  
**Reviewer message:** `e0e25438-2988-411b-87d1-209213f28331`  
**Status:** Real local inference completed; artifact integrity verified; semantic review failed; no owner acceptance.

## Run outcome

The one authorized local task cycle completed:
- Qwen3 implementer model: `qwen3:1.7b`.
- Semantic reviewer model: `gemma3:4b`.
- Run ID: `256fb2f6-d529-42b2-aee3-cd26b4d0364c`.
- Artifact: `.agent-artifacts/256fb2f6-d529-42b2-aee3-cd26b4d0364c/result.md`, 1,745 bytes.
- Artifact SHA-256: `1feaf49b85ffe4be17d417558ba0389234c14e79a717d0de7d1047e7510e9f18`.
- Manifest records the exact provider/model, run ID, source branch/SHA and task-contract digest.
- Artifact byte and provenance verification succeeded.
- The local validation bundle matched the run's exact source and was recorded as supplementary unsigned evidence.
- Semantic assessment failed; zero of six criteria were assessed.
- Reviewer verdict remained blocked. Approval and code execution remained disabled.

The one-run authorization is consumed. Do not replay this run, re-review its acknowledged message, or start another inference without separate authorization.

## Artifact quality assessment

The implementer artifact is a broad summary, not a criterion-by-criterion source review. It omits the exact branch/SHA gate, path/tree-mode validation, file/byte limits, NUL/UTF-8 policy, detailed output/deadline mechanics, and the shared deadline.

It also refers to `test_bounded_git_does_not_kill_process_when_no_timeout()`, which is not present in the supplied `tests/test_bounded_git.py`. The actual success-path test is `test_bounded_git_closes_stdout_after_success()`. This is a concrete unsupported test-name assertion.

The source files themselves contain the relevant controls:
- `GitWorkspaceReader.read()`: exact HEAD/branch pinning, literal pathspec, returned-path checks, regular blob modes, 12-file/8,192-byte per-file/24,576-byte aggregate caps, NUL and strict UTF-8 rejection, 5-second command and 30-second shared monotonic deadline.
- `run_bounded_git()`: shell-free subprocess, isolated `GIT_*` environment, stdout cap, termination on overflow/timeout and pipe cleanup.
- The selected tests cover bounded subprocess success/timeout/environment behavior and reader deadline/late-result handling.

This was only a four-file review. No whole-project or deployment-readiness claim is made.

## Semantic failure observability gap

`AgentReviewClient.process_once()` caught `SemanticAcceptanceError` but recorded only its exception class, discarding the assessor's code-authored diagnostic message. Therefore the terminal output cannot distinguish invalid JSON, incomplete criterion coverage, unsupported status, non-verbatim excerpt, model mismatch, or other bounded validation errors. The raw model response was not retained, which remains the desired privacy boundary.

A small follow-up change preserves only the bounded, single-line exception diagnostic (up to 240 characters) in the review finding. It does not persist raw model output or prompt data, change the blocked verdict, approve work, change the run lifecycle, or invoke another model.

## Safety and operational status

- This run does not constitute a successful semantic review or owner acceptance.
- The task-result and review records must remain preserved.
- No source changes were made by the agent run.
- No provider dispatch, generated-code execution, deployment, publication, buyer contact, purchase, or payout occurred.
- The local runner was one-shot with a temporary loopback API; this does not prove a persistent worker is deployed.
- A future inference attempt requires separate owner authorization after the diagnostic change is validated.


## Follow-up implementation checkpoint — 5 December 2026

The bounded diagnostic follow-up has been selectively recovered onto a clean branch based on current main commit `ebbcdab776c0070305493575d02a25117e15a81b`, rather than merging the stale PR #188 ancestry.

- Branch: `feat/stage-96-semantic-review-diagnostics-recovery-2026-12-05`
- Preserved only the semantic diagnostic helper, reviewer finding addition, focused regression tests, and this stage note.
- The helper collapses whitespace, removes control characters, and truncates the fixed code-authored `SemanticAcceptanceError` diagnostic to 240 characters.
- Regression tests confirm the reviewer remains blocked, assesses zero criteria on semantic failure, preserves the safe diagnostic, and does not persist a deliberately attached raw model-response marker.
- No local inference, task replay, reviewer-message replay, or new owner-machine run is performed. The previously recorded one-run authorization remains consumed.
- Exact-head CI and CodeQL are required before merge; no owner acceptance or operational-readiness claim is implied.


## Unicode diagnostic hardening — 5 December 2026

Static review found that the initial sanitizer filtered ASCII control characters but did not explicitly remove all Unicode `Cc` controls. The helper now uses `unicodedata.category(char) != "Cc"`. The regression test supplies actual U+0081 and U+009F characters and verifies that they are removed. It also confirms newline normalization and the 240-character limit.

Source/test commits: `8201ede74b452851f60f320e8a37c7efccd82c73`, `1e6942ea146a50824553eed03b2cd3b2765e4bc1`, and `6935777e5ffa146925d0f34f1fd7a66ea50bbe3c`.

CodeQL [47512570309](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47512570309) passed 3/3 on the code/test head. CI [47512572807](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47512572807) remained pending with no jobs exposed by the Actions jobs endpoint at last inspection; predecessor-head CI is not evidence for this code.


## Final exact-head validation and council merge gate — 5 December 2026

- Final source/test head before this documentation-only synchronization: `906d39acfc14f3f3b64f55c1713f4abd62b7e182`.
- CI [47512923883](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47512923883) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs. Each reported 1,525 passed, 1 skipped and 3 warnings; compileall passed.
- CodeQL [47512920178](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47512920178) passed Python, Actions and JavaScript/TypeScript (3/3).
- No Pages/deployment check appeared in the PR check inventory. PR #202 has no review submissions or threads.
- The repo has no dedicated AI-council workflow; the legacy multi-role council is demo-only and non-demo readiness fails closed. Automated CI and this assistant's static review are not an independent AI-council vote. PR #202 therefore remains Draft and must not be merged around this governance requirement.
- The previously recorded owner-machine inference authorization is consumed. No local inference, task replay, provider call, generated-code execution, deployment or external action was initiated.


## Fresh documentation-head validation — 5 December 2026

Documentation checkpoint `7f387d57019caa6f15f50f7da29ca62dc3843cbe` passed pull-request CI [47513666631](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47513666631) across all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs. Each reported 1,525 passed, 1 skipped and 3 warnings; compileall passed. CodeQL [47513662915](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47513662915) passed all three analyzers. The duplicate push run was cancelled by same-branch concurrency and is not counted.

PR #202 remains Draft with zero submitted reviews/threads. No real AI-council workflow exists; the legacy council/worker is still demo-only and the live-mode guard stays fail-closed. Therefore the PR must not be marked ready or merged around the council requirement. The old local inference authorization remains consumed.
