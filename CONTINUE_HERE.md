# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026 — verified baseline `e8d287ad6bcf7e554829a05b7b0954e13b2a1a0e`  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Controlling directives:** `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`, `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`, and `docs/PROJECT_CHARTER.md`.

## Mission and boundaries

Build a real, governed multi-agent system. Agents own routine research, planning, architecture, implementation, testing, internal review, GitHub operations, product work and durable record-keeping. Do not ask the owner to review ordinary technical diffs. Never claim consciousness, background execution, live provider calls, production deployment, publication, sales, payout or revenue without evidence.

Never expose credentials in chat or GitHub. Paid provider calls, secret/keyring access, purchases, buyer contact, KYC/legal acts, public deployment/publication and financial actions retain their action-specific approval gates. A generic “continue” does not authorize a paid model call or local inference whose prior one-shot authorization is consumed.

## Current main and validation

- **Verified live main baseline:** `e8d287ad6bcf7e554829a05b7b0954e13b2a1a0e`.
- Main CI [47524872065](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47524872065) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs; CodeQL [47524871187](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47524871187) passed all three analyzers.
- Signed Build Attestation [47525380675](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47525380675) completed successfully, with `build-wheel` and `attest-wheel` both successful.
- GitHub reports `main` as `protected: false`; the repository rulesets endpoint returned an empty list. No branch-protection/ruleset write capability is exposed by the connected GitHub tool, so this governance gap remains open.
- Stage 98 design is merged by [PR #205](https://github.com/ldc902/ai-business-ecosystem/pull/205) as `a0c31162f6bbc9e0a46c8a1ebd90eb552495b77b`; it is documentation only and does not constitute a council decision.

## Stage 98 — merged source-bound council protocol design

File: `docs/STAGE_98_SOURCE_BOUND_AI_COUNCIL_REVIEW_PROTOCOL_2026-12-05.md`.

Defines immutable PR/base/head/diff envelope, complete six-job CI and CodeQL evidence, check/deployment inventory, authenticated architect/reviewer/test_engineer identities, unanimous quorum, source-bound execution lineage, append-only decision ledger, stale/replay/race handling and adversarial tests.

Documentation only. It does not change source, grant execution authority, or constitute a council decision.

## Open source PRs — keep Draft

- [PR #202](https://github.com/ldc902/ai-business-ecosystem/pull/202), Stage 96 semantic review diagnostics, head `1ac64fda408eb80e0c8fccd5a03be4ec5a1a4d41`. CI six OS/Python jobs passed on its recorded head. No real council vote.
- [PR #203](https://github.com/ldc902/ai-business-ecosystem/pull/203), Stage 97 read-only council readiness, head `8c443db7846958664421785394229a198c12e560`. CI 6/6 and CodeQL 3/3 passed. Its checks preserve the six cancelled duplicate push-run records from CI event-concurrency collision. No real council vote.
- No genuine independent AI-council review submissions exist. Do not equate static inspection, this assistant, CI or CodeQL with the required source approval.

## Issue #204 — actual council bootstrap blocker

[Source-bound AI-council approval design and implementation](https://github.com/ldc902/ai-business-ecosystem/issues/204).

Verified code path:
- `CouncilReviewTaskHandler` processes business-opportunity jobs through the legacy `LLMGateway` and `BusinessOrchestrator`. It is not a source-review council.
- `WorkerService` registers that business workflow separately from the no-provider durable agent-run handler, and live mode fails closed.
- `ProviderDispatchCoordinator` handles only source-bound, already-running `AgentRunLedger` runs, with authenticated agent/registry/task bindings and the shared one-shot owner approval, VND reservation, credential broker, provider execution and usage receipt path.
- A PR/diff council review needs a distinct typed GitHub source object/run/ledger; do not weaken the product-run `AgentRunLedger.create_run()` branch/SHA invariants.

## Owner setup guide

- Step-by-step, Windows-specific instructions for secure OpenAI key storage and GitHub `main` branch protection are in [docs/OWNER_SETUP_GUIDE_2026-12-05.md](docs/OWNER_SETUP_GUIDE_2026-12-05.md).
- The ChatGPT encrypted API-key setup panel has been reopened in the current conversation; no key has been created or stored yet.

## Candidate source-review models and pricing

- Current research-only model/price estimate is saved in [docs/SOURCE_REVIEW_INFERENCE_PRICING_CANDIDATE_2026-12-05.md](docs/SOURCE_REVIEW_INFERENCE_PRICING_CANDIDATE_2026-12-05.md). It proposes Terra + Luna model identities and a conservative 2,522 VND ceiling per exact-PR review round; this is **not** owner-confirmation or spend authorization.

## Owner-confirmed local credential setup — 5 December 2026

- The owner ran `ai-ecosystem-provider-credential status` in the local Windows project environment and reported: `Credential backend: keyring.backends.Windows.WinVaultKeyring`; `openai: configured`; Anthropic, DeepSeek, Google Gemini, Groq and Meta: not configured.
- Treat this as owner-reported, local-only status evidence. No secret value was exposed or read by ChatGPT. The key is stored in that Windows user's Credential Locker and is not automatically available to cloud workers or this session.
- No further key-storage command is needed right now. This does not enable provider policy, model pricing, budgets, runtime networking or source-review inference.

## Provider connection discovery and setup

- Plugin search did not reveal direct inference connectors for Anthropic, Gemini, DeepSeek or Groq. The installed OpenAI Developers connection is documentation, not inference.
- The secure OpenAI Platform API-key setup widget was previously opened for `AI Business Ecosystem council runtime`; no completion is confirmed. The current plugin search again found no direct model-inference connector for OpenAI, Anthropic, Gemini, DeepSeek or Groq. The installed OpenAI Developers app is documentation-oriented, not inference. No key is confirmed created, retrieved or stored.
- Do not paste an API key into chat or GitHub. Complete credential setup only in the secure provider UI and approved local secret store.
- A key alone does not authorize inference. Paid calls still require exact model price binding, one-shot approval, VND reservation and usage receipt. The previous local Ollama review authorization is consumed; no new local run was authorized.
- Current demo business council remains non-live; no provider execution, keyring access or paid usage occurred.

## Operational truth

No always-on cloud worker/API, production deployment, public publication, sale, payout or revenue is verified. The owner previously disabled Cloudflare Pages Preview branch and automatic production deployment; still inspect each exact PR check inventory and do not mistake a missing Pages check for a complete deployment inventory. Deployment-list endpoint access through the connected GitHub integration remains unavailable.

## One next action

Continue no-cost integration verification. Use the saved model/price candidate only as a basis for an owner decision; do not set owner-confirmed pricing or send a provider request. Required before inference: account model/billing eligibility, explicit billing/data-sharing attestation, enabled exact-model provider policy, owner-confirmed immutable price + FX, daily/monthly VND budgets, exact one-shot approval/reservation, supervised runtime wiring, and three independent identities with two verified lineages. Keep PR #202/#203 Draft; both are diverged from main and require selective recovery. The repository owner may separately enable `main` protection using the setup guide; the connected tool cannot change repository admin settings.

## Resume procedure

1. Read `AGENTS.md`, this handoff, all of `docs/PROJECT_STATE.md`, `docs/CONTINUITY_PROTOCOL.md`, controlling directives and the Stage 98 protocol.
2. Re-fetch the current main SHA, open PR bases/heads/reviews, CI/CodeQL, check/deployment inventory and repository governance.
3. Continue the first incomplete dependency in one focused step; never use stale PR ancestry or prior-head checks.
4. Update both canonical handoff files together at milestones.
5. Preserve all paid-provider, credential, deployment, publication, buyer-contact, KYC/legal and financial gates.


### Exact validation refresh — 5 December 2026

- Re-fetched live `main` at `e8d287ad6bcf7e554829a05b7b0954e13b2a1a0e` before this documentation-only checkpoint update.
- Exact-head CI passed 6/6, CodeQL passed 3/3 and Signed Build Attestation completed successfully; run links are listed above.
- Confirmed PR #202 and #203 still Draft with zero review submissions each.
- Branch metadata says `protected: false`; repository rulesets API returned `[]`.
- Connector search did not surface a direct LLM inference integration. No secret read, provider request, paid inference, local inference, deployment or production action occurred.


### Latest exact-head validation — 5 December 2026

- Current main at the time of this note: `30a7d836d8251b540ea32983eb5436340458031d`.
- CI [47525693567](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47525693567) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs.
- CodeQL [47525693442](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47525693442) passed all three analyzers.
- Signed build attestation [47526347826](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47526347826) passed `build-wheel` and `attest-wheel`.
- The secure OpenAI key panel was opened again, but no key creation or local keyring storage is confirmed.


### Owner-confirmed credential status — 5 December 2026

The owner reported local command output from `ai-ecosystem-provider-credential status`: backend `keyring.backends.Windows.WinVaultKeyring`; OpenAI `configured`; Anthropic, DeepSeek, Google Gemini, Groq and Meta `not configured`. This confirms only the local keyring metadata. No secret value was supplied or read by ChatGPT, and the key is not shared with remote workers. The new checkpoint keeps the paid-inference gate closed.


### Source-review model/pricing candidate research — 5 December 2026

- Saved `docs/SOURCE_REVIEW_INFERENCE_PRICING_CANDIDATE_2026-12-05.md` with an OpenAI-only two-model lineage proposal (`gpt-6.1-terra` + `gpt-6-luna`) for three separate reviewer identities, 24k input/4k output caps per call, and an illustrative conservative ceiling of 2,522 VND per exact-PR round.
- This is not owner-confirmed pricing/FX, not policy enablement, not a reservation and not spend approval. The OpenAI account's model eligibility, API billing tier/credit and billing/data-sharing settings remain unverified.
- PR #202 and #203 both diverge from current main by six commits from merge base `ebbcdab...`; preserve the branches and recover increments selectively. Do not review/merge stale branch history as current main.
