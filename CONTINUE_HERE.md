# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Controlling directives:** `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`, `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`, and `docs/PROJECT_CHARTER.md`.

## Mission and boundaries

Build a real, governed multi-agent system. Agents own routine research, planning, architecture, implementation, testing, internal review, GitHub operations, product work and durable record-keeping. Do not ask the owner to review ordinary technical diffs. Never claim consciousness, background execution, live provider calls, production deployment, publication, sales, payout or revenue without evidence.

Never expose credentials in chat or GitHub. Paid provider calls, secret/keyring access, purchases, buyer contact, KYC/legal acts, public deployment/publication and financial actions retain their action-specific approval gates. A generic “continue” does not authorize a paid model call or local inference whose prior one-shot authorization is consumed.

## Current main and validation

- Parent main SHA before this checkpoint commit: `32d868558183f6fb0c28f5e98e41a1d6b8f0becd`. This commit updates both `docs/PROJECT_STATE.md` and `CONTINUE_HERE.md` together; re-fetch live main for its resulting SHA.
- Stage 98 design is merged by [PR #205](https://github.com/ldc902/ai-business-ecosystem/pull/205) as `a0c31162f6bbc9e0a46c8a1ebd90eb552495b77b`. Its exact PR head passed CI 6/6 and CodeQL 3/3.
- On parent main `32d868558183f6fb0c28f5e98e41a1d6b8f0becd`, CI [47524426936](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47524426936) had 4/6 jobs passed and both Windows Python jobs still running. CodeQL [47524426754](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47524426754) passed 3/3. These are not complete main validation; verify the new checkpoint head again.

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

## Provider connection discovery and setup

- Plugin search did not reveal direct inference connectors for Anthropic, Gemini, DeepSeek or Groq. The installed OpenAI Developers connection is documentation, not inference.
- The secure OpenAI Platform API-key setup widget was opened for `AI Business Ecosystem council runtime`. The tool confirms only that the interactive UI appeared. No key is confirmed created, retrieved or stored.
- Do not paste an API key into chat or GitHub. Complete credential setup only in the secure provider UI and approved local secret store.
- A key alone does not authorize inference. Paid calls still require exact model price binding, one-shot approval, VND reservation and usage receipt. The previous local Ollama review authorization is consumed; no new local run was authorized.
- Current demo business council remains non-live; no provider execution, keyring access or paid usage occurred.

## Operational truth

No always-on cloud worker/API, production deployment, public publication, sale, payout or revenue is verified. The owner previously disabled Cloudflare Pages Preview branch and automatic production deployment; still inspect each exact PR check inventory and do not mistake a missing Pages check for a complete deployment inventory. Deployment-list endpoint access through the connected GitHub integration remains unavailable.

## One next action

Verify CI/CodeQL on this consolidated checkpoint head. Then complete the secure OpenAI API-key setup in the interactive widget (never expose the key in chat/GitHub) and separately authorize the first narrow, budget-limited source-review inference calls through the existing governance path. Until genuine source-bound reviewer receipts are available, keep PR #202/#203 Draft and do not implement or approve source changes by simulated council votes.

## Resume procedure

1. Read `AGENTS.md`, this handoff, all of `docs/PROJECT_STATE.md`, `docs/CONTINUITY_PROTOCOL.md`, controlling directives and the Stage 98 protocol.
2. Re-fetch the current main SHA, open PR bases/heads/reviews, CI/CodeQL, check/deployment inventory and repository governance.
3. Continue the first incomplete dependency in one focused step; never use stale PR ancestry or prior-head checks.
4. Update both canonical handoff files together at milestones.
5. Preserve all paid-provider, credential, deployment, publication, buyer-contact, KYC/legal and financial gates.
