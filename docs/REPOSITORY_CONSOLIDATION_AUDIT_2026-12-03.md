# Repository consolidation audit — 3 December 2026

> **Historical snapshot.** This report records the repository state seen on 3 December 2026. Its branch, PR, CI and deployment statuses are not current. Use [`docs/PROJECT_STATE.md`](PROJECT_STATE.md) for current truth and [`docs/README.md`](README.md) for the documentation map. The 5 December maintenance audit is [here](DOCUMENTATION_MAINTENANCE_AUDIT_2026-12-05.md).

## Executive decision

The repository has accumulated several overlapping generations of implementation. The safest path is to integrate validated stacks once, preserve old branches for traceability, and recover useful files into small PRs based on the current `main` rather than merging stale monolithic branches.

**Current integrated baseline at this update:** `main` at `6913af21e4dba88f5088c11609cf390de5a3ac29`.

This audit records repository evidence visible on 3 December 2026. A PR state, CI result or deployment statement is a snapshot and must be rechecked before relying on it later.

## Consolidation completed

### Provider execution and billing: PR #127

PR #127 was merged into `main` as `9ad430822cfa6bd4cb3f97eb91e48c34371f2d90`. It consolidates the Stage 62–66 provider stack:

- source-bound provider dispatch intents;
- OS-keyring credential boundary;
- one-attempt OpenAI Responses adapter;
- owner-confirmed versioned model pricing and VND usage settlement;
- append-only provider billing reconciliation.

The source/test commit passed 882 tests on Python 3.11 and 3.12 and CodeQL. The final PR tip added only matching Stage 66 documentation. The post-merge `main` CI run also passed. The older PRs #123–#126 were closed as duplicates of this cumulative integration; their branches and commit history were preserved.

### Stale parallel PRs closed

| Closed PR | Reason | History |
|---|---|---|
| #98 | Broad, stale creative workbench branch; replaced by selective recovery #153 | Preserved |
| #101 | 822-commit monolithic ecosystem/creative integration; most foundations split into smaller merged stages | Preserved |
| #111 | Old Stage 18–42 monolithic branch; portfolio registry foundations superseded by #115–#117 | Preserved |
| #123–#126 | Provider stack superseded by merged #127 | Preserved |
| #128 | Older bounded mock runner superseded by later local-runtime work in #137 | Preserved |
| #134 | Earlier completion-gate design superseded by the Stage 83–85 adjudication chain | Preserved |
| #100 | Superseded by selective, tested CSV Quality recovery #156 | Preserved |
| #105 | Windows Task Scheduler wrapper excluded from the current buyer kit; no exact-head Windows validation in its original PR | Preserved |
| #107 | Dated $39 CSV Schema Guard offer copy superseded by the later Stage 12B commercial priority | Preserved |
| #129 | Reviewer modules byte-for-byte duplicated in later #137 runtime branch | Preserved |
| #132 | Older Stage 71 owner-review ledger superseded by Stage 83 #146 adjudication ledger | Preserved |
| #133 | Older Stage 72 work-item transition superseded by Stage 84 #147 adjudication transition | Preserved |

Closing these PRs does not delete their branches, commits or recoverable files.

## Selective recoveries in progress

### PR #153 — Creative Pack local fulfillment tools

