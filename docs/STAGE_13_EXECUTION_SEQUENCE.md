# Stage 13 — Product completion before AI ecosystem development

**Prepared:** 30 November 2026  
**Status:** Current sequencing plan. Product work is active; new ecosystem/platform development is paused by the owner's latest instruction.

## 1. Controlling direction

The owner's original expanded vision remains preserved in `docs/OWNER_VISION_VERBATIM_2026-11-30.md`. The subsequent correction is preserved verbatim in `docs/OWNER_CORRECTION_PRODUCTS_FIRST_2026-11-30.md`.

The correction changes the order of work, not the long-term destination:

1. Pause development of the AI business ecosystem and its broad autonomous operating capabilities.
2. Complete the products already in progress.
3. Produce a product handover package and verify each product's release state.
4. Resume AI ecosystem construction.
5. Transfer the products and their operational responsibilities into the ecosystem through explicit, tested interfaces and permission boundaries.

During the pause, only the product-specific engineering, testing, packaging, documentation and delivery work necessary to finish existing products should proceed. Do not build new broad multi-agent infrastructure or new business-operation automation.

## 2. Current GitHub inventory (reviewed 30 November 2026)

The repository is private: `ldc902/ai-business-ecosystem`.

| PR | Workstream | Current state | Product-first disposition |
|---|---|---|---|
| #108 | CSV Schema Guard customer starter kit | Open draft; offline local ZIP/install checks described, but required CI/distribution workflow and Windows validation are not yet fully verified on the current head | **Top release priority:** finish package workflow and verify actual CI/artifacts; retain Windows Task Scheduler as excluded unless separately validated |
| #107 | CSV Schema Guard first-sale offer and launch materials | Open draft; references #108 as a release dependency; listing and proposals remain drafts | Complete after #108 artifact is verified; preserve owner-only publication/outreach gates |
| #105 | CSV Schema Guard Windows Task Scheduler CLI-path fix | Open draft; Windows-only runtime regression still needs actual Windows execution | Resolve only if the current supported product scope requires Windows Task Scheduler; do not hold the cross-platform manual installer release hostage if Task Scheduler is expressly excluded |
| #100 | CSV Quality memory/output-integrity hardening | Open draft; static read-back done; PR description says no tests have run on the current head | Complete as an existing product maintenance item; run full tests and parity checks before merge |
| #98 | AI Creative Pack Workbench and short-form motion-graphics tooling | Open, non-draft, unmerged; 33 changed files; current generator is deterministic/template-based; current combined-status lookup returned no status entries | Complete product-specific implementation and tests; verify local MP4/cover output, visual QA, text layout and rights; never describe it as AI-generated footage or an LLM product unless that capability is actually implemented and verified |
| #101 | Mixed multi-agent development foundation and local short-video helper | Open draft; includes broad provider/spend/agent infrastructure plus product materials | **Paused:** do not merge the mixed-scope PR or continue ecosystem development; extract only essential product-specific assets through a separate narrow change if needed |
| #99 | Earlier owner-vision / product-priority documentation | Open draft; older overlapping documentation branch | Do not merge wholesale; use the newer canonical owner wording and this product-first sequencing record |

PR #110 is this documentation/owner-instruction PR. It is not a product deliverable and does not authorize a merge of any product branch.

This inventory is a snapshot of GitHub PR metadata and descriptions, not a claim that any PR has passed tests or shipped.

## 3. Ordered product completion stages

### Stage 13A — CSV Schema Guard customer-ready release

**Relevant PRs:** #108, #107, with #105 only if its Windows Task Scheduler behavior is part of the promised scope.

Work:
1. Re-check the branch heads and workflow definitions; do not rely on old status claims.
2. Execute the customer-kit build workflow on a real allocated runner. Verify ZIP integrity, source-manifest consistency, wheel digest, offline wheel installation and bundled smoke test.
3. Execute Windows installer/runtime validation on Windows. Keep Task Scheduler explicitly outside v1 until #105 has passed its Windows-only checks.
4. Ensure the actual artifact includes the files promised by the customer README, with install steps consistent across Windows, macOS and Linux.
5. Update #107 copy only to the exact verified package and supported platform behavior. Keep price figures labelled as unvalidated hypotheses.
6. Record release artifact URL, digest, source commit, CI run, supported Python/OS matrix, known limitations and reproducible install steps.

Exit gate: actual workflow/CI passes on supported environments; an exact customer artifact exists and can be installed offline; Windows scope is accurately bounded; launch documents match the artifact.

### Stage 13B — CSV Quality product hardening

**Relevant PR:** #100.

Work:
1. Review bounded-memory and transactional-output changes.
2. Run the complete CSV Quality test suite and compare packaged/source copies byte-for-byte.
3. Exercise malformed/overflow rows, high-cardinality profiles, duplicate keys, formula-like values and partial output-publication failures.
4. Verify no existing destination is overwritten and temporary outputs are cleaned on failures.
5. Update product version/release notes only after tests pass.

