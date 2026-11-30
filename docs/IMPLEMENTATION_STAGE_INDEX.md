# Implementation stage index — AI Business Ecosystem

**Last maintained:** 1 December 2026  
**Canonical directive:** [Owner-supplied founding directive (verbatim)](FOUNDING_DIRECTIVE_USER_VERBATIM_2026-11-30.md)  
**Repository AI instructions:** [`AGENTS.md`](../AGENTS.md)  
**Short continuation prompt:** [`docs/ECOSYSTEM_CONTINUATION_PROMPT.md`](ECOSYSTEM_CONTINUATION_PROMPT.md)  
**Implementation target:** [Phased target and acceptance roadmap](FOUNDING_DIRECTIVE_IMPLEMENTATION_TARGET_2026-11-30.md)  
**Integration branch:** `feat/ecosystem-bootstrap-integration`  
**Starting point:** PR #101 head `89fdd64bfb75544240db96cae7c5f002a29cf476`  
**Current repository default branch:** `main` (not modified by this integration stage)

## Current status

<badge>Integration candidate — not yet validated or deployed</badge>

The directive is now preserved in GitHub. Repository-wide AI contributor instructions and a short continuation prompt are committed. The implementation target and a small-stage roadmap are committed. The current integration branch contains the governed provider/development foundation, persistent portfolio registry and demo-only preflight worker. The database-scoped OS lock, Stage 46A OpenAI aggregate API correction, and all Stage 46A/46C test changes are now committed. GitHub read-back verified all 25 changed source/test blobs against the locally validated tree. Local compilation exits 0; 1,412 tests collect; all 24 changed test modules pass in focused executions; the packaging wheel builds. One unrelated PostgreSQL driver-selection test remains blocked because psycopg is not installed; Ruff and the Python 3.11/3.12 and Windows matrices remain unverified. See the [exact-source validation and integration read-back](STAGE_46_SOURCE_PATCH_LOCAL_VALIDATION_2026-11-30.md). This is not a production deployment: the CI gate remains pending, provider dispatch remains disabled for the portfolio preflight path, and Railway remains unprovisioned.

## Stage register

