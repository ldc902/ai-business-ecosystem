# MVP-03E — isolated local Ollama inference adapter

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** owner-host CLI and real native-HTTP adapter inference passed with `qwen3:1.7b`. The separate owner-only local inference API is default-off, loopback-only and disconnected from the business gateway/worker. GitHub Actions run #33 passed all three jobs on commit `a438c9d542c404794270784a36fcef9566f64c12`: Ubuntu full suite 1,729 passed; Ubuntu security regression 212 passed; Windows Ollama adapter tests 37 passed, Stage 48E focused tests 20 passed, and broader proposal/security regressions 220 passed. One non-failing Starlette/httpx TestClient deprecation warning appeared in the Python test jobs. The API remains disabled until the owner explicitly enables it locally.

## Objective

Prepare a no-cloud local inference path while hosted API funding is unavailable. This is a separate local runtime, not a substitute identity for OpenAI, DeepSeek, Groq, or another provider. It must not silently join the live business council or receive business/customer data.

The owner supplied a read-only Windows hardware inventory. Its full device-specific output is intentionally not copied into this public repository. The reported machine is memory-constrained and CPU-oriented, so the initial candidate is a single small quantized model, executed sequentially.

## Model candidate

Initial candidate: **Qwen3 1.7B, Q4_K_M**, Ollama model identifier `qwen3:1.7b`.

The Ollama registry currently reports approximately **1.4 GB** for this quantized model and advertises a 40K model context window. The 40K maximum is not the intended runtime context for this host. Start with a **4,096-token context** and a small output cap; increase only after observing RAM, latency, and stability.

- Model page: https://ollama.com/library/qwen3:1.7b
- Model tags: https://ollama.com/library/qwen3/tags
- Windows install and model-storage guide: https://docs.ollama.com/windows

This model is a feasibility candidate, not evidence that local inference works on the owner's machine. Quality and tokens/second must be measured after installation.

## Adapter contract

New module: `src/ai_company/llm/ollama_local.py`.

- Provider identity is `ollama_local`.
- The only endpoint is hard-coded to `http://127.0.0.1:11434/api/chat`; no caller or environment variable can supply a URL.
- The adapter uses Ollama's native chat JSON API through HTTPX rather than the OpenAI-compatible `/v1` endpoint.
- HTTP proxy environment variables are ignored (`httpx trust_env=False`), redirects are disabled, and no retry loop is implemented.
- The request explicitly sets `think: false`, `stream: false`, and `options.num_predict` from the request's output-token cap.
- Only `message.content` is returned; `message.thinking` is never exposed. Unexpected tool calls and incomplete responses are rejected.
- Model IDs are validated; `:cloud` tags are rejected.
- The configured model is pinned for each adapter instance; request-time model substitution is rejected.
- Prompt and completion usage must be present as non-negative integers in Ollama's `prompt_eval_count` and `eval_count` fields; totals are derived and validated by `TokenUsage`.
- Errors are reduced to safe provider codes and exception class names; request bodies and local prompts are not copied into exception strings.
- There is no cloud fallback and no external URL path.
- The adapter is deliberately **not wired into `LLMGateway`, business role routing, the worker, or the proposal execution system**. This prevents its mere presence from changing current demo/live behavior.

Tests: `tests/test_ollama_local_provider.py`. They use an injected fake HTTP client to verify the native request shape, strict loopback target, thinking suppression, token limits, response validation, usage parsing, tool-call rejection, sanitized errors, and transport cleanup. They do not launch Ollama or prove owner-host runtime availability.

## Owner-host installation and observed CLI results

The owner installed Ollama 0.40.19 with the official Windows PowerShell installer and downloaded `qwen3:1.7b`. The model is recognized by `ollama list`. A CPU-only `ollama ps` observation showed a 4,096-token context and approximately 1.9 GB loaded model memory. A short synthetic CLI prompt with Qwen3's `/no_think` directive returned the exact expected response in approximately 1.41 seconds. This is a successful CLI inference smoke, not a general throughput benchmark; the earlier reasoning-enabled response was much longer, so those timings are not directly comparable.