Exit gate: real test execution on the current head, repeatable package behavior and documented resource limits.

### Stage 13C — AI Creative Pack Workbench / short-form ad deliverable

**Relevant PR:** #98.

Work:
1. Continue only the existing creative-product scope; do not start ecosystem-level agent infrastructure.
2. Inspect current code and tests for the deterministic brief-to-creative-pack flow and the local still-image motion-graphics renderer.
3. Run the relevant Python tests, package/build checks and supported OS checks on the exact current head.
4. Generate a fictional, rights-cleared sample using only a permitted generation/render path. If no authorized generation credits are available, complete and verify the local deterministic pack and clearly state that a genuine AI-generated video sample is blocked.
5. Review output MP4/cover for correct dimensions, duration, encoding, text-safe margins, captions, product fidelity, spelling, visual defects and audio behavior.
6. Keep claims accurate: a template pack, storyboard, prompt pack, still-image motion graphic, and provider-generated AI video are different deliverables.
7. Do not integrate a live LLM/media provider merely to make the product sound more intelligent. Any such integration must be necessary for the existing product, separately consented, cost-bounded and tested.

Exit gate: exact release build is repeatable; tests pass; sample assets and output rights are documented; human visual review is complete; marketing text matches actual capabilities and scope.

### Stage 13D — Cross-product packaging, release records and handover

Work:
- Build a product inventory with version, source PR/commit, artifacts, checksums, supported platforms, dependencies, install/upgrade/rollback instructions, data/privacy boundaries, license/rights notes, costs and open defects.
- Make each README, listing and fulfillment playbook consistent with tested behavior.
- Distinguish release candidate, verified release, published listing and customer delivery.
- Produce one operator handover guide per product: inputs, outputs, failure modes, support steps, data deletion/retention, backup/restore and escalation.
- Keep commercial copy and proposals as drafts until the owner performs or explicitly approves the external action.

Exit gate: every active product is either a verified release or explicitly deferred with a documented reason and owner-visible decision. All known limitations and owner-only launch steps are documented.

## 4. Ecosystem development hold

Until Stage 13D is complete:
- No new provider-federation or multi-agent foundation expansion.
- No new autonomous business-operation workflows, account/publishing/payment automation or production deployment.
- No expansion of general-purpose orchestration, agent factories, provider spend dashboards or background autonomy unless an existing released product cannot otherwise be completed and the change is narrowly product-specific.
- Preserve draft PR #101 as historical/reviewable work. Keep it unmerged and do not add new ecosystem scope.
- Continue only read-only assessment of the future architecture when required for the handover design; do not implement it during the hold.

## 5. Ecosystem resumption and product transfer

After product exit criteria pass, resume the ecosystem in a separate phase.

The resumed ecosystem should take responsibility for operating the products, not require the current assistant to act as a manual business operator. The transfer sequence is:

1. **Product adapters:** define a stable product/service contract for each released product, with typed inputs/outputs, versioning and health checks.
2. **Permission model:** grant least-privilege access by product and action; default-deny all external writes. The ecosystem cannot authorize its own spending, publication, legal commitments or financial actions.
3. **Shared operations:** introduce a product registry, job ledger, customer-safe telemetry, incident records, support queues and release inventory.
4. **Commercial operation:** connect approved billing, marketplace, customer-support and payout adapters only after legal/account-owner authorization and provider terms review.
5. **Autonomous internal operations:** allow research, triage, draft creation, product-health monitoring and bounded internal maintenance with audit and rollback.
6. **Controlled external actions:** require scoped human approval for account/KYC, publishing, outreach, contracts, paid usage, customer data transfer, refunds and money movement.
7. **Handover proof:** demonstrate the ecosystem can identify product state, run approved health checks, prepare releases, route support, respect spend limits and recover from failure. Require an explicit owner-visible handover record.

Do not represent this future system as conscious, human, continuously running or unrestricted. Its capability must be established by tests, deployment evidence, monitoring and verified outcomes.

## 6. Continuing operating constraints

- No routine prompt should be required for safe product coding, local testing, documentation, packaging and evidence recording.
- Never invent test passes, CI status, deployed services, buyers, sales, cleared revenue or bank credits.
- Do not create/verify owner accounts, complete KYC, accept terms, publish listings, contact buyers, submit proposals, incur costs, buy credits/subscriptions, sign contracts, transfer funds or change payout destinations without explicit action-specific approval.
- The 10 million VND amount is a possible funding ceiling, not spending authorization.
- Never store passwords, OTPs, full bank/card credentials, identity documents or customer-sensitive exports in GitHub, prompts, logs or unapproved model-provider context.
- Preserve all branch histories. Do not force-push, delete branches, bulk-merge PRs or merge mixed-scope work without review.
- At each stage, report exact PRs/commits, tests actually executed, artifact hashes, unresolved blockers, costs and the exact owner-only step (if any).

