# Stage 99 — Bounded Local Semantic Reviewer Runtime

Date: 2026-12-04

## Problem

The Stage 98 run verified the full artifact bytes and source provenance, but its independent semantic review failed with:

`Local semantic model request failed safely (ReadTimeout).`

The reviewer CLI configured the non-streaming Ollama request with a fixed 45-second client timeout. The surrounding local task has a longer timeout, so the reviewer could stop long before the bounded task deadline.

The operator-reported host observations are consistent with a constrained local inference environment:

- Intel Core i5-8350U, 4 cores / 8 logical processors.
- 7.85 GB total visible RAM and 2.66 GB free when inspected.
- Ollama 0.40.19.
- Installed model files: Gemma 3 4B (3.4 GB) and Qwen 3 1.7B (1.4 GB).
- `ollama ps` showed no loaded model after the earlier run.

These are observations, not a benchmark. Model-file size is not the same as runtime memory use. The supplied display-adapter query returned no result, so GPU availability is not established. The snapshot does not prove that low RAM or CPU inference alone caused the timeout.

## Changes

- Add `--semantic-timeout-seconds` to the reviewer CLI, defaulting to 180 seconds.
- Accept only values from 30 through 300 seconds; invalid values are rejected before credentials are requested.
- Keep the Ollama connection timeout at 5 seconds, independently from the semantic response timeout.
- Expose and forward the same bounded setting through `ai-ecosystem-local-run`.
- Set the semantic request context budget explicitly to 4,096 tokens, while retaining the 2,048-token output cap.
- Keep the request loopback-only, non-streaming and tool-free.

## Safety properties retained

A longer timeout does not weaken acceptance. A request timeout, malformed response, invalid quote, or incomplete assessment remains a semantic failure. The independent reviewer still records a blocked verdict; semantic output remains advisory and cannot approve a run, change run status, execute generated code, dispatch a cloud provider, publish, merge, deploy, or grant owner acceptance.

The historical Stage 98 run and its artifact are not replayed or modified. No model inference is performed by this change.

## Validation plan

- Unit tests cover timeout bounds and propagation to the Ollama HTTP client.
- Unit tests assert the explicit 4,096-token context budget.
- Run the repository's normal cross-platform CI matrix.
- The owner should run focused and full local validation on the exact PR commit before considering a separately authorized inference cycle.

## Limitations

This is a bounded runtime configuration correction, not a performance guarantee. The chosen 180-second default and 4,096-token context require observation on the actual host. If the model still exceeds the timeout, the correct outcome remains blocked; do not silently treat a timed-out semantic review as successful.
