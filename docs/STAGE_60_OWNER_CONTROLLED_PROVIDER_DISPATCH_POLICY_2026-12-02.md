# Stage 60 — Owner-controlled provider dispatch policy (2026-12-02)

## Objective

Add the default-deny provider policy layer required before live multi-vendor inference. Define which providers, exact models, agent identities and data classes may become eligible, and make the owner review of billing limits and data sharing explicit and auditable.

## Implemented

- Added `src/ai_company/provider_dispatch.py` with a SQLite-backed owner-controlled policy ledger.
- Seven provider identities are seeded disabled: OpenAI, DeepSeek, Groq, Anthropic, Google Gemini, Meta and local Ollama.
- All providers start with empty model/agent/data allowlists and zero token ceilings.
- Owner policy configuration supports exact model names, built-in agent IDs, per-call input/output token ceilings, enabled/disabled status, and explicit owner attestations for billing-limit and data-sharing review.
- Enabling a policy fails unless model, agent and data-class allowlists are non-empty, both token ceilings are positive, and both owner attestations are true.
- Initial data-sharing policy permits only `public_business_information`. Unclassified, confidential, personal/sensitive, financial-account and secret-bearing data classes are not eligible in this stage.
- Configuration is versioned. Per-provider audit history is append-only and protected by database triggers.
- Added a pure `evaluate` method that checks provider/model/agent/data-class allowlists and per-call token ceilings. It reports `policy_eligible_pending_one_shot_approval_and_budget_reservation`; it does not perform a provider call.
- Added owner-admin-only API routes to list, inspect, configure and audit provider policies.
- Every API response states `effective_provider_dispatch_enabled: false`. Configuring an eligible policy does not activate a provider runtime.
- Added ten service-level tests and five API tests covering defaults, allowlists, data-class rejection, token ceilings, required attestations, owner authentication, disabling, versioning and append-only audit history.

## Existing financial governance reused

The repository already contains an exact-scope `ApprovalLedger`, an `ApprovalExecutor`, and VND daily/monthly budget limits. This stage deliberately does not duplicate that financial system.

Before a live provider adapter is enabled, the next layer must connect each individual model request to:
- an exact one-shot owner approval bound to the provider, model, agent, run and request fingerprint;
- a VND budget reservation under the existing `ApprovalExecutor`;
- bounded token quotas, timeout/cancellation rules and conservative treatment of uncertain provider responses.

The owner's possible funding ceiling is not an automatic budget, API-credit purchase or provider approval.

## Deliberate non-capabilities

- No provider SDK or live provider adapter is added or invoked.
- No API credentials are read, written, requested or stored.
- No account connection, data transfer, model inference, purchase, API-credit spend or external network call occurs.
- The policy's billing/data-sharing booleans are owner attestations recorded in audit history; this code cannot independently verify provider billing settings, contracts, account ownership, data retention terms or credentials.
- Policy eligibility does not grant dispatch authority. The local runtime remains mock-only and rejects real adapter versions.
- No daily or monthly token usage is reserved/consumed by this stage; those checks belong in the next quota-and-approval integration stage.

## Validation

Full-suite Python 3.11/3.12 GitHub Actions validation is requested on this PR. No test pass is claimed until both actual jobs complete successfully.

## Next small stages

1. Connect policy eligibility to exact one-shot approvals and VND reservations through the existing `ApprovalExecutor`; add idempotent token-quota reservations, settlement and uncertain-outcome recovery.
2. Add provider credential configuration through a secure local secret store; never commit API keys or place them in agent prompts/messages.
3. Implement one real provider adapter behind the policy/approval/quota gate, initially with strict data allowlists and human-reviewed run scope.
4. Add independent reviewer execution and verified evidence before any run can be accepted as successful.
5. Add authenticated TLS/broker transport only when cross-machine vendor agents are actually needed.

## Current state

- This branch is stacked on Stage 59 PR #120 and contains the preceding PR chain.
- PRs #113–#120 remain open/unmerged pending owner review in dependency order.
- No external provider, account, API key, paid call, background worker, public deployment, sale or revenue is claimed.