## 7. Immediate next actions

1. Work on PR #108's current-head release workflow and runner verification; this is the clearest near-term customer-deliverable dependency.
2. In parallel only where safely separable, review and execute local tests for PR #100 and #98 without spending GitHub Actions compute or paid media credits.
3. Keep PR #107's listing/proposal as drafts until the corresponding CSV Schema Guard package and launch scope are verified.
4. Keep PR #101 on hold. Do not develop the AI ecosystem until the existing product queue is complete and its handover package is accepted.


## 8. Verified CI capacity blocker (30 November 2026)

The latest reviewed product PR runs are blocked before test execution because GitHub Actions cannot allocate hosted runners. This is an account/billing-capacity issue, not evidence of failing test assertions or broken workflow YAML.

- Product PR #108 latest reviewed head: `46f1ec2b5902ca0f5180ae6bdbacd64b3447b34b`.
  - CI run: https://github.com/ldc902/ai-business-ecosystem/actions/runs/46287040644
  - Distribution run: https://github.com/ldc902/ai-business-ecosystem/actions/runs/46287040684
  - Jobs show `runner_id=0`, empty runner names and no execution steps. The Windows validation job was skipped because its Ubuntu build dependency did not complete.
- Product PR #100 latest reviewed head: `2b656a1b68859549bf95b6cb43c3d661596b3b39`; its CI and distribution runs similarly have no allocated runner/steps.
- Product PR #98 latest reviewed head: `269f7fae9b3197308d84e186412044a5317d473b`; the six-job cross-platform CI run shows zero executed steps.
- Product PR #105 latest reviewed head: `91c7a5da92d9703c60f22dd8095190f2b92db024`; its CI run likewise failed before test steps.

Repository issue #102 records the confirmed root cause: the November 1–30 included GitHub Actions compute allowance was exhausted, the account Actions budget was `$0.00` with stop-at-limit enabled, and the payment method was missing. GitHub's run annotation says hosted jobs were not started because recent account payments failed or the spending limit needed to be increased; the issue explicitly notes that this wording does not prove a card payment was declined. The account billing inspection in that issue states the included compute allowance resets on **1 December 2026**.

**No-spend path:** keep the $0 hard stop and missing-payment setting unchanged. After the next included allowance becomes available on 1 December, run only the most important validation workflow first, then inspect its actual runner allocation, steps, logs and artifacts before spending the remaining included quota. Do not add a payment method, increase the budget, or authorize paid overage without explicit owner approval.

Until a real runner has executed the relevant tests and artifact checks, keep affected PRs unmerged and do not describe them as CI-passing.


## 9. Product work log — CSV Schema Guard memory review (30 November 2026)

A static review of the current #108 candidate found that schema inference held every cell value in `values_by_column` even though only per-category counts were needed. This created avoidable memory amplification for larger/wider CSV inputs under the existing 25 MiB / 250,000-row / 500-column limits.

A product-scoped fix was committed to the existing #108 branch:

- `src/ai_company/csv_schema_guard.py` and `products/csv-schema-guard/csv_schema_guard.py` now aggregate per-column type-category counters while reading records. The two files were read back from GitHub and confirmed byte-identical.
- Added a regression test for leading-zero text, boolean, mixed-type inference, null ratios and a short malformed record.
- Updated product and customer privacy/limits documentation to describe aggregate-only type inference.
- Current #108 head at this review: `673c4aee4ee838a4c85463d092ca69b0715adb64`.

**Verification status:** this is a source change and regression-test addition, not a test pass. New GitHub Actions runs [46297270863](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46297270863) and [46297270843](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46297270843) again failed before runner allocation: required jobs had `runner_id=0` and zero steps; the Windows validation job was skipped because its build dependency could not run. Issue #102 remains the account-level included-compute / $0 hard-stop blocker. Do not mark #108 verified or merge it until the exact current head passes runner-backed CI, packaged install/smoke checks and the supported Windows installer validation.


## 10. Product work log — CSV Quality review (30 November 2026)

A static source review of PR #100 confirmed the application and standalone package copies remain byte-identical. The reviewed implementation adds aggregate ceilings for distinct profile values and duplicate-key entries, uses fixed-size binary row fingerprints, skips fingerprint retention when duplicate removal is disabled, counts formula-like cells in overflow fields, and stages requested outputs before exclusive publication with rollback on a later publication failure.

The review found one test-fixture defect in the new `test_clean_csv_does_not_retain_row_fingerprints_when_deduplication_is_disabled`: its CSV input and expected output strings used double-escaped newline literals. The fixture was corrected on the PR branch. Current PR #100 head: `4e697c845746793d1ec51bb4c9939906875e4879`.

**Verification status:** this was static review and a test-source correction only. CI run [46297391154](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46297391154) and distribution run [46297391155](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46297391155) again failed before runner allocation: Python 3.11/3.12 and package jobs show `runner_id=0` and zero executed steps. No test or artifact pass is claimed. Keep #100 draft and unmerged pending runner-backed tests, package parity, and release checks.


