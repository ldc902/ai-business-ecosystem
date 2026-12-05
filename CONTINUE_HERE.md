# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Controlling directives:** `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`, `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`, `docs/PROJECT_CHARTER.md`.

## Mission and operating boundaries

Build a genuine governed multi-agent ecosystem. Agents must own routine research, planning, implementation, testing, review, GitHub operations, product work and durable records through real orchestration and audit mechanisms. Do not simulate collaboration or claim that models are conscious, that work continues unattended, or that a worker is running without direct evidence.

Keep secrets out of chat and the public repository. Paid provider calls, owner-machine inference, deployment, external publication, identity/legal acts, purchases, buyer contact and financial actions retain their specific authorization gates. Generated code remains non-executable by default. The user's general "continue" instruction does not authorize those gated actions.

## Verified baseline

- Live `main`: `ebbcdab776c0070305493575d02a25117e15a81b`.
- Stage 95 / PR #201 is merged. Its merge commit is `2d3ffc24a81a18c593ded7dd23a6f7c4ace96e02`. Post-merge main CI [47510343568](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47510343568) succeeded; post-merge CodeQL [47510343443](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47510343443) is recorded as 3/3 successful.
- Stage 96 / PR [#202](https://github.com/ldc902/ai-business-ecosystem/pull/202) is the single active Draft PR. Branch: `feat/stage-96-semantic-review-diagnostics-recovery-2026-12-05`. Base: `main` at `ebbcdab776c0070305493575d02a25117e15a81b`.
- Immediately before this handoff-only documentation commit, the PR head was `31f36a2451b4ba32757e66e14ab2f6a77c7dc501`; re-fetch the PR after the commit to get the new exact head. Never reuse a check result from the prior head as current-head evidence.
- On the prior code/documentation head `fe1bde8efe0b862b82707aabae77bcc58f01ee65`, CI [47514584853](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47514584853) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs (1,525 passed, 1 skipped, 3 warnings per job), and CodeQL [47514580021](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47514580021) passed all three analyzers. The latest docs-only commits require fresh exact-head checks.
- The bounded Stage 96 diagnostic static audit is recorded in [PR comment #7437487136](https://github.com/ldc902/ai-business-ecosystem/pull/202#issuecomment-7437487136). It is not Copilot review or AI-council approval.

## Current gate: genuine AI-council decision path

- The repository has no dedicated AI-council decision/quorum workflow in `.github/workflows`. The legacy five-role council and worker still use the demo-only legacy gateway; non-demo readiness remains fail-closed with `governed_provider_dispatch_runtime_not_integrated`.
- Issue [#103](https://github.com/ldc902/ai-business-ecosystem/issues/103) is the canonical integration blocker. Reuse the existing AgentRun, ProviderDispatchCoordinator, policy/pricing ledgers, one-time credential broker, provider executor, usage receipts and audit path. Each provider role invocation needs its own source-bound run/idempotency key, exact one-shot approval and VND reservation, immutable provider/model/adapter/source/prompt/data-class/output-cap/acceptance snapshot, one attempt, normalized receipt and deterministic settlement. Unify synchronous API and durable worker enforcement; preserve ambiguous outcomes for reconciliation rather than retrying paid calls. Require independent attributable role decisions and explicit quorum. Do not build a parallel spend ledger or fabricate votes.
- Keep `DEMO_MODE=true` and all live provider dispatch flags disabled until the shared paths, recovery/race/concurrency behavior, actual provider hard spend caps, invoice reconciliation and cloud credential locality are verified.
- PR #202 remains Draft. Do not mark ready or merge by substituting static review, CI, CodeQL or one Copilot comment for the owner-required multi-agent council approval.
- The user authorized requesting GitHub Copilot review, but it has not been submitted. The GitHub connector exposes no Copilot-specific POST action; TinyFish browser automation was blocked before starting by wallet balance `-0.04 USD`. Do not retry until the wallet is funded, do not guess a GitHub reviewer username, and remember Copilot review is supplemental rather than council approval.
- The previous owner-machine local inference authorization is consumed. Do not replay the old run or start another Ollama/provider inference without separate authorization.

## Deployment and operations reality

- Railway production environment `de061f35-5f61-4687-955e-3a23fb001f6a`: zero live services and zero deployments.
- API `ai-business-ecosystem-api` is only `staged-create`; the 500 MB volume `ai-business-ecosystem-state` is also `staged-create`.
- Staged patch `132629c2-08a3-4416-808e-ff9f57cb6e7d` remains `STAGED` with 25 changes. It has not been applied. Do not accept or deploy it without a separate action-specific owner authorization.
- No always-on worker, production API, live provider request, public publication, buyer contact, customer sale, payout or revenue is verified. SQLite remains single-instance; multi-replica operation is not verified.
- The owner previously confirmed Cloudflare Pages Preview branch = None and production auto-deployment disabled. This is owner-reported configuration; no complete Cloudflare account inventory is exposed here. Inspect actual checks before any future public deployment-related change.

## One next action

Re-fetch PR #202's new head after the handoff commit and run/check fresh six-job CI and CodeQL 3/3. Keep the PR Draft while no genuine governed council decision path exists. Then continue issue #103 only through the existing source-bound approval, reservation, credential, pricing, execution, receipt and audit mechanisms; do not change application source in order to bypass its council requirement.

## Resume procedure

1. Read `AGENTS.md`, this file, all of `docs/PROJECT_STATE.md`, `docs/CONTINUITY_PROTOCOL.md`, the owner directives, and the active Stage 96 note.
2. Re-fetch live `main`, PR #202, exact head, reviews, CI/CodeQL, deployment checks and Railway runtime state.
3. Resume the first incomplete dependency in small increments, preserving immutable history and one active PR.
4. Update `docs/PROJECT_STATE.md` and this handoff after meaningful changes.

**The repository is the durable source of truth. Never treat prior chat state or predecessor-head workflow results as evidence for the latest revision.**
