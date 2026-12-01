# Stage 58 — Provider-neutral agent model contract (2026-12-02)

## Objective

Create a typed, vendor-neutral boundary between a started source-bound agent run and a future model adapter. Keep the contract testable without installing vendor SDKs, connecting accounts, or making network requests.

## Implemented

- Added `src/ai_company/agent_runtime.py`.
- `AgentModelRequest.from_started_run` accepts only a run in `running` state and requires the authenticated agent identity to match the run assignment.
- The request builder verifies canonical run/correlation UUIDs, provider/model/adapter snapshot metadata, full Git SHA, task-contract SHA-256, and agreement between the source fields in the contract and the run record.
- The task contract is serialized canonically and exposed through a copy-returning property, preventing downstream mutation of the immutable request snapshot.
- Path allowlists, acceptance criteria and output-token limits are bounded and revalidated at the adapter boundary.
- Added the asynchronous `AgentModelAdapter` protocol and an explicit `AgentModelAdapterRegistry`, keyed by exact provider name and adapter version. Registry registration and resolution do not invoke an adapter.
- Added `MockAgentModelAdapter`, which is deterministic and marks every output as simulated. It performs no network call.
- Added result validation for exact provider/model match, non-empty bounded output, non-negative token counts, the run's maximum output-token limit, and an explicit boolean simulated marker.
- Added nine focused tests covering source-bound request construction, run/agent state, task-contract hash and source tampering, path scope, output budget, registry exact-version resolution, duplicate registration, async adapter contract, and simulated response validation.

## Deliberate non-capabilities

This stage defines a contract; it does not dispatch model calls:

- No OpenAI, Anthropic, Gemini, DeepSeek, Groq, Meta, Ollama, or other vendor adapter is implemented or registered by the application.
- No API key, credential, provider endpoint, or vendor account is read, stored, or requested.
- No model inference, remote network request, code execution, GitHub write, deployment, publishing, customer contact, paid usage or financial action occurs.
- The adapter registry is a library-level extension point, not an enabled runtime or permission grant.
- There is not yet a durable provider budget ledger, data-sharing consent gate at dispatch time, model timeout/retry policy, or external-provider transport. Those are prerequisites for any live adapter.

The previous Stage 57 inbox remains loopback-only. This stage does not weaken that boundary. Remote cross-vendor agents still need a separately reviewed authenticated TLS/broker transport with identity mapping, rate limiting, revocation, audit and owner setup.

## Validation

Full-suite Python 3.11/3.12 GitHub Actions validation is requested on this branch. No test pass is claimed until the real jobs complete successfully.

## Provider connection decision

Plugin discovery did not identify a supported direct Claude/Gemini/DeepSeek/Groq model-provider connector suitable for this runtime. The installed OpenAI Developers integration provides developer documentation, not a provider credential or model-dispatch connection for this application. No plugin was connected and no API credentials were handled.

The next safe step is to add a local runtime client and mock end-to-end tests against the Stage 57 inbox. Provider selection and secure credential setup should happen only after that client, dispatch approval gate, cost ceilings and data-sharing controls are in place. The first live provider should be a deliberately selected adapter, not simultaneous activation of every vendor.

## Next small stages

1. Add a provider-neutral local agent client to read its credential-scoped inbox, start its own run and submit a bounded result through the existing agent-message transport. Exercise the flow with a mock adapter only.
2. Add explicit dispatch policy, data classification/consent checks, per-provider token/cost budgets, timeout and cancellation rules.
3. Implement and test one real vendor adapter against the shared protocol only after the corresponding provider connection and secure local secret configuration are approved.
4. Add TLS/broker transport for independently hosted providers without weakening local loopback protections.
5. Build supervised worker lifecycle, durable execution events, review and recovery before broader autonomy.

## Current state

- This branch is stacked after the open Stage 57 PR (#118), which is itself stacked on PRs #113–#117.
- All prerequisite PRs remain open/unmerged; no dependency was merged as part of this stage.
- No live model call, autonomous business operation, public deployment, commercial activity, sale or revenue is claimed.
