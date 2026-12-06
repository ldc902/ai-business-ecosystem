# PR #208 — independent human security review handoff

**Prepared:** 6 December 2026 (Asia/Ho_Chi_Minh)  
**Status:** Handoff prepared only. No external request has been submitted and no reviewer has accepted this scope.  
**Tracking:** [Issue #204](https://github.com/ldc902/ai-business-ecosystem/issues/204)  
**Owner authorization:** [Issue #204 comment 7444215382](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7444215382)

## Exact review target

- Repository: [ldc902/ai-business-ecosystem](https://github.com/ldc902/ai-business-ecosystem), public.
- Pull request: [#208 — Stage 98 source-bound AI-Council bootstrap](https://github.com/ldc902/ai-business-ecosystem/pull/208).
- Base SHA: `1e614b9339c021c40894f60b0d65096fcbb1da2c`.
- Exact head SHA: `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`.
- Branch: `feat/stage-98-council-bootstrap-2026-12-06`.
- State: open, Draft, unmerged; no submitted reviews.
- Exact-head PR CI: [47590937791](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47590937791), 6/6 matrix jobs passed.
- Exact-head CodeQL: [47590933369](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47590933369), 3/3 analyzers passed.

Review this exact commit, not the branch name alone. Re-fetch PR base/head before starting. Any code push makes this target and its check evidence stale and requires a new review of the new head. The repository is public; no collaborator invitation or private archive is required.

## Purpose and independence

The owner authorized one narrowly scoped, bootstrap-only exception so this single PR can receive independent external human security review before merge. The reviewer must be a real, independently accountable professional who did not author or implement the change. Automated scanners, AI-generated reports, review bots, CI, and simulated model roles do not count.

This security review is **not** an AI-Council vote and does not authorize later source changes, paid provider calls, deployment, publication, or financial actions. Please disclose reviewer identity, organization, qualifications, review date, and any conflict of interest.

## Review scope

Review the complete PR diff and relevant main-branch integration points. Prioritize:

1. **GitHub Actions OIDC:** JWT/JWKS signature and claim validation; issuer/audience; repository and owner IDs; `pull_request` event and merge ref; caller/reusable workflow path and immutable SHA; run ID/attempt; JTI replay; token redaction.
2. **GitHub evidence:** exact PR/base/head/merge-base and same-repository checks; recursive Git tree/blob verification; path normalization; binary/LFS/symlink/submodule handling; workflow-run association; six CI jobs, three CodeQL analyzers; pagination/rate limits; active ruleset and deployment inventory; stale-evidence and TOCTOU risks.
3. **SQLite and HTTP trust boundaries:** append-only constraints, uniqueness, transactions, races, replay, crash recovery and idempotency; server-derived identity; auth, rate limits, transport security, bounded inputs, no-store responses and redaction.
4. **Execution and vote gates:** receipt verification versus mere persistence; proof a genuine reviewer model/runtime executed; binding to assignment, source/task digest, provider/model/adapter, one-shot reservation and usage settlement; unanimous quorum and blocker precedence.
5. **Regression and supply chain:** adversarial test coverage, dependency risks, error handling, logging, denial of service and information disclosure.

## Known limitations to verify independently

The project currently documents that:
- The three role-specific reusable workflows and dispatcher are absent; no real reviewer workflow identity has been exercised.
- `src/ai_company/api.py` does not mount the Stage 98 router; the router factory is intentionally unmounted.
- `CouncilReviewLedger.record_receipt_verification()` is a persistence hook, **not** a cryptographic signature verifier; it must not be exposed to agents or untrusted HTTP callers.
- No genuine signed model-execution receipt, authenticated reviewer vote, unanimous Council decision or merge-eligibility record exists.
- Reviewer packets are deterministically reconstructed and digest-bound, but no separate immutable packet-blob row exists.
- Council review runs are not yet integrated with the shared product-AgentRun provider executor; do not weaken existing product-run invariants or create a parallel spend ledger.
- Railway production is not deployed: the API service and 500 MB volume remain staged-create in a 25-change patch; there are zero live deployments.

Independently confirm these statements against the exact head, identify additional findings, and say whether the PR must remain blocked, needs changes, or is safe to consider only after all required conditions are met. Green CI/CodeQL is not proof of operational Council behavior.

## Required report

Tie the report to repository, PR, base SHA and head SHA. For every finding provide severity (critical/high/medium/low/informational), exact file/line or immutable source reference, impact, reproduction or reachability explanation, remediation, and whether it blocks merge.

Also provide reviewer identity/organization/qualifications and independence statement; date; actual scope/exclusions; tests run and results (or state none); unverified assumptions; and a final disposition of `approve`, `changes_requested`, or `blocked`. The review must be posted by the reviewer's own GitHub identity or provided as a verifiable signed report with traceable identity. The reviewer may request changes or decline the scope.

## Candidate independent-review routes

### FreeCodeAudit / Webisoft

[FreeCodeAudit / Webisoft](https://freecodeaudit.com/) advertises a free manual engineer-led code audit and written prioritized findings. Its [FAQ](https://freecodeaudit.com/faq) says the code is not retained, shared or used for model training, and explains that audits help Webisoft meet potential engineering clients; any remediation service is separately paid and optional.

**Scope caveat:** its FAQ distinguishes a general codebase audit from a pull-request code review. Before counting its work as the authorized review, the owner must confirm that an engineer will inspect PR #208 at the exact head SHA above and deliver a traceable human-authored report against this scope. Its public form requires truthful owner contact fields (Name, Work email and Company). These have not been supplied or approved for submission. No form, account, collaborator invitation or external request has been created.

### Striga open-source maintainer programme — plausible, eligibility unconfirmed

[Striga's open-source maintainer programme](https://www.striga.ai/open-source) says qualifying public projects may receive a free audit of one release. Its stated fit is software that many people depend on (widely used libraries/tools/servers or critical building blocks) and that has active maintainers able to receive a private report, fix findings and publish an advisory. Applications are reviewed by the team and acceptance depends on fit.

Striga's general [source-audit description](https://www.striga.ai/striga) says a dedicated specialist verifies, chains and reports findings, while its main site describes separate release-audit and pull-request-review products. This makes it a plausible specialist-backed option, but the open-source programme specifically promises a release audit; it does **not** explicitly promise a human-authored review of a specified PR. Before it can count, Striga must agree to inspect the exact frozen PR #208 head and provide a traceable human report or GitHub review. A model-generated scan alone is insufficient.

**Repository fit is currently weak:** as of 6 December 2026 GitHub reports 0 stars, 0 forks, no declared licence and no published releases for this repository. Those facts do not demonstrate the programme's "many people depend on" criterion and leave no existing release to nominate. The application page requires Name and Work email (Company is optional). Owner contact fields were not provided; no application or email was submitted, no commit metadata was repurposed as contact information, and no source was sent. A request would only be appropriate after accurate contact details and exact-scope acceptance are available through an authorized channel.

### Other routes assessed but not pursued

- **OSTIF:** provides a professional audit-team sourcing and RFP process, but its [published audit guide](https://ostif.org/get-an-audit/) says initial audits typically cost USD 30,000–200,000. It may help projects raise funds or find sponsors, but this is not a free review and no paid engagement or fundraising request is authorized.
- **Alpha-Omega:** its [grant programme](https://alpha-omega.dev/grants/how-to-apply/) can support security improvements for projects with an OSI-approved open-source licence and meaningful security impact. The Q4 2026 intake closes 31 December 2026; Q1 2027 applications are 1–31 January 2027. This is funding, not a pull-request review. The repository has no declared licence; no licence choice or grant application was made.
- Earlier screening found that CodeCR, Veridical.dev, ReviewRouter, Sourcery/CodeRabbit, Anthropic OSS Scanner, Snyk, OpenSSF security-reviews, 4Tify and OpenVScan do not establish the required independent human review of this exact PR head. See [Issue #204 comments 7455128091](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7455128091), [7455194271](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7455194271) and [7455248954](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7455248954).

No service was installed, no account was created, no external contact or application was submitted, no repository access was granted, no credential was shared, no paid engagement was accepted and no cost was incurred. No candidate has accepted the exact review scope.

## Completion conditions

The review is complete only when a verifiable human report or GitHub review is attached to the exact final head. Any material push requires re-review. Findings must be resolved, exact-head CI/CodeQL rerun, and ruleset/deployment evidence rechecked. The human security review is not an AI-Council vote and does not approve later source changes. Keep PR #208 Draft/unmerged until every owner-authorized and repository gate passes.
