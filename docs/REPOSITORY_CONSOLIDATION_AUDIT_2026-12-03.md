# Repository consolidation audit — 3 December 2026

## Executive decision

The repository has accumulated several overlapping generations of implementation. The safest path is to integrate validated stacks once, preserve old branches for traceability, and recover useful files into small PRs based on the current `main` rather than merging stale monolithic branches.

**Current integrated baseline:** `main` at `9ad430822cfa6bd4cb3f97eb91e48c34371f2d90`.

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

The initial six-platform CI surfaced an existing Windows stdout encoding defect in the Vietnamese settlement Markdown CLI. That failure was traced to CP1252 output, not the renderer. A UTF-8 stdio initialization fix is now on the current PR head `cbab188f377906e462fc8c753d4555168d7b76ca`; fresh CI is in progress. The prior run passed Ubuntu Python 3.11/3.12 (including MP4 render/upload) and macOS Python 3.11, but failed the two Windows jobs on that encoding defect. Do not mark #153 validated until the new exact-head matrix and CodeQL complete.

### PR #154 — CSV Schema Guard customer delivery kit

[PR #154](https://github.com/ldc902/ai-business-ecosystem/pull/154) selectively recovers #108:

- bounded-memory per-column type counters (rather than retaining every source cell);
- deterministic recursive ZIP and SHA-256 manifest builder;
- buyer intake, privacy, acceptance and handoff documentation;
- Windows and POSIX installer/runner, wheel digest verification and packaged smoke tests;
- a private Ubuntu-build/Windows-validation distribution workflow with immutable Node 24 action pins.

The original #108 source/test head previously passed 599 tests on both Python versions and its Windows packaging workflow verified the wheel digest, executed the PowerShell installer, and passed packaged smoke tests. Those historical runs do not validate the new integration head. PR #154 must pass its own current-head suite and distribution workflow before merging.

The customer kit explicitly limits Windows to manual CLI use; Windows Task Scheduler automation is not promised until its own exact-path runner is validated.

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

- **PR #137 and #128:** #137 advances the local Ollama runtime and independent evidence reviewer, but its provider-dispatch, OpenAI adapter, pricing and billing files are older/different copies of modules now integrated from #127. Recover only the local Ollama/bootstrap/reviewer pieces after comparing against current `main`; do not merge duplicate provider implementations.
- **PRs #138–#152:** these are a long staged workspace/evidence/adjudication/completion/provenance chain. Their dependencies must be kept in order and checked on exact current heads. Stage 85/86 documentation records green historical source/test commits, but Stage 87 PR #152 had no exact-head Actions execution when audited. Do not jump to #152 or merge a later stage ahead of its required predecessors.
- **PR #105 and #100:** prior Windows runner/CSV Quality fixes had no executed exact-head tests in their recorded state. Recover only after the required platform test executes.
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

1. Validate and merge #153 only after exact-head six-platform CI, render artifact and CodeQL are green.
2. Validate and merge #154 only after exact-head CI and Windows distribution/smoke tests are green.
3. Reconcile #137 against the provider stack now on `main`, recovering only unique Ollama and reviewer functionality.
4. Review #138–#152 as one dependency chain; complete the exact-head test and trust-evidence gates in order.
5. Update the canonical roadmap with each verified merge and operational prerequisite. Do not create another parallel “current stage” branch.