| Stage | Scope | Status | Evidence |
|---|---|---|---|
| 0 | Capture the owner's full directive and translate it into a permanent target | **Recorded** | [Verbatim directive](FOUNDING_DIRECTIVE_USER_VERBATIM_2026-11-30.md); [implementation target](FOUNDING_DIRECTIVE_IMPLEMENTATION_TARGET_2026-11-30.md) |
| 1 | Governed provider council, spend/data-sharing controls, approvals, durable queue/worker foundations | **Implemented on PR #101; runner validation pending** | [PR #101](https://github.com/ldc902/ai-business-ecosystem/pull/101) |
| 2 | Persistent product/work-item portfolio and owner audit APIs | **Integrated into separate candidate branch; validation pending** | [Stage 43](STAGE_43_PORTFOLIO_API_INTEGRATION_2026-11-30.md) |
| 3 | Portfolio-to-worker demo preflight and immutable source revision binding | **Implemented in candidate source; tests not executed** | [Stage 43](STAGE_43_PORTFOLIO_API_INTEGRATION_2026-11-30.md) |
| 4 | Local one-process/one-SQLite activation procedure | **Runbook recorded; software not started from this session** | [Stage 44](STAGE_44_LOCAL_DEMO_ACTIVATION_RUNBOOK_2026-11-30.md) |
| 5 | Durable full proposal artifacts and OS-enforced isolated validator | **Design/acceptance criteria recorded; implementation pending** | [Stage 45](STAGE_45_PROPOSAL_ARTIFACT_AND_SANDBOX_DESIGN_2026-11-30.md) |
| 6 | Integrated runtime, API/worker recovery tests, DB backup/restore and owner emergency pause verification | **In progress — Linux lock tests (3), embedded-worker lifespan tests (4), Stage 46A/46C changed tests and package build pass locally; Windows and owner-control implementation pending** | [Stage 46B](STAGE_46B_DATABASE_PROCESS_LOCK_2026-11-30.md); [exact-source validation](STAGE_46_SOURCE_PATCH_LOCAL_VALIDATION_2026-11-30.md); [Stage 46D analysis](STAGE_46D_OPERATOR_CONTROL_GAP_ANALYSIS_2026-11-30.md) |
| 6A | Exact-source compile, test and package validation | **Source and regression fixes committed; 25/25 changed file blobs match the tested local tree. Compilation and wheel build pass; 1,412 tests collect; all 24 changed test modules pass in focused runs; one database-driver test is blocked by missing psycopg; Ruff/Python matrix/Windows pending** | [Stage 46A report](STAGE_46A_LOCAL_VALIDATION_2026-11-30.md); [exact-source validation and read-back](STAGE_46_SOURCE_PATCH_LOCAL_VALIDATION_2026-11-30.md); [rerun report](STAGE_46_VALIDATION_RERUN_2026-11-30.md) |
| 6C | SQLite backup/restore, schema reinitialization, queue-lease restart and audit-log recovery coverage | **Two recovery tests are committed; 96 tests pass across the recovery, portfolio-registry and worker modules; GitHub blobs match the tested tree** | [Stage 46C report](STAGE_46C_PERSISTENCE_RECOVERY_2026-11-30.md); [exact-source validation and read-back](STAGE_46_SOURCE_PATCH_LOCAL_VALIDATION_2026-11-30.md) |
| 6D | Durable worker/spend/publishing pause and emergency stop | **Implemented for current runtime paths — 46D.1–46D.5 committed; 321 focused local regressions pass; worker/scheduler/spend gates and cooperative emergency cancellation active; Windows/Python matrix pending; publishing remains unavailable** | [Stage 46D contract](STAGE_46D_OPERATOR_CONTROL_GAP_ANALYSIS_2026-11-30.md); [46D.1 ledger](STAGE_46D_OPERATIONAL_CONTROL_LEDGER_2026-11-30.md); [46D.2 owner API](STAGE_46D_2_OWNER_CONTROL_API_2026-12-01.md); [46D.3 worker gates](STAGE_46D_3_TRANSACTIONAL_WORKER_PAUSE_2026-12-01.md); [46D.4 spend gate](STAGE_46D_4_PROVIDER_SPEND_GATE_2026-12-01.md); [46D.5 in-flight handling](STAGE_46D_5_INFLIGHT_EMERGENCY_STOP_2026-12-01.md) |
| 7A | Durable immutable proposal-artifact ledger for development outputs | **Stage 47.1 complete — full content, source/task/prompt fingerprints, append-only audit and idempotency committed; 63 focused tests pass; no file write or execution capability** | [Stage 47.1 report](STAGE_47_1_IMMUTABLE_PROPOSAL_ARTIFACT_STORE_2026-12-01.md) |
| 7B | Synthetic/no-provider handoff from proposal-only orchestrator to immutable store | **Stage 47.2 complete — exact prompt preview fingerprint and no-provider result contract committed; 61 focused tests pass; no file write or execution** | [Stage 47.2 report](STAGE_47_2_NO_PROVIDER_PROPOSAL_HANDOFF_2026-12-01.md) |
| 7C | Owner-only proposal metadata, audit and bounded content preview | **Stage 47.3 complete — read-only owner routes committed; 55 focused tests pass; source-relative unified diff and acceptance action not included** | [Stage 47.3 report](STAGE_47_3_OWNER_PROPOSAL_REVIEW_API_2026-12-01.md) |
| 7D | Exact-source, read-only unified diff engine | **Stage 47.4a complete — trusted checkout mapping, SHA-pinned Git-object reads, literal path lookup, text/manifest validation and 65,536-byte output cap; 9 focused tests pass; source/test blobs verified** | [Stage 47.4a report](STAGE_47_4A_READ_ONLY_SOURCE_DIFF_2026-12-01.md) |
| 7E | Owner-only source-relative diff review API and trusted checkout configuration | **Stage 47.4b complete — separate owner-admin auth, server-only HTTPS URL/absolute path map, bounded diff endpoint, fail-closed 503 without a checkout; 86 focused regressions pass across 7 modules** | [Stage 47.4b report](STAGE_47_4B_OWNER_DIFF_REVIEW_API_2026-12-01.md) |
| 8A | Stage 48 sandbox runtime capability preflight | **Preflight complete; current session cannot execute proposals safely: no Docker/Podman/OCI-compatible runtime and network namespace creation is denied. No host-execution fallback.** | [Stage 48A preflight](STAGE_48A_SANDBOX_RUNTIME_PREFLIGHT_2026-12-01.md) |
| 8B | Fail-closed OCI proposal validation launcher | **Launcher and fixed validator profile implemented; execution disabled by default and additionally gated by security attestation. Dedicated mocked tests: 20 passed; focused proposal/security regression selection: 106 passed. Exact source/test blobs verified. Real OCI isolation remains unverified because this host has no runtime and cannot create a network namespace.** | [Stage 48B report](STAGE_48B_FAIL_CLOSED_SANDBOX_RUNNER_2026-12-01.md) |
| 8C | Trusted disposable proposal snapshot materializer | **Integrated as normal source/test files in commit `42a8b43d120ad9f2e380af18ebcc21311feb3bb0`; GitHub read-back confirms exact original blobs. Local compile succeeds and focused nine-module regression selection passes 102. The nine test files and nine directly relevant implementation files match branch blob IDs; full CI/Windows/matrix validation remains pending. Not yet wired into the validator API/worker.** | [Stage 48C report](STAGE_48C_TRUSTED_DISPOSABLE_SNAPSHOT_2026-12-01.md) |
| 7 | Provider federation/cross-agent collaboration evaluation using real connected adapters | **Pending** | Implementation target, Phase 2 |
| 8 | Product-by-product release completion | **Pending** | Implementation target, Phase 4 |
| 9 | First-week market/revenue experiment and owner-account payout reconciliation | **Offer research exists; sale and payout not verified** | [Revenue execution sequence](REVENUE_EXECUTION_SEQUENCE_2026-11-29.md) |
| 10 | Scale, reinvestment, specialist agents and measurable self-improvement | **Long-term target** | Implementation target, Phase 6 |

