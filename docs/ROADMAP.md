# Implementation Roadmap

The project advances through evidence gates. A later phase must not be started merely because the earlier software was built; it starts when the earlier phase passes its acceptance criteria.

## Stage 09A — Interactive owner command console

**Status: merged via PR #73 in commit `2cfe03f7a6ec6694f3a47863f7848504fbf6e58f`.** PR checks and post-merge run `46102503936` passed on Python 3.11 (493 tests), Python 3.12 (493 tests), and Cloudflare Pages. The goal is to provide an always-available owner interface without making the owner issue routine prompts to keep background work progressing. The API code is merged; a live service deployment has not been performed.

Deliverables:
- Same-origin browser console at `/console`, packaged into the API image.
- Free-text strategy/research reviews and explicit `/help`, `/status`, `/agents`, `/review`, `/queue`, and `/job` commands.
- Queueing is available only when runtime status reports the embedded worker is running; direct reviews use the existing bounded request path.
- API bearer key is held in page memory, not browser storage; live reviews require explicit per-command public-data/provider-sharing consent.
- Protected API routes remain authenticated; the console cannot grant approvals or enable external/financial actions.

Acceptance criteria:
- CI passes on supported Python versions and the Cloudflare check.
- Console shell and assets serve from the packaged application.
- Console security headers, API authentication boundaries, and no-browser-storage behavior are tested.
- Existing API auth and worker safety behavior remains unchanged.

## Stage 09B — Persistent single-instance runtime

**Status: merged via PR #74 in commit `caadf420bb0af2ad9804b5d6b9fef172a4e87e19`.** PR checks and post-merge run `46103390712` passed on Python 3.11 (496 tests), Python 3.12 (496 tests), and Cloudflare Pages. The actual Railway project still has zero services, volumes, and deployments. This phase prepares (but does not apply) Infrastructure as Code for one Singapore API replica with a 512 MB persistent volume, SQLite under `/app/data`, and the embedded worker enabled in demo mode. The public `/ready` endpoint returns 503 if the enabled worker is unhealthy. No cloud resource has been provisioned and no domain has been created.

Acceptance criteria:
- API liveness and worker-aware readiness have distinct semantics.
- Tests prove readiness responds 503 after an enabled worker becomes unhealthy and stays ready when embedded worker mode is disabled.
- Infrastructure code declares exactly one replica, one attached persistent volume, demo mode, and an embedded worker.
- CI passes on supported Python versions and Cloudflare Pages.
- Owner reviews `railway config plan` and explicitly approves any future apply; no infra mutation is performed by this phase.

## Stage 09C — Local SQLite backup and verification

**Status: merged via PR #75 in commit `c62114e5ce41bf888555445e5f05fa5c1069795a`.** PR and post-merge run `46103720862` passed on Python 3.11 (504 tests), Python 3.12 (504 tests), and Cloudflare Pages. Adds an on-demand `ai-ecosystem-db-backup` CLI that uses SQLite's online backup API to create a consistent ZIP snapshot and verifies archive structure, SHA-256, and SQLite `integrity_check`. The command is local-only, does not restore or upload files, and refuses overwrites unless `--force` is explicit. The archive contains the entire application database and must be treated as sensitive.

Acceptance criteria:
- Backup snapshot includes committed WAL data while the source database is open.
- Verification detects digest mismatch, corrupt archive structure, and invalid SQLite files.
- Existing source database is never overwritten; backup destination overwrite is opt-in.
- CI passes on Python 3.11 and 3.12.
- No automatic upload, customer-data sharing, or paid infrastructure is introduced.

## Stage 09D — Safe SQLite restore to a new path

**Status: merged via PR #76 in commit `6d9ff417b0500376063b38f789460e419deae6e8`.** PR and post-merge run `46104026420` passed on Python 3.11 (509 tests), Python 3.12 (509 tests), and Cloudflare Pages. Extends `ai-ecosystem-db-backup` with a local `restore --archive ... --output ...` command. It validates archive members, SHA-256, ZIP CRC and SQLite integrity, then atomically writes to a new destination only if it does not already exist. No in-place overwrite, live database swap, Railway variable update, or restart is performed.

Acceptance criteria:
- Restore reproduces application SQLite tables/data into a new path.
- Corrupted backups are rejected before the destination is created.
- Existing destinations and archive-path collisions are refused; there is no force-overwrite option.
- Source archive and source/live database remain unchanged.
- CI passes on Python 3.11 and 3.12.

## Stage 09E — Worker heartbeat and scheduler observability

**Status: merged via PR #77 in commit `44b2ed071115446cf3179b144966bc65d52f6774`.** PR checks passed on Python 3.11 (509 tests), Python 3.12 (509 tests), and Cloudflare Pages; post-merge checks are tracked separately. Extends authenticated `GET /v1/runtime/status` with safe aggregate heartbeat, poll, scheduler, task-completion and error-count fields. The browser console displays the fields. It does not expose task inputs, outputs, prompts, research excerpts, or raw exception details.

Acceptance criteria:
- Disabled workers report empty timestamps and zero counters.
- Running workers expose the health fields without leaking payloads or secrets.
- The console displays last heartbeat, last scheduler tick, last task completion, enqueued schedule occurrences and worker/scheduler error counts.
- Existing `/ready` semantics and API authentication remain unchanged.
- CI passes on Python 3.11 and 3.12 plus Cloudflare Pages.

## Stage 09F — Worker poll failure recovery and degraded readiness

**Status: merged via PR #78 in commit `a3442c2773a4043ad9b06daa28497538dabb2c74`.** PR checks passed on Python 3.11 (514 tests), Python 3.12 (514 tests), and Cloudflare Pages; post-merge checks are tracked separately. Fixes the previously unused worker error counter, catches supervised poll failures without swallowing cancellation, keeps worker loops retrying at their configured interval, and degrades `/ready` while any worker or scheduler failure remains active. Readiness recovers only when all current failure markers clear. Heartbeat logging also survives a queue-counter/database error without exposing exception text.

Acceptance criteria:
- Worker and scheduler failures increment cumulative counters and retain class names only.
- Poll loops continue after transient exceptions and do not spin in a tight loop.
- Readiness remains degraded until every worker and scheduler has recovered.
- A failed queue-counter query does not break heartbeat supervision or leak exception text.
- CI passes on Python 3.11 and 3.12 plus Cloudflare Pages.


## Stage 09G — Bounded worker and scheduler recovery backoff

**Status: merged via PR #79 in commit `12aee6131edb7f824ca217cd71bb75d0d9b4f9d4`.** PR checks passed on Python 3.11 (526 tests), Python 3.12 (526 tests), and Cloudflare Pages; post-merge `main` CI run `46107758525` is tracked separately. Adds deterministic exponential backoff for repeated worker-poll and scheduler-tick infrastructure failures. Each loop starts at its configured interval, doubles after consecutive failures, and caps at 60 seconds; a successful poll/tick resets its own streak. The authenticated runtime status and owner console expose current backoff durations. Task-level queue retry policy, provider billing safeguards, cancellation, and readiness recovery semantics remain unchanged.

Acceptance criteria:
- Repeated worker and scheduler failures increase delays exponentially without exceeding 60 seconds.
- Independent worker loops retain independent backoff state; reported worker delay is the maximum active delay.
- A successful poll/tick resets only its own backoff and active failure marker.
- Normal task failures do not enter the infrastructure backoff path.
- Runtime status and console expose only numeric delays and existing safe error metadata.
- CI passes on Python 3.11 and 3.12 plus Cloudflare Pages.

## Stage 10A — Client-ready reconciliation workbook and international service offer

**Status: merged via PR #80 in commit `10c2885326c4460ac4040e7063987a519c62988d`.** Post-merge run `46109845689` passed on Python 3.11 (529 tests), Python 3.12 (529 tests), and Cloudflare Pages; the standalone wheel/XLSX smoke test and artifact upload passed in run `46109845707`. Extends the local invoice/payment auditor with a three-sheet XLSX deliverable (Summary, Exceptions, Limitations) and prepares a narrowly scoped international freelance-service offer. The XLSX output keeps amount values as text, uses source row numbers, omits raw invoice/payment/supplier IDs and invoice numbers, contains no formulas, and leaves human review pending. It is not a bank-statement fuzzy matcher.

Commercial decision:
- International first-order hypothesis: bounded invoice/payment CSV reconciliation service for bookkeepers and small operations teams.
- Payout research: Upwork documents Direct to Local Bank in VND for Vietnam, subject to seller KYC and a matching beneficiary name. A newly added withdrawal method takes three days to activate; funds generally arrive within four business days after the withdrawal is sent.
- Domestic alternative: retain the TikTok Shop offline settlement-review hypothesis as a separate product, but do not compete feature-for-feature with Fiona AI's broader, low-priced, integrated accounting product.
- One current Upwork listing shows interest in Python account-reconciliation automation, but it requires bank-statement/ledger matching by amount/date/reference. The current tool does not implement that matching mode; it is a lead signal only and does not prove our capability or a sale.
- No seller account, proposal, customer communication, public listing, payment integration, KYC, provider spending, or cloud infrastructure is activated.

Acceptance criteria:
- XLSX workbook is tested for sheet names, privacy minimization, formula-free cells, and no-overwrite behavior.
- Standalone package wheel installs its declared openpyxl dependency and smoke-tests both JSON and XLSX output.
- Product README and listing state exact input scope and matching limits.
- Commercial offer compares existing alternatives, documents Vietnam-compatible payout, and labels all pricing as hypotheses.
- CI passes on Python 3.11 and 3.12 plus Cloudflare Pages.

## Stage 10B — Finance Operations Exception Auditor v0.2.0 release

**Status:** release candidate on branch `stage-10b-finance-ops-v0-2-0-release`; pending CI and merge. Advances the standalone package from `0.1.0` to `0.2.0`, adds an explicit installed-wheel version assertion, and aligns the private build artifact name with the package metadata. The release contains the privacy-minimized three-sheet XLSX review workbook and declares `openpyxl` as a runtime dependency. The workflow builds/installs the standalone wheel and tests synthetic JSON and XLSX outputs; it uploads the private artifact on `main` only, with 14-day retention.

Acceptance criteria:
- Built wheel metadata reports exactly `0.2.0`.
- Isolated wheel installation resolves the declared XLSX dependency and exposes `finance-ops-audit`.
- JSON and XLSX synthetic smoke tests pass with exact exception counts and privacy assertions.
- The artifact label, wheel filename, README, and release note all identify version `0.2.0`.
- CI passes on Python 3.11 and 3.12 plus Cloudflare Pages.
- No public listing, seller-account onboarding, buyer outreach, customer data, provider spend, or financial action is introduced.

## Stage 10G — Validation-only CSV paid-pilot operations

**Status: merged via PR #86 in commit `20b74e75e3ac587887b4f718e7676992c46ff5f9`.** Documentation CI passed on Python 3.11 and Python 3.12. Adds the validation-only offer scope, seller-run local processing playbook, intake/rule agreement template, unsent proposal draft, and pseudonymous lead-to-bank-settlement pipeline ledger. A US$15 one-file pilot price remains a hypothesis; current competitor pages include a US$25 product-CSV check (500 rows/20 columns/10 rules with value-bearing issue CSV and PDF checklist), a validator service up to 50,000 records/20 columns with JSON row numbers, and a US$15 cleanup tier for 2,000 rows/10 columns. These are asking prices, not completed sales. No seller account, listing, outreach, contract, customer file, payment, or revenue is claimed. Adds a fixed validation-only service scope, local delivery runbook, rule-agreement intake template, unsent honest Upwork proposal draft, and pseudonymous lead/contract/payout ledger template. Pilot hypothesis: one non-sensitive UTF-8 CSV up to 5,000 rows/30 columns, up to five agreed rule declarations, aggregate JSON summary, row-numbered JSON issues, and handoff note for US$15. No cleaned/rejected-row CSV, fuzzy matching, XLSX, PII enrichment, or external integrations are included. No marketplace account, listing, proposal submission, buyer contact, contract, payment, or revenue is claimed.

Acceptance criteria:
- Intake captures exact header, required-field, duplicate-key, numeric, allowed-value, acceptance-example, retention, and privacy requirements.
- Delivery procedure requires a funded contract, local-only processing, preflight, frozen rules, issue-output privacy review, source-file unchanged check, and agreed retention/deletion.
- The service is expressly validation-only; no record is silently repaired, removed, or certified.
- The pipeline ledger separates lead, proposal, funded contract, delivery, buyer acceptance, platform-cleared funds, and bank settlement.
- No personal details, customer file contents, bank details, credentials, OTPs, or identity documents enter the repository.
- Any marketplace account/KYC, proposal, contract, and payout actions remain the real seller's responsibility.