## 11. Product work log — Creative Pack commercial-claim alignment (30 November 2026)

A static consistency review of PR #98 found one proposal sentence that said “AI assists creative planning,” while the current Workbench README and implementation describe deterministic template-based planning with no LLM or media-provider calls. The listing had already disclosed this limitation; the proposal and related checklist language were inconsistent.

Aligned the existing product documents:

- `products/ai-shortform-ad-studio/UPWORK_PROPOSAL_DRAFT.md` now states that current planning is deterministic/template-based and no LLM or media-generation provider is called.
- `products/ai-shortform-ad-studio/FULFILLMENT_PLAYBOOK.md` now distinguishes template planning, operator edits and any separately authorized future generative-media element.
- `docs/FIRST_WEEK_REVENUE_MVP.md` uses the same distinction in its handoff requirements.
- Read-back confirmed the stale “AI assists creative planning” / “AI-assisted elements” claims are no longer present in these files; the Workbench README continues to state no LLM inference and no provider integration.

Current PR #98 head at review: `29220d43bc0bc60550a3e84da63fc2152360ca9a`. The commit-status endpoint returned an empty status list and no PR-triggered workflow run was returned for this new head. Therefore no current-head test, renderer, media, or CI pass is claimed. The earlier workflow attempt on the prior head still failed before runner allocation; use issue #102 as the billing-capacity record.

PR #98 remains unmerged. Release gates still include actual tests on the current head, cross-platform renderer verification, genuine MP4/cover artifact inspection, and human visual QC. The current procedural/vector or still-image motion-graphics output must never be described as AI-generated footage.


## 12. Product work log — CSV Schema Guard source-bundle secret exclusions (30 November 2026)

A second packaging review of #108 found that the recursive source ZIP builder excluded build/cache folders but did not explicitly exclude local environment files or common credential/private-key files. Hardened the existing source-bundle builder:

- Excludes `.env` and nested `.env.*` paths, `.git`, common credential JSON names, SSH private-key filenames, and common private-key/container suffixes (`.pem`, `.key`, `.p12`, `.pfx`).
- Added synthetic source-tree fixtures and archive assertions for environment files, credential JSON and private-key files.
- Updated the product README to disclose the exclusions.
- Read-back confirms the application and standalone CSV Schema Guard source modules remain byte-identical.

Current #108 head: `cc1555e0bf9a4602f2000c0574e5421b64e1b40d`.

**Verification status:** source/read-back checks only; no archive test or CI pass is claimed. New CI run [46297660501](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46297660501) and distribution run [46297660563](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46297660563) again failed before runner allocation due the same account-level issue #102. No tests or build steps ran. Keep #108 draft and unmerged until Python 3.11/3.12 CI, packaged offline install/smoke tests and Windows installer validation run on actual hosts.


## 13. Product work log — CSV Schema Guard source archive hardening (30 November 2026)

A follow-up review of PR #108 found the recursive source ZIP builder filtered `.env` path components case-sensitively, unlike its case-insensitive credential-name and private-key-suffix filters. Updated the filter to normalize path components, and added test coverage for root uppercase `.ENV`, nested uppercase `.ENV.production`, and symlinked files. The product README now discloses case-insensitive environment-file exclusions and skipped symbolic links.

Current PR #108 head: `4ef0b896290351b2560866d9b51a65dd1b58df96`.

**Targeted local validation:** a standalone local archive check using the current-head source-builder logic read back from GitHub passed checks for deterministic ZIP output, ZIP integrity, nested source inclusion, SHA-256 manifest contents, lower/uppercase root and nested `.env` exclusions, credential/private-key exclusions, symlink exclusion, and rejection of an output archive inside the product source tree.

**Verification limitation:** this was an isolated archive-builder check, not the repository pytest suite, package build/install, Python 3.11/3.12 validation, or Windows installer execution. Current-head CI run [46298568051](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46298568051) and distribution run [46298568012](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46298568012) completed with zero executed steps; the Windows job was skipped because the distribution dependency did not run. Issue #102 remains the account-level runner-allocation blocker. Keep #108 draft and unmerged until the remaining release gates run on supported hosts.

No billing setting, payment method, spend limit, public listing, buyer communication, purchase, or deployment was changed.


## 14. Product work log — Creative Pack renderer test-contract corrections (30 November 2026)

A source/test review of PR #98 found that two fixtures intended to verify newline rejection actually supplied a literal backslash-plus-`n`, not a newline character. Corrected both fixture values so the renderer validator is tested against real newline characters.

Added regression tests for the renderer's own pack-loader contract: 600-character fields and 12 product facts are accepted at the boundary; 601-character fields and 13 facts are rejected. Added the reciprocal decoded-format test for PNG bytes stored under a `.jpg` suffix, complementing the JPEG-bytes-under-`.png` test.

