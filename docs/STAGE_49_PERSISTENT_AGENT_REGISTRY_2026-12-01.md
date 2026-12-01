# Stage 49 — persistent owner-managed agent registry

**Date:** 1 December 2026  
**Branch:** feat/ecosystem-bootstrap-integration  
**Validated source head:** 5a86e2d420aa557de70035f149ffffbe95aa5e4f  
**Status:** Source, owner-only API and regression suite passed exact-head full-suite and cross-platform CI.

## Objective

The founding directive requires persistent identities, specialized roles, capability discovery, model/provider provenance, availability and accountable agent lifecycles. Before connecting those records to automatic task routing, the system needs an owner-managed registry that can describe each agent without silently granting permissions or making provider calls.

## Implementation

Added `src/ai_company/agent_registry.py`:

- Seeds the nine existing built-in identity IDs from the typed-message catalog.
- Starts every identity in `registered` state, without a provider, model, adapter version, capabilities or declared scopes.
- Persists display name, role, provider family, exact configured model label, adapter version, supported modalities, declared capabilities, requested/declared scopes, status, version and timestamps.
- Keeps provider, model and adapter version as an all-or-none tuple.
- Requires an enabled roster identity to have provider/model/adapter metadata. Reconfiguration of an enabled identity requires pausing it first.
- Makes retirement terminal; records versioned, append-only lifecycle events for registration, configuration, enabling, pausing and retirement.
- Prohibits deletion of agent identity rows and update/deletion of event history.
- Does not store provider keys or agent credential tokens and does not create credentials.

Added owner-only API routes in `src/ai_company/api.py`:

- `GET /v1/owner/agents` — bounded list/filter.
- `GET /v1/owner/agents/{agent_id}` — one profile.
- `PUT /v1/owner/agents/{agent_id}` — owner-configured metadata.
- `POST /v1/owner/agents/{agent_id}/transition` — roster lifecycle.
- `GET /v1/owner/agents/{agent_id}/events` — append-only audit history.

Profile and transition reason text passes the existing sensitive-pattern screening. Every route requires the separate owner-admin bearer credential.

## Explicit boundary

This registry is **not** yet the provider router, runtime agent manager, or permission authority.

- `runtime_routing_enabled` is always reported as false.
- `provider_dispatch_enabled` is always false on registry list/transition responses.
- `declared_scopes` and `capabilities` are descriptive owner-maintained metadata, not effective grants.
- Provider dispatch still requires the existing provider factory, valid credentials, live-mode/operational controls, exact spend configuration and limits, exact payload data-sharing authorization, and applicable owner approval.
- A provider/model label in a profile does not prove that credentials work, the model exists for the account, the adapter is healthy, or a vendor call succeeded.
- This stage does not connect the registry to the message authentication middleware, development orchestrator, worker, local Ollama path, cloud providers, tools, or proposal execution. Those integrations require their own bounded changes and tests.

## Regression coverage added

- `tests/test_agent_registry.py`: 12 test functions, including a parametrized metadata-validation matrix.
- `tests/test_agent_registry_api.py`: 6 owner-authenticated API test functions, including a forbidden-secret-field check.

Coverage includes built-in seeding, restart/idempotent initialization, no-dispatch defaults, metadata validation, exact provider/model/adapter tuple, audit sequencing and immutability, database deletion protection, enable prerequisites, pause-before-reconfiguration, terminal retirement, bounded list/event queries, owner-only API access and no accidental credential creation.

All 18 registry/service/API test functions executed and passed as part of the full repository suite on Python 3.11 and 3.12.

## Commit record

- `0a6f06ee383e26d9feac260bfbb6f8c1d6fa001b` — persistent agent registry module.
- `ad2ea16c6800fa0d27f42df2d2eb558585119027` — service regression tests.
- `b9e56527a96c1e11a54d94746e2d853c1613dc62` — owner-only registry API and bootstrap.
- `904e8284a70995d0ccb220ce4a92c4e896a78dc5` — identity deletion guard and input-validation hardening.
- `14fdc000474481f5d32995c4ea03d4bc1e52acd6` — database deletion regression and unused-import cleanup.
- `51aa291b8b61ea83b09ffd6e22e2f4b903cec805` — corrected the profile version expectation after the complete enable/pause/reconfigure lifecycle.
- `76b327c80101062a12d166bc2557e752a33496e1` — added API rejection coverage for secret and unknown profile fields.

## Validation and blockers

- GitHub read-back verified the new module, API imports/initialization, all five routes, no-dispatch markers, append-only event triggers and both test files on the integration branch.
- The exact integration head `5a86e2d420aa557de70035f149ffffbe95aa5e4f` passed the full repository suite: **1,779 passed** on Python 3.11 and **1,779 passed** on Python 3.12 in [CI run #46693747519](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46693747519).
- The same head passed [Stage 48E cross-platform/security run #46693747715](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46693747715): Ubuntu security regression **221 passed**; Windows Ollama adapter **37 passed**; Stage 48E focused tests **20 passed**; broader Windows proposal/security regression **225 passed**.
- Each pytest selection emitted one non-failing Starlette/httpx TestClient deprecation warning. GitHub runner actions emitted Node.js runtime deprecation notices; none affected test results.
- No provider account, API key, rate card, data-sharing grant, budget, permission or runtime dispatch was activated or changed.
- No production host or sandbox flag was changed.

## Next smallest steps

1. Execute the service and API registry tests, then the broader repository suite on this exact integration head when a safe runner path is available; fix any actual failures.
2. Add a read-only capability/health projection that combines the registry with provider readiness, credential presence, message transport, worker health, sandbox acceptance and tool availability—without probing providers or treating configuration as connectivity.
3. After validation, connect registry state to agent authentication/assignment so paused or retired identities cannot receive new runtime work, while preserving credentials and audit history. Keep provider dispatch independently gated.
4. Then add a durable, source-bound agent run record and one safe no-provider collaboration cycle before considering live multi-vendor dispatch.

**Completion claim:** Stage 49 identity registry and owner APIs are verified by the exact-head full-suite and cross-platform test runs. Runtime registry-to-worker routing, independent model-agent health, live provider collaboration and effective-permission integration remain unimplemented or unverified. This is one identity/governance building block, not a declaration that the ecosystem is operational or complete.
