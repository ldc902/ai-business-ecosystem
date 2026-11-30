# Implementation stage index — AI Business Ecosystem

**Last maintained:** 30 November 2026  
**Canonical directive:** [Owner-supplied founding directive (verbatim)](FOUNDING_DIRECTIVE_USER_VERBATIM_2026-11-30.md)  
**Repository AI instructions:** [\`AGENTS.md\`](../AGENTS.md)  
**Short continuation prompt:** [\`docs/ECOSYSTEM_CONTINUATION_PROMPT.md\`](ECOSYSTEM_CONTINUATION_PROMPT.md)  
**Implementation target:** [Phased target and acceptance roadmap](FOUNDING_DIRECTIVE_IMPLEMENTATION_TARGET_2026-11-30.md)  
**Integration branch:** `feat/ecosystem-bootstrap-integration`  
**Starting point:** PR #101 head `89fdd64bfb75544240db96cae7c5f002a29cf476`  
**Current repository default branch:** `main` (not modified by this integration stage)

## Current status

<badge>Integration candidate — not yet validated or deployed</badge>

The directive is now preserved in GitHub. Repository-wide AI contributor instructions and a short continuation prompt are committed. The implementation target and a small-stage roadmap are committed. The current integration branch contains the governed provider/development foundation plus the persistent portfolio registry, owner-only portfolio routes, a demo-only preflight queue/worker, full source-SHA binding, local activation instructions, and a proposal/sandbox security design. A database-scoped OS process lock now guards both continuous and one-shot worker execution; its implementation and regression tests are committed, but the repository tests have not been run.

This is not yet a live production ecosystem. The exact integration-branch archive was validated locally against GitHub blob hashes. The uploaded source snapshot was revalidated locally. Compilation exits 0; 1,412 tests collect; module-isolated execution records 1,411 passing tests and one environment-blocked PostgreSQL-driver test because psycopg is absent. Ruff and the Python 3.11/3.12 matrix remain unavailable. The package wheel builds successfully (SHA-256 recorded in [the validation rerun](STAGE_46_VALIDATION_RERUN_2026-11-30.md)). Stage 46C's five focused backup/queue/portfolio/worker modules pass 96 tests; the runtime-lock regression module passes 3 and embedded-worker lifespan passes 4. The Stage 46A and 46C source/test changes remain separate patches; both hashes and clean-apply checks are verified against a fresh archive extraction, with focused suites passing, but the changes are not yet applied to branch source. See the [reproducible validation rerun](STAGE_46_VALIDATION_RERUN_2026-11-30.md). The CI gate remains pending. Provider dispatch remains disabled for the product preflight path. Railway remains unprovisioned.

## Stage register

| Stage | Scope | Status | Evidence |
|---|---|---|---|
| 0 | Capture the owner's full directive and translate it into a permanent target | **Recorded** | [Verbatim directive](FOUNDING_DIRECTIVE_USER_VERBATIM_2026-11-30.md); [implementation target](FOUNDING_DIRECTIVE_IMPLEMENTATION_TARGET_2026-11-30.md) |
| 1 | Governed provider council, spend/data-sharing controls, approvals, durable queue/worker foundations | **Implemented on PR #101; runner validation pending** | [PR #101](https://github.com/ldc902/ai-business-ecosystem/pull/101) |
| 2 | Persistent product/work-item portfolio and owner audit APIs | **Integrated into separate candidate branch; validation pending** | [Stage 43](STAGE_43_PORTFOLIO_API_INTEGRATION_2026-11-30.md) |
| 3 | Portfolio-to-worker demo preflight and immutable source revision binding | **Implemented in candidate source; tests not executed** | [Stage 43](STAGE_43_PORTFOLIO_API_INTEGRATION_2026-11-30.md) |
| 4 | Local one-process/one-SQLite activation procedure | **Runbook recorded; software not started from this session** | [Stage 44](STAGE_44_LOCAL_DEMO_ACTIVATION_RUNBOOK_2026-11-30.md) |
| 5 | Durable full proposal artifacts and OS-enforced isolated validator | **Design/acceptance criteria recorded; implementation pending** | [Stage 45](STAGE_45_PROPOSAL_ARTIFACT_AND_SANDBOX_DESIGN_2026-11-30.md) |
| 6 | Integrated runtime, API/worker recovery tests, DB backup/restore and owner emergency pause verification | **In progress — Linux lock tests (3) and embedded-worker lifespan tests (4) pass locally; Windows verification pending** | [Stage 46B](STAGE_46B_DATABASE_PROCESS_LOCK_2026-11-30.md); [validation rerun](STAGE_46_VALIDATION_RERUN_2026-11-30.md) |
| 6A | Exact-source compile, test and package validation | **Locally validated — both patches checksum-verified and apply cleanly; all 24 changed test modules pass in focused runs; compilation and wheel build pass; 1,412 tests collect; one existing database test is blocked by missing psycopg; Ruff/Python matrix/Windows pending; local source diff is not yet committed to branch** | [Stage 46A report](STAGE_46A_LOCAL_VALIDATION_2026-11-30.md); [rerun report](STAGE_46_VALIDATION_RERUN_2026-11-30.md); [exact-source local validation](STAGE_46_SOURCE_PATCH_LOCAL_VALIDATION_2026-11-30.md); [local fixes patch](STAGE_46A_LOCAL_FIXES.patch.gz) |
| 6C | SQLite backup/restore, schema reinitialization, queue-lease restart and audit-log recovery coverage | **Patch applies cleanly to fresh source; 96 recovery-focused tests pass locally; tests remain pending branch application** | [Stage 46C report](STAGE_46C_PERSISTENCE_RECOVERY_2026-11-30.md); [recovery test patch](STAGE_46C_PERSISTENCE_RECOVERY.patch.gz); [exact-source validation](STAGE_46_SOURCE_PATCH_LOCAL_VALIDATION_2026-11-30.md) |
| 7 | Provider federation/cross-agent collaboration evaluation using real connected adapters | **Pending** | Implementation target, Phase 2 |
| 8 | Product-by-product release completion | **Pending** | Implementation target, Phase 4 |
| 9 | First-week market/revenue experiment and owner-account payout reconciliation | **Offer research exists; sale and payout not verified** | [Revenue execution sequence](REVENUE_EXECUTION_SEQUENCE_2026-11-29.md) |
| 10 | Scale, reinvestment, specialist agents and measurable self-improvement | **Long-term target** | Implementation target, Phase 6 |

## Next actions — small, independent steps

1. **Stage 46A — source correctness.** Exact-source compilation, package build and 1,409/1,410 module-level tests are recorded in the [validation report](STAGE_46A_LOCAL_VALIDATION_2026-11-30.md). Apply the [saved local fixes patch](STAGE_46A_LOCAL_FIXES.patch.gz) to this branch; then repeat Ruff and the Python 3.11/3.12 suite with all declared dependencies installed. One database-driver test still needs psycopg, Ruff is unavailable in the current environment, and the source patch is not yet applied to the branch.
2. **Stage 46B — runtime lifecycle.** The database-scoped lock is implemented for `run_once()` and `run_forever()`; verify it with repository tests and validate API start/readiness/graceful stop/restart on Linux and Windows. See the [Stage 46B report](STAGE_46B_DATABASE_PROCESS_LOCK_2026-11-30.md).
3. **Stage 46C — persistence recovery.** The two focused backup/restore, WAL, schema-reinitialization, queue-lease restart and audit-log continuity tests pass in the local tree (96 tests across five relevant modules). Apply the [Stage 46C test patch](STAGE_46C_PERSISTENCE_RECOVERY.patch.gz) after Stage 46A's separate patch, then re-run focused tests on the branch. The portfolio audit log is append-only/transactional but not a cryptographic hash chain; see the [Stage 46C report](STAGE_46C_PERSISTENCE_RECOVERY_2026-11-30.md).
4. **Stage 46D — operator controls.** Implement the separate durable control ledger and final-boundary gates using the [source-backed Stage 46D contract](STAGE_46D_OPERATOR_CONTROL_GAP_ANALYSIS_2026-11-30.md). The existing autonomy pause does not stop general queue work; provider budgets are not a global spend pause; publishing is not yet an executable capability.
5. **Stage 47 — proposal artifact ledger.** Persist complete structured proposals immutably, bound to task/prompt/source hashes and strict path manifests. Keep it local and demo-only initially.
6. **Stage 48 — isolated validation.** Implement the pinned networkless sandbox and fixed validator profile described in Stage 45. Test hostile paths, network attempts, resource exhaustion, timeouts, and cleanup.
7. **Stage 49 — owner review handoff.** Present exact diffs and signed validation evidence; acceptance must bind to the exact artifact hash.
8. **Stage 50 — provider federation.** Register connected providers, measure actual capability/quality/cost/latency, and test collaboration with synthetic tasks. Unavailable providers remain explicitly disconnected.
9. **Stage 51 — first product revenue lane.** Complete CSV Schema Guard's outstanding Windows/cross-platform and buyer handoff gates, then prepare the smallest truthful offer and a measured seven-day experiment. Do not promise a sale.
10. **Later product stages.** Complete CSV Quality Starter, Finance Ops, Bank/Ledger, Creative Pack Workbench, and AI Short-Form Ad Studio independently against product-level release criteria.

Each step should be a small Git commit and stage note. Avoid mixing code integration, sandbox design, and product feature development in one large change.

## Owner-intervention policy

Do not ask the owner to repeat the vision, choose routine implementation details, or approve reversible local engineering work. Make the best evidence-based decision and record it.

Ask for a human action only when a capability boundary makes it necessary: connecting a provider/plugin, completing identity verification, entering a secret into the correct secret manager, accepting platform terms, authorizing a paid service/ad/upgrade, or confirming a financial/legal/public action. Give exact, minimal steps and expected effect. Never request bank account details, phone numbers, OTPs, identity documents, or credentials in GitHub, chat logs, or source code.

## Cost and validation gates

- Keep GitHub Actions hard-stop behavior and the zero overage budget until the owner verifies the next included-usage reset in Billing. Do not create repeated failed workflow runs.
- Do not provision Railway or another paid service until local validation and separate cost approval.
- Keep `DEMO_MODE=true`, provider keys blank, and preflight as no-provider until provider spend, account limits, privacy policy, usage receipts, and integration tests are proven.
- User's possible funding amount of up to VND 10,000,000 is a ceiling to discuss, not permission to spend it.
- Paid model plans, hosting, domains, media APIs, ads, marketplaces, and other subscriptions require exact-scope owner authorization.

## Revenue acceptance rule

A first-week revenue experiment is complete only when its outcome is evidenced. Record outreach, response, offer, accepted/funded order, delivery, platform fees/taxes/refunds, withdrawal, and confirmed credit to the owner's designated account separately. No sale, account balance, payout, or profit may be inferred from activity metrics or a model's narrative.

## Resume instruction

At the start of every continuation session:

1. Read this index and the canonical directive.
2. Inspect the current branch HEAD and the most recent stage report.
3. Reconcile GitHub PR, CI, billing, and deployment state.
4. Continue the first incomplete numbered action above.
5. Commit the next small, independently reviewable stage and update this index.

The canonical directive is permanent. The stage index is the operational resume pointer.