Current PR #98 head: `42d5166a06245c5401414f74b6fd592df7ac6c9a`.

**Verification status:** GitHub read-back confirms the corrected fixture literals and test cases are present. This update did not execute the pytest suite, FFmpeg, renderer, Windows/macOS/Linux artifact matrix, MP4 integrity check, or human visual QC. Current CI run [46298793847](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46298793847) failed before execution: all six Python/platform jobs returned zero steps. The CSV distribution workflow [46298793869](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46298793869) also returned zero build steps. These are runner-allocation failures tracked by issue #102, not code-test failures or passes.

PR #98 remains unmerged. Do not represent this deterministic/template-based Workbench as LLM-assisted or AI-generated footage. A low-memory multi-image batch measurement and real MP4/cover visual inspection remain release gates.



## 15. Product work log — CSV Quality runtime-limit and publication documentation (30 November 2026)

Updated the standalone CSV Quality Starter README on PR #100 to align the product-facing contract with its proposed runtime hardening. The documentation now states the aggregate 500,000 distinct (column, value) profile-entry ceiling and 100,000 unique duplicate-key-entry ceiling across validation groups. It also explains that multi-output publication stages all artifacts, then uses exclusive hard links on the destination filesystem; the filesystem must support hard links, and a failed publication returns exit code 2 with best-effort removal of files created by that invocation.

Current PR #100 head: `42f7cc553af6beb6de1745f4277d0c6ce015e10a`.

**Verification status:** GitHub read-back confirms the README contains these limits and the filesystem requirement. This update is documentation-only. The current PR #100 test suite and distribution workflow have not executed on this head; no test pass, package build, or release artifact is claimed. Keep #100 draft and unmerged pending runner-backed validation and platform checks.



## 16. Product work log — Windows scheduled-runner package boundary (30 November 2026)

Static review confirmed that PR #105 adds optional `-CliPath` support to the repository-level PowerShell scheduled-runner script, but PR #108's downloadable customer starter kit does not package that PowerShell wrapper. The current #107 commercial offer correctly limits Windows to manual CLI use. Therefore, merging #105 by itself would not enable Task Scheduler automation for customers receiving the #108 ZIP.

Clarified PR #105's title and description: it is an optional repository-level enhancement, not an already released customer capability. Any future Windows scheduled-runner offer requires a separate package change that includes the PowerShell wrapper, customer instructions, and executed Windows install/scheduled-runner smoke tests.

Current PR #105 head remains `91c7a5da92d9703c60f22dd8095190f2b92db024`; it remains draft. The script and test were statically reviewed, but no Windows/PowerShell runtime test was run. Issue #102 continues to block GitHub-hosted runner allocation. No test pass is claimed.



## 17. Product work log — case-insensitive credential archive regression cases (30 November 2026)

Expanded the PR #108 recursive source-bundle test fixtures to include uppercase `CREDENTIALS.JSON` and `private-key.PEM` files, with archive assertions that neither file is included. These complement the existing lowercase credential/private-key examples and uppercase root/nested `.ENV` regression cases. The implementation already lowercases filenames and suffixes before applying the exclusion filters.

Current PR #108 head: `160845d51a1076e014592ad9181e421b40925616`. GitHub read-back confirms the new test fixtures and assertions are present.

**Verification status:** source/test read-back only; no pytest suite, distribution build, customer-kit install/smoke test, or Windows test has executed on this head. Keep #108 draft and unmerged pending actual runner-backed and supported-host validation.



## 18. Product work log — source archive OS metadata exclusion defect (30 November 2026)

Focused local execution of the PR #108 source-bundle builder exposed a defect that static read-back had not caught: `.DS_Store` and `Thumbs.db` were stored in mixed case in `EXCLUDED_FILENAMES`, while the builder compared `path.name.lower()` to that set. The metadata files could therefore be included in the ZIP. Corrected the entries to lowercase and added regression fixtures/assertions for `.DS_STORE` and `THUMBS.DB`. Updated the product README to disclose case-insensitive OS metadata exclusions.

Current PR #108 head: `aa0dff45990074e78b2a9b60f38ac8c7c6eb7621`.

**Focused local validation passed** against the current source-builder implementation and archive writer fetched from the PR branch. The check exercised deterministic ZIP bytes, ZIP CRC, recursive inclusion, SHA-256 manifest integrity, lowercase/uppercase root and nested environment files, lowercase/uppercase credential names and private-key suffixes, lowercase/uppercase OS metadata names, symlink exclusion, stable archive metadata, and output-inside-source rejection.

**Not claimed:** full repository pytest, customer ZIP packaging/offline installation, Windows installer, Windows Task Scheduler, or hosted CI. PR #108 remains draft/unmerged pending full package and platform validation.



## 19. Product work log — focused Linux customer-kit install and smoke run (30 November 2026)