The user-level `OLLAMA_MODELS` setting points to `D:\\AI\\Ollama\\Models`, and the existing model blobs were copied there. The original default C: model directory is intentionally retained until the active server's storage selection is conclusively verified. Do not delete either copy as part of this stage. The full device-specific hardware inventory remains excluded from this public repository.

## Owner-run real adapter smoke

Added `scripts/smoke_test_ollama_local.py`. It sends one synthetic exact-string prompt through the actual `OllamaLocalProvider` and the native endpoint fixed at `http://127.0.0.1:11434/api/chat`. The adapter enforces loopback-only transport, ignores proxy environment variables, disables redirects and retries, pins the configured local model, disables thinking, and has no cloud fallback. The script prints the synthetic response, elapsed time, and token counts; it does not enable tools, workers, agent routing, code execution, or external provider calls.

Run it from the repository root using the dedicated Windows/Python 3.12 environment:

```powershell
D:\\Projects\\.venvs\\ai-business-ecosystem-stage48e-py312\\Scripts\\python.exe scripts\\smoke_test_ollama_local.py
```

The owner's direct native `/api/chat` probe succeeded: `LOCAL_NATIVE_API_OK`, zero thinking characters, 40 prompt tokens, 5 output tokens, and 1.224 seconds. The subsequent real adapter smoke also passed: `LOCAL_ADAPTER_OK`, 8.201 seconds, 54 prompt tokens, 4 completion tokens, and 58 total tokens. This second result verifies an actual HTTP request through `OllamaLocalProvider`, not just the server CLI or a fake client. The two timings use different prompts and are not directly comparable.

Owner-host adapter smoke result on 1 December 2026:

```text
provider=ollama_local
model=qwen3:1.7b
elapsed_seconds=8.201
prompt_tokens=54
completion_tokens=4
total_tokens=58
response=LOCAL_ADAPTER_OK
result=passed
```

The owner-host adapter smoke and revised hosted test matrix are now complete. Remaining acceptance work:
1. Preserve the original C: model copy until the active D: store is conclusively verified; do not delete model files manually.
2. Keep `LOCAL_INFERENCE_ENABLED=false` unless the owner explicitly opts into the local-only endpoint through local configuration. The feature is not connected to the council or worker.
3. Proceed to MVP-04 only through the real-host OCI sandbox acceptance gate; do not use a host-shell fallback.

## Non-goals and safety gates

- No hosted provider call or API-token purchase.
- No data-sharing with a cloud provider.
- No background worker use or multi-agent orchestration.
- No model-generated code execution.
- No automatic tool use, shell execution, repository modification, publication, or financial operation.
- No change to `DEMO_MODE=true`, the OpenAI canary flag, spend limits, data-sharing grants, or OCI sandbox flags.

Fake-client tests, CLI inference, and real adapter HTTP inference are separate evidence. The owner-host real HTTP adapter smoke has passed. Hosted validation of the revised fake-client and HTTPX MockTransport tests is now complete in run #33 on the integration branch.

## Automated validation — 1 December 2026

