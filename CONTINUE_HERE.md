# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Controlling directives:** `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`, `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`, and `docs/PROJECT_CHARTER.md`.

## Mission and operating boundaries

Build a genuine, governed multi-agent ecosystem. Agents own routine research, architecture, implementation, tests, internal review, GitHub operations, product work and durable record-keeping. Do not ask the owner to review ordinary technical diffs or make routine engineering decisions.

Do not claim consciousness, unattended activity, live model/provider calls, production deployment, publication, buyer contact, sales, payout or revenue without direct evidence. No secrets in chat or repository. Paid provider calls, credential access, purchases, buyer contact, KYC/legal acts, public deployment/publication and financial actions retain action-specific approval gates. Generated code remains non-executable by default.

## Current verified main

- `main`: `ebbcdab776c0070305493575d02a25117e15a81b` (Stage 95 merge baseline).
- The live main SHA was retrieved from the GitHub main-branch commit endpoint on 5 December 2026. Older checkpoint text elsewhere in this file's repository history is historical and must not override it.
- The first current incomplete dependency is an independently authenticated, append-only AI-council source-review decision protocol. See Issue #204 and Stage 98 design below.

## Open implementation PRs — keep Draft

- [PR #202](https://github.com/ldc902/ai-business-ecosystem/pull/202), Stage 96 semantic review diagnostics. Head: `1ac64fda408eb80e0c8fccd5a03be4ec5a1a4d41`. Latest PR CI run `47516759578` passed six OS × Python jobs. No genuine council vote exists.
- [PR #203](https://github.com/ldc902/ai-business-ecosystem/pull/203), Stage 97 read-only council readiness diagnostics. Head: `8c443db7846958664421785394229a198c12e560`. PR CI `47521212279` passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs; CodeQL `47521209072` passed all three analyzers. Its check inventory also retains six cancelled duplicate push-run checks from the CI concurrency defect. No Cloudflare Pages check appeared in check-runs, but the deployments endpoint was unavailable through the connected tool. No genuine council vote exists.
- Neither PR has review submissions. Do not treat CI, CodeQL or this assistant's static inspection as the council approval required by the owner directive.

## Issue #204 — governing dependency

[Design and implement source-bound AI-council approval for GitHub changes](https://github.com/ldc902/ai-business-ecosystem/issues/204).

The issue now contains:
- architecture separation between the demo-only business council and the engineering review panel;
- proposed unanimous technical quorum from architect, reviewer and test_engineer;
- identity/source/provider-lineage binding and append-only decision evidence;
- the CI concurrency collision and candidate minimal fix location;
- verified source-level reuse constraints for AgentRunLedger, AgentMessageLedger, proposal/reviewer components, provider dispatch and GitHub Actions verification.

## Stage 98 — design-only Draft PR in progress

- Branch: `docs/stage-98-source-bound-council-design-2026-12-05`.
- Base: live main `ebbcdab776c0070305493575d02a25117e15a81b`.
- First commit: `da37e51fab9017bc7e3d1bef62328e1dc310e8c5`.
- New specification: `docs/STAGE_98_SOURCE_BOUND_AI_COUNCIL_REVIEW_PROTOCOL_2026-12-05.md`.
- The document defines the immutable PR/diff envelope, exact six-job CI and CodeQL evidence, complete check/deployment inventory, authenticated reviewer identities, unanimous technical quorum, model execution lineage, append-only decision ledger, API authorization, staleness/replay/race defenses and adversarial tests.
- Critical constraint: do not weaken `AgentRunLedger.create_run()` product-branch/SHA invariants. PR review needs its own typed GitHub source binding.
- This is documentation only. No application source, workflow, secret, provider config, database or runtime setting changed.

## Known blockers and safety state

- The five-role council still uses the demo-only legacy gateway. It is not a live provider-backed source-review council.
- The existing single-agent provider execution path is not yet connected to council roles.
- The prior local Ollama review authorization is consumed. No new local run has been authorized or performed.
- No paid provider calls, keyring reads or VND reservations are authorized or performed. A generic `continue` prompt is not paid-inference approval.
- The current GitHub integration could not read branch protection (403) or the deployment-list endpoint. Missing governance/deployment evidence must block a future merge eligibility decision.
- No always-on cloud worker/API or production deployment, public publication, sale, payout or revenue is verified.
- Owner previously set Cloudflare Pages Preview branch to None and disabled automatic production deployment. Still inspect the exact check/deployment inventory for each new PR; do not assume settings or old evidence prove current state.

## One next action

Finish the Stage 98 documentation-only PR with exact-head CI/CodeQL and check/deployment inventory inspection. Keep PRs #202/#203 Draft. Do not start application-source changes until a genuine independently authenticated AI-council bootstrap route exists, with distinct enabled reviewer identities and source-bound provider/local execution receipts.

## Resume procedure

1. Read `AGENTS.md`, this file, all of `docs/PROJECT_STATE.md`, `docs/CONTINUITY_PROTOCOL.md`, the controlling owner directives and the Stage 98 design.
2. Re-fetch live main, open PR heads/bases/reviews, exact-head CI/CodeQL, checks, deployments and repository governance. Never reuse predecessor-head evidence.
3. Continue the first incomplete dependency in a single small increment. Preserve history and do not merge stale stacked PRs wholesale.
4. Update `docs/PROJECT_STATE.md` and this handoff after each meaningful checkpoint.
5. Stop at the actual paid-provider, credential, production deployment, publication, buyer-contact, KYC/legal and financial authorization boundaries.


## Stage 98 review surface

- Draft PR: [#205 — source-bound AI-council review protocol](https://github.com/ldc902/ai-business-ecosystem/pull/205).
- Scope: documentation only (Stage 98 specification plus current state and handoff updates). No application source or workflow modifications.
- Base: `ebbcdab776c0070305493575d02a25117e15a81b`. The state-update commit advances the PR head; fetch the latest head before treating any check as evidence.
- Exact-head six-job CI, CodeQL 3/3, complete check inventory and deployment visibility remain to be verified. PR intentionally remains Draft.
