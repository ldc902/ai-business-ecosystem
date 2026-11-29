# Stage 13 — Owner vision and staged execution sequence

**Prepared:** 30 November 2026  
**Status:** active planning record; no external business action, sale, payout, or new deployment is claimed.

## 1. Objective

Use the owner's expanded statement, preserved verbatim in \`docs/OWNER_VISION_VERBATIM_2026-11-30.md\`, as the long-term product direction. Build toward a real multi-provider AI business operating system, while prioritizing a small, verifiable first-revenue experiment before attempting a broad autonomous platform.

The target of an initial revenue stream within one week is an experiment, not a guarantee. A seven-day window can produce a completed offer, sample, listing draft, submitted owner-approved proposals, or a funded pilot only if the necessary platform access, buyer response, and approvals are available. Record those states separately; do not describe preparation as revenue.

## 2. Verified repository baseline

- Repository: \`ldc902/ai-business-ecosystem\` (private); default branch: \`main\`.
- Main head observed during this review: \`de985523603b54c7a47bea64ee977550558ed422\`.
- The main README describes version 0.3.4 as a governed multi-provider orchestration starter, not a production-ready autonomous company.
- Existing capabilities include OpenAI/DeepSeek/Groq provider routing, a five-role council, bounded work queue and worker libraries, evidence/approval primitives, local CSV/finance tools, and an opt-in runtime. These components do not by themselves prove that a persistent worker, paid provider runtime, external action executor, or unattended business is deployed.
- Stage 12B selected a narrow short-form product-ad service as the first-revenue experiment. Its initial offer hypothesis is one human-reviewed 10–20 second 9:16 ad with agreed concept, two hook variants, captions, CTA, cover, and one in-scope revision. US$25 is an unvalidated test price, not a published tariff.
- PR #98 (\`feature/stage-12c-ai-creative-pack-workbench\`) is open, draft, and unmerged. Its observed head is \`269f7fae9b3197308d84e186412044a5317d473b\`. The commit-status endpoint returned no status entries for that head at review time; an empty status response is not a passing CI result.
- PR #98's review notes distinguish the current deterministic/template-based Creative Pack generator from actual LLM-based creative generation. Do not market it as an AI model producing bespoke content until an approved provider integration has actually been implemented and tested. A storyboard, prompt pack, or motion-graphics mockup is not a rendered AI video.
- No seller account/KYC, published offer, buyer message, submitted proposal, funded contract, customer acceptance, cleared platform funds, withdrawal, or VND bank credit is verified by this review. No paid subscription, generation credit, or advertising spend is authorized.

## 3. Delivery stages and acceptance gates

### Stage 13A — Preserve the vision and synchronize project records

**Goal:** keep the owner's wording intact and make the execution plan discoverable from the existing charter.

**Acceptance:**
- Store the complete statement and the supplemental instructions verbatim in a dedicated GitHub document.
- Link that document from \`docs/PROJECT_CHARTER.md\`.
- Keep this staged plan separate from the exact quotation so later decisions do not silently rewrite the owner's words.

### Stage 13B — Complete and verify the first-revenue MVP

**Priority:** finish the existing Creative Pack Workbench track rather than starting a duplicate product.

**Work:**
1. Inspect PR #98's current diff and the exact latest source tree.
2. Run source review, unit tests, package checks, and cross-platform checks on the current head using available non-billable/local execution first.
3. Resolve correctness, localization, text layout, file-safety, media, and packaging issues before calling the deliverable ready.
4. Produce one fictional, rights-cleared portfolio example. Generate and inspect a real MP4 only when the available tool/account tier permits the intended commercial use. Record the actual tool, tier/license, render type, dimensions, duration, time, and cost.
5. Preserve the distinction between a template-based pack, a storyboard, a motion-graphics mockup, and a generated/edited MP4.
6. Merge only when the repository's review and CI gates are satisfied. Do not trigger metered compute or paid media credits without a verified authorized cost path.

**Acceptance:** reproducible tests; packaged artifact can be installed and run; a genuine MP4 exists if the offer promises MP4 delivery; asset rights are recorded; visual QC is signed off by a human; exact production time and cost are measured.

### Stage 13C — Prepare a truthful commercial offer

**Work:**
- Prepare a concise portfolio page/sample, scope, pricing hypothesis, turnaround assumptions, exclusions, buyer intake, rights checklist, revision policy, and delivery checklist.
- Prepare tailored marketplace profile/listing and proposal drafts for suitable current opportunities.
- Make all claims match the actual output and verified tool licenses. Do not promise reach, views, leads, sales, conversion lift, or ROAS.
- Keep the CSV Schema Guard and other existing tools as fallback assets; do not expand them without evidence of recurring buyer pain.

**Acceptance:** offer and sample are internally checked and ready for owner review. Drafting does not equal publishing or marketplace activation.

### Stage 13D — Owner-approved marketplace activation and first paid pilot

**Owner-only gates:** account creation or changes, identity/KYC checks, acceptance of marketplace terms, public listing, buyer messages, proposal submissions, paid tool credits, subscriptions, contracts, and any other binding action require the owner's explicit action-specific approval or direct execution.

**Work that can be prepared independently:** shortlist public opportunities, assess fit, tailor proposal drafts, prepare answers to likely buyer questions, define scope, and maintain a privacy-minimized pipeline ledger.

**Acceptance:** distinguish (1) listing drafted, (2) listing live, (3) buyer replied, (4) proposal drafted, (5) proposal submitted by the owner, (6) contract funded, (7) work delivered, (8) buyer accepted, (9) platform funds cleared, (10) withdrawal completed, and (11) VND bank credit confirmed. Count revenue only at a supported cleared-funds stage; distinguish platform balance from bank settlement.

### Stage 13E — Cross-border payout readiness

**Work:**
- Compare only payment/payout methods officially supported for the selected marketplace, the owner's country, and the owner's account type.
- Confirm current fees, minimums, payout currency, beneficiary-name rules, activation delay, tax/KYC requirements, and local bank compatibility from primary sources and the actual eligible account screen.
- Prefer a lawful platform-supported local-bank payout when available; do not assume a domestic debit card alone establishes international payout eligibility.
- Prepare owner instructions and stop at identity, account, beneficiary, or financial confirmation steps.

**Acceptance:** one verified, owner-controlled, eligible payout route with the actual fee and settlement timing recorded. Never bypass country restrictions, identity verification, tax, sanctions, or payment-provider controls.

### Stage 13F — Turn the repeatable service into a product

**Trigger:** at least one funded and completed paid pilot, or three independent qualified buyers describing the same repeated workflow problem, plus measured positive unit economics.

**Work:**
- Turn the proven steps into a reusable brief-to-delivery workflow: intake, audience/offer summary, hooks, script/storyboard, prompt pack, captions/SRT, rights manifest, QA, revision tracking, exports, and handoff.
- Add customer accounts, secure project storage, quotas, audit logs, deletion controls, billing, support, and service-level boundaries only after privacy/security review.
- Evaluate recurring service tiers/subscriptions only when actual repeated use and support costs justify them.

**Acceptance:** buyers repeat or pay for the same workflow; delivery is reproducible; margins account for labor, platform fees, model/media costs, revisions, and support; security and data-handling gates pass.

### Stage 13G — Expand the multi-provider AI ecosystem

**Work:**
- Implement provider adapters only for documented APIs with lawful credentials, user consent, explicit model IDs, rate limits, provider-specific cost caps, timeouts, structured outputs, and evaluation tests.
- Coordinate role-specialized agents through shared task contracts, evidence, state, and disagreement records. Treat consensus as a decision aid, never as proof.
- Add a policy-enforced tool registry, scoped approvals, idempotent external actions, audit trails, durable worker deployment, observability, recovery, and human escalation.
- Add more providers or specialized models only when benchmarks show a measurable quality, latency, cost, reliability, or capability advantage.
- Keep the system cross-platform through supported APIs and browser-based/local clients; avoid tying core business logic to one vendor.

**Acceptance:** measured provider evaluation; repeatable task execution; reliable recovery; default-deny external tools; independently verified outcomes; deployment and security review; transparent operating costs.

### Stage 13H — Broader portfolio and recurring revenue

**Work:** use measured demand to select additional products and channels, such as creator tooling, generative micro-apps, workflow automation, or vertical SaaS. Rank each by real buyer pain, reachability, willingness-to-pay evidence, differentiation, distribution cost, compliance burden, and unit economics.

**Acceptance:** no new vertical is built merely because it is technically interesting; each has buyer evidence, a small test, a stop condition, and measured contribution margin.

## 4. Operating rules for every stage

- Continue research, documentation, coding, local tests, draft preparation, and reversible repository work without requesting routine prompts.
- Do not claim an action, test, deployment, sale, payout, or capability unless a primary artifact or independent result verifies it.
- Do not create accounts as the owner, complete KYC, accept contracts/terms, publish, message buyers, submit proposals, purchase services, spend credits, transfer funds, change payout destinations, or make commitments without explicit action-specific owner approval.
- Do not request or store passwords, OTPs, full bank credentials, card details, buyer personal data, or identity documents in GitHub, prompts, logs, or model context.
- Treat the 10 million VND figure as a possible funding ceiling only, not permission to spend. Default to free/local execution and record zero cost when no cost was incurred.
- Provider/model agreement is not independent validation. Public market signals are not a guaranteed path to the first sale.
- Human intervention should be requested only when an exact owner-only step is reached; identify the action, why it is needed, what account/platform screen or decision is involved, and what safe work can continue meanwhile.

## 5. Next concrete work item

Continue with PR #98: verify the latest source tree and identify the smallest remaining blockers, run the tests locally where possible, and prepare the real portfolio MP4 plus truthful sales materials. Keep the new work focused on completing that existing track. Do not start public outreach, publish listings, buy media credits, or merge an unverified build.


## 6. Video-generation preflight (30 November 2026)

A read-only Higgsfield catalog and credit-estimate check was performed for one 12-second, vertical 9:16 sample. The following are account-context estimates, not fixed public prices; re-quote immediately before any generation:

| Model | Requested sample settings | Estimated cost |
|---|---|---:|
| Grok Video 1.5 Lite | 720p, 12 seconds, 9:16 | 12 credits |
| MAGI-2 | 1080p, 12 seconds, 9:16 | 30 credits |
| Marketing Studio | 720p, 12 seconds, 9:16 | 60 credits |
| Seedance 2.5 | 720p, 12 seconds, 9:16 | 84 credits |

No generation job was submitted and no credits were spent. The connected workspace had 0 credits on the free plan at the time of this check. Its remaining free allowance applied to Genjutsu motion transfer with a supplied driving video, not ordinary text-to-video generation. No trial was started and no plan or credit purchase was made.

**Decision:** use the deterministic local workbench for brief/script/storyboard/prompt/quality and handoff preparation. Do not submit a paid render until the owner explicitly approves the exact credit expenditure or supplies another authorized, commercial-rights-compatible generation path. The lowest quoted model is a cost lead, not a final quality recommendation; it still needs a controlled sample and visual QA before client use.

