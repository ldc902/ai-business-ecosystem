# Implementation stage index — AI Business Ecosystem

**Last maintained:** 1 December 2026  
**Latest governing directive:** [Owner's latest instruction, verbatim (1 Dec 2026)](FOUNDING_DIRECTIVE_USER_VERBATIM_2026-12-01.md)  
**Earlier directive (history):** [Owner-supplied founding directive, verbatim (30 Nov 2026)](FOUNDING_DIRECTIVE_USER_VERBATIM_2026-11-30.md)  
**Repository AI instructions:** [`AGENTS.md`](../AGENTS.md)  
**Short continuation prompt:** [`docs/ECOSYSTEM_CONTINUATION_PROMPT.md`](ECOSYSTEM_CONTINUATION_PROMPT.md)  
**Implementation target:** [Phased target and acceptance roadmap](FOUNDING_DIRECTIVE_IMPLEMENTATION_TARGET_2026-11-30.md)  
**Integration branch:** `feat/ecosystem-bootstrap-integration`  
**Starting point:** PR #101 head `89fdd64bfb75544240db96cae7c5f002a29cf476`  
**Current repository default branch:** `main` (not modified by this integration stage)

## Active execution priority — minimum ecosystem activation

**Current objective:** complete and activate the minimum governed AI ecosystem, then hand the existing product portfolio to that ecosystem for completion. This priority comes from the owner's latest directive (1 Dec 2026) and supersedes the older next-action ordering below it.

**Current truth:** Stage 48E journal implementation is integrated in [Stage 48E report](STAGE_48E_APPEND_ONLY_VALIDATION_RUN_JOURNAL_2026-12-01.md); its focused tests have not been executed and real-host OCI acceptance is still open. MVP-01 static boot-path audit is also complete in [MVP-01 report](MVP_01_RUNTIME_BOOT_AUDIT_2026-12-01.md). The owner has now run the local app on Windows with Python 3.12: API/runtime/worker checks succeeded, and the Uvicorn log records a completed application shutdown. The first helper verdict was a false negative because it required exit code 0; Uvicorn's Windows SIGBREAK shutdown can report code 3 after orderly shutdown. A guarded fix is committed; rerunning the corrected helper remains the immediate acceptance step. Live mode is unconditionally locked pending end-to-end validation; demo responses are deterministic placeholders. Real OCI security acceptance, live provider calls, cross-provider collaboration, and hosted deployment remain unverified. Do not infer any of those states have changed without fresh evidence.

**Immediate sequence:**

1. **MVP-01B — owner-run local smoke:** rerun the corrected `python scripts/owner_local_smoke.py` on the owner's Windows machine. The first run verified the API, worker, console and docs; the log confirms graceful shutdown, but the original helper misread Windows/Uvicorn exit code 3. The fix and focused regression tests are committed; final acceptance awaits the corrected helper's passing JSON.
2. **MVP-02 — owner command path:** make a natural-language owner goal create a durable task, ID, plan, assignment, status, audit trail, and reviewable result.
3. **MVP-03 — real AI collaboration:** prove at least two addressable agents communicate through typed messages and shared state. OpenAI is the preferred first live provider; use a second vendor for actual cross-provider proof when credentials are available. Never substitute mocked calls for connectivity evidence.
4. **MVP-04 — safe operations:** enforce spend/data-sharing/tool/repository policies and finish real OCI security acceptance before enabling model-generated code execution. No host fallback.
5. **MVP-05 — operational pilot:** verify restart, failure, pause/stop, costs, and task review; publish a capability matrix and mark local demo, provider-connected pilot, or operational MVP accurately.
6. **MVP-06 — product handoff:** register all active products/repositories/backlogs/tests and demonstrate one safe end-to-end delegated product task before claiming handoff.
7. **MVP-07 — first-week revenue attempt:** start the seven-day measurement window from verified ecosystem activation, choose the best evidence-backed opportunity, and report real customer and payout evidence. Sales are not guaranteed.

Stage 48E journal implementation is now integrated; its focused tests have not been executed, and real-host OCI security acceptance is still open. Keep proposal execution disabled until both test evidence and target-host security acceptance are recorded. This security gate does not replace the separate need to establish the basic owner command/runtime/provider vertical slice. Until the sandbox gate is accepted, the ecosystem may research, plan, and create non-executed proposals only. Keep product feature work paused outside the ecosystem except where it blocks activation or handoff.

## Current status

<badge>Integration candidate — not yet validated or deployed</badge>

The directive is now preserved in GitHub. Repository-wide AI contributor instructions and a short continuation prompt are committed. The implementation target and a small-stage roadmap are committed. The current integration branch contains the governed provider/development foundation, persistent portfolio registry and demo-only preflight worker. The database-scoped OS lock, Stage 46A OpenAI aggregate API correction, and all Stage 46A/46C test changes are now committed. GitHub read-back verified all 25 changed source/test blobs against the locally validated tree. Local compilation exits 0; 1,412 tests collect; all 24 changed test modules pass in focused executions; the packaging wheel builds. One unrelated PostgreSQL driver-selection test remains blocked because psycopg is not installed; Ruff and the Python 3.11/3.12 and Windows matrices remain unverified. See the [exact-source validation and integration read-back](STAGE_46_SOURCE_PATCH_LOCAL_VALIDATION_2026-11-30.md). This is not a production deployment: the CI gate remains pending, provider dispatch remains disabled for the portfolio preflight path, and Railway remains unprovisioned.

## Stage register

| Stage | Scope | Status | Evidence |
|---|---|---|---|
| 0 | Capture and preserve owner directives and translate them into a permanent target | **Recorded; latest priority update committed 1 Dec 2026** | [Latest verbatim directive](FOUNDING_DIRECTIVE_USER_VERBATIM_2026-12-01.md); [earlier verbatim directive](FOUNDING_DIRECTIVE_USER_VERBATIM_2026-11-30.md); [implementation target](FOUNDING_DIRECTIVE_IMPLEMENTATION_TARGET_2026-11-30.md) |
| 1 | Governed provider council, spend/data-sharing controls, approvals, durable queue/worker foundations | **Implemented on PR #101; runner validation pending** | [PR #101](https://github.com/ldc902/ai-business-ecosystem/pull/101) |
| 2 | Persistent product/work-item portfolio and owner audit APIs | **Integrated into separate candidate branch; validation pending** | [Stage 43](STAGE_43_PORTFOLIO_API_INTEGRATION_2026-11-30.md) |
| 3 | Portfolio-to-worker demo preflight and immutable source revision binding | **Implemented in candidate source; tests not executed** | [Stage 43](STAGE_43_PORTFOLIO_API_INTEGRATION_2026-11-30.md) |
| 4 | Local one-process/one-SQLite activation procedure | **Owner-run Windows/Python 3.12 API and worker checks passed; Uvicorn shutdown log is clean; original helper false-negative corrected in source/tests; corrected helper rerun pending** | [Stage 44](STAGE_44_LOCAL_DEMO_ACTIVATION_RUNBOOK_2026-11-30.md); [MVP-01B helper report](MVP_01B_LOCAL_SMOKE_HARNESS_2026-12-01.md) |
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
| 8D | Owner-gated disposable proposal validation orchestration | **Service and owner-admin POST endpoint committed in `f897043f2f7eea831d300395ebf273d2c37bc106`; configuration defaults fail closed. Local compile and 14-module focused regression selection pass 165 tests; Ruff and hosted validation remain unverified. No real OCI run; execution and security attestation remain false.** | [Stage 48D report](STAGE_48D_OWNER_GATED_PROPOSAL_VALIDATION_2026-12-01.md) |
| 8E | Append-only durable proposal validation journal and owner history API | **Implementation integrated: immutable run identity, ordered append-only events, pinned image/profile identity, per-step output digests, cleanup outcome, and owner-only history routes. Focused tests authored but not executed; real-host OCI acceptance remains open. Execution and security-attestation flags remain false.** | [Stage 48E report](STAGE_48E_APPEND_ONLY_VALIDATION_RUN_JOURNAL_2026-12-01.md) |
| 7 | Provider federation/cross-agent collaboration evaluation using real connected adapters | **Pending** | Implementation target, Phase 2 |
| 8 | Product-by-product release completion | **Pending** | Implementation target, Phase 4 |
| 9 | First-week market/revenue experiment and owner-account payout reconciliation | **Offer research exists; sale and payout not verified** | [Revenue execution sequence](REVENUE_EXECUTION_SEQUENCE_2026-11-29.md) |
| 10 | Scale, reinvestment, specialist agents and measurable self-improvement | **Long-term target** | Implementation target, Phase 6 |

## Next actions — small, independent steps

1. **MVP-01B — owner-run local smoke test.** Rerun the corrected local helper on the owner's Windows computer using the [Stage 44 runbook](STAGE_44_LOCAL_DEMO_ACTIVATION_RUNBOOK_2026-11-30.md). Preserve demo mode, blank provider keys, disabled proposal sandbox and no-seed policy. The first run verified the API and worker, but the original helper mishandled Uvicorn's Windows exit code 3; the guarded correction is committed. Save the corrected JSON result.
2. **MVP-02 — durable owner-goal task lifecycle.** Extend the current strategy-review console into a governed task-intake path: durable task ID, goal, constraints, dependency plan, agent assignment, status, artifact references, review, and audit. Do not grant general shell access.
3. **MVP-03 — actual multi-agent/provider collaboration.** Validate real provider adapters and role routing. OpenAI is the preferred first provider; prove an actual second-vendor path before claiming cross-provider federation. Keep live mode locked until end-to-end tests and owner-side billing/privacy gates are complete.
4. **MVP-04 — safe development execution.** Stage 48E journal implementation is integrated. Run its focused regression tests, then complete real-host OCI security acceptance before enabling model-generated code execution. No host fallback.
5. **MVP-05 — operational pilot.** Verify restart/recovery, failure handling, pause/stop, cost limits, data-sharing gates, and owner review; classify the system honestly as local demo, provider-connected pilot, or operational MVP.
6. **MVP-06 — product handoff.** Register every existing product/repository/backlog/test/release requirement and demonstrate one safe delegated product task. Only then resume product completion through ecosystem agents.
7. **MVP-07 — first-week revenue attempt.** Begin the seven-day measurement period from verified operational activation. Let the ecosystem choose an evidence-backed product/service and channel; no revenue promise. Keep public, paid, contractual, advertising, and payout actions behind exact authorization gates.

All steps remain small, with their own commit and evidence report. MVP-01 source audit is complete; MVP-01B requires one local activation on the owner's machine.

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