## Stage 10F — Configurable CSV validation and row-level exceptions

**Status: merged via PR #85 in commit `c66aa09256bd318aef9682be4d1f8d7a91330d3c`.** Main CI run `46120875725` passed 563 tests on Python 3.11 and 563 on Python 3.12. Main distribution run `46120875691` built and uploaded artifact `csv-quality-starter-0.2.0` (artifact ID `15253227437`; expires 12 December 2026). The downloaded ZIP passed integrity checks; the wheel installed in a fresh local virtual environment and its CLI returned the expected exit code 1 with exactly 3 synthetic findings on records 3, 4, and 5. The issue report contained no sample cell values. Upgrades `csv-quality-starter` to 0.2.0 and the main application to 0.3.3. Adds strict `csv-quality-rules/v1` configuration for required headers/values, single or composite duplicate keys, Decimal numeric ranges, and allowed-value sets. Produces privacy-minimized row-numbered issues without source cell values, with a 10,000-detail cap and complete aggregate issue counts. CLI exit codes are 0 (pass), 1 (findings), and 2 (invalid input/rules/outputs). Application and standalone modules remain byte-for-byte identical. The capability is local-only and read-only; cleaning remains separate and opt-in. No fuzzy matching, PII enrichment, XLSX, or external integrations are added.

Acceptance criteria:
- Invalid/unknown rules fail closed; all referenced headers must exist.
- Required values, composite duplicate keys, numeric boundaries, allowed-value rules, and malformed row widths report logical CSV record numbers.
- Incomplete duplicate keys are skipped, with missing components flagged only when configured as required values.
- Issue details contain no source cell values or duplicate-key values and are capped at 10,000 while total counts remain exact.
- Rules files are bounded to 64 KiB; configured rule counts and lists have explicit limits.
- Output paths cannot overwrite the source or rules document.
- Python 3.11/3.12 CI, standalone wheel/install, sample validation output, and parity checks pass.

Commercial note: Stage 10F supports rule-based pre-import CSV checks and value-free row-numbered issue reports. A validation-only US$15 pilot hypothesis is documented in Stage 10G; rejected-row exports, cleaning by key, fuzzy record linkage, field normalization and XLSX remain out of scope. Price and buyer demand remain unvalidated; no listing, outreach, paid order, or revenue is claimed.

## Stage 10E — CSV Quality Starter distribution and first-sale offer

**Status: merged via PR #84 in commit `305c0a6ce0349cb4fea742685de54d01b3f02b96`.** PR CI run `46119693556` passed 547 tests on Python 3.11 and 547 on Python 3.12; standalone build and smoke run `46119693602` passed. Main-branch CI run `46119754773` passed 547 tests on Python 3.11 and 547 on Python 3.12. Latest main-branch distribution run `46119954240` built and uploaded artifact `csv-quality-starter-0.1.0` (artifact ID `15252844718`; expires 12 December 2026). The downloaded ZIP passed integrity checks and the wheel installed in a fresh local virtual environment; CLI and synthetic JSON/cleaned-copy checks passed. Packages the existing local `csv-quality` command as a standalone Python wheel/source ZIP, adds a package-parity test and a private GitHub Actions build with synthetic JSON/cleaned-CSV smoke tests. Prepares a bounded one-file CSV quality service offer and honest proposal draft. The first pilot is capped at 5,000 data rows/30 columns and excludes XLSX/PDF, fuzzy or near-duplicate matching, PII enrichment, field-specific normalization, and external integrations. A US$15 introductory price is an unvalidated hypothesis, not a revenue forecast. Recent direct competitors offer key-based duplicate rules and row-level issue reports that this package does not yet support; treat it as a price-discovery asset, not a differentiated service. The current sales state remains no public listing, outreach, contract, or revenue.

Acceptance criteria:
- The standalone wheel installs in a clean Python 3.11 environment without third-party runtime dependencies.
- The CLI audits the synthetic input and produces the expected JSON metrics.
- The optional cleaned copy demonstrates trim, blank-row removal, exact duplicate removal, and formula-like-text escaping without changing the source.
- Synthetic source values do not appear in the aggregate JSON report.
- The standalone module remains byte-for-byte identical to the application module.
- CI passes on Python 3.11/3.12 and the dedicated distribution smoke test passes.
- No customer files, PII, provider API, marketplace account, public publishing, or financial action is introduced.

## Stage 10D — Reference uniqueness hardening

**Status: merged via PR #83 in commit `812b4d7d9d3e7620f25c7b5606ea8ca0fd70d19d`.** PR CI run `46119151919` passed with 546 tests on Python 3.11 and 546 tests on Python 3.12; standalone package build/install and JSON/XLSX smoke run `46119151924` passed. Advances the standalone package to version `0.1.1`. Hardens the bank/ledger matcher so a reference is considered unique only when it occurs exactly once among eligible rows in both input files. If either side repeats the reference, the complete reference group is marked as an ambiguity exception and no row in that group is automatically matched—even when only one duplicate happens to satisfy amount/date constraints. Adds regression tests for duplicate bank-side and ledger-side references. The application module and standalone distributable remain byte-for-byte identical.

This is a correctness/safety refinement, not a new matching capability or evidence of customer demand. Amount/date-only candidates remain review-only; no fuzzy matching, bank connection, or accounting sign-off is added.

## Stage 10C — Conservative bank and ledger CSV reconciliation

**Status: merged via PR #82 in commit `1ba1e6fddd648553763bc675faf1ec237f8f364d`.** Post-merge run `46110951046` passed on Python 3.11 (544 tests), Python 3.12 (544 tests), and Cloudflare Pages; the standalone wheel/XLSX smoke test and private artifact upload passed in run `46110950979`. Adds a separate local-only `bank-ledger-reconcile` module/package for bank statement and ledger CSV exports. It accepts only unique one-to-one exact-reference matches that also satisfy currency, debit/credit direction, amount tolerance, and date-window constraints. Amount/date-only matches remain review candidates, never auto-accepted. The workbook includes Summary, Control Totals, Matched, Review Candidates, Exceptions, Unmatched Ledger, Unmatched Bank, and Limitations. Raw IDs and references are omitted from reports.

Acceptance criteria:
- Exact unique reference matching, explicit amount tolerance and date window.
- Amount/date-only candidates are never auto-accepted.
- Ambiguous or mismatched rows remain visible as review exceptions.
- Control totals remain separate by currency and DEBIT/CREDIT direction.
- Strict CSV schemas reject descriptions, names, account details, and extra columns.
- JSON/XLSX reports omit raw identifiers and contain no formulas; human review remains pending.
- Standalone wheel builds and smoke-tests on synthetic examples.
- CI passes on Python 3.11 and 3.12 plus Cloudflare Pages.

Commercial status: market evidence exists for bank/ledger automation services, but buyer demand, willingness to pay, and delivery accuracy on real sanitized files remain unvalidated. No listing, outreach, proposal, KYC, contract or revenue is claimed.

## Phase 0 — Foundation (starter 0.3.2)

**Status: starter 0.3.1 and Stages 04A–04V are merged. Stage 04T merged via PR #45, commit `8966b481f0171d158b3f4ada966369c04be6167e`; PR CI run `46080097754` passed on Python 3.11/3.12 and Cloudflare Pages. Stage 04U merged via PR #46, commit `b49a4cbdc8232af49d5cc98d6abd1536a65cb3e2`; PR CI run `46083874463` passed on Python 3.11/3.12 and Cloudflare Pages. Stage 04V merged via PR #47, commit `5a47c87ae4799a4515a8bffa729da4f3e0cbdfba`; PR CI run `46084474488` passed on Python 3.11/3.12 and Cloudflare Pages. Its post-merge `main` CI run `46084531997` is tracked separately. Demo mode remains on, provider credentials are absent, owner-admin credentials remain unset, and the worker/scheduler process is not deployed or running.**

Deliverables:
- Five council roles: Primary Research, Secondary Research, Strategy, Red-Team Critic, and Executive.
- Provider adapter for OpenAI-compatible endpoints.
- Parallel specialist analysis followed by critique and synthesis.
- SQLite task and audit history.
- Default-deny policy for consequential external operations.
- Demo mode and API skeleton.

Acceptance criteria:
- `python -m compileall -q src tests` succeeds.
- `pytest` passes.
- Demo workflow produces a task record and an executive result.

Remaining verification: confirm the first real, consented and sanitized TikTok Shop export matches the documented layout; no actual seller export has yet been validated.

## Phase 1 — First vertical workflow: marketplace settlement reconciliation

Prototype implemented in 0.3.1: offline XLSX/CSV analyzer, synthetic example file, strict column recognition, multi-sheet PII/sensitive-header screening, finite Decimal money totals, duplicate/missing-row checks, mixed-currency rejection, and a limited inferred settlement comparison. It has not yet been tested against an actual seller export. Direct competitor research shows broader integrated products at low public prices; see `docs/OPPORTUNITY_001.md`. Do not create a public upload endpoint until interviews, sanitized real-file validation, paid-pilot demand, and privacy/legal design pass their gates.
Stage 04S adds machine-readable `analysis_scope` fields that explicitly mark transaction-level fee-rate validation, individual fee recalculation, savings eligibility, and underpayment determination as `not_performed`. Stage 04T is merged via PR #45: the installed CLI now supports a deterministic Vietnamese Markdown handoff draft through `--format markdown`, while JSON remains the default. The draft includes aggregate totals, quality checks, explicit audit exclusions, and a manual checklist, and always states that human review is pending. It rejects privacy/scope contract drift, omits raw IDs, and escapes worksheet/warning text. It does not sign off or send the report externally; see `docs/STAGE_04T_SELLER_READABLE_REPORT_VI.md`. The one-off paid-pilot brief and permission-first outreach copy remain hypotheses, not completed sales or market-validated pricing. Stage 04U is merged via PR #46 (commit `b49a4cbd`): `src/ai_company/marketplace/settlement_validation.py` compares three analyzer aggregates with independently entered reference totals using Decimal arithmetic, classifies match/mismatch/partial/not-comparable, and records exact deltas plus a SHA-256 fingerprint of the source export. Its strict local JSON workflow protects the export/reference inputs from overwrite, uses no provider API, and always leaves human approval pending. See `docs/STAGE_04U_AGGREGATE_VALIDATION_VI.md` and the synthetic schema example. This is a validation mechanism, not evidence that any real seller export has been checked. Stage 04V is merged via PR #47 (commit `5a47c87`): the CLI can render a Vietnamese Markdown comparison report from the Stage 04U validation record. The renderer revalidates the source digest, exact Decimal deltas, status consistency and pending human-review state, rejects tampered/approved records, and escapes untrusted limitation text. JSON remains the default; the optional Markdown output remains unsigned and local-only. See `docs/STAGE_04V_VALIDATION_MARKDOWN_REPORT_VI.md`. This makes the controlled pilot output easier to inspect but does not constitute real-file validation. The updated 13 October 2026 TikTok Shop transaction-fee guidance contains a 6% standard rate and tiered savings from 21 October 2026 based on L30D ads take rate; the CLI does not model those rules. Fiona AI advertises a broader integrated product from VND 79,000/month annually or VND 99,000 monthly. Do not sell a fee audit or claim recoverable underpayment. See `docs/STAGE_04S_PILOT_SCOPE_AND_FEE_POLICY_BOUNDARY_VI.md`, `docs/PAID_PILOT_BRIEF_VI.md`, and `docs/SELLER_FIRST_OUTREACH_SCRIPTS_VI.md`.

## Phase 2 — Customer validation before more agent infrastructure

Interview materials: `docs/SELLER_INTERVIEW_GUIDE_VI.md` contains the neutral Vietnamese interview script, privacy rules, evidence worksheet, and pilot decision gates.

