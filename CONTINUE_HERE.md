# Continue the AI Business Ecosystem project

**Checkpoint date:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified main before this documentation-only refresh:** `96e499050ee890e19dfaa8ff21949e1923b3cea0`  
**Latest exact-head validation on that SHA:** CI 6/6, CodeQL 3/3, signed build and attestation passed.  
**This commit changes only the two canonical handoff files. Re-fetch current main and its own checks before further writes.**

## Mission and controlling rules

Follow `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`, `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`, and `docs/PROJECT_CHARTER.md`.

AIs own routine research, architecture, engineering, testing, internal review and GitHub record keeping. Do not ask the owner to review routine technical diffs or repeat completed setup. Do not claim consciousness, autonomous background work, live provider execution, production deployment, publication, sales or revenue without evidence.

No secrets in chat or GitHub. Paid provider calls require exact one-shot owner approval, confirmed pricing/FX, VND reservation and audited credential brokering. A generic “continue” does not authorize provider spending, OS keyring reads, local inference with consumed authorization, publication, deployments, purchases, buyer contact or financial actions.

Original source-code changes require genuine AI-council approval for the exact source revision. CI, CodeQL, static code inspection and this assistant's analysis are not council votes. Do not bypass or simulate this gate.

## Latest validated baseline

- Main at audit: `96e499050ee890e19dfaa8ff21949e1923b3cea0`.
- CI [47528896913](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47528896913): all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed.
- CodeQL [47528896694](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47528896694): Python, JavaScript/TypeScript and Actions passed 3/3.
- Signed build [47529441028](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47529441028): `build-wheel` and `attest-wheel` passed.
- Exact check list had six test jobs, three CodeQL analyzers and the two attestation jobs. No Cloudflare Pages check was present; this does not prove deployment state.
- GitHub still reports `main.protected=false`; repository rulesets were empty at the last verified read, and the connected GitHub integration cannot write branch protection.

## Local OpenAI credential setup is complete

The owner supplied local Windows CLI status:
- Backend `keyring.backends.Windows.WinVaultKeyring`
- OpenAI `configured`
- Anthropic, DeepSeek, Google Gemini, Groq and Meta `not configured`

Do not ask the owner to repeat key setup. The key was not exposed to ChatGPT and remains local to that Windows account; it is not available to remote workers by default. Account model entitlement, API billing/credits, data-sharing settings and the key's project association remain unverified. This local credential status is not permission to make a model call.

## Corrected provider integration map

Existing implementation has more than one adapter:
- OpenAI Responses adapter.
- DeepSeek and Groq Chat Completions adapters using fixed base URLs through `OpenAICompatibleChatCompletionsAdapter`.
- All three are supported through the shared `ProviderDispatchExecutionService`/authenticated reserved agent API route. DeepSeek/Groq adapters are registered only when their switches are explicitly enabled.
- All relevant switches default off; `DEMO_MODE=true`, both live billing/data-sharing confirmations false. Execution also requires authenticated agent assignment, exact owner approval, a positive VND reservation, immutable owner-confirmed pricing and the one-time broker/usage receipt path.

Do not rebuild DeepSeek/Groq adapters. Their presence in code does not mean accounts are connected or API calls are possible.

**Actual gap:** the business-opportunity council's `CouncilReviewTaskHandler` and `WorkerService` still use the demo-only legacy `LLMGateway`. That worker flow has no typed GitHub PR/diff input, source-review round/run ledger, independent technical votes, or connection to the governed provider executor. The API's existing individual-agent execution endpoint is not a council.

Detailed correction and source trace are in [Issue #204](https://github.com/ldc902/ai-business-ecosystem/issues/204), especially comment [7439429986](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7439429986).

## Low-cost provider findings — research only

- Groq docs expose Free Plan Limits separately from Developer Plan Limits, but actual quotas depend on the account; this audit could not prove a specific free model quota for this owner. Groq says inference inputs/outputs are not retained by default, but may be temporarily logged for reliability/abuse up to 30 days. All customers may enable Zero Data Retention; the owner's ZDR setting is unknown. See [Groq rate limits](https://console.groq.com/docs/rate-limits) and [Groq data controls](https://console.groq.com/docs/your-data).
- Gemini's Free tier offers limited model access and free input/output, but Google says Free-tier content is used to improve its products. The current pricing page shows `gemini-3.6-flash`; do not rely on the earlier `gemini-3.8-flash` name. Gemini has no adapter in the current governed executor. See [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing).
- The existing VND reservation ledger requires a positive amount and owner-confirmed immutable price; a provider being labelled free does not bypass this requirement.
- GitHub Models was retired on 30 July 2026. It is not a provider fallback.
- Plugin search did not find direct Groq/Gemini inference connectors. OpenAI Developers is documentation, not model inference.

No new provider account/key was created or read; no model call was made.

## Source PRs and council status

- [PR #202](https://github.com/ldc902/ai-business-ecosystem/pull/202): Draft, head `1ac64fda408eb80e0c8fccd5a03be4ec5a1a4d41`, 9 ahead / 9 behind main, five changed files, zero reviews.
- [PR #203](https://github.com/ldc902/ai-business-ecosystem/pull/203): Draft, head `8c443db7846958664421785394229a198c12e560`, 12 ahead / 9 behind main, seven changed files, zero reviews.
- Both share merge base `ebbcdab776c0070305493575d02a25117e15a81b`. Their CI results are only for old heads. Preserve the branches and selectively recover desired work after a genuine source-review council exists.
- Stage 98 is a docs-only design. The five-role business-opportunity council is not the source-review council. No authentic PR-bound council vote exists.

## One next action

Continue no-cost source-review bootstrap analysis. Identify a legitimate independent initial review path that does not treat the implementer as a voter, bypass owner spend consent, read local credentials outside the broker, or weaken the product-bound `AgentRunLedger`. Until that bootstrap authority is genuinely available, keep source code, provider switches, credentials and budget configuration unchanged and keep PR #202/#203 Draft.

## Resume procedure

1. Read `AGENTS.md`, this handoff, all of `docs/PROJECT_STATE.md`, `docs/CONTINUITY_PROTOCOL.md`, the controlling directives and the Stage 98 protocol.
2. Re-fetch the live main SHA, open PR heads/bases/reviews, exact-head CI/CodeQL/build checks, check/deployment inventory and main protection.
3. Continue the first incomplete dependency; do not redo the local keyring setup, merge stale PRs, or rebuild existing DeepSeek/Groq adapters.
4. Update both canonical handoff files together when a milestone or blocker changes.
5. Keep all provider spend, keyring access, deployment, publication, buyer contact, purchases, KYC and financial actions behind their separate gates.
