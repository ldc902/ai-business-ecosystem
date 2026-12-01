# Stage 50 — unified ecosystem capability and status report

**Date:** 1 December 2026  
**Branch:** feat/ecosystem-bootstrap-integration  
**Validated source head:** 5a86e2d420aa557de70035f149ffffbe95aa5e4f  
**Status:** Read-only capability snapshot module and owner-only API passed exact-head full-suite and cross-platform CI.

## Objective

The founding directive requires the ecosystem to be able to report what it can actually do, which agents/providers/tools are available, what remains gated, and whether its operating goals have been achieved. Existing runtime, provider, agent, portfolio and sandbox information was split across separate owner endpoints. This stage adds one consolidated, deliberately conservative snapshot.

## Implementation

Added `src/ai_company/ecosystem_capabilities.py` and `GET /v1/owner/capabilities`.

The endpoint composes bounded local metadata from:

- Runtime and embedded-worker status.
- Provider adapter configuration and the existing read-only provider readiness snapshot.
- Agent registry states and active credential count (never the credential values).
- Local Ollama owner-endpoint configuration.
- Proposal sandbox flags and known target-host acceptance state.
- Product and work-item registry counts/states.
- External actions, multimodal generation, tool registry, finance and autonomy gates.

It returns a versioned JSON snapshot with explicit distinctions between configured, enabled by configuration, accepted in a bounded test, connected, operational and complete. The route requires owner-admin authentication, uses private/no-store response headers, and has no provider/tool network path.

## Safety and truthfulness rules

- A configured provider credential/model is not reported as a successful connection.
- Configured routes are not reported as live model calls or independent cross-provider collaboration.
- An agent profile or active credential is not reported as a running/healthy agent process or effective permission grant.
- A local model endpoint being enabled by local configuration does not mean it is connected to the business gateway, development orchestrator or worker.
- A sandbox feature flag and security-attestation flag do not establish acceptance of the target host. `model_generated_code_execution_enabled` remains false until that acceptance is separately verified and recorded.
- Product/work-item counts do not mean a product was handed off or released.
- Publishing, advertising, outreach, purchases, contracts, financial transactions, verified revenue and reinvestment remain false.
- Minimum operational activation, provider-connected pilot, product handoff, business monetization and full founding vision completion all remain false until their own gates have evidence.
- The snapshot performs no provider network probes, model dispatches, worker jobs or external actions.

## Regression coverage added

- `tests/test_ecosystem_capabilities.py`: five unit test functions covering configuration-vs-operation distinction, two-vendor configured routes without claiming live collaboration, local inference/sandbox gating, external/financial actions remaining disabled, and invalid input handling.
- `tests/test_ecosystem_capabilities_api.py`: three owner-only API test functions covering authentication, private response handling, safe provider/agent reporting, credential non-disclosure and local/sandbox distinction.

All eight capability snapshot/API test functions executed and passed as part of the full repository suite on Python 3.11 and 3.12.

## Current evidence

- GitHub read-back verified the snapshot module, owner API route and both test modules on the integration branch.
- The implementation is read-only and does not add any provider, tool, worker or proposal execution capability.
- The exact integration head `5a86e2d420aa557de70035f149ffffbe95aa5e4f` passed the full repository suite: **1,779 passed** on Python 3.11 and **1,779 passed** on Python 3.12 in [CI run #46693747519](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46693747519).
- The same head passed [Stage 48E cross-platform/security run #46693747715](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46693747715): Ubuntu security regression **221 passed**; Windows Ollama adapter **37 passed**; Stage 48E focused tests **20 passed**; broader Windows proposal/security regression **225 passed**.
- Each pytest selection emitted one non-failing Starlette/httpx TestClient deprecation warning. GitHub runner actions emitted Node.js runtime deprecation notices; none affected test results.
- No account, API key, payment method, rate card, data-sharing grant, spend limit, provider request, deployment, publishing action, transaction or payout was created/performed by this stage.

## Next steps

1. Run the five snapshot unit tests and three API tests on this exact integration head, then run the complete repository test suite.
2. Add a durable, source-bound agent run record that joins the owner goal, portfolio work item, agent identity, messages, proposal artifacts and independent review without dispatching any model by default.
3. Connect agent registry state to runtime assignment/authentication only after its tests pass; paused/retired identities must not receive new work.
4. Only after the no-provider lifecycle is fully tested should provider dispatch be connected, still behind exact spend, privacy, provider and owner authorization.

**Completion claim:** Stage 50 capability snapshot and owner-only API are verified by the exact-head full-suite and cross-platform runs. The report is intentionally read-only; its `false` values do not enable operations. It does not mean the system is yet provider-connected, autonomously operating a business, monetized or complete against the founding directive.