**Stage 02 execution kit:** `docs/STAGE_02_CUSTOMER_DISCOVERY_KIT_VI.md` adds recruitment messages, screening criteria, a 25-minute interview protocol, consent/privacy wording, evidence grading, follow-up procedure and decision thresholds. The blank tracker schema is `docs/SELLER_DISCOVERY_TRACKER_TEMPLATE.csv`. No interviews have been completed by creating these templates; findings must only be entered after real conversations. **Stage 03 recruitment plan:** docs/STAGE_03_RECRUITMENT_CHANNEL_PLAN_VI.md documents official TikTokHood access requirements, permission-first community and partner routes, an initial eight-invitation batch, and recruitment-funnel metrics. docs/SELLER_OUTREACH_BATCH_TEMPLATE.csv is a blank, non-identifying channel-level tracker. Researching channels does not mean invitations have been sent. **Stage 03B self-selection fallback:** docs/STAGE_03B_SELF_SELECTION_RECRUITMENT_VI.md provides a public recruitment post, a no-identity screening-form specification, and an execution plan when the researcher has no seller contact list. The Stage 03C implementation in tools/seller_screening_form_vi.html is a self-contained offline screening form; tests/test_screening_form_privacy.py guards its no-network/no-storage constraints. Usage and limitations are in docs/STAGE_03C_LOCAL_SCREENING_TOOL_VI.md. The self-selection screening form is now publicly hosted at https://seller-screening-research.pages.dev on Cloudflare Pages Free. The form does not transmit or persist answers; respondents must voluntarily copy and send their screening code. No recruitment invitation has been posted and no interviews are claimed. **Stage 03D static-hosting bundle:** `site/` contains only the screening form and static-host configuration; `scripts/build_screening_site.py` synchronizes the reviewed canonical form, and `scripts/package_screening_site.py` creates a deploy ZIP. `tests/test_static_site_package.py` guards consistency and hosting headers. Deployment instructions are in `docs/STAGE_03D_STATIC_HOSTING_VI.md`. The bundle is deployed to Cloudflare Pages project seller-screening-research at https://seller-screening-research.pages.dev on the Free plan. `scripts/verify_screening_deployment.py` checks HTTPS, same-host redirects, response headers, CSP, CORS removal, and robots.txt. The production verifier passed on main in GitHub Actions run https://github.com/ldc902/ai-business-ecosystem/actions/runs/46046995086. The Static seller screening package workflow creates a private, 14-day ZIP artifact on matching main changes; it does not deploy the website.

This phase remains the commercial evidence gate. The orchestration platform is a cost center until it supports a validated product. A limited local-only autonomy foundation may be developed in parallel, but no paid providers, hosted worker, or recurring infrastructure may be activated before validation.

- Interview at least 10 target sellers.
- Validate three real, sanitized Seller Center finance exports from separate seller accounts/periods.
- Validate the three supported aggregate totals (actual settlement, reported revenue, signed reported fees) for each sanitized real export against independently derived Seller Center / seller-record references. Inspect exceptions manually, but do not describe this aggregate workflow as transaction-level fee auditing or per-order recalculation.
- Demonstrate the output to qualified prospects and secure at least two paid-pilot commitments.
- Measure processing time, exceptions, false-positive variance flags, support burden, and actual willingness to pay.
- If sellers already get sufficient value from integrated competitors or spreadsheets, stop or pivot the product.

Acceptance criteria: repeated buyer pain, stable file mapping, a credible differentiation, and paid demand. Do not start hosted development or recurring infrastructure before these gates pass.

**Stage 04W — controlled seller-pilot operations:** `docs/STAGE_04W_CONTROLLED_SELLER_PILOT_OPERATIONS_VI.md` defines consent, privacy-safe file preflight, local aggregate-reference validation, human review, seller handoff, retention and commercial evidence capture. `docs/SELLER_PILOT_EXECUTION_RECORD_TEMPLATE.csv` is a blank status-only template; completed records and exact financial artifacts stay local and must not be committed. This stage changes no validation threshold and records no seller activity. The current status remains zero interviews, zero real exports validated, zero paid-pilot commitments and zero revenue.

## Stage 04 — Durable work queue and autonomy bootstrap

Stage 04A added the local-only queue in `src/ai_company/work_queue.py`: idempotent enqueue, bounded JSON payloads, atomic SQLite claims, expiring and renewable leases, stale-worker fencing, delayed retries, a maximum of five attempts, and cancellation only before work is claimed. Stage 04B adds `src/ai_company/worker.py`: an explicit allowlist of async handlers, bounded task duration, lease heartbeat, safe error codes, and a graceful stop signal. Tests cover the queue and worker runtime on Python 3.11 and 3.12. The queue and worker remain local primitives. Stage 04D added a process entry point, and Stage 04E adds a durable interval scheduler integrated into that service; the process is still not deployed or running and does not yet provide unattended production operation. See `docs/STAGE_04_DURABLE_WORK_QUEUE_VI.md`, `docs/STAGE_04B_ALLOWLISTED_WORKER_VI.md`, and `docs/AUTONOMY_OPERATING_CHARTER.md`.

Stage 04C is merged into `main` via PR #16 (commit `9136bd5b051216dcca3f38580ee770dfeb6f9d39`); PR and post-merge CI passed on Python 3.11 and 3.12. It adds `src/ai_company/approvals.py`: exact-scope approval grants, canonical request fingerprints, expiry/revocation, bounded use counts, VND-only budget reservations, daily/monthly ceilings, audit events, and separate `ApprovalAdmin` / `ApprovalExecutor` capabilities. Boolean approval bypasses have been removed. Reservations preserve both the original cap and actual settled amount, and repeated idempotency keys cannot return a new executable receipt. The ledger does not authenticate an approver, configure any budget, or execute external actions; the authenticated owner approval interface and governed tool executor are still absent. No approval or spend has been created. See `docs/STAGE_04C_SCOPED_APPROVALS_AND_BUDGETS.md`.

Stage 04D is merged into main via PR #17 as commit 15a6be8a981d6dee67ebd80399fe153c0163978c; PR CI (run 46052382813) and post-merge CI (run 46052455682) passed on Python 3.11 and 3.12. Cloudflare Pages main check succeeded, and the production screening form plus robots.txt were fetched successfully after the merge. The stage adds src/ai_company/worker_service.py and the ai-ecosystem-worker CLI. It runs a bounded number of allowlist-filtered local workers, supports one-shot mode, stops gracefully on SIGINT/SIGTERM, and emits structured aggregate health events. The only built-in handler is system_health_report; it reads queue state counts only. Unregistered task types remain pending, and expired-lease cleanup is scoped to the worker's registered task types. This is a process-ready local CLI, not a deployed or always-on service. No scheduler, external supervisor, Railway worker, public health port, or recurring job is activated. See docs/STAGE_04D_SUPERVISED_WORKER_SERVICE.md.

Stage 04E adds `src/ai_company/scheduler.py` and integrates it into `ai-ecosystem-worker`: fixed UTC intervals, registry allowlisting, atomic schedule-cursor plus queue insertion, deterministic occurrence idempotency, concurrent-poller safety, disable/resume, and coalescing of missed intervals. The only automatic schedule is an internal `system_health_report` every 15 minutes; no provider or external action is enabled. Tests cover concurrent scheduler processes, restart persistence, catch-up behavior, and schedule bounds. See `docs/STAGE_04E_DURABLE_SCHEDULER_VI.md`.

Stage 04G is merged into `main` via PR #21, commit `230976efcec8fe988c8d82513d03d92e26035355`; PR and post-merge CI passed on Python 3.11 and 3.12. It adds `src/ai_company/source_evidence.py`: exact-host HTTPS allowlisting, DNS validation that rejects any non-public answer, IP-pinned TLS requests, same-host redirects only, response/time/size/content-type bounds, conservative HTML text extraction, SHA-256 provenance, and a durable evidence store that marks external content as `untrusted_external_data`. See `docs/STAGE_04G_PUBLIC_SOURCE_EVIDENCE_VI.md`.

Stage 04H is merged into `main` via PR #23, commit `35cb713965274167b52590dc484bfcb843a8e2bc`; PR and post-merge CI passed on Python 3.11 and 3.12. It adds `src/ai_company/research_catalog.py` and connects `fetch_public_source` to the allowlisted worker. Six exact URLs already cited in the Stage 01 research memo are scheduled at weekly/fortnightly intervals with staggered first fetches. Queue payloads contain only fixed source IDs; a persisted SQLite host slot enforces at least 30 seconds between requests to the same host across workers. Queue results contain evidence metadata only; page text remains in the evidence store and is not passed to an LLM. The process is not running, so no source fetch has yet been performed. See `docs/STAGE_04H_ALLOWLISTED_RESEARCH_WORKER_VI.md`.

Stage 04J is merged into `main` via PR #25, commit `dcecc5e14903d70b7d684f1cc4a2bf80eda87ee9`; PR CI passed on Python 3.11 and 3.12. It adds `src/ai_company/research_report.py`, a deterministic renderer that reads only claim-ledger assessments, keeps four status groups separate, escapes untrusted text, and prints exact excerpts and full source provenance. It neither calls an LLM nor publishes a report. See `docs/STAGE_04J_DETERMINISTIC_RESEARCH_REPORT_VI.md`.

Stage 04K is merged into `main` via PR #27, commit `c3458e2d1f8cae6a6c627a21a5a9909995a5fdbf`; PR and post-merge CI passed on Python 3.11 and 3.12. It adds a five-call multi-provider council: primary and optional secondary research run through separately configured provider IDs, strategy is developed in parallel, then a critic cross-examines both analyses and an executive preserves disagreements. It records provider/model IDs and safe failure status, skips same-provider or unconfigured secondary routes, and never treats agreement as evidence. `GET /v1/providers` exposes configuration status without secrets or network calls. Demo mode remains a hard no-network switch; no live provider credentials are configured. See `docs/STAGE_04K_MULTIMODEL_COUNCIL_VI.md`.

Stage 04L is merged into `main` via PR #30, commit `fa5021a1dd0b044a041cfea475e57982d1e62512`; CI passed on Python 3.11 and 3.12. The authoritative gate lives in `src/ai_company/privacy.py` and requires request-time `data_scope=public_business_information` and strict boolean `provider_sharing_consent=true` for live reviews. Common PII/credential patterns are rejected before task persistence and before cross-provider handoffs. See `docs/STAGE_04L_PROVIDER_DATA_PRIVACY_GATE_VI.md`.

Stage 04M is merged into `main` via PR #31, commit `c592885294d21e2a00c87ee4e75a8b5b7daf5d1f`; main CI run `46061040373` passed. It adds provider-prefixed secret detection, Vietnamese bank-account labels, Luhn-valid card-number screening, and protected `GET /v1/data-policy`. It does not add a second consent switch or weaken the request-level gate. See `docs/STAGE_04M_PROVIDER_DATA_SCREENING_HARDENING_VI.md`.

Stage 04N is merged into `main` via PR #36, commit `c99f8fa4b12a801006ee0c23811570466789904`; PR CI run `46061637352` and post-merge CI run `46061771960` passed on Python 3.11 and 3.12. It introduces `src/ai_company/structured_outputs.py`: strict Pydantic contracts for primary/secondary research, strategy, critic and executive roles; bounded single-object JSON parsing with duplicate-key, extra-field and size checks; safe schema-error codes; and a six-check structural evaluator. Required role outputs fail closed when invalid, while malformed optional secondary output is isolated without a retry. The output evaluator measures structure only and never upgrades generated content to verified evidence. The privacy scanner runs before structured parsing and cross-provider handoff. No evidence-ledger records are passed to agents yet, and no provider-specific response mode or live provider output has been tested. See `docs/STAGE_04N_STRUCTURED_AGENT_OUTPUTS.md`.

Stage 04O was merged into `main` via PR #37, commit `1cd2bf905910b3530aa247f40f10c3067aa8f4e3`; post-merge CI run `46063091203` passed on Python 3.11 and 3.12. It adds `src/ai_company/evidence_context.py`, which builds a maximum 16 KiB prompt block from no more than ten explicitly selected claim IDs and 24 existing ledger references; no source fetch or model-directed retrieval occurs. The review API accepts `evidence_claim_ids`; protected `GET /v1/research/claims` lists recent claim summaries and up to five excerpts per claim while omitting values flagged by the common privacy scanner. Every role's structured output now includes an `evidence_citations` array. The deterministic validator requires exact claim ID, evidence ID, relationship and excerpt matches against the selected ledger tuple; an invalid required-role citation fails before handoff. Exact match is provenance/quotation validation only, not semantic entailment or truth. Task input records only selected IDs, and untrusted excerpts are privacy-screened before task persistence or provider calls. See `docs/STAGE_04O_EVIDENCE_BOUNDED_CONTEXT.md`.

Stage 04P adds `src/ai_company/claim_review.py` and owner-only `POST/GET /v1/owner/research/claims/{claim_id}/reviews`. The reviewer identity comes from server-side `OWNER_APPROVER_ID`, never the request body. A human verdict (`supports_claim`, `contradicts_claim`, `insufficient_evidence`, or `requires_domain_expert`) must cite evidence IDs already attached to the claim and include a bounded, privacy-screened rationale. Reviews are append-only and kept separate from deterministic claim status; no review creates a `verified` state or changes source citations. The owner-admin key remains unset until the operator configures it. See `docs/STAGE_04P_HUMAN_SEMANTIC_CLAIM_REVIEW_VI.md`.

