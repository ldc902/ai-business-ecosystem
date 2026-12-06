# Stage 98 — server-attested provider execution receipt verifier

**Date:** 6 December 2026  
**Status:** First implementation increment on the owner-authorized Stage 98 enablement branch. Draft-only; not merged, deployed, or exercised against a live provider.  
**Dependency:** Stacked on frozen bootstrap PR #208 head `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`.  
**Owner authorization:** Issue #204 comment [7455452085](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7455452085).

## Implemented increment

`src/ai_company/council_review_execution.py` adds an Ed25519-signed server attestation contract for provider execution metadata:

- The signer accepts only the existing `ProviderExecutionReceipt` returned after the shared provider executor has recorded the provider response and settled the linked VND reservation. This is a signature from the trusted ecosystem runtime, **not a provider-native signature**; its evidentiary value depends on protecting the injected signing key and restricting signer access to the trusted execution path.
- Signing validates the stored assignment and round, exact head SHA, role/agent/run/correlation/registry/provider/model/adapter bindings, task-contract and task-packet digests, exact response ID and token usage, settled cost and current owner-confirmed price binding.
- The signed canonical payload binds the reservation ID, response ID, usage breakdown, actual VND settlement, task-input digest, provider model-input digest, output digest and source envelope. It never includes raw model output, prompts, credentials or secrets.
- Verification uses a trusted Ed25519 public-key map, re-reads the assignment, round and settled provider reservation, and fails closed on missing or changed evidence.
- A separate SQLite signature store records the signed envelope append-only. If interrupted between signature persistence and Council ledger persistence, the signed record is inert and the deterministic receipt identity allows safe recovery.
- The verifier uses the existing Council ledger receipt/verification hooks only after checking the signature and settlement bindings. The hooks remain persistence operations, not cryptographic verifiers; they must not be exposed directly as caller-controlled API routes.
- Local Ollama receipts are explicitly excluded from this provider path and require a separate runtime-attestation verifier.

Adversarial tests cover real Ed25519 signing/verification, signature tampering, wrong keys, assignment drift, settlement drift, unsettled execution, missing price binding, replay/idempotency and output redaction from persisted signed metadata.

## Role-specific GitHub Actions admission workflows

The enablement branch now contains the three required role-specific reusable workflow files:

- `.github/workflows/council-review-architect.yml`
- `.github/workflows/council-review-reviewer.yml`
- `.github/workflows/council-review-test_engineer.yml`

All three are pinned by the dispatcher to immutable workflow commit `0013fe04718c78e244319c2d5bff215ef7650922`. The dispatcher is `.github/workflows/council-review-dispatch.yml` and is restricted to the unprivileged `pull_request` event. Each reusable workflow has only `id-token: write` permission, accepts only the PR number from the caller, obtains a short-lived GitHub OIDC token for audience `ai-business-ecosystem-council`, and calls the PR-scoped admission endpoint. The server derives the role and assignment from the pinned reusable-workflow identity; the request cannot supply an agent ID, role, provider or model.

The workflows are deliberately **disabled by default**. They run only when the owner-managed repository variable `COUNCIL_REVIEW_WORKFLOWS_ENABLED` is exactly `true` and `COUNCIL_REVIEW_API_URL` contains a public HTTPS origin. The endpoint is validated before an OIDC token is requested. No endpoint variable or enablement flag has been configured by this change.

This is only a workflow identity-admission increment. An admitted job does **not** execute a model, create a vote, establish quorum, approve a merge or authorize deployment. The trusted production receiver, OIDC JWKS/binding configuration, fresh evidence loader, provider execution service integration, signing-key custody and vote service still require trusted host wiring. No PR workflow has been run against a live Council endpoint.

## Deliberate limitations

This increment does **not** make Stage 98 operational by itself:

- No provider key was retrieved; no live inference or paid token usage occurred.
- The private signing key is injected into the signer by trusted runtime configuration; no private key is embedded or generated persistently by this code. No key enrollment, hardware-backed signing, key rotation, or deployment trust-root configuration is implemented in this increment.
- The new verifier is not yet wired into an authenticated vote-submission endpoint.
- The provider dispatch coordinator still needs a typed council-review run source that reuses the existing one-shot approval, VND reservation, pricing, credential broker, one-attempt execution and settlement path without creating a dummy product work item or weakening `AgentRunLedger.create_run()`.
- Role-specific reusable GitHub workflows and immutable OIDC pins, authenticated vote submission, deterministic unanimous decision/freshness checks, and safe API mounting remain subsequent work in this same authorized PR.
- No source merge, production deployment, external contact, publication or financial action is authorized by this increment.

The PR must remain Draft until the complete enablement scope is implemented, exact-head CI/CodeQL passes, an independent human security reviewer approves the exact final diff, and all required policy checks are freshly revalidated.