PR #108's executable customer-kit components were fetched from the current product branch and key files were verified against their Git blob hashes: the CSV Schema Guard module, customer-kit packager, archive writer, wheel verifier, smoke test, POSIX installer, POSIX scheduled runner, CSV samples, baseline manifest, and golden drift report.

**Focused local Linux checks passed:** a pure-Python wheel was manually assembled from the exact current product module and standard wheel metadata (the environment does not have the Python build package needed to run the workflow's official `python -m build` step). The current customer-kit packager assembled a ZIP; ZIP integrity and wheel SHA-256 verification passed; the wheel installed offline into a fresh virtual environment; the packaged smoke test returned no-drift 0, drift 1, invalid input 2, and existing output 2 without overwrite. The POSIX runner returned 0/1/2/2 for clean, drift, invalid input and bad arguments, produced two unique report paths, and the wheel verifier rejected a tampered wheel with exit 2. Repeated ZIP assembly from identical inputs was byte-identical. POSIX shell syntax and Python support-script compilation checks also passed.

**Limitations:** this is focused local Linux evidence, not the official setuptools wheel build, full repository pytest suite, Windows PowerShell install/smoke test, Windows Task Scheduler test, or a release certification. The local wheel was assembled manually, and no Windows host was used. Current PR #108 head: `aa0dff45990074e78b2a9b60f38ac8c7c6eb7621`. Hosted CI run [46299914379](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46299914379) has zero steps in both Python jobs; distribution run [46299914432](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46299914432) has zero build steps and the Windows validation job was skipped. Keep #108 draft and unmerged until the official build and supported-host gates pass.

No billing, payment method, spend limit, public listing, buyer communication, purchase, or deployment action was taken.

## 20. Product work log — Creative Pack renderer syntax and procedural visual-QC corrections (30 November 2026)

Review of PR #98's current `creative_motion_mockup.py` found an unmatched nested `try:` around temporary cover creation. The block had no corresponding `except` or `finally`, making the Python module unparseable. Removed the inner `try` and dedented the cover-generation/publication statements under the already-existing outer `try/except/finally`, retaining the renderer's error and temporary-file cleanup behavior.

Visual review of a procedural sample also found that the disclaimer badge lost contrast on light palettes and steam arcs crossed the product-fact caption. Updated the badge to use the dark translucent fill on every scene and moved the steam arcs lower. Added a pixel-level regression test, `test_procedural_disclaimer_badge_has_contrast_on_light_scenes`.

Current PR #98 head: `5193f05afddafcc5f06a734e296b096c645f8b89`. GitHub read-back confirms the syntax correction, dark badge fill, lower steam coordinate, and added test are present.

**Focused local verification:** the exact current `creative_pack.py` Git blob was executed to build the sample 10-file concept pack. A locally reconstructed renderer using the fetched branch logic (the local file is not byte-identical to the Git blob because formatting differs) encoded a procedural sample MP4; FFprobe reported H.264, 540×960, 24 fps, 360 frames, 15.000 seconds, and no audio stream. The cover PNG is 540×960. A timeline contact sheet at 0.5s, 4s, 8s and 12s was visually reviewed; the two contrast/overlap issues were corrected, and the focused pixel-level badge check passed.

**Release limitation:** local renderer execution is not a byte-identical run of the current Git blob, and no full pytest/platform matrix has passed. Current CI run [46301201714](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46301201714) again had zero executed steps across its six Linux/macOS/Windows Python jobs due runner allocation. Keep #98 open/unmerged pending exact-source executable CI, real platform checks, artifact inspection, and human QC.

No generative-media provider, paid credit, external cost, listing, buyer contact, or deployment was used. Do not describe the procedural preview as AI-generated footage.

## 21. Product work log — Creative Pack builder focused local tests (30 November 2026)

The exact current PR #98 `src/ai_company/creative_pack.py` blob (`8f88505b5557033134fb3263e7207a3f0083b2c6`) was executed locally. A locally reconstructed copy of the branch's `tests/test_creative_pack.py` cases passed **23 tests** against the byte-identical builder module. Cases covered the ten-file pack inventory, no-media/no-provider/no-cost flags, overwrite protection, consent and asset-rights review, spreadsheet formula-safe CSV cells, credential/long-number rejection, invalid JSON, multiline/unsafe filename rejection, asset count limits, Markdown escaping, English-only locale, display/caption limits, and subtitle fact selection.

**Verification boundary:** the local test file was reconstructed rather than byte-identically materialized, so this is focused local evidence, not a full repository pytest run or a runner-backed pass. Renderer regression tests and the six-platform matrix remain unexecuted on GitHub. Current PR #98 head: `5193f05afddafcc5f06a734e296b096c645f8b89`; CI run [46301201714](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46301201714) again contains zero steps across all six OS/Python jobs. Keep #98 unmerged pending exact-source CI and platform validation.

No generative media provider, paid credit, external cost, public listing, buyer contact, or deployment was used.

## 22. Product work log — CSV Quality runtime-integrity static review (30 November 2026)

Performed a read-only review of PR #100's current head, `42f7cc553af6beb6de1745f4277d0c6ce015e10a`.

- GitHub read-back confirms `src/ai_company/csv_quality.py` and `products/csv-quality-starter/csv_quality.py` are byte-identical (blob SHA `847d5beafebcd62f2b6db40132fe19697b03a16d`). The current test module blob is `0a70cb79024fc881f5783dbafd88f894584325e6`, containing 37 test function definitions.
- Static review confirms the 500,000 distinct (column, value) profile-entry limit uses one aggregate counter across columns. Duplicate-key dictionaries across up to 10 groups share one aggregate 100,000-entry counter. The input is also bounded to 25 MiB and 250,000 data rows; row-fingerprint storage for duplicate-row reporting therefore has a separate fixed upper bound.
- The cleaning path computes row fingerprints only when duplicate removal is enabled. Audit formula counting evaluates every field in the logical CSV record, including malformed overflow fields beyond the header width.
- The CLI prepares requested output files in temporary sibling directories before publication. It then uses exclusive hard-link creation so existing destination paths are not overwritten. A later publication error triggers best-effort removal of files published earlier in the same invocation. This is not a simultaneous atomic transaction across multiple paths; each destination filesystem must support hard links.
- No additional source patch was justified by this static review.

**Execution limitation:** the exact-head CI run [46298975119](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46298975119) and distribution run [46298975141](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46298975141) both have `steps: null`; no pytest, official package build, install, or smoke-test command ran. No test pass or package artifact is claimed. The findings were recorded in PR #100's conversation (comment 7261455699).

Keep PR #100 draft and unmerged pending runner-backed Python 3.11/3.12 tests, official package build/install, and supported-platform validation. No billing, payment, budget, public listing, buyer contact, purchase, or deployment action was taken.

## 23. Product work log — CSV Schema Guard generated-directory archive exclusions (30 November 2026)

A cross-platform review of PR #108's recursive source-bundle builder found that file exclusions and `.env` components were normalized case-insensitively, but generated-directory names and the `.egg-info` suffix were compared case-sensitively. Uppercase variants such as `.GIT`, `.VENV`, `BUILD`, `DIST`, `__PYCACHE__`, and `artifact.EGG-INFO` could therefore appear in the archive.

Updated `products/csv-schema-guard/package_source_bundle.py` to lowercase each relative path component before checking the generated-directory set and `.egg-info` suffix. Added `test_source_bundle_excludes_case_variants_of_generated_directories`, which verifies uppercase directory variants are omitted while a normal source file remains in the ZIP. Updated the product README to disclose case-insensitive generated-directory exclusions.

Current PR #108 head: `574908cb1a0ecec83ba613f8fd18350bdfcdf009`. GitHub read-back verifies:
- Source-builder blob `551da28ee75a508701feb0e6ec52a93f2a638233`.
- Customer-package test blob `0d59e35e7e8a92c52d2af7f12181c40a63948aec`, now with 12 test function definitions.
- README blob `96f20224e914ab174cfd7a56f8faeb8fa530a5a8`.

**Verification limitation:** this is source/test/documentation read-back only. The new regression test and changed builder have not been executed in this turn. The latest previously known hosted workflow pair [46299914379](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46299914379) / [46299914432](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46299914432) had zero executed steps due runner allocation; do not treat them as test evidence for this new head. Keep PR #108 draft/unmerged pending exact-head CI, official build, local install/smoke, and Windows installer validation.

No billing, payment, budget, purchase, public listing, buyer contact, or deployment action was taken.

## 24. Product work log — focused exact-source CSV Schema Guard archive checks (30 November 2026)

Executed the PR #108 source-bundle builder in a focused local Linux harness after verifying the two production files against the exact Git blob hashes:
- `products/csv-schema-guard/package_source_bundle.py`: `551da28ee75a508701feb0e6ec52a93f2a638233` (byte-identical Git blob match).
- `products/csv-schema-guard/archive_utils.py`: `406d02202c31740913dad89096ea8b0b39e20140` (byte-identical Git blob match).

**Focused local pytest result: 3 passed in 3.11s.**
1. The PR's case-insensitive generated-directory exclusion regression was executed: uppercase variants of `.GIT`, `.VENV`, `BUILD`, `DIST`, `VENV`, `__PYCACHE__`, `.PYTEST_CACHE`, `.RUFF_CACHE`, `.MYPY_CACHE`, and `.EGG-INFO` are omitted while a normal source file remains included.
2. Two archive builds over identical input were byte-identical; ZIP CRC integrity passed; sorted relative paths were preserved; and the SHA-256 manifest contained the expected digest for a nested source file.
3. Symlinked source files remained excluded.

The local harness reused the exact builder and ZIP writer code, and recreated the focused regression test body from the branch's test logic. It also added isolated determinism/manifest/symlink checks. This is not the complete repository pytest suite, official wheel or customer-kit build/install, Python 3.11/3.12 CI, Windows installer/PowerShell validation, or release certification.

The exact-head hosted Actions runs [46302747578](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46302747578) and [46302747588](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46302747588) report `steps: null`; no hosted test or build command executed. The evidence and limits were recorded in PR #108's conversation (comment 7261659462).

Current PR #108 head remains `574908cb1a0ecec83ba613f8fd18350bdfcdf009`, draft/open/unmerged. Keep it unmerged pending full runner-backed CI, official packaging/install/smoke, and Windows validation. No billing, spending, purchase, deployment, public listing, or buyer outreach action was taken.

## 25. Product work log — customer smoke-test sample/baseline immutability (30 November 2026)

A customer acceptance review found that the packaged CSV Schema Guard smoke test validated the four CLI exit-code/non-overwrite scenarios and report presence, but did not verify that the bundled synthetic fixtures or baseline manifest remained unchanged.

Updated `products/csv-schema-guard/customer-kit/scripts/smoke_test.py` to compute SHA-256 digests for the baseline CSV, changed CSV and baseline schema JSON before the test journey, then compare the digests after all four scenarios. The script now fails with the names of any modified fixtures. Updated the customer README and acceptance checklist to make this check explicit.

Added a parameterized regression test for both a normal smoke run and a simulated CLI that modifies a synthetic sample. **Focused local result: 2 passed.** The exact smoke-test script was copied from GitHub and verified byte-for-byte against blob `16a1e8aaa5985d4e79c6f4716a40d356431ec331`. The local pytest harness recreated the two behavioral cases from the branch's new test logic; it did not execute the full repository test module or a built/installed customer kit.

Current PR #108 head: `2b784ed727b5f6eae7c1b1f5a0d411095a55c355`. Read-back verifies:
- Smoke-test script blob `16a1e8aaa5985d4e79c6f4716a40d356431ec331`.
- Customer package test blob `0c15682e2e07233a3233573c66a6aee387dd1c57`, with 13 test function definitions.
- Customer README blob `e5b530ac810d057c5d2d9e429415a821c446b217`.
- Acceptance checklist blob `3ab9912fab3da5d313455f696107c42db5d80cc0`.

**Execution limitation:** exact-head Actions runs [46304050719](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46304050719) and [46304050751](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46304050751) failed before any steps executed. No official wheel build, customer-kit ZIP, complete pytest suite, or Windows installer validation ran. The code/docs/test changes remain on draft PR #108 and must not be represented as release certification.

No billing, payment, spend, purchase, deployment, public listing, or buyer contact was used.

## 26. Product work log — Creative Pack preview-font missing-glyph guard (30 November 2026)

A local check showed that Pillow 12.3.0's default Aileron Regular font renders several accented characters (`é`, `ü`, `ã`, `Đ`, `ơ`, `ư`) using the same fallback mask as an unassigned private-use code point. Pillow's ImageFont documentation describes `load_default()` as Aileron Regular with a more limited character set: https://pillow.readthedocs.io/en/stable/reference/ImageFont.html

Because Creative Pack briefs were English-only but did not restrict Unicode display text, accented brand/product names or product facts could have silently appeared as missing-glyph boxes. Updated `src/ai_company/creative_motion_mockup.py` so the renderer validates the displayed brand/product names, CTA and product facts before rendering and rejects characters outside printable basic ASCII with a clear MotionMockupError. The builder can still create a structured pack, but the MP4 renderer now fails clearly rather than producing a corrupt visual. This is a temporary v1 font-coverage constraint, not Vietnamese localization.

Added a parameterized regression for accented brand, product, CTA and product-fact text. Updated the Workbench README, product listing draft and fulfilment playbook with the ASCII display-copy limitation.

**Focused local verification:** 14 pytest cases passed on local Pillow 12.3.0, testing printable ASCII acceptance, Aileron fallback masks for affected accented characters, and rejection by the guard logic. This was an isolated font/guard harness, not the complete renderer module, full repository test suite, MP4 render matrix, or supported-platform verification.

Current PR #98 head: `b2701f4c10de9e4690bc10b116eb047098804cf8`. GitHub read-back verified renderer source blob `958ebcc570cc7305a25a4e62ae6da99074139be3`, test blob `ac4cbcdd5a42af8029982f9dd677f6164ccfb9a8` (32 test function definitions), Workbench README `f5546ae874472498005816c8bc3c4c30b501e68d`, product listing `820372f9e28785d52cae32bb6bf8a937a08ed3f2`, and fulfilment playbook `83d77bf89d5f1945ac8b48889a87266a25c3ade8`. The change and evidence limitations were posted in PR #98 comment 7261815346.

The latest head has no reported check statuses yet; runner-backed CI, exact-source full tests, Linux/macOS/Windows render validation, MP4 playback and human visual QC remain release gates. PR #98 stays open and unmerged.

No provider calls, paid media, spend, public listing, buyer contact, purchase or deployment was involved.