## Next actions — small, independent steps

1. **Stage 46A — source correctness.** The production fix and 24 test files are committed and hash-verified against the validated local tree. The remaining work is environment-matrix validation: install the declared psycopg/Ruff tools in a network-enabled validation environment and run Python 3.11/3.12 plus Windows checks. Do not trigger paid/overage CI.
2. **Stage 46B — runtime lifecycle.** The database-scoped lock is implemented for `run_once()` and `run_forever()`; verify it with repository tests and validate API start/readiness/graceful stop/restart on Linux and Windows. See the [Stage 46B report](STAGE_46B_DATABASE_PROCESS_LOCK_2026-11-30.md).
3. **Stage 46C — persistence recovery.** The backup/restore and queue-lease restart tests are committed, and the focused backup, queue, portfolio-registry and worker modules pass 96 tests locally against the same file blobs now read back from GitHub. The portfolio audit log is append-only/transactional but not a cryptographic hash chain; see the [Stage 46C report](STAGE_46C_PERSISTENCE_RECOVERY_2026-11-30.md).
4. **Stage 46D — operator controls.** **46D.1–46D.5 complete** for the current runtime: durable ledger, owner API, transactional worker/scheduler and provider-spend gates, normal-pause draining, emergency-stop cancellation, and a managed provider-constructor audit are committed; the focused local regression selection passes 321 tests. Publishing remains blocked because no publishing adapter exists. Read the [Stage 46D contract](STAGE_46D_OPERATOR_CONTROL_GAP_ANALYSIS_2026-11-30.md) and the linked 46D.1–46D.5 reports in the Stage register above. Continue with **Stage 47 — immutable proposal artifacts**, then Stage 48's OS-enforced networkless sandbox. Cross-platform/CI validation remains outstanding.
5. **Stage 47 — proposal artifact pipeline.** **47.1–47.4 complete:** immutable proposal storage, no-provider handoff, owner-only metadata/preview, exact-source unified diffs, and owner-only diff review API are committed. The API requires the trusted server-side checkout map; no request can choose a filesystem path. Focused validation passed 86 tests; Ruff and GitHub Actions remain unverified. Continue with **Stage 48 — OS-enforced networkless proposal validation sandbox**. Do not apply or execute proposals before that isolation and its owner-control acceptance tests are complete.
6. **Stage 48 — isolated validation.** **48A–48B implemented:** runtime preflight and a fail-closed OCI launcher with a fixed validator profile, digest-pinned image check, no-network/read-only/non-root/capability/resource/output/time limits, and cleanup verification. Mocked launcher tests pass 20; the recorded focused Stage 48B selection passed 106. **48C integrated:** trusted source SHA verification, fixed source allowlist, proposal-manifest integrity checks, private disposable snapshot creation, read-only freeze, and cleanup are now committed as normal source/test files. Their Git blobs match the exact archive; the focused nine-module suite passes 102 locally, and the nine test modules plus nine directly relevant implementation modules match branch blob IDs. This is limited local evidence, not a full-suite/hosted matrix pass. **Next: Stage 48D** — add a narrow owner-only validation orchestration boundary that builds the disposable snapshot, invokes only the fixed Stage 48B validator profile, records exact source/artifact/manifest/validator provenance, and guarantees cleanup. Execution remains disabled; no proposal execution until real-host OCI security acceptance. See [Stage 48A](STAGE_48A_SANDBOX_RUNTIME_PREFLIGHT_2026-12-01.md), [Stage 48B](STAGE_48B_FAIL_CLOSED_SANDBOX_RUNNER_2026-12-01.md), and [Stage 48C](STAGE_48C_TRUSTED_DISPOSABLE_SNAPSHOT_2026-12-01.md).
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
