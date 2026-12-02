# Stage 61 — One-shot provider approvals and VND budget reservations (2026-12-02)

## Objective

Bind future provider requests to the Stage 60 owner-controlled provider policy and the repository's existing exact-scope approval and VND spending ledgers. Create a durable, recoverable pre-dispatch authorization record without adding provider calls.

## Implemented

- Classifies `call_ai_provider` as a financial action in `governance.py`.
- Adds read-only approval-grant inspection to the narrow `ApprovalExecutor` facade.
- A provider reservation requires an active, unexpired, financial-classified `call_ai_provider` grant.
- The approval must match the exact target `provider:model`, canonical request fingerprint, VND currency, and an adequate amount cap.
- Grants must be strictly one-shot (`max_uses == 1`, `use_count == 0`).
- The canonical approved payload binds provider, model, agent, run UUID, data classification, provider-sharing consent, input/output token ceilings, estimated VND cost, and current provider-policy version.
- Provider policy is rechecked before reserving and again inside the local SQLite write transaction. Each reservation durably records the exact policy version reviewed by the owner.
- VND budget reservations reuse the existing `ApprovalExecutor.reserve` and require both daily and monthly provider budgets to exist. No parallel financial ledger was created.
- Added a separate durable provider-dispatch reservation journal with append-only audit events, immutable request identity, no-delete guard, token limits, estimated/actual cost, owner approval ID and linked VND reservation ID.
- Each reservation now stores immutable `policy_version` and canonical request SHA-256 fields. Existing SQLite databases are migrated with fail-closed legacy values (`policy_version = 0`, empty digest); old rows cannot be treated as valid reservations or dispatched.
- Recovery, settlement, release and uncertain-state transitions verify the linked budget record against the exact approval ID, action/class, provider:model target, request hash, provider budget scope, amount, VND currency, idempotency key and reservation ID. An identity mismatch leaves the provider reservation pending and the budget held.
- If the approval ledger commits a VND reservation but the caller loses the return response, the provider journal remains pending. The durable budget record is inspected and may be reconciled; it is never incorrectly marked rejected or blindly retried.
- Settlement checks actual input tokens, output tokens and VND cost against their reserved ceilings, then settles the existing VND reservation.
- Ambiguous provider outcomes can be marked `uncertain`; this deliberately keeps the VND reservation held. They are not retried or released automatically.
- Release requires explicit `confirmed_not_sent=True`. The budget reservation is inspected first; already-released reservations are reconciled idempotently.
- Added crash recovery for a process interruption after the VND budget has been reserved but before the provider ledger links it. A held budget is linked; a committed budget with unknown provider usage becomes `uncertain`; a missing budget record stays `pending_approval` and non-dispatchable.
- Added owner-admin-only, no-store list/detail audit routes for provider reservations.
- Added seventeen service/API test functions covering successful reservation, one-shot grant rules, exact approval binding, missing budgets, budget caps, replay, settlement, token/cost ceilings, uncertainty, explicit release, interrupted reservation reconciliation, legacy SQLite migration, mismatched-budget rejection, lost-response reconciliation and owner API isolation.

## Deliberate non-capabilities

- There is still no provider dispatch function or live model invocation in the application.
- A successful reservation is only a precondition for a future provider call. It does not send a request.
- No OpenAI, Anthropic, Gemini, DeepSeek, Groq, Meta, Ollama or other provider SDK is invoked.
- No API credential, account token, password or payment credential is read, requested or stored.
- No provider purchase, API-credit spend, public deployment, repository release, publication, customer outreach, advertising or financial transfer occurs.
- A timeout or uncertain provider result remains reserved and requires explicit reconciliation; the system never assumes that a failed response means the provider did not receive a request.
- VND amount and model token usage remain owner-configured estimates and metered actuals; this layer does not verify provider billing statements independently.

## Validation — exact tested PR head

Validated exact PR head: `bf4e3d7c2ff7db7be73de25a6607174aab7ed46c`.

- GitHub Actions [run 46954960137](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46954960137) completed successfully on this exact commit.
- Python 3.11: **774 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Python 3.12: **774 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Both jobs completed dependency installation, `python -m compileall -q src tests`, and the full `pytest -q` suite.
- GitHub CodeQL analysis [run 46954941715](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46954941715) completed successfully for the Actions, Python, and JavaScript/TypeScript analyzers.
- A separate GitHub Advanced Security CodeQL status check was still queued at the last check; it is not represented here as a completed result.

## Repository hygiene note

An earlier API test-only file was briefly written to the default branch rather than the intended feature branch by a GitHub contents operation. It contained no application/runtime code, secrets, configuration changes or production behavior. It was removed in a normal follow-up commit without rewriting history:

- Temporary test-only commit: `1adc94b47a290a8c339cc7e32b109461fced2635`.
- Removal commit: `82e7fde0ad0167d33fe15ead97f6edc40d541d3d`.
- Current `main` is a descendant of the removal commit (104 commits ahead at the last comparison); the branch history was not rewritten. The removal commit's post-cleanup CI [run 46733581280](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46733581280) completed successfully.
- The test coverage was moved into this feature branch's service test file. The exact Stage 61 PR head above includes the tests.

## Next small stages

1. Add a local secure credential-provider boundary and model-adapter execution gate that can consume only an approved, reserved dispatch record. Keep provider calls disabled until the owner has reviewed the provider's actual account billing, retention and data-sharing settings.
2. Add explicit per-day/per-month token quotas, provider timeout/cancellation, and reconciliation workflows for provider-side usage receipts.
3. Implement one real provider adapter only after a secure local secret store, owner approval and testable metering path exist.
4. Add an independent reviewer runtime and artifact/evidence requirements before a run may be accepted as successful.
5. Add supervised worker lifecycle and remote-agent TLS/broker transport as separate reviewed stages.

## Current state

- PR #122 is Draft, open and unmerged pending final integration.
- Its prerequisites are now integrated: PRs #113–#121 are merged into `main`, including the durable agent registry, messaging, portfolio and goal ledgers, source-bound runs, credential-scoped inbox, provider-neutral mock runtime, and default-deny provider policies.
- Stage 61 still creates authorization and budget reservations only. It does not expose a provider invocation endpoint or call a model.
- No live vendor call, API-key connection, autonomous background worker, public deployment, sale, revenue or payout is claimed.