Stage 04Q is merged via PR #41 and adds the latest append-only human semantic review to deterministic reports without changing automatic source status. Stage 04R is merged via PR #43 (commit `81afb1aed168d051bc0f28222d91d8514bf20657`): owner-only `GET /v1/owner/research/reports/latest` returns a read-only, non-cacheable preview from the configured ledgers. It requires the separate owner-admin key, fails closed while that key is unset, and does not save, publish, or deliver the report. PR and post-merge CI passed on Python 3.11 and 3.12. See `docs/STAGE_04Q_REVIEWED_RESEARCH_REPORTS_VI.md` and `docs/STAGE_04R_OWNER_REPORT_PREVIEW_VI.md`.

**Commercial priority:** pause infrastructure expansion and execute the seller-validation experiment. The acceptance gate remains at least 10 target-seller interviews, three sanitized real Seller Center exports validated line-by-line, demonstrations to qualified prospects, and at least two paid-pilot commitments. These are goals, not completed work; the repository currently records zero real exports validated, zero interviews, zero paid-pilot commitments, and zero revenue. The one-off offer and permission-first outreach scripts are in `docs/PAID_PILOT_BRIEF_VI.md` and `docs/SELLER_FIRST_OUTREACH_SCRIPTS_VI.md`. A VND 99,000 pilot price is an internal hypothesis only, not a public tariff. No invitations have been sent by the system.

The worker/scheduler remains local-only and is not running. Demo mode remains enabled; no live provider credentials, owner-admin secret, hosting runtime, external action executor, or financial handler is active. PostgreSQL migration, worker deployment, reviewer escalation, provider-retention review, public publishing, and payment integration remain gated.

## Phase 3 — Reliable agent runtime

Implemented in starter 0.2.2: strict fail-safe demo-mode parsing, bounded input sizes, a per-process concurrency limit on reviews, bounded provider timeouts, disabled automatic provider retries, and sanitized task failure metadata.

Implemented in starter 0.2.1: deterministic demo mode is a hard no-network switch, provider request timeouts are bounded, automatic SDK retries are disabled, and provider exception text is not persisted in task records.

Deliverables:
- The API adapters and multi-provider council protocol are implemented for OpenAI, DeepSeek and Groq. Real provider credentials and provider-side spending limits are not configured; test live routing only after the owner completes that setup.
- Stage 04N implements bounded role-specific JSON schemas, local strict validation, safe failure codes and structural council checks. Invalid required outputs fail closed without automatic retries; no provider JSON-mode feature is assumed.
- Add per-task correlation IDs, provider latency, token accounting, and error traces.
- Add PostgreSQL persistence and a durable task queue.
- Add task timeout, retry policy, idempotency keys, and cancellation.
- Add source-backed research tools; every factual market claim must retain its source URL and retrieval date.

Acceptance criteria:
- A failed agent can be retried without duplicating an external side effect.
- Every model call is traceable to one task and one provider.
- The runtime stops when its configured task-call or budget cap is reached.
- Research claims can be audited back to sources.

### Stage 06 — Shared persistence and scale readiness

Stage 06A documents the seven SQLite persistence modules, all 14 current tables, foreign-key relationships, and the concurrency invariants that must survive a PostgreSQL migration. Stage 06B adds SQLAlchemy Core and psycopg dependencies, a reusable engine/transaction boundary, and migrates task/audit history as the first pilot. The other six stores remain on their existing SQLite connections; PostgreSQL URL construction is not wired to application configuration. See `docs/STAGE_06A_POSTGRESQL_MIGRATION_READINESS_VI.md` and `docs/STAGE_06B_SHARED_DATABASE_FOUNDATION_VI.md`.

Planned sequence: 06B shared database layer; 06C versioned schema; 06D store-by-store migration; 06E real PostgreSQL concurrency tests; 06F offline import/reconciliation/rollback tooling; 06G cost, security, backup, and cutover review. Keep one SQLite-backed instance until these gates pass. No horizontal scaling or paid database deployment is authorized by the design document.

## Phase 4 — Governed tool execution

Stage 04F is merged into `main` via PR #20, commit `87ca05b8c0df86c42b895e8ae13777ba43b5ea34`; post-merge CI passed on Python 3.11 and 3.12. It adds separate bearer-key authentication for owner-only approval grant, revocation, VND budget-limit, and audit endpoints. `OWNER_ADMIN_API_KEY` is optional, must be 32+ characters when configured, and is separate from `APP_API_KEY`; `OWNER_APPROVER_ID` is server-configured so clients cannot impersonate the actor. The endpoints fail closed while the key is unset, require HTTPS for non-loopback connections, and never execute the approved action. Do not inject the owner key into worker processes. The control plane is not configured or deployed; no approval, spend limit, or external action is active.

Deliverables:
- A tool registry with typed schemas and narrow permissions.
- Separate read-only, reversible-write, and consequential-action capabilities.
- Human approval records for account creation, public publishing, code pushes, purchases, legal commitments, and money movement.
- Secret storage outside source code and ordinary agent memory.
- Audit records for every tool invocation, approval, rejection, and result.

Acceptance criteria:
- Agents cannot obtain unrestricted shell, browser, account, or financial access.
- Tool permissions are checked by code, not by prompt instructions alone.
- Duplicate payment/publishing requests are protected by idempotency controls.
- Approval is explicit, scoped, and recorded.

## Phase 5 — Further opportunity discovery and portfolio selection

Deliverables:
- Research several customer segments and recurring problems.
- Collect independent evidence from public sources and, where permitted, customer conversations.
- Compare direct competitors, substitute solutions, pricing, reachable channels, and switching costs.
- Score opportunities with a documented rubric and explicit uncertainty.
- Design low-cost experiments before building a full product.

Suggested decision rubric (weights sum to 100%):

| Criterion | Weight |
|---|---:|
| Severity and frequency of customer pain | 20% |
| Evidence of willingness to pay | 20% |
| Reachable customer acquisition channel | 15% |
| Competitive differentiation | 10% |
| Delivery feasibility | 10% |
| Gross-margin potential | 15% |
| Legal, privacy, security and operational risk | 10% |

Score each criterion from 1 (weak) to 5 (strong), with evidence and confidence levels. Risk is scored inversely: a higher score means lower, more manageable risk.

Do not accept a high score when the underlying evidence is weak. A weighted score helps rank hypotheses; it does not prove demand.

**Stage 05A — synthetic workflow assurance demonstrator:** implementation is in `src/ai_company/workflows/enquiry_workflow.py`; a local example is `examples/run_synthetic_enquiry_workflow.py`; operator boundaries and commands are in `docs/STAGE_05A_SYNTHETIC_WORKFLOW_ASSURANCE_VI.md`. It is an in-memory simulator using synthetic codes only. It tests idempotency, bounded retries, visible exception states, a human-approval gate and a simulated-only completion. It is not a live integration, durable queue, hosted service or proof of demand. No external service, provider, paid plan or customer data is used.

**Independent research checkpoint — Opportunity 002:** `docs/OPPORTUNITY_002_VI.md` and the Da Nang-focused screen `docs/OPPORTUNITY_002_DANANG_WORKFLOW_SCREEN_VI.md` assess narrow workflow-automation hypotheses for Vietnamese small businesses. Both are desk research, not evidence of validated demand. Do not treat an industry, pain point, buyer, or pricing assumption as confirmed.

**Stage 05B — enquiry handoff and follow-up specification:** `docs/STAGE_05B_ENQUIRY_QUEUE_PRODUCT_SPEC_VI.md` defines a candidate flow from enquiry intake to owner assignment, next action, due-time tracking and human-recorded outcome. It sets pseudonymous, code-only data boundaries; defines measurable workflow metrics; compares spreadsheet/inbox/CRM substitutes; and creates explicit walkthrough, alternative-solution and buying-signal gates. This stage is a specification only. It does not authorize product implementation, customer contact, integrations, paid infrastructure or changes to Issue #2. The target segment remains unselected and the pain point remains unvalidated.

**Stage 05C — enquiry workflow discovery kit:** `docs/STAGE_05C_ENQUIRY_WORKFLOW_WALKTHROUGH_KIT_VI.md` provides a neutral 30-minute walkthrough protocol, privacy/consent rules, evidence-quality rubric, quantified workflow measures and explicit continue/pivot/stop gates. The blank participant and observation templates are `docs/ENQUIRY_WORKFLOW_PARTICIPANT_TEMPLATE.csv` and `docs/ENQUIRY_WORKFLOW_EVIDENCE_TEMPLATE.csv`. They are intended to be completed offline by an authorized human; completed records must not be committed or uploaded to the repository/LLMs. No outreach or interviews are performed by this stage.

**Stage 05D — durable multi-provider council jobs:** `src/ai_company/council_queue.py` connects the five-role council to the durable SQLite queue. Authenticated `POST /v1/council/jobs` enqueues a strictly validated, idempotent read-only review; `GET /v1/council/jobs/{job_id}` returns status and result without exposing the queued input. The worker revalidates the payload, uses one attempt per job to avoid automatic repeated provider charges, and still enforces the existing per-review call/token ceilings. The queue caps pending/running council jobs at ten. Live jobs require public-business-information scope and explicit provider-sharing consent; demo mode remains the default no-network path. The local demo is `examples/run_queued_council_review.py`. The worker is not deployed or running, and no external-write or financial handler is registered. See `docs/STAGE_05D_DURABLE_COUNCIL_JOBS_VI.md`.
**Stage 05E — supervised embedded worker runtime:** `EMBEDDED_WORKER_ENABLED` is an explicit, strict-boolean opt-in. When enabled, the API lifespan starts one worker against the same SQLite database, shuts it down gracefully, and fails startup if its initial readiness check fails. Protected `GET /v1/runtime/status` exposes safe worker/queue/provider-configuration metadata and keeps secrets and job input private. The default worker task timeout is derived from three sequential model-call phases (`max(120, 3 × LLM_TIMEOUT_SECONDS + 15 seconds)`); an explicit CLI timeout override is honored. This runtime is single-instance only, remains disabled in `.env.example` and Railway IaC, and is not deployed. Keep `DEMO_MODE=true` until provider credentials, provider-side spending caps, authentication, persistent storage, and live-call controls are reviewed. See `docs/STAGE_05E_SUPERVISED_EMBEDDED_WORKER_VI.md`.
**Stage 05F — fail-closed live-mode readiness:** API lifespan and standalone worker startup now call `validate_live_mode_readiness` before any live provider request. Live mode requires a 32+ character application bearer key, configured credentials/model IDs for the four required council roles, at least two distinct provider routes, and explicit `LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED=true` and `LIVE_DATA_SHARING_REVIEW_CONFIRMED=true` operator attestations. Both flags default to false in `.env.example` and Railway IaC. Runtime status exposes safe readiness results. Provider billing and contractual data-handling controls cannot be independently verified by this application; the flags are attestations, not proof. See `docs/STAGE_05F_LIVE_MODE_READINESS_VI.md`.



Suggested validation gate before a substantial build:
- Identify one specific customer segment and one recurring, expensive problem through independent workflow walkthroughs.
- Confirm that multiple operators independently describe the same failure and quantify its impact.
- Demonstrate that existing tools cannot solve it adequately at lower total cost.
- Obtain at least one concrete buying signal, preferably a paid pilot or a signed purchase commitment.
- Demonstrate a credible acquisition path and positive unit economics at realistic prices.

## Phase 6 — First revenue experiment

Default strategy: start with a narrow productized service or workflow automation that can be delivered with substantial AI assistance, then productize the repeatable parts.

Why: a small service pilot can test whether someone will pay before the organization spends months building a broad SaaS platform.

Possible revenue models to compare, not pre-approve:
- Fixed-price setup or implementation.
- Monthly service retainer.
- Subscription software.
- Usage-based pricing.
- Digital templates, datasets, or specialized tools.
- Carefully selected affiliate or licensing revenue.

Acceptance criteria:
- A real customer completes a paid transaction.
- Delivery cost, acquisition cost, support burden, refunds and gross margin are measured.
- There is a credible reason to believe customers will repeat, renew, or refer.

## Phase 7 — Controlled scaling

Only after real revenue and repeatable unit economics:
- Expand acquisition channels.
- Automate customer onboarding and support within approved policies.
- Improve reliability and monitoring.
- Add new products only when the first business has a measurable operating baseline.
- Reinvest a defined share of realized profit, not uncollected revenue.

## Stage 07B — Multi-channel revenue portfolio and opportunity scoring

**Status:** implementation is prepared in `src/ai_company/opportunity_portfolio.py`; validation is in `tests/test_opportunity_portfolio.py`; platform and execution research is in `docs/STAGE_07B_REVENUE_OPPORTUNITY_PORTFOLIO.md`. This stage expands beyond the initial seller-reconciliation vertical. It defines a deterministic weighted score, confidence discount, evidence references, and explicit hard blockers across independent business sectors. The score is a research-prioritization tool, not evidence of demand or a prediction of revenue.

