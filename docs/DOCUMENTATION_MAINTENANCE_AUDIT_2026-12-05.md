# Documentation and repository maintenance audit — 5 December 2026

## Scope

This maintenance pass reviewed the live `main` tree, all 136 top-level Markdown files in `docs/`, the 10 files in `docs/templates/`, the other structured CSV/JSON records, the root README and handoff, project instructions, architecture/decision records, product READMEs, workflow configuration, the active PR queue and the current Actions evidence.

The repository was public throughout this audit. No customer files, credentials, private runtime data or secrets were added.

## Confirmed baseline before this documentation-only change

- `main`: `72729c87854bd7dc46f0cf41c712d9bb9ed18851`.
- Tree inventory: 460 Git tree entries; 435 files; 90 application source files; 112 test files; 51 product files; 151 files under `docs/`.
- Main CI: six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed in [47530667166](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47530667166).
- CodeQL: Python, JavaScript/TypeScript and GitHub Actions passed 3/3 in [47530666595](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47530666595).
- Signed wheel build and attestation verification passed 2/2 in [47531361025](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47531361025).
- The exact main-commit check inventory had 11 successful checks and no Cloudflare Pages check. No production deployment is inferred.
- Provider switches remain default-off; the source-review council is not implemented; Railway infrastructure remains staged and unapplied; no always-on worker, buyer contact, sale or payout is verified.

## Main defects found in the documentation layer

1. **The canonical checkpoint was not usable as a current handoff.** `docs/PROJECT_STATE.md` opened with 3 December metadata, contained 2,245 lines / 276,826 characters and 70 chronological addenda, including multiple stale “next action” sections. The latest facts were at the end, so a reader had to scan a very large file to identify the current state.
2. **The roadmap advertised a 3 December snapshot as current.** The stage history remains valuable, but the current summary had not been refreshed for the later council, Stage 95 and Stage 109 work.
3. **The project charter contained an obsolete baseline and PR #168 next steps.** Those instructions no longer described the live repository.
4. **Several reports used “current” or “pending” language after their implementation had moved on.** Stage 95's status did not reflect its selective recovery through merged PR #201. Old deployment and autonomy reports also mixed a dated snapshot with current-sounding instructions.
5. **There was no single map of the 151 documentation files.** Owner directives, current status, stage reports, hypotheses, draft proposals and templates were mixed together without an entry point.
6. **The README omitted the status distinction for the short-form-ad-studio collateral.** The directory is draft commercial collateral and a deterministic unit-economics helper, not a running generative-video service.

## Rework performed on this branch

- Preserved the former 276,826-character checkpoint byte-for-byte at `docs/archive/PROJECT_STATE_HISTORY_2026-12-05.md`; it remains available for audit history.
- Replaced `docs/PROJECT_STATE.md` with a concise current checkpoint: exact main SHA/checks, integrated architecture, operational limitations, product status, active issues, non-repeat rules and one next action.
- Added `docs/README.md` as the documentation catalogue and classification guide. It separates current authority, historical stage reports, research hypotheses, drafts, templates and archive materials.
- Added this dated maintenance report to explain why files are retained and how to avoid duplicating completed work.
- Closed the obsolete review surfaces #186 and #189–#198 with individual explanations. Their branches and commits are preserved. The already-closed #184, #187 and #188 also remain preserved.
- Retained Draft PRs #202 and #203; both remain subject to the source-council requirement and must not be treated as merge-ready merely because CI/CodeQL passed.
- Opened Draft PR #206 for this documentation-only maintenance pass; it changes only README/handoff and `docs/` paths and is awaiting exact-head CI/CodeQL.
- No application source, tests, provider switches, secrets, infrastructure, customer-facing product behavior or deployment configuration were changed.

## Documentation overlap review

The following groups overlap in topic but serve different purposes; they are not duplicate files that should be blindly deleted:

- `OPPORTUNITY_001.md` and its addendum are a research report plus a dated competitive/fee-policy update.
- `OPPORTUNITY_002_DANANG_WORKFLOW_SCREEN_VI.md` is a local niche screen; `OPPORTUNITY_002_VI.md` is the broader workflow-automation research report.
- Stage 10A–10J documents record successive product/commercial decisions and implementation increments; later stages may narrow or supersede earlier commercial hypotheses without making earlier evidence redundant.
- Stage 10K/10L and the two Vietnam interview guides address discovery/recruitment for an order-to-cash hypothesis; they are preparation material, not completed interviews.
- `STAGE_12A_FIRST_WEEK_REVENUE_MVP.md` records the earlier CSV Schema Guard readiness offer, which is now a fallback asset. `STAGE_12B_GENERATIVE_AI_FIRST_REVENUE_REVIEW.md` records the market-research decision for a short-form ad service. `FIRST_WEEK_REVENUE_MVP.md` is the detailed owner-review and fulfilment plan for that same Stage 12B offer, not a second product or independent backlog; `PAID_PILOT_BRIEF_VI.md` is its Vietnamese pilot-brief draft. These documents overlap in offer details by design but have different roles. Use Stage 12B for historical decision evidence and the first-week file for the practical offer/fulfilment gate; the current charter/checkpoint take precedence.
- The three Upwork proposals are alternative unsent drafts for different offers. They are not submissions or customer evidence.
- Stage reports for 04–12 and 52–109 are chronological evidence. The roadmap should link them, not copy each report's status into another active checklist.
- Product package copies in `src/ai_company` and `products/` are deliberate standalone distribution boundaries for some tools. Existing parity tests (including CSV Quality and Bank & Ledger) guard the copies; do not remove either side without redesigning the distribution model.

## Repository / PR hygiene decision

The PR queue was a stale stack rather than 13 independent current tasks:

- #189–#194 depended on the closed Stage 96/Stage 95 branch ancestry.
- #195–#198 were a Stage 103–106 dependency chain on stale bases and their own reports explicitly state that proposal validation/inbox handling is non-authorizing.
- #186 was a 51-commit local-runtime branch with an old base, no independent review and no mergeability.
- Each of those PRs was closed with its own explanation; the source branches and Git history were not deleted.
- #202 and #203 remain the only open Draft PRs. Both still lack a genuine AI-council decision; neither is authorized for merge by this audit.

The repository has many historic branches. They are not deleted merely for cosmetic cleanup. Future work must compare each recovery candidate with current main and port only a justified incremental change.

## Remaining accuracy and policy boundaries

- `docs/PROJECT_STATE.md` is the only current project state. Do not add another handoff or progress report.
- Research documents must retain their research dates and primary-source links; this audit did not revalidate every external market, price or legal claim.
- Historical stage test results remain historical. The latest test evidence is tied to the exact main SHA above.
- No source-code changes were made because the genuine source-review council in Issue #204 is not yet operational.
- No keyring was read, no model inference was made, no paid/free provider request was sent, no VND reservation was created, no Railway patch was applied, no external post/proposal was sent, and no buyer was contacted.
- The only next engineering dependency remains Issue #204: establish an independently authenticated, exact-source council bootstrap path. Avoid parallel implementations until that gate is resolved.