[PR #153](https://github.com/ldc902/ai-business-ecosystem/pull/153) selectively recovers the useful portion of #98:

- deterministic brief-to-creative-pack builder;
- local silent 9:16 motion-graphics renderer and cover image;
- regression tests and fictional render sample;
- fulfillment playbook, owner launch checklist, listing and proposal drafts;
- optional video dependencies and CLI commands;
- cross-platform CI matrix for Ubuntu/macOS/Windows × Python 3.11/3.12, with a synthetic MP4 render on Ubuntu.

This is a template-based, local creative preparation tool. It does not call an LLM or media provider and does not generate AI footage, voice or music. Buyer assets are not uploaded. It is not a public launch or evidence of a sale.

The six-platform tests found that Windows' default CP1252 encoding affected both the existing Vietnamese settlement CLI and the test harness reading its UTF-8 output. The CLI now initializes UTF-8 stdout/stderr, and both JSON and Markdown subprocess tests explicitly decode UTF-8. Current head `5f40c4a185d429d62a7e2e50583152884ba122ea` passed all six combinations (Ubuntu, Windows and macOS × Python 3.11/3.12), and the Ubuntu/Python 3.12 synthetic MP4 render and artifact upload passed. CodeQL for Python, JavaScript/TypeScript and Actions passed. PR #153 is marked ready for review; its original #98 branch remains closed and preserved.

### PR #154 — CSV Schema Guard customer delivery kit

[PR #154](https://github.com/ldc902/ai-business-ecosystem/pull/154) selectively recovers #108:

- bounded-memory per-column type counters (rather than retaining every source cell);
- deterministic recursive ZIP and SHA-256 manifest builder;
- buyer intake, privacy, acceptance and handoff documentation;
- Windows and POSIX installer/runner, wheel digest verification and packaged smoke tests;
- a dedicated Ubuntu-build/Windows-validation distribution workflow with immutable Node 24 action pins. Its workflow artifacts are temporary outputs and are publicly downloadable by repository readers; the workflow itself is not a private access boundary.

The original #108 source/test head previously passed 599 tests on both Python versions and its Windows packaging workflow verified the wheel digest, executed the PowerShell installer, and passed packaged smoke tests. Those historical runs do not validate the new integration head. PR #154 must pass its own current-head suite and distribution workflow before merging.

The customer kit explicitly limits Windows to manual CLI use; Windows Task Scheduler automation is not included.

### PR #156 — CSV Quality bounded-memory and transactional-output recovery

[PR #156](https://github.com/ldc902/ai-business-ecosystem/pull/156) selectively recovers the useful four-file change from stale #100, without importing its old branch history. Exact head `d2856c645dc5e090d62e5ff8470f1b3a0913cc90` passed:
- Python 3.11 and 3.12 full repository CI;
- standalone CSV Quality build and smoke workflow;
- CodeQL for Python, JavaScript/TypeScript and Actions.

It caps retained profile/duplicate-key state, stores fixed-size SHA-256 row fingerprints, includes overflow fields when counting formula-like content, and stages/publishes outputs transactionally without overwriting destinations. Application and standalone modules remain byte-for-byte identical. The original #100 PR is closed; its branch is preserved. PR #156 merged as `6913af21e4dba88f5088c11609cf390de5a3ac29`. Its exact-head tests passed 904 on Python 3.11 and 904 on Python 3.12; standalone build-and-smoke and all three CodeQL analyses passed.

### PR #158 — Short-form pilot unit-economics calculator

[PR #158](https://github.com/ldc902/ai-business-ecosystem/pull/158) recovers the small standard-library-only pricing calculator from the preserved Stage 18–42 branch. It calculates:
- minimum quote (P_{min} = (H R + C + F)/(1-f)), rounded upward to the configured currency minor unit;
- optional effective hourly earnings (E = (P(1-f)-C-F)/H).

The first recovered run caught a test-fixture omission (required direct/fixed cost inputs were not supplied to one test). The test now supplies explicit zero costs. Exact head `f20ddb818d455f593fc29efa7f74d014bff3d7ee` passed 921 tests on Python 3.11 and 921 on Python 3.12, all three CodeQL analyses, and a Cloudflare branch preview. PR #158 merged as `c1dc663b9e5b015cadc830382784d3bc7b750f87`. The tool is an internal calculation aid, not a market-price recommendation, tax calculator or profitability guarantee.

## Remaining reusable assets

These were found on the preserved #111 branch and are worth keeping as candidates, not merging wholesale:

| Asset | Potential use | Gate before recovery |
|---|---|---|
| `client_footage_editor.py` | Local, watermarked review cuts from buyer-authorized video; source audio discarded | Focused security/rights review, FFmpeg/FFprobe behavior, platform tests and actual licensed-codec review |
| `delivery_approval.py` | Owner-attested release receipt bound to video/project hashes | Clarify HMAC limitation: symmetric HMAC is not a buyer signature or public-key non-repudiation; independently test key handling and receipt binding |
| `unit_economics.py` | Reusable quote-floor calculator for service offers | Retain as a standalone pure-Decimal utility; add only if pricing workflows need it |
| CSV Schema Guard handoff material | Already being recovered into #154 | Do not duplicate the product documentation elsewhere |

The old fictional-only `render_concept_demo.py` is superseded by the newer generic local mockup renderer in #153 and should not be merged as a second renderer.

## Stacks that must not be merged wholesale

- **PR #137 and #128:** #137 advances the local Ollama runtime and independent evidence reviewer, but its provider-dispatch, OpenAI adapter, pricing and billing files are older/different copies of modules now integrated from #127. PR #129's three reviewer files are byte-for-byte identical to the reviewer modules carried by #137 and that older PR is closed. Recover only the local Ollama/bootstrap/reviewer pieces after comparing against current `main`; do not merge duplicate provider implementations.
- **PRs #138–#152:** these are a long staged workspace/evidence/adjudication/completion/provenance chain. Their dependencies must be kept in order and checked on exact current heads. Stage 85/86 documentation records green historical source/test commits, but Stage 87 PR #152 had no exact-head Actions execution when audited. Do not jump to #152 or merge a later stage ahead of its required predecessors.
- **PR #105:** Windows Task Scheduler support is out of scope for the current customer kit; Windows is manual CLI only. The old wrapper branch remains preserved and unvalidated.
- **PR #130/#131:** the old allowlisted artifact reader and criterion-evidence index overlap conceptually with the later workspace-reader, artifact-writer/verifier and semantic-acceptance chain. Some exact code (the artifact reader) is reused by Stage 85 #149; do not merge the old branch wholesale. Retain the old branch pending function-by-function reconciliation.
- **PR #107:** its US$39 CSV Schema Guard offer, competitor snapshot and Vietnam payout/unit-economics research are dated historical research. The current priority is the Stage 12B short-form creative experiment; do not restore the old price as a current recommendation. The materials remain recoverable from the preserved branch.
- **Bank & Ledger, Finance Ops, CSV Quality and CSV Schema Guard:** keep these as distinct products. Stage 10K order-to-cash remains research-only. Do not combine customer schemas, financial exports or product logic until buyer evidence proves a specific shared workflow and privacy plan.

## Repository governance and documentation gaps

1. The repository is **public**, although the README still used the phrase “private repository.” That wording is corrected in this documentation change.
2. At the time of audit, the `main` branch had no branch protection and the repository had no rulesets. The GitHub administration read endpoint for branch protection was not available through the current connection, but the branch metadata reported `protected: false` and the rulesets endpoint returned an empty list.
3. The canonical `docs/ROADMAP.md` ended at Stage 12B, while the later Stage 52–87 work was documented separately and was not represented in one concise current-state map. This audit supplements, but does not replace, the phase gates in the existing roadmap.
4. The repository is public. Treat source code, sample data, branch names, issues, PR descriptions and workflow output as publicly visible. Never place credentials, client files or private execution evidence in it.

Recommended owner-side repository controls: protect `main`; require successful CI and an explicit review before merge; disallow force-push and deletion of `main`; retain least-privilege workflow token permissions; and review who can trigger deployments. These controls were not changed by this audit because the connected GitHub administration surface did not expose the required settings mutation.

## Operational reality — do not overstate

Merged code is not a running service. The repository contains a durable queue, schedulers, autonomy controls and local agent/provider primitives, but the operating charter says the application-native worker is not deployed or running as an unattended service. Live provider credentials, owner approval configuration, production persistence/monitoring and the applicable privacy/legal gates remain separate prerequisites.

No real buyer, funded order, sale, payout, customer file validation or recurring autonomous business operation is claimed by this audit or by the recovery PRs.

## Next integration order

1. PR #153 has passed exact-head six-platform CI, the synthetic render/artifact check and CodeQL.
2. PR #156 has passed exact-head Python 3.11/3.12 CI, package smoke and CodeQL.
3. PR #158 has passed exact-head Python 3.11/3.12 CI and CodeQL.
4. PR #157 has passed Python CI and CodeQL and records the current consolidation state.
5. Before merging any of #153, #156, #157 or #158, confirm the Cloudflare GitHub App's merge-triggered deployment behavior with the owner. Their PR check suites include Cloudflare Pages branch previews; preview success is not proof of production deployment, and merge approval is a separate public-deployment decision.
6. Reconcile #137 and #138–#152 in dependency order; recover only unique Ollama/runtime/evidence functionality and keep the current provider modules from #127 canonical.
7. Update the canonical roadmap with each verified merge and operational prerequisite. Do not create another parallel “current stage” branch.


## Latest integration checkpoint — 3 December 2026

The earlier sections above are a historical recovery audit. This section supersedes their PR states and integrated-baseline SHA where they differ.

**Current `main`:** `6913af21e4dba88f5088c11609cf390de5a3ac29`.

### Provider and local-agent execution stages

- **Stage 88 / PR #161** merged as `7fbbb7074c940b7a8bac75709238cb0fa92ecca6`. Exact post-merge CI passed 1,163 tests on each of Python 3.11 and 3.12; CodeQL passed Actions, Python and JavaScript/TypeScript. Cloudflare reported a successful main deployment check, but no canonical production hostname was established.
- **Stage 89 / PR #162** merged as `1a3eebfa08cbec8ee072ceb298086efb70345b30`. Exact feature-head CI passed 1,173 tests per Python version in push and PR contexts; CodeQL passed all three analyses. The OpenAI dispatch feature remains disabled by default.
- **Stage 90 / PR #163** merged as `d5b98d5624a7f9a422ac6a87f46ab27958771380`. The refreshed PR merge commit passed 1,177 tests on each Python version; CodeQL passed all three analyses. Post-merge main CI also passed 1,177 tests per Python version. Cloudflare reported successful deployment checks; the public production endpoint remains unverified.
- The Stage 89 and 90 implementation paths use the existing canonical provider dispatcher; they do not duplicate the Stage 62–66 provider/billing foundation. No real keyring, paid provider call, API-credit spend, or VND reservation was used.

### Recovered product utilities

- **PR #158 — unit economics calculator** merged as `c1dc663b9e5b015cadc830382784d3bc7b750f87`. Exact PR-head CI passed 921 tests per Python version and CodeQL passed all three analyses.
- **PR #156 — CSV Quality bounded-memory and staged-output recovery** merged as `6913af21e4dba88f5088c11609cf390de5a3ac29`. Exact PR-head CI passed 904 tests per Python version; the dedicated CSV Quality build-and-smoke workflow and all three CodeQL analyses passed. Regression coverage includes aggregate memory ceilings, overflow-field formula detection, rollback after a simulated second-output publication failure, and a destination-file race.
- Post-merge validation at current main SHA `6913af21e4dba88f5088c11609cf390de5a3ac29` passed **1,206 tests on Python 3.11 and 1,206 on Python 3.12**, all three CodeQL analyses, and the CSV Quality distribution smoke test. Cloudflare reported "Deployed successfully."
- The wheel workflow rejected one delayed stale workflow-run event rather than signing a mismatched main revision. A subsequent run for the exact current main SHA (`47052081164`) built the wheel, generated SLSA build provenance, verified it with `gh attestation verify`, and uploaded the signed wheel plus attestation bundle.

### Remaining integration order

1. **PR #157** is this audit update. It must pass a fresh exact-head CI/CodeQL run against current main before merge.
2. **PR #153** remains the next selective creative-pack recovery candidate, but its mergeability must be re-evaluated against current main. Its previous six-platform CI and CodeQL results apply only to the recorded historical PR head, not automatically to a new merge base.
3. **PRs #137–#152** remain a staged dependency chain. Preserve order, reconcile current main ancestry, and recover unique runtime/evidence work only; do not replace the integrated provider dispatcher, price/billing ledger, or existing local artifact tools with parallel copies.
4. **PRs #130–#131** remain historical evidence-reader/criterion-index branches that overlap later local-workspace and artifact-review implementations. Recover only unique value after function-by-function comparison; do not merge wholesale.
5. Continue re-checking branch protection, workflow permissions and merge-triggered deployment behavior. The successful Pages status checks above do not establish a canonical public production endpoint.

All provider-dispatch gates remain default-off. This checkpoint records code integration and tests, not live autonomous operation, actual buyer work, revenue, or payouts.


## Historical repository-wide re-audit — 3 December 2026, main 04cca9e

This section records the evidence available before PR #167 was merged. It is historical; the latest post-merge state is in the addendum below and `docs/PROJECT_STATE.md`.

**Historical verified main:** `04cca9e1a167a18d81080d21df6ec5b347a7f7a2`.

### Current integration facts

- PRs #160–#166 are merged. These include selective local runtime integration, provider/agent handoff, creative-pack and product recovery, GitHub Actions Node 24 compatibility, recovered provenance tests, and the owner-directive archive.
- Stages 88–90 are integrated. The OpenAI execution gate remains default-off and its tests use fake provider execution; no live model call or API-credit spend was made.
- Stage 11A was already merged as PR #92. The historic charter statement that it was merely a feature-branch candidate is outdated.
- The integrated source includes local Ollama adapter, source-bound task/run ledger, reviewer and artifact pipeline, owner adjudication/completion, and workflow-provenance verification. These components are not the same as a demonstrated local inference run or a deployed continuous service.
- The public repository has no branch protection (`main.protected=false`) and no repository rulesets. The connected GitHub administration surface used in this audit does not provide a mutation operation for branch protection.
- Railway project `AI Business Ecosystem` has zero services. No API, persistent volume or embedded worker is deployed.
- The provider routing configuration names OpenAI, DeepSeek and Groq, but the legacy council is demo-only; the separately governed OpenAI agent endpoint is default-off. Anthropic and Gemini adapters are not implemented. Provider names in config must not be reported as fully supported live provider execution.
- Workflow artifacts in this public repository are readable by people with repository read access. They are not a confidential delivery channel.

### Current recovery candidate and checks

- Branch: `feat/bounded-local-ecosystem-runner-2026-12-03`.
- Latest pre-audit head: `3f30cf075fd2cfac8774c435357882a2553b5bdd`, 21 commits ahead and 0 behind main.
- The branch contains a bounded one-command local Ollama run, subprocess environment allowlisting, dotenv autoload disabled for child processes, operator guide and recovery checkpoint.
- Latest workflow run `47073563808` ended with 5 successful matrix jobs and one cancelled macOS 3.12 job; there were no reported test assertion failures in the five completed jobs. Earlier revision `f1158ba2bfca79a9932b11c7e35fd981b7d7abd3` completed all six jobs successfully, but it predates the python-dotenv minimum-version pin and therefore is not exact-head validation.
- The branch did not have a pull request at the point of this audit. This was a process error: the work should have been presented as one focused draft PR rather than left as an orphan branch. The PR must be created after exact-head validation, and merge/deploy remains gated if merging can trigger public production deployment.
- No Ollama model/server on the operator's computer has been observed. The local one-command flow is not yet operationally proven on the operator's hardware.

### Main correction findings

1. Project/package/API versions were inconsistent: project metadata and README said 0.3.4, while `ai_company.__version__` and FastAPI's OpenAPI version reported 0.3.1. A regression test now enforces equality.
2. The tracked `.env.example` comment incorrectly called the template itself secret. It now distinguishes the template from the untracked secret-bearing `.env`.
3. The README and deployment/charter materials incorrectly called the public GitHub repository private. Those claims are corrected and workflow artifact visibility is explicitly disclosed.
4. The CI matrix lacked a concurrency group and per-job timeout. New branch/PR commits could leave obsolete six-job matrix runs active or queued. A same-branch concurrency group now cancels superseded runs and a job timeout bounds stuck runners.
5. The Docker build context previously had only a small exclusion list. A deny-by-default `.dockerignore` now allowlists only `pyproject.toml`, `README.md` and `src/`, matching the current Dockerfile's COPY inputs. It excludes secrets, databases, Git history, tests, customer/product samples and agent artifacts.

### Remaining verified debt

- Main branch protection remains disabled; it must be configured through GitHub repository administration by an actor with the required permissions.
- Docker currently runs the application as root. A non-root switch must account for Railway volume ownership and be tested before applying; it is recorded as a security improvement, not silently changed.
- The FastAPI routes and application assembly remain concentrated in a very large `api.py` module. Modular router extraction is architectural debt and should be performed incrementally with endpoint-parity tests, not as a wholesale rewrite.
- All stores have not completed PostgreSQL migration. SQLite remains single-instance; do not scale the current design horizontally.
- Hosted operation, local Ollama execution, private customer artifact delivery, live provider execution, commercial transactions and revenue remain unverified or disabled.





## PR queue closure and active review — 3 December 2026

After the function-by-function comparison, the former 15 open stacked drafts (#130, #131 and #137–#147, #149–#150) were closed with individual reason comments. Branches and commit history were retained; no force-push or branch deletion was performed. The code represented by #130 and #137–#150 is already present in current main through selective integration and subsequent stages. #131's lexical candidate-anchor index remains a preserved, deferred optional experiment because it is not required by the current reviewer/owner-approval path.

At the time of this historical snapshot, the current corrections and bounded local-runner work were grouped in draft PR #167. PR #167 subsequently merged as `929fb9ffd7dc8883da5c200394d28475d48a59af` at 2026-12-03T09:58:34Z. It passed exact-head six-platform CI, CodeQL, four affected product packaging checks, post-merge main CI/CodeQL, and signed build attestation. The earlier draft/open statements in this section are superseded by the current addendum below.


## Current post-merge and production-authentication audit — 3 December 2026

This section supersedes the PR states and baseline in the historical sections above.

**Live main:** `929fb9ffd7dc8883da5c200394d28475d48a59af`. PR #167 is merged; no other PR was open until the focused production-authentication correction PR #168 was opened.

### Verified merge and checks

- PR #167 merge commit: `929fb9ffd7dc8883da5c200394d28475d48a59af`; merged by the repository owner at 2026-12-03T09:58:34Z.
- PR-head CI [47080122115](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47080122115) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs (1,333 passed and 1 skipped per job).
- CodeQL [47080110919](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47080110919) passed Actions, Python and JavaScript/TypeScript.
- Product build/smoke workflows passed: Finance Ops [47080122092](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47080122092), Bank Ledger [47080122324](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47080122324), CSV Quality [47080121966](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47080121966), CSV Schema Guard [47080122056](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47080122056).
- Post-merge main CI [47081390208](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47081390208), CodeQL [47081388549](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47081388549), and signed build attestation [47082231129](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47082231129) succeeded.
- The old 15-PR stacked draft queue is closed with individual comments; branches and commit history are preserved.

### New production authentication defect and correction

The audit found a mismatch between deployment documentation and code: FastAPI's `lifespan` called `validate_live_mode_readiness()`, which returns early when `DEMO_MODE=true`. The production bearer-key check existed only at protected-route request time, so a production demo container could still start, expose public liveness/readiness endpoints and fail protected endpoints with 503 instead of refusing startup.

PR #168 (`fix/production-api-startup-auth-2026-12-03`) introduces a separate production authentication readiness check before the API lifecycle proceeds, independent of provider demo mode. It rejects missing, short, whitespace-containing or control-character application keys; development remains key-optional. The Dockerfile defaults `APP_ENV=production` so containerized deployment does not silently inherit the development default. Regression tests cover config validation and FastAPI lifespan behavior. This is authentication hardening, not live-provider activation and not deployment.

### Current operational reality and remaining blockers

- Railway production has zero services, volumes, buckets and deployments; no staged changes or hosted API exist.
- No operator-machine Ollama execution is recorded; local runtime is code-complete for a bounded one-task cycle but not operationally demonstrated.
- Provider dispatch remains default-off, legacy council stays demo-only, and no paid call or credential retrieval occurred.
- Issue #103 remains the critical live-provider spend-enforcement blocker; #109 tracks crash-safe durable usage receipts. Issues #104/#106 and #2 remain deferred workstreams.
- Main branch protection remains disabled and no rulesets exist; the current GitHub connection exposes no mutation action to change these settings.

A PR CI preview is not itself the production deployment. However, the Cloudflare Workers and Pages GitHub App metadata states that it automatically deploys code when a PR is merged. PR #167's merge commit `929fb9ffd7dc8883da5c200394d28475d48a59af` has Cloudflare Pages check run [144166056226](https://github.com/ldc902/ai-business-ecosystem/commit/929fb9ffd7dc8883da5c200394d28475d48a59af/checks), reporting `Deployed successfully` for `seller-screening-research` with a commit-specific `pages.dev` URL. The canonical production domain/branch setting remains unverified. This means PR #168's merge is also a public Pages deployment event unless an authorized administrator decouples it. Keep PR #168 unmerged until separate owner approval for that publishing side effect. No Railway resource was provisioned and no Railway deployment occurred.