The current research portfolio includes custom digital services, digital downloads, indie software/games, open-source sponsorship, stock creative assets, and B2B workflow implementation. It separates asset readiness, live offers, paid orders, and settled funds. Platform payout rules are checked against current official documentation and must be rechecked before account setup.

**Current critical boundary:** no marketplace seller identity, customer list, public publishing credential, merchant account, or payout account is connected to the repository. With no owner participation or pre-authorized seller identity, the ecosystem can prepare and test products but cannot create a legally valid seller account, complete KYC, accept platform contracts, publish under the owner's identity, contact customers as the owner, or move money. A guaranteed sale within 48 hours is not supportable under those conditions.

**Next:** Stage 07C prepares original, quality-checked product assets in at least three sectors. Distribution and financial actions remain separate approval gates.

## Budget policy

The stated 10,000,000 VND is treated as a maximum potential initial capital ceiling, not a command to spend it.

Default allocation policy:
1. Begin with local development, demo mode, free tiers, and customer research.
2. Buy a domain or paid infrastructure only when required by a validated experiment.
3. Keep a written ledger for API, hosting, domain, payment, advertising, and refund costs.
4. Preserve a cash reserve; do not purchase premium subscriptions merely to make the agent network appear more sophisticated.
5. Require explicit human authorization for external spending, paid subscriptions, money movement, and other consequential financial actions.

## Core success metrics

Business:
- Qualified leads
- Lead-to-paid conversion
- Revenue actually collected
- Refund and chargeback rate
- Customer retention / repeat purchase
- Gross margin and contribution margin
- Customer acquisition cost and payback period

Operations:
- Cost per completed task
- Cost per verified research report
- Task success and retry rate
- Human approval rate
- Tool error rate
- Agent evaluation score
- Budget variance

The organization should optimize for verified customer value and sustainable contribution margin, not agent count, messages exchanged, or code volume.


## Phase 08 — Cross-sector commercial intelligence and product selection

**Stage 08A — Cross-sector opportunity docket:** `docs/STAGE_08A_CROSS_SECTOR_OPPORTUNITY_REVIEW.md` and `src/ai_company/market_opportunity_catalog.py` compare SMB finance operations, human-first lead response, e-commerce operations, and generic CSV utilities using the existing weighted score plus explicit evidence references, confidence discounts, and hard blockers. The current research priority is a local-first invoice/payment exception analyzer for bookkeepers and small business operations. This is a hypothesis; survey and vendor evidence do not prove that buyers will purchase it. See ADR-042.

**Stage 08B — candidate build (not started):** Implement one narrowly scoped invoice-to-payment exception analyzer with Decimal arithmetic, explicit currency handling, local-only processing, synthetic data, and human-review output. No bank connections, payment initiation, accounting writes, or hosted financial data until separate validation and privacy/security gates pass.


**Stage 08B — Finance operations exception auditor:** `src/ai_company/finance_ops_audit.py` and `products/finance-ops-exception-auditor/` provide a local-only invoice-to-payment review CLI with Decimal arithmetic, exact CSV schemas, duplicate/reference/supplier/currency checks, partial/overpayment and overdue-balance flags, and reports that omit raw invoice/payment/supplier identifiers. No bank connection, accounting write, payment approval, or money movement is implemented. See `docs/STAGE_08B_FINANCE_OPS_EXCEPTION_AUDITOR.md`. This is a product hypothesis; no real customer data or revenue is claimed.


## Stage 10H — Human-readable offline HTML validation report

**Status:** merged via PR #87 in commit 4502df3a80fa41b43fd860cd9503f5541f2879ba. Post-merge CI run 46122079870 passed 569 tests on Python 3.11 and 569 tests on Python 3.12. Standalone distribution run 46122079881 built artifact csv-quality-starter-0.3.0 (artifact ID 15253503483; created 28 November 2026; expires 12 December 2026). The downloaded ZIP passed integrity checks, the wheel installed in a fresh virtual environment, and an independent synthetic CLI rerun generated the expected privacy-minimized HTML and JSON reports.  
**Package:** CSV Quality Starter 0.3.0; ecosystem starter 0.3.4.

Adds the --html-report option as an optional companion to the existing row-numbered JSON validation output. The single-file HTML report presents pass/findings status, records checked, blank records skipped, total issue count, counts by stable rule code, row-numbered details, affected columns, generic messages, duplicate first-occurrence record references, and an explicit warning when issue details are truncated.

The report is derived from the same deterministic validation result. It contains no source cell values, full source rows, duplicate-key values, or configured allowed-value values. Untrusted filenames, header names, rule codes, and messages are HTML-escaped. The file has static inline CSS and a restrictive Content Security Policy; it includes no JavaScript, external resources, network requests, or browser persistence. The HTML file is written exclusively and is subject to the same path-collision checks as every other output. It requires --rules-file; existing JSON formats and exit codes are unchanged.

Tests cover escaping of malicious header/file-name content, absence of source cell values, truncation disclosure, invalid report shape, CLI requirements, and output collisions. The package workflow builds and installs the wheel, runs synthetic JSON and HTML smoke tests, confirms application/standalone module byte parity, and uploads a private versioned artifact after a main-branch build.

This is a presentation improvement, not a new validation algorithm or evidence of buyer demand. It does not expose observed cell values or produce rejected-row files; competitor differentiation and the US$15 service-price hypothesis remain unvalidated.


## Stage 10I — Commercial wedge review and bank/ledger pilot selection

**Status:** merged via PR #88 in commit `6cd176d92c38e4c4515cf799d8b1a3dfc4e6251e`. Post-merge CI run `46122806776` passed 569 tests on Python 3.11 and 569 tests on Python 3.12. Standalone distribution run `46122806772` built artifact `bank-ledger-reconciliation-0.1.1` (artifact ID `15254935056`; created 28 November 2026; expires 12 December 2026). The downloaded ZIP passed integrity checks; the wheel installed in a local virtual environment and the CLI generated an eight-sheet XLSX from a synthetic CSV pair. The workbook contained two accepted unique-reference matches, one review-only candidate, and zero formulas; exit code 1 correctly signaled the outstanding human-review candidate. **Decision:** pause generic CSV Quality as the main monetization experiment and prioritize a bounded Bank & Ledger Reconciliation review pilot. Rowbench and OpenRefine provide substantial free/local CSV and data-cleaning substitutes; several Upwork CSV services overlap with our feature set and advertise more complete issue/cleaned-file handoffs. By contrast, current Upwork listings show bank/ledger reconciliation demand and pairwise reconciliation services, but the available buyer request is broader than the present workbench.

The existing Bank & Ledger Reconciliation Workbench 0.1.1 is the closer starting asset: two exact-schema UTF-8 CSV exports, conservative unique-reference matching, separate currency/direction control totals, human-review-only amount/date candidates, and an eight-sheet XLSX report. It does not directly accept XLSX input, fuzzy match descriptions, handle split/merged payments, perform FX/fee/reversal logic, or make accounting decisions.

The proposed first pilot is one bank CSV and one ledger CSV, exact documented schemas, one period/currency, up to 1,000 data rows per file, agreed amount/date tolerances, an eight-sheet XLSX review pack and a human handoff note. A US$29 fixed price is only a hypothesis anchored to one listed Upwork pairwise reconciliation service. No listing, proposal, seller account, customer, file transfer, funded contract, revenue or payout is claimed. See docs/STAGE_10I_COMMERCIAL_WEDGE_REVIEW.md, products/bank-ledger-reconciliation/PRODUCT_LISTING.md and products/bank-ledger-reconciliation/UPWORK_PROPOSAL_DRAFT.md.

**Engineering gate:** no fuzzy matching, expanded schemas or additional product features until a qualified buyer accepts a specific rule set and a funded pilot or repeated buyer evidence justifies the work. No customer financial data may be sent to model providers or public repositories; real files require seller authorization, lawful basis, secure transfer, local-only handling and agreed retention/deletion.


## Stage 10J — Buyer-validation kit and competitive re-evaluation

**Status:** merged via PR #89 in commit `1b795d17ae6f4584b0cc962c3c44e693a2009bcc`. Post-merge CI run `46124146424` passed 569 tests on Python 3.11 and 569 on Python 3.12. Standalone distribution run `46124146439` built artifact `bank-ledger-reconciliation-0.1.1` (artifact ID `15255325874`; created 28 November 2026; expires 12 December 2026). The wheel built, installed and passed its synthetic JSON/XLSX smoke test. The separate demo pack was regenerated from the 0.1.1 wheel and verified to contain eight expected sheets, zero formulas, no synthetic source IDs/references in its outputs, matching metrics, and a valid ZIP archive. **Decision:** keep the workbench as a conditional pilot candidate only; pause further feature development until qualified buyer evidence supports a funded pilot.

Adds a buyer-discovery guide for five qualified bookkeepers/finance operators, a pseudonymous metrics template, and a synthetic sample portfolio ZIP generated outside the repository. The sample includes two fabricated CSV inputs, the corresponding eight-sheet XLSX and JSON outputs, pilot scope, run metadata and SHA-256 checksums. Workbook verification confirmed the eight expected sheets, zero formulas, and omission of synthetic source IDs/references.

The only candidate positioning to test is a conservative, reproducible review pack that accepts only unique-reference one-to-one pairs after amount/currency/direction/date checks and leaves amount/date-only candidates for human review. No claims of accounting sign-off or superiority over free tools are permitted. The US$29 pilot price remains an unvalidated hypothesis. Go to a paid pilot only after five qualified conversations, three independently observed recurring pains, two compatible buyer schemas, and at least one funded commitment. No further matching feature work should occur before buyer evidence.

No seller account, listing publication, proposal, outreach, customer file, contract, revenue or payout is claimed. Real financial data remains excluded from initial discovery; real pilot files require authorized handling, secure transfer and local-only processing.


## Stage 10K — Vietnam multi-channel e-commerce order-to-cash discovery

**Status:** research-only discovery lane; no product build authorized. Public job descriptions and vendor materials point to operational work across marketplace orders, invoices, fulfilment/3PL, COD, settlement, banks and accounting, but they do not establish demand for this project's software. The existing TikTok settlement analyzer, Finance Operations Exception Auditor and Bank & Ledger Workbench remain separate, limited assets. Do not combine them or add integrations/features before buyer evidence.

Deliverables prepared in the Stage 10K research branch:
- `docs/STAGE_10K_VIETNAM_ECOMMERCE_ORDER_TO_CASH_RESEARCH.md` — evidence limits, incumbent alternatives, existing-project fit, workflow hypothesis, decision gates and unit-economics framework.
- `docs/VIETNAM_ECOMMERCE_ORDER_TO_CASH_INTERVIEW_GUIDE_VI.md` — neutral Vietnamese interview guide.
- `docs/templates/vietnam_ecommerce_o2c_discovery.csv` — pseudonymous, non-identifying research tracker.

**Discovery gate:** ten qualified interviews across at least eight independent organizations; at least four independent reports of the same recurring cross-system exception; at least three quantified recent impacts; at least three compatible sanitized header/schema maps; at least one funded/signed scoped pilot; and an approved local-data handling plan. These are internal experiment thresholds, not statistical market claims.

No feature development, marketplace outreach by automation, seller account creation, public listing, real financial-file ingestion, hosting or paid spend is authorized by this stage. The Bank & Ledger Stage 10J gate remains in force. No customer, contract or revenue is claimed.


## Stage 10L — Buyer recruitment and consent pack

**Status:** documentation-only; prepared for manual owner-led use, not sent.

Deliverables:
- `docs/STAGE_10L_BUYER_RECRUITMENT_AND_CONSENT_PACK_VI.md` — short invitation, longer email, qualification questions, scheduling/consent language, sampling targets and no-go rules.
- `docs/templates/stage_10l_recruitment_log.csv` — pseudonymous recruitment/qualification tracker with no contact-detail columns.
- Stage 10K research memo updated with primary vendor documentation from MISA eShop and BOMAX. The competitive bar is higher: MISA documents native marketplace workflows, and BOMAX markets a managed reconciliation service. Do not claim an unmet market gap until interviews identify one that survives existing tools.

No outreach has been sent, no buyer is recruited, and no participant data is present. The owner may manually send the invitation to a suitable contact using a permitted channel and their real identity. No scraping, mass messaging, automated outreach, or requests for live financial files.


## Stage 11A — Persistent autopilot control plane

**Status:** merged via PR #92 into main as commit a005f50d74874d78af11038bcec9119a46e53e1e; post-merge CI run 46130962531 passed. The application-native worker is still not deployed or running.

