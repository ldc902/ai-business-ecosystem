# Stage 97 — Read-only council runtime readiness diagnostics

**Date:** 5 December 2026  
**Base:** `ebbcdab776c0070305493575d02a25117e15a81b` (main; PR #201 / Stage 95 merge)  
**Branch:** `feat/council-runtime-readiness-diagnostics-2026-12-05`  
**Status:** Implementation and regression tests added; exact-head CI and CodeQL are the acceptance gate.

## Why this increment exists

The five-role deliberation protocol already exists: primary research, optional secondary research, strategy, red-team critic and executive synthesis. However, the queued `CouncilReviewTaskHandler` still calls `BusinessOrchestrator` through the deliberately demo-only legacy `LLMGateway`. A separate source-bound provider executor and owner-approved VND reservation path exist for individual agent runs, but they are not connected to the council's per-role execution lifecycle.

The non-demo startup gate correctly remains closed with `governed_provider_dispatch_runtime_not_integrated`. Do not remove that blocker merely because provider model IDs or dispatch flags are configured.

## Delivered in this increment

- Added `build_council_runtime_readiness()`, a read-only inventory of:
  - required and optional council role routing;
  - model configuration and default-off provider dispatch switches;
  - current agent-registry profile counts;
  - the real wiring boundary between the legacy council handler and the separate source-bound individual-agent provider executor;
  - the specific integration blockers that keep live council execution disabled.
- Added authenticated `GET /v1/council/readiness` with no-store headers.
- Added the same council readiness report to the authenticated `GET /v1/runtime/status` response.
- Added regression tests for demo-mode reporting, live-mode fail-closed behavior even when routes and dispatch switches appear configured, credential non-disclosure, endpoint authentication and non-executing status semantics.

## Security and evidence boundary

This diagnostic:
- makes no provider network request;
- reads no provider secret or OS keyring entry;
- creates no owner approval or VND reservation;
- does not start an agent run, execute generated code, write to GitHub, deploy, publish, contact buyers, purchase or move money;
- never reports production readiness or live provider readiness as true.

A configured model is not a successful connectivity test. A dispatch feature flag is not an owner approval. An enabled registry profile is not proof of runtime routing or permission. This endpoint is observability only.

## Remaining integration requirements

The next substantive council integration must, in dependency order:

1. Give each council role an immutable source-bound agent-run assignment and task contract.
2. Connect each eligible role request to the existing `ProviderDispatchCoordinator`, exact source/input fingerprint, one-shot owner approval, VND budget reservation, price binding and credential broker. Do not create a parallel spending or credential system.
3. Make each model request one-shot, bounded, idempotency-aware and auditable; handle uncertain provider outcomes without automatic retry or budget release.
4. Persist provider receipts and exact role outputs as bounded artifacts/messages, not raw secrets or unbounded model transcripts.
5. Add an independent council adjudication protocol that records role decisions, disagreements, critic findings and executive synthesis without majority-vote-as-evidence or self-approval.
6. Keep generated-code execution and all external side effects behind their existing independent approval gates.
7. Remove the global live-mode blocker only when the full council-to-executor-to-ledger path is integrated and verified by deterministic tests. Real provider use remains separately owner-authorized.

## Acceptance checks

- Full six-platform CI (Ubuntu/macOS/Windows × Python 3.11/3.12) on the exact PR head.
- CodeQL passes all configured analyzers on the exact PR head.
- The endpoint requires the application bearer credential and returns no-store headers.
- The readiness report never includes API keys, credential values, prompts or provider output.
- Demo and non-demo requested configurations both report live council execution as unavailable until the integration is complete.
- No unexpected Cloudflare Pages preview or production deployment check appears on the PR.

## Explicitly not claimed

This stage does not complete the AI council, enable live multi-provider inference, prove a running worker, establish production deployment, or produce revenue. It makes the current blocker visible through a protected operational API so later integration cannot be mistaken for a completed capability.


## Exact-head validation update

- PR [#203](https://github.com/ldc902/ai-business-ecosystem/pull/203) head `00e494c8c5dcb9c8b4b81255fe748f7c917692db) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 CI jobs on run [47520281769](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47520281769). Every job passed compileall and pytest and reported **1,528 passed / 1 skipped / 3 warnings**.
- CodeQL [47520277013](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47520277013) passed Python, JavaScript/TypeScript and GitHub Actions analyzers (3/3) on the same exact SHA.
- The complete PR check inventory contained no Cloudflare Pages preview or production deployment check.
- No review submissions, inline comments or genuine AI-council decision exist. Keep this PR Draft and unmerged pending the real source-change council approval protocol.
- Final static review found no concrete defect in the Stage 97 read-only diagnostic scope. The Stage 97 endpoint remains observability only and is not the missing source approval mechanism.
