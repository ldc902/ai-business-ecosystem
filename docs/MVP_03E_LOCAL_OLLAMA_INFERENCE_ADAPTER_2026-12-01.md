# MVP-03E — isolated local Ollama inference adapter

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** adapter and deterministic unit tests committed; GitHub Actions run #27 passed on Windows and Ubuntu. Ollama is not installed on the owner host, no model is downloaded, and no real local inference has been performed.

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

## Owner-host installation constraints

Ollama's official Windows guide says the native installer supports Windows 10 22H2 or newer, requires at least 4 GB for the application, and permits changing both installation location and model storage. The default model store is under the user's profile; use the D: drive for both application and model storage so the C: drive is not consumed unexpectedly.

Official instructions:
- Installer directory: launch `OllamaSetup.exe /DIR="D:\\Apps\\Ollama"`
- Model directory: create a user-level `OLLAMA_MODELS` variable pointing to a dedicated D: folder, for example `D:\\AI\\Ollama\\Models`.
- After changing user environment variables, quit and restart the Ollama tray application so it inherits the new value.

Do not install or download anything without the owner's local action. Do not commit the hardware inventory, local model files, database, `.env`, or credentials.

## Next acceptance sequence

1. Owner installs Ollama to D: and configures `OLLAMA_MODELS` on D:.
2. Owner downloads only `qwen3:1.7b`; no additional model is needed for the first trial.
3. Create a derived local model profile with `PARAMETER num_ctx 4096` and a bounded output ceiling; record the exact model name.
4. Start with one synthetic prompt and verify the local endpoint is only `127.0.0.1:11434`.
5. Inspect `ollama ps` to confirm whether the model runs on CPU or any available accelerator, record peak RAM and response latency, then stop the server.
6. Only after real local smoke succeeds, add an explicit owner-only local-inference entry point with separate enablement and audit. Do not add it to the provider council automatically.

## Non-goals and safety gates

- No hosted provider call or API-token purchase.
- No data-sharing with a cloud provider.
- No background worker use or multi-agent orchestration.
- No model-generated code execution.
- No automatic tool use, shell execution, repository modification, publication, or financial operation.
- No change to `DEMO_MODE=true`, the OpenAI canary flag, spend limits, data-sharing grants, or OCI sandbox flags.

A green fake-client test suite is not real local inference acceptance. The next gate is an observed local model response on the owner host, followed by measured memory and latency.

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
- Owner-host Ollama installation: **not performed**.
- Model download: **not performed**.
- Real local inference, model latency, CPU/RAM use and restart behavior: **not verified**.
- Business-council/worker integration: **intentionally not enabled**.
- Hosted provider calls, paid spend, model-generated code execution and cloud fallback: **not enabled**.

The next required evidence is one owner-host synthetic local inference smoke test with the selected model and the 4,096-token profile. Only after that should a separately owner-gated local inference route be integrated into agent workflows.