Adds a durable SQLite autonomy control record, idempotent daily cycle ledger, a 24-hour `autonomy_cycle` worker schedule, read-only deterministic evidence/claim/queue/schedule triage, owner-only pause/resume/status/cycle-history/control-event endpoints, runtime-status reporting, and console visibility. The cycle records a next-step recommendation and explicitly keeps model-provider calls, external writes, customer contact and financial actions at zero. It does not automatically interpret source prose or establish customer demand.

**Activation boundary:** the cycle runs only when the existing opt-in worker process is actually running. It requires a single-instance deployment with persistent SQLite storage. No deployment or paid infrastructure change is included. The existing daily ChatGPT repository-maintenance automation is separate from this application-native worker.

**Next engineering gates:** the merged implementation's Python 3.11/3.12 CI passed. Before activation, deploy a single-instance worker with persistent storage and inspect the runtime authorization, idempotency, backups, TLS and monitoring configuration. A later provider-consent and enforceable usage-budget layer is required before model-driven recurring research is enabled. Never enable live recurring model calls based solely on a broad request for autonomy.


## Stage 12A — First-week revenue MVP readiness

**Status:** merged via PR #93 into main as commit 0c004fd40cdcfc44e1fc873086dc82c555b5a1db. PR CI run 46134442295 and post-merge main CI run 46134552953 passed on Python 3.11 and 3.12. Standalone distribution run 46134552929 built and smoke-tested the wheel, created the source bundle, and uploaded artifact 15259246677 on 28 November 2026 (expires 12 December 2026). The offer remains unpublished and unsold.

Build the smallest sellable/fulfillable offer before continuing broad autonomous-ecosystem expansion. The first offer is a fixed-scope local CSV export change-guard setup based on the existing csv-schema-guard 0.1.0 utility. It includes one buyer-approved baseline, one daily/weekly local scheduled check, non-overwriting JSON reports, a synthetic drift test, and a handoff guide. New Windows PowerShell and POSIX shell runners preserve exit codes 0 (no drift), 1 (drift; human review), and 2 (invalid input/configuration).

The initial US$39 setup price is an unvalidated hypothesis. The offer excludes sensitive/customer financial data, source-system API retrieval, cloud uploads, AI-provider processing, alerts to external messaging systems, automatic repairs, and semantic/business correctness claims. The customer retains source data locally.

**Minimum commercial path:** technically verified bundle -> owner-operated seller account/KYC/payout setup -> owner-reviewed public listing -> owner-approved buyer proposals -> funded contract -> bounded fulfilment -> buyer acceptance -> platform-cleared funds -> confirmed VND bank credit. These are separate states. No account, listing, buyer, contract, sale, or payout exists solely because the software or collateral is ready.

The first-seven-day target is a working experiment, not a guaranteed sale or cash-settlement promise. Marketplace onboarding, a buyer response, funded contract, and payout timing remain external. See docs/STAGE_12A_FIRST_WEEK_REVENUE_MVP.md and the product's local scheduled-runner documentation.

Defer new bank/ledger functionality, broad product expansion, autonomous marketplace interactions, live provider usage, public hosting, and paid infrastructure until buyer evidence or an explicit decision supports them. Core reliability and security work remains allowed.


## Stage 12B — Generative AI short-form creative first-revenue experiment

**Status:** research decision recorded; execution assets and synthetic portfolio sample remain to be built. No seller account, listing, proposal, buyer, funded order or revenue is claimed.

Prioritize a productized AI-assisted 10–20 second 9:16 social video ad over a generic AI video generator or broad app-builder clone. Initial pilot hypothesis: one approved product/campaign concept, storyboard, two alternate opening hooks, captions, cover frame, one revision and a quality-checked MP4; start at US$25 as an unvalidated price test. Buyer supplies/licences product assets and paid model credits or explicitly approves their cost. No client uploads, claims, endorsements, likeness/voice cloning, subscriptions, ads or spending without rights and approval.

Market evidence reviewed 28 November 2026: Upwork reports growing AI video/AI ad demand; Fiverr reports completed-order pricing/delivery data for AI video projects. The market also shows intense competition and low-priced jobs. Read docs/STAGE_12B_GENERATIVE_AI_FIRST_REVENUE_REVIEW.md and ADR-049 for citations, constraints, price hypotheses and seven-day execution gates.

Stage 12A CSV Schema Guard stays as a completed fallback product; pause incremental feature work until the AI video offer is tested. The long-term product candidate is an internal AI Creative Pack Workbench (brief -> hooks/scripts/storyboard/prompts/captions/export/QC), to be built only after one funded pilot or repeated independent buyer evidence. Generic generative app development remains a later, scoped service opportunity.


## Stage 12D — Proposal-only multi-agent software-development foundation

**Status:** implementation staged on the standalone branch feat/multi-agent-openai-foundation; not merged, not deployed, not connected to the business council, and not authorized for live provider usage. This is an engineering track, not a new revenue experiment and does not change Stage 12B's commercial priority.

The prototype adds an OpenAI Responses adapter, a bounded architect/implementer/test-engineer/reviewer DAG coordinator, deterministic patch-proposal parsing, protected repository-path scopes, an owner-authenticated exact-prompt preview endpoint, and SQLite ledgers for provider spend and exact-payload data-sharing authorization. The coordinator returns inert proposals only: it has no repository writer, shell, test runner, GitHub writer, PR creation, merge, deployment, buyer-contact, or financial-action capability.

The provider-call boundary is fail-closed. A request would require (1) a strongly configured OpenAI credential and explicit owner attestations, (2) an owner-reviewed expiring OpenAI rate card with standard, cached, generic cache-write, 30-minute cache-write, 12-hour cache-write and output rates, (3) all six global/provider/task spend limits, (4) common-pattern secret/PII screening, and (5) a one-use or bounded owner grant for the exact prompt hash, task, provider and model. The current rate-card schema rejects other providers. The SQLite budget is a preflight control, not a provider-side billing cap; external account limits remain mandatory.

**Validation gate:** focused regression tests have been authored for the adapter, ledgers, owner routes, path protections, preview, factory and orchestrator, but the complete branch test suite has not been executed. No branch CI run has received a runner. Do not create a PR, merge, provision infrastructure, configure live keys, grant data-sharing permissions, or enable paid usage until executable CI, independent security review, pricing verification, provider-side limits and owner-approved data-retention conditions are in place.

**Activation gate:** first implement a hermetic patch verifier and isolated no-network test executor, then require independent review and successful CI. Any future live provider call also requires explicit owner authorization; this Stage 12D implementation itself does not authorize one.

## Stage 15 — Synthetic provider/agent evaluation and guarded runner

**Status:** deterministic evaluator, content fingerprints, and a preview-first guarded runner are implemented on draft PR #101. No provider request, live benchmark result, or comparative result is claimed.

Adds immutable synthetic benchmark cases, provider-response observations, canonical case/suite fingerprints, deterministic assertion scoring, hash-only result records, and exact provider/model/adapter-version aggregation. Text assertions use explicit required/prohibited phrases; JSON-object cases validate parseability, unique keys, required top-level keys, and strict-type exact values. Latency thresholds are reported separately from quality acceptance, and summaries expose repeated-trial coverage, acceptance rate among successful responses, median/p95 latency and normalized token totals. The runner separately reports provider dispatch success over all planned calls and categorized failures; mixed success/failure trials prove the availability denominator is not biased toward completed calls.

The `GuardedEvaluationRunner` generates exact prompt/hash previews, uses only `SpendGuardedProvider` routes, can borrow the exact guarded instances from the development orchestrator, defaults dispatch to disabled, and enforces a 30-dispatch ceiling with sequential no-retry execution. Each actual request must pass through the same privacy scan, atomic spend reservation, exact-payload data-sharing grant, dispatch-time pricing snapshot and settlement used by the rest of the application. The runner never creates grants, pricing cards or spend limits. Raw model outputs are evaluated in memory and only output hashes/metrics are retained in results.

The rubric is deterministic but non-semantic; it is not a factuality detector. Token totals are not cost; future cost reporting must use the exact effective provider/model rate card and settlement path. Provider/model identifiers remain declared provenance labels rather than independent identity attestation.

See `docs/STAGE_15_SYNTHETIC_EVALUATION_HARNESS.md`. The 31 test functions across evaluator and runner modules are committed but have not executed: Actions runner allocation remains blocked by exhausted included compute and the $0 hard-stop budget. Keep live provider usage disabled and do not claim model superiority from this work alone.


## Stage 17D1 — Provider capability revalidation (2026-11-29)

**Status:** official-schema revalidation and capability-registry scope completed in draft PR #101; not merged to `main`. Groq's Enterprise-only Prometheus endpoint is documented as MetricsQL over model/project-labelled `rate5m` series. It is sampled aggregate telemetry, not raw usage buckets, monetary cost, or per-request evidence. DeepSeek's `GET /user/balance` returns a current multi-currency account snapshot with decimal-string total, granted and topped-up balances; it is not usage or spend evidence. DeepSeek Responses usage distinguishes token counters from separate successful server-tool counts, and safety-review tokens are already included in output tokens.

The capability registry and regression assertions keep these concepts separate: Groq has Prometheus metrics but no aggregate usage/cost capability; DeepSeek has inline response usage and account balance but no aggregate usage/cost capability. Balance snapshots must use a future dedicated journal, preserve currencies/components, and never touch reservation settlement. The official revalidation used public documentation only; no provider account, credential, balance endpoint or live API call was accessed.

The focused tests are source-level definitions, not verified passes. The latest Actions run ended before runner allocation with no job steps, so validation remains unconfirmed. See `docs/STAGE_17_PROVIDER_USAGE_RETRIEVAL_CAPABILITY_AUDIT_2026-11-29.md` for field-level findings and links. Next gates: Stage 17D2 (Groq query-range contract) and Stage 17D3 (DeepSeek balance observation journal).


## Stage 17D2 — Groq MetricsQL query-range contract (2026-11-29)

**Status:** offline request/response contracts and synthetic regression definitions implemented on draft PR #101; not merged to \`main\`, not connected to a provider. Adds \`src/ai_company/llm/groq_metrics.py\` and exports the bounded query type, fixed 11-name Groq \`rate5m\` allowlist, Decimal sample and immutable series-observation type. Queries are fixed vector selectors scoped to a single project with only validated model/status/bucket label filters; query ranges are capped at 24 hours and use a step aligned to the five-minute rate window. The parser accepts only successful matrix responses with matching project/metric identity and documented labels, rejects duplicate/malformed/out-of-window samples, and caps 20 series/5,000 samples.