[GitHub Actions run #27](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46643883967) completed successfully on commit `71cc42b2d77b8aee971b59e3498a8d14c1429e8e`.

- **Windows / Python 3.12:** both owner-local PowerShell scripts parsed; the new isolated Ollama fake-client unit selection passed; Stage 48E compilation and focused regression passed (**20 passed**); broader Windows-compatible regressions passed (**185 passed**). Each pytest step had one non-failing Starlette/httpx TestClient deprecation warning.
- **Ubuntu / Python 3.12 security regression:** **205 passed, 0 failed**, one non-failing Starlette/httpx warning.
- **Ubuntu / Python 3.12 full repository suite:** full source/test/script compilation passed; **1,694 passed, 0 failed**, one non-failing Starlette/httpx warning.
- All three jobs were assigned distinct GitHub-hosted runners and completed successfully. No Node.js 20 action-runtime deprecation warning appeared.

Run #27's Windows and Ubuntu unit tests used fake OpenAI-compatible clients and predate the native API rewrite. The revised tests use a fake HTTP client and HTTPX MockTransport. They verify the strict native loopback URL, proxy isolation, redirect restrictions, `think: false`, model pinning, cloud-tag rejection, native token usage, sanitized errors, tool-call rejection and transport cleanup. The revised tests passed in GitHub Actions run #33; the owner-host smoke above independently verifies one actual native HTTP adapter request.

### Intermittent pre-existing test failure observed

An earlier full-suite run (#19) had one failure in `tests/test_operational_controls.py::test_concurrent_subsystem_transitions_preserve_every_flag_and_event` because SQLite returned `database is locked` during `PRAGMA journal_mode=WAL`. The latest full-suite run #27 passed the same repository suite. No operational-control production code was changed as part of MVP-03E; track this as a separate intermittent SQLite-concurrency issue rather than attributing it to the Ollama adapter.



## Native API correction and current runner status — 1 December 2026

The owner directly tested Ollama's native chat endpoint with `think: false`. It returned `LOCAL_NATIVE_API_OK`, zero thinking characters, 40 prompt tokens, 5 output tokens, and completed in 1.224 seconds. This proves the native local endpoint behavior for that synthetic request; it does not prove the Python adapter until the owner runs the adapter smoke script.

The adapter was corrected to use Ollama's native `POST /api/chat` JSON API rather than the OpenAI-compatible `/v1/chat/completions` endpoint. The corrected request explicitly disables thinking and streaming, sets the output limit through `options.num_predict`, reads only `message.content`, rejects incomplete responses and unexpected tool calls, and records usage from `prompt_eval_count` and `eval_count`. The transport remains fixed to loopback, uses `httpx.AsyncClient(trust_env=False, follow_redirects=False)`, has no retry loop, and does not support cloud fallback. HTTPX is now declared as a direct runtime dependency.

The revised tests use a fake HTTP client and an HTTPX `MockTransport` test to validate serialization and response handling without contacting a network service. They do not prove the actual owner-host adapter connection.

### GitHub Actions startup failures after the native adapter change

The following push-triggered workflow runs were created but ended with `startup_failure` before any jobs were allocated:

| Run | Commit | Result |
|---|---|---|
| [#28](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46656680461) | `2f8e70a4` | `startup_failure`; no jobs |
| [#29](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46657919480) | `5efaec27` | `startup_failure`; no jobs |
| [#30](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46658001898) | `356ad305` | `startup_failure`; no jobs |
| [#31](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46658022630) | `5338b95b` | `startup_failure`; no jobs |
| [#32](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46658524736) | `c5260cc1` | `startup_failure`; no jobs |

The latest attempt's jobs endpoint returned an empty list. This is a runner/workflow startup problem, not a pytest failure: no code test step ran. The previous successful run #27 predates the native API rewrite and does not validate the revised adapter. The exact cause of the startup failures is not exposed by the available run metadata. Do not mark the revised adapter as CI-validated until a run with allocated Windows and Ubuntu jobs completes.

### Current acceptance boundary

- Direct native Ollama API with `think: false`: **owner-verified passed**.
- Revised adapter implementation and tests: **committed on the integration branch**.
- Revised adapter fake-client / MockTransport tests in a GitHub-hosted runner: **passed in run #33**.
- Real owner-host adapter smoke through `scripts/smoke_test_ollama_local.py`: **passed; 8.201 seconds, 54 prompt tokens, 4 completion tokens, exact `LOCAL_ADAPTER_OK` response**.
- Business council/worker integration and autonomous execution: **still disabled**.

## Current acceptance boundary

- Adapter implementation: committed. The revised native API tests are committed but not yet validated on hosted Windows/Ubuntu runners.
- Owner-host Ollama installation and Qwen3 model download: **completed by the owner**.
- Real local CLI inference: **verified with a synthetic exact-response prompt**; the observed runtime was CPU-only with 4,096 context.
- Direct native `/api/chat` request with `think: false`: **owner-verified passed (1.224 seconds)**.
- Real local HTTP adapter inference through `OllamaLocalProvider`: **owner-verified passed; exact `LOCAL_ADAPTER_OK`, 8.201 seconds, 54 prompt tokens and 4 completion tokens**.
- Final confirmation of active D: model-store selection and safe removal of the old C: copy: **pending; preserve both copies**.
- Business-council/worker integration: **intentionally not enabled**.
- Hosted provider calls, paid spend, model-generated code execution and cloud fallback: **not enabled**.

The native Ollama adapter and its owner-host synthetic HTTP smoke are now verified. The next required evidence is successful hosted validation of the revised Windows/Ubuntu adapter tests. After that, a separately owner-gated local inference route may be designed; provider council/worker routing remains intentionally disabled.


## Owner-only local inference entry point — 1 December 2026

A separate owner-controlled API entry point is added without wiring the local adapter into `LLMGateway`, business role routing, the council, worker, or proposal execution system.

- `LOCAL_INFERENCE_ENABLED` defaults to `false`. Enabling requires the separate owner-admin credential and API `HOST` binding of `127.0.0.1`, `::1`, or `localhost`.
- The model is pinned to `qwen3:1.7b`; cloud model tags and request-time model substitution are rejected.
- Each native Ollama request explicitly uses a 4,096-token context and an output cap of at most 256 tokens.
- The owner-only POST endpoint requires an explicit `synthetic` or `public` data-scope declaration and applies common high-risk pattern screening before inference. Pattern screening is not complete DLP and does not prove arbitrary text safe.
- Requests are serialized to one at a time on the CPU-constrained host.
- The SQLite audit journal stores only a prompt SHA-256, data-scope declaration, token counts, duration, outcome and safe error code. It does not store prompt text or generated response text. Database triggers reject UPDATE and DELETE against the event table.
- Owner-only status and event-inspection endpoints do not probe Ollama. The route has no tools, shell, repository, publication, financial or code-execution capability and no cloud fallback.

This is a local development capability, not business-agent activation. It remains disabled by default. `DEMO_MODE=true`, provider spend/data-sharing gates, and OCI proposal-execution gates remain unchanged.

The new tests cover configuration fail-closed behavior, owner authentication, default-off state, data-policy rejection, metadata-only append-only audit, provider-failure sanitization and the native request context/output cap. They are included in the Windows and Ubuntu CI regression jobs. Run #33 passed the full Ubuntu suite (1,729), Ubuntu security regression (212), Windows adapter tests (37), Windows Stage 48E focused tests (20), and Windows broader proposal/security regression (220). All three CI jobs succeeded.


## Hosted CI evidence — run #33

**Workflow run:** [Stage 48E Windows Validation #33](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46663591702)  
**Commit:** `a438c9d542c404794270784a36fcef9566f64c12`  
**Outcome:** all three jobs succeeded.

| Job / selection | Result |
|---|---:|
| Ubuntu / Python 3.12 full repository suite | 1,729 passed |
| Ubuntu / Python 3.12 security regression | 212 passed |
| Windows / Python 3.12 Ollama adapter tests | 37 passed |
| Windows / Python 3.12 Stage 48E focused selection | 20 passed |
| Windows / Python 3.12 broader proposal/security regression | 220 passed |

All compile steps succeeded. Python test jobs reported one non-failing Starlette/httpx TestClient deprecation warning. CI used fake clients/HTTPX MockTransport for local adapter tests; it did not contact the owner's Ollama server or any paid cloud provider. This is hosted CI evidence, not end-to-end activation on the owner's host.

**Acceptance status:** hosted CI validation for this increment is complete. This does not enable the feature, connect it to business agents, prove host-local API behavior end-to-end, or satisfy MVP-04 OCI sandbox acceptance.
