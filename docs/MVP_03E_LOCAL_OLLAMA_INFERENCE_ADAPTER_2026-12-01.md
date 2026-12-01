# MVP-03E — isolated local Ollama inference adapter

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** adapter and deterministic unit tests passed on Windows and Ubuntu in GitHub Actions run #27. The owner has since installed Ollama, downloaded `qwen3:1.7b`, and verified real CPU-only CLI inference. The real OpenAI-compatible HTTP adapter smoke test is the remaining MVP-03E acceptance step.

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
- The only endpoint is hard-coded to `http://127.0.0.1:11434/v1`; no caller or environment variable can supply a URL.
- HTTP proxy environment variables are ignored (`httpx trust_env=False`).
- Redirect following is disabled.
- SDK retries are disabled (`max_retries=0`).
- The SDK receives a fixed non-secret placeholder key, because the compatibility client requires a key parameter and the local Ollama server ignores it.
- Model IDs are validated; `:cloud` tags are rejected.
- The configured model is pinned for each adapter instance; request-time model substitution is rejected.
- Streaming, tools and reasoning-effort overrides are not exposed.
- Prompt/completion/total usage must be present, non-negative integers, and arithmetically consistent.
- Errors are reduced to safe provider codes and exception class names; request bodies and local prompts are not copied into exception strings.
- There is no cloud fallback and no external URL path.
- The adapter is deliberately **not wired into `LLMGateway`, business role routing, the worker, or the proposal execution system**. This prevents its mere presence from changing current demo/live behavior.

Tests: `tests/test_ollama_local_provider.py`. They use an injected fake OpenAI-compatible client; they prove request construction and fail-closed behavior only. They do not launch Ollama, download a model, or prove real local inference.

## Owner-host installation and observed CLI results

The owner installed Ollama 0.40.19 with the official Windows PowerShell installer and downloaded `qwen3:1.7b`. The model is recognized by `ollama list`. A CPU-only `ollama ps` observation showed a 4,096-token context and approximately 1.9 GB loaded model memory. A short synthetic CLI prompt with Qwen3's `/no_think` directive returned the exact expected response in approximately 1.41 seconds. This is a successful CLI inference smoke, not a general throughput benchmark; the earlier reasoning-enabled response was much longer, so those timings are not directly comparable.

The user-level `OLLAMA_MODELS` setting points to `D:\\AI\\Ollama\\Models`, and the existing model blobs were copied there. The original default C: model directory is intentionally retained until the active server's storage selection is conclusively verified. Do not delete either copy as part of this stage. The full device-specific hardware inventory remains excluded from this public repository.

## Owner-run real adapter smoke

Added `scripts/smoke_test_ollama_local.py`. It sends one synthetic exact-string prompt through the actual `OllamaLocalProvider` and the OpenAI-compatible endpoint fixed at `http://127.0.0.1:11434/v1`. The existing adapter enforces loopback-only transport, ignores proxy environment variables, disables redirects and retries, pins the configured local model, and has no cloud fallback. The script prints the synthetic response, elapsed time, and token counts; it does not enable tools, workers, agent routing, code execution, or external provider calls.

Run it from the repository root using the dedicated Windows/Python 3.12 environment:

```powershell
D:\\Projects\\.venvs\\ai-business-ecosystem-stage48e-py312\\Scripts\\python.exe scripts\\smoke_test_ollama_local.py
```

The next acceptance sequence is:
1. Run the owner-run adapter smoke script and confirm `result=passed`.
2. Review its response, latency, and usage counts; this verifies the actual local HTTP compatibility path, unlike the existing fake-client tests.
3. Keep the C: model copy until the active D: store is verified; do not delete model files manually during this test.
4. Only after the real adapter smoke succeeds, design a separately owner-gated local inference entry point. Do not wire the adapter into the council or worker automatically.

## Non-goals and safety gates

- No hosted provider call or API-token purchase.
- No data-sharing with a cloud provider.
- No background worker use or multi-agent orchestration.
- No model-generated code execution.
- No automatic tool use, shell execution, repository modification, publication, or financial operation.
- No change to `DEMO_MODE=true`, the OpenAI canary flag, spend limits, data-sharing grants, or OCI sandbox flags.

Fake-client tests and successful CLI inference are distinct evidence. The remaining gate is a real HTTP call through `OllamaLocalProvider`; CLI success alone does not close adapter acceptance.

## Automated validation — 1 December 2026

[GitHub Actions run #27](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46643883967) completed successfully on commit `71cc42b2d77b8aee971b59e3498a8d14c1429e8e`.

- **Windows / Python 3.12:** both owner-local PowerShell scripts parsed; the new isolated Ollama fake-client unit selection passed; Stage 48E compilation and focused regression passed (**20 passed**); broader Windows-compatible regressions passed (**185 passed**). Each pytest step had one non-failing Starlette/httpx TestClient deprecation warning.
- **Ubuntu / Python 3.12 security regression:** **205 passed, 0 failed**, one non-failing Starlette/httpx warning.
- **Ubuntu / Python 3.12 full repository suite:** full source/test/script compilation passed; **1,694 passed, 0 failed**, one non-failing Starlette/httpx warning.
- All three jobs were assigned distinct GitHub-hosted runners and completed successfully. No Node.js 20 action-runtime deprecation warning appeared.

The Windows and Ubuntu unit tests use fake OpenAI-compatible clients. They verify the adapter's strict loopback URL, proxy isolation, redirect/retry restrictions, model pinning, cloud-tag rejection, usage validation, sanitised errors and transport cleanup. They do not launch Ollama or prove a real local model response.

### Intermittent pre-existing test failure observed

An earlier full-suite run (#19) had one failure in `tests/test_operational_controls.py::test_concurrent_subsystem_transitions_preserve_every_flag_and_event` because SQLite returned `database is locked` during `PRAGMA journal_mode=WAL`. The latest full-suite run #27 passed the same repository suite. No operational-control production code was changed as part of MVP-03E; track this as a separate intermittent SQLite-concurrency issue rather than attributing it to the Ollama adapter.

## Current acceptance boundary

- Adapter implementation: committed and automated Windows/Ubuntu tests passed.
- Owner-host Ollama installation and Qwen3 model download: **completed by the owner**.
- Real local CLI inference: **verified with a synthetic exact-response prompt**; the observed runtime was CPU-only with 4,096 context.
- Real local HTTP adapter inference through `OllamaLocalProvider`: **pending owner-run smoke script**.
- Final confirmation of active D: model-store selection and safe removal of the old C: copy: **pending; preserve both copies**.
- Business-council/worker integration: **intentionally not enabled**.
- Hosted provider calls, paid spend, model-generated code execution and cloud fallback: **not enabled**.

The next required evidence is a successful owner-host run of `scripts/smoke_test_ollama_local.py`. Only after the real adapter HTTP path succeeds should a separately owner-gated local inference route be considered.