Every observation remains \`aggregate_metric_series\` with sampled \`Decimal\` rates and \`settlement_eligible=false\`. Rates are not multiplied by 300 or converted into billable token/request totals. The code has no HTTP client, credential loader, retry, network call or journal write. Groq Enterprise entitlement and API-key permissions remain owner-verification gates.

Twenty-one focused tests are authored but unexecuted; GitHub Actions still fails before runner allocation. No live metric has been retrieved and no test pass is claimed. The Stage 17D3 balance snapshot contract/journal is now implemented separately below. See \`docs/STAGE_17_PROVIDER_USAGE_RETRIEVAL_CAPABILITY_AUDIT_2026-11-29.md\`.


## Stage 17D3 — DeepSeek account-balance snapshot contract and journal (2026-11-29)

**Status:** offline parser, immutable CNY/USD snapshot contract, append-only SQLite journal and 23 synthetic test functions implemented on draft PR #101; not merged to \`main\`, not connected to DeepSeek. \`GET /user/balance\` is documented as a current balance snapshot containing \`is_available\` and per-currency decimal strings for total, granted and topped-up balances. The new \`src/ai_company/llm/deepseek_balance.py\` parses these without binary floats, supports only CNY/USD, keeps currencies separate, rejects malformed/unknown fields and preserves a component-total consistency flag without inferring spend.

The dedicated \`deepseek_account_balance_observations\` journal uses canonical content IDs/digests, idempotent writes, immutable update/delete triggers and integrity-checked reads. It is isolated from aggregate usage, token/cost receipts, reservation and per-request evidence journals. Its records are classified as \`account_balance\`, with \`usage_evidence=false\` and \`settlement_eligible=false\`; no balance delta is treated as expenditure or request disposition.

The 23 focused tests are authored but not executed; runner allocation remains blocked. No provider key, account access, HTTP client, polling schedule, live read, migration or public API was added. See \`docs/STAGE_17_PROVIDER_USAGE_RETRIEVAL_CAPABILITY_AUDIT_2026-11-29.md\` for the schema, parser bounds and limitations. Next gate: recover executable CI and complete an independent review before any authorized read connector is considered.


## 10. Validate the provider-observation additions (Stages 17B–17D3)

The following group is completely offline. It must use only synthetic fixtures and temporary SQLite paths:

\`\`\`bash
pytest -q \\
  tests/test_provider_observations.py \\
  tests/test_groq_metrics.py \\
  tests/test_deepseek_balance.py
\`\`\`

The group covers:
- append-only aggregate usage observations and their separation from request-level settlement;
- Groq's fixed metric-name allowlist, bounded project-scoped query construction, Prometheus matrix parsing, Decimal rate preservation and non-settlement classification;
- DeepSeek's current-balance schema, separate CNY/USD Decimal values, immutable content identity, account-balance journal integrity and no-usage/no-settlement flags.

Neither Stage 17D2 nor Stage 17D3 includes a provider HTTP client, credential loader, polling schedule, or live API call. A pass of this group would verify only the local contract/parser/journal code; it would not verify Groq Enterprise entitlement, DeepSeek account access, provider billing, or live endpoint behavior. These tests are source definitions until run against the exact commit under review.

## Stage 17D4 — Source-specific aggregate-observation capabilities (2026-11-29)

**Status:** source-specific provider capability registry, validation guard and regression definitions committed on draft PR #101; not merged or test-executed. API and console exports are now separate capability surfaces. A provider's API capability cannot authorize importing a console export, and a console export cannot elevate a provider's API evidence.

The registry includes separate aggregate usage/cost capabilities for API reads and for console exports. OpenAI has both sets: its official Help Center documents Activity-data and Cost-data CSV exports from the API Usage Dashboard. Groq's Enterprise Prometheus endpoint and curated charts provide sampled `rate5m` metrics, not a verified aggregate CSV usage/cost export. DeepSeek's `/user/balance` endpoint provides current account balance, not an aggregate usage/cost export. The current registry therefore grants no aggregate console-export capability to Groq or DeepSeek.

The validator maps `OFFICIAL_API` to the API capabilities and `OFFICIAL_CONSOLE_EXPORT` to the separate console-export capabilities. Added two test functions: one parameterized over eight negative source/provider/metric combinations and one positive OpenAI console-export case; capability-matrix assertions cover the four source-specific capabilities. Tests are authored, not executed; GitHub Actions still stops before job steps.

Official OpenAI export reference: https://help.openai.com/en/articles/20001072-exporting-monthly-usage-details-from-the-api-usage-dashboard
See the Stage 17 audit for Groq/DeepSeek source limitations and the complete offline validation command in section 10 below. The release gate remains a Python 3.11/3.12 run and independent review; no live provider access, credentials, spend, settlement or merge is implied.

## Stage 17D5 — Exact sub-second journal ordering (2026-11-29)

**Status:** source-level query fixes and synthetic test definitions committed on draft PR #101; not test-executed. The DeepSeek balance journal and provider aggregate-observation journal both used descending lexical order on UTC strings whose fractional component is omitted at exact seconds. That string form can misorder a timestamp at an exact second relative to a newer timestamp 1 microsecond later, potentially causing a LIMIT 1 latest-observation query to return stale data.

Both list paths now order by the fixed-width UTC second prefix, exact microseconds (missing fraction treated as zero), then row ID. Canonical payloads, content hashes and record digests are unchanged. Added one regression test to each journal which inserts the latest microsecond record first, followed by an older exact-second record, and asserts that limit=1 returns the latest snapshot.

The DeepSeek balance focused test inventory is now 23 functions. The Stage 16 section 10 offline command already includes both updated test modules. Tests remain authored, not executed; no provider data, credentials, network calls, settlement or production database migration was involved.

## Stage 17D6 — Strict Prometheus matrix sample-value typing (2026-11-29)

**Status:** offline parser hardening and synthetic regressions committed on draft PR #101; not test-executed. Prometheus range-vector matrix samples are `[unix_timestamp, "<sample_value>"]`: the timestamp is numeric, but the sample value is a quoted JSON string. Groq parsing now keeps those types separate. It rejects raw numeric JSON sample values, preventing a binary float from being converted to `Decimal` after precision has already been lost; the immutable series sample contract requires a finite `Decimal` after parsing. Added two tests, including float/integer/boolean rejection and precise Decimal acceptance. The focused Groq test module now contains 23 test functions.

Official reference: https://prometheus.io/docs/prometheus/3.12/querying/api/#expression-query-result-formats
Tests are source definitions only; no execution pass, live Groq call, Enterprise entitlement, accounting conversion, or settlement behavior is claimed.

## Stage 17D7 — Groq selector integrity and matrix-shape validation (2026-11-29)

**Status:** offline validation hardening and two synthetic tests committed on draft PR #101; not test-executed. The series data class now validates the actual MetricsQL expression against a fixed project-scoped vector-selector allowlist matching its metric and returned labels. A matching SHA-256 hash alone is no longer sufficient to authorize an arbitrary expression. The query-range parser also rejects per-series response objects containing unsupported extra keys (including native `histograms`) rather than silently ignoring an additional sample payload alongside float values.

Added two tests for a correctly hashed but unsafe aggregation expression and an unsupported mixed histogram/float response. The focused Groq test module now contains 25 functions. No network transport, provider access, credential use, rate conversion, cost calculation or settlement linkage was introduced.

The offline Prometheus source contract is documented at https://prometheus.io/docs/prometheus/3.12/querying/api/#expression-query-result-formats. Tests remain authored, not executed; no passing result is claimed.

## Stage 17D8 — Exact OpenAI aggregate cost decimals (2026-11-29)

**Status:** strict JSON decimal decoding and cost normalization committed on draft PR #101; tests authored but not executed. The OpenAI Costs API returns `amount.value` as a JSON number. The buffered transport now parses fractional JSON numbers directly as `Decimal`, rejects non-standard `NaN`/`Infinity` constants, and the cost parser rejects binary floats from alternate transports. Decimal scaling uses bounded precision, an integer-magnitude bound and no rounding; amounts with over six exact decimal places are rejected rather than rounded into micro-units.

Added regressions for exact decimal JSON decoding, non-standard numeric constant rejection, binary float/bool rejection, and large exact integer scaling. Focused tests: 34 in `test_openai_aggregate_reader.py`, 8 in `test_openai_aggregate_transport.py`. No credentials, provider requests, account reads, persistence, or settlement were used.

Official schema: https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs



## Stage 17D9 — Bind aggregate metrics to endpoint semantics (2026-11-29)

**Status:** endpoint-to-field validation and synthetic test definitions committed on draft PR #101; not merged and not test-executed. The shared aggregate-observation model now binds OpenAI API source paths to one semantic family: Completions Usage accepts usage metrics only, while Costs accepts cost metrics only. Unknown API paths are rejected, and no one observation may mix usage and cost fields, including console-export records. The API-vs-console capability separation from Stage 17D4 remains in force.

Added two test functions for mismatched and unknown endpoints, the valid cost-only shape, and mixed usage/cost rejection. These tests are authored but unexecuted; current Actions runner allocation remains blocked. This guard validates the claimed contract shape, not source authenticity. Groq Prometheus rates and DeepSeek balance observations remain distinct from OpenAI aggregate usage/cost and are not converted or merged. No credentials, provider calls, console exports, currency conversion, persistence changes, or settlement operations were introduced by this stage.

Official references:
- https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/completions
- https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs
- https://help.openai.com/en/articles/20001072-exporting-monthly-usage-details-from-the-api-usage-dashboard


## Stage 17D10 — Validate OpenAI API-source attribution (2026-11-29)

**Status:** strict source-label validation and synthetic tests committed on draft PR #101; not merged or test-executed. OpenAI's aggregate Usage and Costs schemas define `api_source` values `agents_api` and `unlabeled`; an ungrouped/unspecified value may be null. The observation model now exposes `OpenAIAPISource`, preserves the raw label and rejects undocumented values. The OpenAI parser applies the same allowlist and fails closed on values such as `direct_api`.

The word `unlabeled` is not interpreted as direct API usage, non-Agent traffic, or a verified origin; according to the provider documentation it includes historical and unknown origins without published attribution. Added model acceptance/rejection cases and a parser rejection case. Focused source inventories are now 29 functions in `test_provider_observations.py` and 35 in `test_openai_aggregate_reader.py`. These remain unexecuted definitions, not test passes. No cross-provider aggregation, attribution inference, provider calls, credentials, spending or settlement was introduced.

Official references:
- https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/completions
- https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs


## Stage 17D11 — Exact aggregate-observation comparability gate (2026-11-29)

**Status:** pure comparison API, public exports and eleven synthetic regression functions committed on draft PR #101; not merged or test-executed. Added `assess_provider_observation_comparability`, returning immutable reason-coded eligibility for side-by-side comparison. It requires exact same provider, metric family, currency, UTC window, bucket granularity, scope kind and scope reference, endpoint-valid grouping dimensions, an actual value for every declared group dimension, grouped identity consistent with scope/model, and exact metric-field coverage; both retrievals must be complete. Missing metric fields are not silently converted to zero.

The result contains only the two observation IDs, a boolean and stable reason codes. It does not merge values, add totals, align/resample windows, convert currencies, authenticate source data or settle reservations. The acquisition source can differ (for example OpenAI API versus its console export) for side-by-side review, but provenance must remain visible and source records are never considered automatically independent or additive. Groq Prometheus rate series and DeepSeek account-balance snapshots remain separate evidence types and are not inputs to this aggregate comparison helper.

Added eleven regression functions covering source-different but otherwise identical snapshots, window/scope/granularity mismatches, grouping-value completeness, endpoint-specific group allowlists, grouped identity consistency, incomplete retrieval, metric/currency mismatches and invalid function inputs. The focused shared observation test inventory is now 40 functions. Tests remain authored but unexecuted because Actions still terminates before runner allocation. No live provider access, credentials, billing, conversion or settlement was used.

A future reporting/aggregation layer still requires separate duplicate detection, overlapping-window/partition rules, source precedence, metric semantics and currency policies; comparability alone is not aggregation authorization.


## Stage 17D12 — Official aggregate bucket-width and UTC-window contract (2026-11-29)

**Status:** source-level guard and one synthetic regression function committed on draft PR #101; not merged or test-executed. The shared observation model now enforces the documented OpenAI aggregate bucket sizes: Completions Usage accepts minute/hour/day, while Costs accepts daily only. Both UTC window boundaries must be whole-second timestamps aligned to the declared bucket width; daily Costs therefore requires UTC midnight boundaries. This protects direct construction/journal writes in addition to the parser's existing query alignment checks.

The guard is limited to official API observations. Console exports remain a separate input source until an explicit export schema defines equivalent bucket constraints. The new regression covers start/end misalignment, unsupported custom Usage granularity, hourly Costs rejection and valid daily Costs. The focused shared observation test inventory is now 41 functions; tests are authored but unexecuted while Actions fails before runner allocation.

Official references:
- https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/completions
- https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs


## Stage 17D13 — Duplicate candidates, overlapping windows and source-precedence review (2026-11-29)

**Status:** pure pairwise overlap classifier, public package exports and nine synthetic regression functions committed on draft PR #101; not merged or test-executed. Added `assess_provider_observation_overlap(left, right)` with immutable result and enum types. It applies half-open UTC interval semantics: exact windows, partial overlaps, and touching/disjoint intervals are distinct. It classifies exact same-window/same-value records as duplicate candidates, same-window/different-value records as conflicts, partial intersections as overlaps, and separate windows as disjoint. Incomplete retrieval and incomplete group identity fail closed; different semantic cells are not treated as duplicates.

Different acquisition-source enums on an overlapping same-cell pair return `DIFFERENT_SOURCE_UNCONFIGURED` and require source-precedence review. The implementation deliberately does not rank API versus console export or choose a winning record; no source-precedence policy is currently established. Same-source repeats also remain retained candidates/conflicts. Every result prohibits automatic resolution.

The helper has no delete, update, merge, sum, currency-conversion or settlement path. It does not establish source authenticity. A later collection-level reporting layer still needs an explicitly authorized source policy and rules for partitioning windows, duplicate groups, conflicts, authenticity and metric-specific roll-ups. The focused shared observation test inventory is now 50 functions; tests are authored but unexecuted because Actions has not allocated a runner.

No live provider access, credentials, exports, spending, suppression, currency conversion or settlement was used.


## Stage 17D14 — Collection-level observation analysis

The provider-observation layer now has a bounded collection scan for one exact semantic reporting cell and an explicit target interval. It evaluates every distinct pair, exposes connected duplicate-candidate groups for owner review, preserves same-window conflicts and partial overlaps, and reports source-precedence review pairs without ranking sources. Temporal coverage is computed as the union of fully retrieved observation windows; incomplete retrievals do not close gaps. This is interval coverage only, not a metric roll-up. The collection is limited to 100 unique observations and requires complete non-null grouped identity. Automatic deduplication, source selection, metric summation, currency conversion, settlement and deletion remain prohibited. Eight synthetic regression functions were added; the focused test inventory is 58 definitions, not executed results.



## Stage 17D15 — Exact structural partition gate (2026-11-30)

**Status:** a read-only partition assessment, public package exports and seven synthetic regression functions are committed on draft PR #101; not merged or test-executed. Added `assess_provider_observation_partition`, which builds on the D14 collection scan and requires a structurally exact partition before a collection can proceed to a separate human review.

The gate reports deterministic blockers for incomplete retrieval, target coverage gaps, observations extending outside the explicit target interval, mixed acquisition source/endpoint paths, exact duplicate candidates, same-window conflicts, partial overlaps, and unresolved source-precedence pairs. A structurally complete result therefore means only that fully retrieved observations from one source path form a gap-free, in-target, non-overlapping half-open time partition for the same semantic reporting cell.

The immutable assessment explicitly reports `source_authenticated=false` and `automatic_rollup_permitted=false`. It does not prove source authenticity, rank different sources, sum token/cost metrics, convert currencies, reconcile or settle a reservation, delete records, or create an execution/API route. It is a structural prerequisite for manual review, not accounting authorization.

Seven focused regression functions cover a single full-window observation, adjacent windows, incomplete retrieval and its gap, duplicate/conflict/partial-overlap blockers, mixed source/endpoint paths, windows outside the target interval, and immutable/canonically ordered blockers. The focused test inventory rises from 58 to 65 function definitions; these are authored tests, not executed results. GitHub Actions remains blocked before usable runner step evidence, so no Python 3.11/3.12 pass is claimed.

No provider credentials, external API reads, exports, spend, data-sharing grant, currency conversion, settlement or production database migration was used.


## Stage 17D16 — bounded aggregate-journal integrity audit (2026-11-30)

**Status:** read-only journal audit, public package export and six synthetic regression functions committed on draft PR #101; not merged or test-executed. Added `ProviderUsageObservationJournal.audit_integrity()` and immutable `ProviderUsageObservationIntegrityAudit`.

The audit evaluates a bounded, deterministic SQLite snapshot using the same per-row verifier as ordinary reads: canonical payload reconstruction, indexed-column agreement, content SHA-256, actor validation, canonical UTC recording time and record SHA-256. It reports scanned/valid/invalid counts, a bounded set of invalid observation references, and separate truncation flags for the scan and invalid-reference list. A scan that hits its configured limit cannot report the entire journal as verified. The per-call scan bound is 1–100,000 rows; invalid-reference output is separately bounded to 1–1,000 identifiers.

The result explicitly keeps `source_authenticated=false` and `settlement_eligible=false`. Hash consistency is not cryptographic source authentication, a signature, proof that the provider returned the record, a provider invoice match, or request-level billing evidence. The audit does not repair records, update/delete rows, write provider evidence, reconcile reservations or settle spend.

Six focused test functions cover empty/valid journals, modified record metadata, scan truncation, invalid-reference output truncation, audit-result invariants, and invalid arguments. The focused test module now contains 71 test function definitions; tests remain authored and unexecuted, not passes. No Actions runner-backed validation is claimed.

No provider credentials, external API reads, exports, spending, data-sharing grants, currency conversion, settlement or production database migration was used.



## Stage 17D17 — query and filter provenance fingerprints (2026-11-30)

**Status:** source-query/filter fingerprints, comparison/collection safeguards, owner-ingestion schema support and regression definitions are committed on draft PR #101; not merged or test-executed.

The OpenAI aggregate reader now persists two distinct non-secret SHA-256 values:

- `source_query_sha256` hashes the exact GET query definition: caller query reference, endpoint, and canonical request parameters including the UTC time range, bucket width, page limit and exact filter parameters. Pagination cursor values and all credentials/headers are excluded.
- `source_filter_sha256` hashes the semantic selection identity: method/endpoint, scope/scope reference, bucket width, grouping and non-time filter parameters. It intentionally excludes time boundaries, page size and query reference so separately retrieved adjacent windows with identical filters can be recognized as one selection cell.

The observation model validates both as lowercase 64-character digests and includes them in its canonical content checksum and generated observation identity. The journal retains compatibility with earlier payloads that do not contain one or both optional hashes. The owner ingestion request accepts both fields but explicitly describes manually supplied values as caller-provided consistency fingerprints, not provider signatures.

Comparability now rejects differing filter fingerprints and returns a dedicated unknown-provenance reason when a fingerprint is absent. Pairwise overlap classification fails closed when filter provenance is unknown, and collection/partition analysis requires a known, identical selection fingerprint. This prevents snapshots with different ungrouped filters from being treated as the same semantic reporting cell. The exact query hash is not required to match across adjacent time windows; the stable filter hash is the grouping key.

These hashes do **not** authenticate the provider, verify TLS identity or organization binding, prove that a request was actually sent, establish source independence, or provide request-level billing evidence. They cannot drive reservation settlement, release, cost aggregation or currency conversion.

Regression definitions now cover exact-query changes, selection-hash stability across date/query-reference/page-size changes, parser attachment, comparison mismatch/unknown cases, overlap/collection fail-closed behavior, journal round-trips, legacy payload compatibility and API digest validation. The relevant focused suites have authored tests but have not been run on an Actions runner. No provider API call, secret, export or paid usage was used.


## Stage 17D18 — explicit aggregate provenance trust classes (2026-11-30)

**Status:** provenance classification, fail-closed comparison/collection rules, machine-readable trust flags, owner API restrictions and regression definitions are committed on draft PR #101; not merged or test-executed.

Added `ProviderObservationProvenance` as a classification separate from the claimed source type (`official_api` or `official_console_export`):

- `legacy_unknown`: older journal records whose original ingestion path was not persisted.
- `owner_submitted_unverified`: aggregate data submitted through the authenticated owner ingestion endpoint. The endpoint does not accept a provenance field; the server assigns this classification.
- `caller_supplied_page_snapshot_unverified`: data passed directly to the pure page parser, which performs no network I/O.
- `application_connector_captured_unverified`: parsed data that passed through the enabled OpenAI reader's injected transport path. The production owner route injects the fixed-host HTTPS transport. The label records the ingestion path; it is not a provider signature or independent verification.

The aggregate observation contract now hard-codes `source_authenticated=false`, `independently_verified=false`, `request_level_evidence=false` and `settlement_eligible=false`. Journal views and owner API responses expose the same explicit flags. No `independently_verified` provenance class exists because no current feature authenticates a provider record or verifies the provider organization's ownership of the data.

Old journal payloads remain readable; missing provenance is assigned `legacy_unknown`, never upgraded to owner-submitted or connector-captured. Comparability rejects unknown or mismatched provenance. Pairwise overlap refuses to classify legacy-unknown provenance as a duplicate candidate, conflict or source-precedence case. Collection/partition analysis requires an explicit non-legacy provenance classification and keeps acquisition modes in separate semantic cells. The owner ingestion API rejects any caller attempt to supply the internal provenance field.

These are application-side trust labels, not cryptographic guarantees. A connector-captured observation is not independently provider-authenticated, does not prove organization/account binding, and is not request-level billing evidence. No aggregate observation can settle/release a reservation, reconcile one request, authorize metric roll-up or prove source independence. A future independent-verification capability requires a separate documented provider evidence mechanism, verification procedure, durable proof record and owner-approved policy; it must not be represented by a caller-supplied boolean or hash.

Regression definitions cover all provenance modes, legacy decoding, comparisons/overlap/collection fail-closed behavior, parser-vs-reader assignment, API spoof rejection and machine-readable false trust flags. Focused inventories: 82 functions in `test_provider_observations.py`, 36 in `test_openai_aggregate_reader.py`, and 32 in `test_provider_spend_admin_api.py`. These are authored test definitions, not execution results. No live provider request, credential, spend, invoice, independent-verification claim or reservation mutation was used.


## Stage 17D19 — read-only independent-verification blocker assessment (2026-11-30)

**Status:** implemented on draft PR #101; no independent provider verification is claimed.

A bounded review of the official OpenAI Admin usage/cost references, Groq Enterprise Prometheus metrics documentation, and DeepSeek current-balance endpoint found no signed evidence envelope or provider signature contract documented for the currently integrated aggregate/balance surfaces. OpenAI's Admin APIs require an Admin key and return aggregate pages; Groq's documented Enterprise metrics endpoint uses an API key and produces rate5m time series; DeepSeek's balance endpoint reports current availability and current granted/topped-up balance components. These sources are operationally useful but do not furnish a locally verifiable provider signature over billing data or prove the intended organization/account binding. See docs/STAGE_17_PROVIDER_USAGE_RETRIEVAL_CAPABILITY_AUDIT_2026-11-29.md §17D19 for exact official references and limits.

Added immutable ProviderObservationVerificationAssessment, the ProviderObservationVerificationBlocker reason taxonomy, and assess_provider_observation_verification. Current aggregate observations receive a blocked assessment with explicit missing-proof reasons. Legacy rows additionally report unknown ingestion provenance. The assessment has no verified state and hard-codes all source-authentication, independent-verification, request-evidence, settlement and automatic-roll-up permissions to false. Journal read views expose the assessment as a derived nested object; invalid journal rows do not receive a passing assessment. There is no schema migration, provider request, trust-anchor configuration or evidence mutation.

Five synthetic regression definitions were added; tests/test_provider_observations.py now contains 87 test functions. These remain unexecuted and are not test-pass evidence.

## Stage 17D20 — OpenAI monthly Cost-data CSV export intake manifest (2026-11-30)

**Status:** pure offline intake/manifest contract committed on draft PR #101; no provider export or invoice was imported.

OpenAI Help Center now documents an official Usage Dashboard Cost-data CSV workflow intended to reconcile a detailed monthly cost breakdown to the Enterprise API invoice. Its recommended settings are Cost data, Group by Line item, Projects All or one selected project, CSV, invoice service-period dates in UTC, and a daily interval. It warns that the export must match the invoiced organization and service dates; a consolidated invoice may require one export per organization and organization-level costs. Official sources and qualifications are recorded in the Stage 17D20 capability audit.

Added OpenAIConsoleCostExportDeclaration, OpenAIConsoleCostExportIntake, OpenAIConsoleExportIntakeBlocker, and assess_openai_console_cost_export in src/ai_company/llm/openai_console_exports.py, exported through ai_company.llm. The intake validates bounded CSV structure and documented report settings; it records raw CSV, header and metadata manifest hashes without retaining row values. It does not assume an unpublished CSV column schema, parse or sum cost values, reconcile invoices, or authenticate the provider/organization. Every record remains owner_submitted_unverified with verification_status=blocked; all authentication, independent-verification, invoice-reconciliation, settlement and automatic-roll-up flags are false. Header-only files are empty, not zero spend.

Nineteen synthetic regression functions were added in tests/test_openai_console_exports.py. These are source definitions, not test-pass evidence. No live keys, API requests, export downloads, credentials, payment data, spend or account changes were used.

## Stage 17D21 — versioned operator-mapped OpenAI Cost CSV parser (2026-11-30)

**Status:** versioned schema-profile and exact-decimal parser implemented on draft PR #101; no genuine dashboard sample or invoice is present.

The current OpenAI Help Center says daily exports are delivered in 31-day increments and confirms the invoice workflow's Cost data / Line item / CSV / UTC service-period requirements. The OpenAI Costs API has a documented JSON response schema with amount value/currency, line item, quantity and unit, but that JSON contract is not the dashboard CSV header schema. The CSV mapping is therefore not guessed.

Added `OpenAIConsoleCostCSVSchemaProfile`, `OpenAIConsoleCostCSVLineItem`, `OpenAIConsoleCostCSVStructuredReport`, and `parse_openai_console_cost_export_rows` in `src/ai_company/llm/openai_console_cost_schema.py`, exported through `ai_company.llm`. A profile binds a specific sample-file SHA-256, operator confirmation record, exact ordered header tuple and explicit service-date/line-item/amount/currency mappings. Operator confirmation defaults false. The parser rejects any header drift, enforces ISO service dates inside the declared invoice service period, preserves exact Decimal values and per-row currencies, and does not drop negative adjustments or duplicate records. It performs no totals, deduplication, currency conversion, invoice reconciliation, provider authentication or settlement. All evidence remains blocked and every financial-trust/roll-up flag remains false.

Added 27 synthetic test functions in `tests/test_openai_console_cost_schema.py`; these are source inventories, not test-pass evidence. A real non-sensitive sample export is required before a deployment-specific profile can be created.
