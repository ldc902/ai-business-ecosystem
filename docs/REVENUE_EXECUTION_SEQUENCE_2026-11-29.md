# Revenue execution sequence — 29 November 2026

**Governing user intent:** [canonical owner directive, preserved verbatim](FOUNDING_DIRECTIVE_USER_VERBATIM_2026-11-30.md) and its [permanent implementation target](FOUNDING_DIRECTIVE_IMPLEMENTATION_TARGET_2026-11-30.md). This revenue sequence is a subordinate execution plan, not a replacement for the owner's words.

**Decision:** lead with the already-released CSV Schema Guard setup service for the first paid experiment. Continue short-form creative as the next growth lane, but do not market the current helper as an AI video generator. Keep the multi-provider autonomous ecosystem as the long-term platform track.

This decision prioritizes a real, deliverable offer over the most exciting category label. The goal is a funded, bounded pilot and verified customer value—not a guaranteed sale in seven days.

## 1. Primary first-sale offer: local CSV export change-guard setup

### Why this comes first

The CSV Schema Guard CLI is already present on `main` and has a truthful buyer listing/proposal draft. It is a standard-library local tool and has a packaged customer starter-kit draft in PR #108. The POSIX shell runner is documented; the Windows Task Scheduler offer in draft PR #107 is conditional on confirming that the CLI is resolvable in the task's non-interactive environment. Do not promise Windows scheduling until the explicit virtual-environment path has passed a Windows test. The current customer-kit/offer PRs remain unmerged. This is a stronger first-sale release state than the current video work.

The service is deliberately small:
- one recurring CSV export;
- one buyer-approved known-good baseline;
- one local machine and one daily or weekly scheduled run;
- a private, non-overwriting JSON drift-report directory;
- one synthetic drift demonstration and a handoff guide.

It works locally with Python's standard library. It does not upload source CSVs, call an AI provider, modify source data, repair files, fetch exports from third-party systems, send alerts, or interpret business meaning. The initial pilot excludes personal, payroll, health, banking, financial, identity, credential, and confidential customer data.

**Price hypothesis:** US$39 for the fixed one-feed setup. It is not market-validated. The exact scope and buyer acceptance criteria must be agreed before contract start.

### Fresh marketplace price snapshot (29 November 2026)

Current public Upwork Project Catalog examples show:
- **US$35** for a local Python script checking one CSV up to 50,000 rows, with a validation report and README; listed delivery is three days.
- **US$59** for a fixed CSV validator to check a file before replacing an existing dataset; the listing explicitly excludes scheduling, remote installation and upstream retrieval.
- **US$99** for a repeatable CSV quality check with an exception report and Python tool, up to 10,000 rows.
- **US$25** for a one-time CSV cleanup of up to 1,000 rows and 15 columns with five agreed rules.

These are seller asking prices and listed scopes, not completed-sale prices, order volumes or conversion evidence. The US$39 hypothesis should therefore be distinguished from commodity cleanup: it pays for one buyer-approved baseline, setup of one recurring local daily/weekly monitor, non-overwriting reports, a synthetic drift test and handoff. Do not promise a full ETL pipeline, repair, alerts or a hosted monitoring service.

Sources:
- https://www.upwork.com/services/product/development-it-a-python-script-to-validate-csv-files-and-report-duplicate-records-2123156077911001262
- https://www.upwork.com/services/product/development-it-a-python-script-to-validate-csv-files-before-replacing-existing-data-2125222576178987440
- https://www.upwork.com/services/product/development-it-a-repeatable-csv-quality-check-with-an-exception-report-and-python-tool-2108275311509536466
- https://www.upwork.com/services/product/development-it-a-cleaned-csv-file-with-a-change-log-and-flagged-data-issues-2113251160452340760

### Unit-economics discipline

Use the actual fee shown on the specific marketplace contract. Upwork currently publishes a 0–15% freelancer service fee per contract. For an individual freelancer in Vietnam, Upwork's published tax guidance currently describes 5% marketplace-facilitator VAT and 2% PIT withholding on earnings, plus 10% VAT on taxable Upwork purchases/service fees. The 5%/2% earnings treatment may differ for a business that supplies a qualifying VAT-registered TIN; the actual tax screen and local obligations must be checked by the account owner.

For a US$39 gross contract, a planning-only individual-account scenario is:
- platform fee (f): 0–15% of US$39;
- VAT on Upwork's service fee: 10% of that fee;
- marketplace VAT and PIT: 5% and 2% of US$39 under the current individual-freelancer guidance;
- Direct to Local Bank withdrawal: US$0.99, plus possible receiving-bank/FX costs.

Estimated remainder before labour and any other local tax/cost obligations:
`39 - 39f - 3.9f - 1.95 - 0.78 - 0.99`
where (f) is the service-fee fraction. This is approximately US$35.28 at 0% service fee and US$28.85 at 15%. It is an estimate, not tax advice or a guaranteed net payout.

Record actual seller time, displayed platform fee, tax withholding, bank/FX fee, support/rework time and final VND credit. Do not confuse a funded milestone, accepted delivery, pending platform balance, withdrawable funds and a completed bank credit.

## 2. Secondary growth lane: short-form creative production

There is a credible category-level demand signal:
- Upwork's October 2026 hiring report says AI Ad Creation contracts grew for three consecutive months and AI Video Ads grew for two consecutive months. Its September report says AI video was the most-searched AI-related marketplace term for that month.
- Fiverr's 2026 business trends data reports strong growth in AI videography and AI UGC video ads, while also showing continuing demand for human editing work.

These sources describe marketplace category activity, not buyer demand for this specific service or proof that our account will win a contract. Upwork's data is marketplace-specific and Fiverr's AI videography category expanded from a relatively new base.

Community reports also warn about acquisition friction: one September 2026 video freelancer self-reported 464 proposals, 67 interviews, six hires, and roughly US$1,183 in Connects over the year. This is a single anecdote, not a market-wide conversion benchmark, but it is enough to reject an unbounded paid-bidding strategy for a new seller. A separate editor discussion described low-budget competition and expectations for more complex motion graphics. Therefore, do not buy Connects, ads, or subscriptions to chase the one-week target. Prefer fixed-scope catalog discovery and only a few highly qualified opportunities if the account provides no-cost proposal capacity.

Comparable service listings also show the competitive bar: public Upwork offerings include CSV cleanup with a cleaned deliverable and change report at a US$50 starter tier, and a text-PDF-to-CSV/JSON extraction service at US$350 for a much larger 100-page scope. These are substitutes/adjacent offers, not direct price comparables for recurring schema-drift setup. A live snapshot of Upwork Project Catalog on 29 November 2026 found a $35 starter for up to 1,000 rows/15 columns, $39 for a single-file cleanup, $45 for a repeatable validation/cleanup script, $60 for a traceable CSV change report, and $60 for clean/validated CSV with audit trail. Broader workflow services were listed much higher ($95 starter to $425 advanced), but include broader automation and workflow scope. These are seller asking prices, not verified completed-sale prices or evidence of order volume.

The $39 setup hypothesis should therefore stay at the low end for a very narrow first job: one CSV schema, one known-good baseline, one machine, one scheduled monitor and one synthetic acceptance test. Do not compete on generic cleaning. The differentiator to test is recurring local structural-change monitoring, source-preserving behavior, a private non-overwriting drift report, and precise exit codes—not a claim that the tool replaces full data engineering or data-quality platforms.

### Our actual capability boundary

- Stage 13B `short-video-pack` is a deterministic, standard-library-only brief-to-planning-pack generator. It produces hooks, script, storyboard, SRT, prompt templates, rights register, QC checklist, and manifest. It does not generate media or call an LLM.
- The local motion-graphics renderer is in separate PR #98. It creates silent, template-based motion graphics from buyer-supplied still images; it is not AI footage, image generation, voice generation, or music generation.
- PR #98 is not merged. Its current-head renderer changes have not passed CI or fresh visual QC because GitHub Actions has not allocated runners.
- PR #101's current branch has the planning helper and multi-agent foundation, not an integrated, production-verified generative-media provider.

Therefore, **do not publish an AI-generated-video offer or promise generative scenes today**. The near-term creative offer is a motion-graphics edit from buyer-supplied stills, and it remains gated on PR #98's integration, current-head tests, and visual QC. A genuinely generative AI-video add-on comes later, only after a licensed provider adapter, account authorization, per-client data-transfer consent, provider-side/application spend limits, and commercial-rights review exist.

### Market research references

- Upwork, October 2026 Monthly Hiring Insights: https://www.upwork.com/research/upwork-monthly-hiring-insights-october-2026
- Upwork, September 2026 Monthly Hiring Insights: https://www.upwork.com/research/upwork-monthly-hiring-insights-september-2026
- Fiverr, 2026 Business Trends Index: https://www.fiverr.com/resources/guides/reports/business-trends-index-june-2026/
- Fiverr, AI Skills in Demand 2026: https://www.fiverr.com/resources/guides/business/ai-skills-in-demand
- Community-reported Upwork video acquisition funnel (anecdotal): https://www.reddit.com/r/UpworkOfficial/comments/1wgb7li/6_hires_from_67_interviews_in_a_year_video/
- Public CSV cleanup service substitute: https://www.upwork.com/services/product/development-it-clean-standardized-csv-excel-or-json-data-with-a-change-report-2120956884215987805
- Public PDF-to-structured-data adjacent service: https://www.upwork.com/services/product/development-it-structured-json-or-csv-data-extracted-from-your-pdf-documents-2123749010737514670

## 3. First-week commercial sequence

1. **Prepare:** use the existing CSV Schema Guard product, listing, proposal, sample fixture, and setup acceptance checklist. No new code feature is needed for the first offer.
2. **Seller activation (owner-only):** the owner creates or verifies the seller profile, completes KYC/tax steps, accepts platform terms, and verifies a local-bank payout method through the platform's secure account interface.
3. **Publish (owner-only):** review and publish the CSV Schema Guard listing with its exact limitations and price hypothesis.
4. **Acquire (owner-approved):** identify a small number of relevant, current jobs; prepare tailored proposals and let the owner approve and submit them. Do not mass-message or scrape.
5. **Contract:** require an in-scope funded fixed-price milestone before beginning.
6. **Fulfil:** use synthetic fixtures for the demo. For a real buyer, keep files on the buyer's device and do not place their data in GitHub, chat, or an AI provider.
7. **Close:** record buyer acceptance, cleared platform balance, withdrawal, and actual VND bank credit as different events.

A one-week paid contract is a stretch target. Account verification, marketplace discovery, buyer response, contract funding, acceptance, and withdrawal clearing are external dependencies. No sale or payout is claimed.

## 3A. Marketplace economics and proposal spend controls

Current Upwork Help Center information (checked 29 November 2026):
- Connects cost US$0.15 each; the job post shows the base requirement, which can change while the job is open. Boosting is optional and never part of our default acquisition plan.
- A proposal does not guarantee views, interviews, an offer or a hire. Invitations can be answered without using Connects, but some new seller accounts must still make a qualifying Connects purchase or join Freelancer Plus before any marketplace proposal can be submitted.
- Freelancer service fees range from 0% to 15% per contract; the actual rate is displayed before proposal submission/offer and fixed when the contract begins.
- Upwork's current Vietnam tax guidance describes 5% marketplace-facilitator VAT and 2% PIT withholding for individual freelancers, and 10% VAT on taxable Upwork purchases/service fees. A qualifying VAT-registered business account may have different treatment.
- Fixed-price money is not revenue until the funded milestone is released, any applicable security/clearance period ends, and a withdrawal actually reaches the bank.

Therefore the first-week acquisition budget is **US$0 by default**. Do not buy Connects, boost proposals, subscribe to Freelancer Plus, or run ads without the owner's explicit spend authorization. Prioritize marketplace catalog/listing discovery and legitimately no-Connect invitation/direct-offer opportunities where the seller account is eligible. If the account cannot submit proposals without a qualifying purchase, report that as a seller-onboarding blocker and do not spend automatically.

Official references:
- Connects price and new-account qualification rules: https://support.upwork.com/hc/en-us/articles/211062898-About-Connects-costs-uses-balances-and-expiration
- Freelancer fee (0%–15%): https://support.upwork.com/hc/en-us/articles/211062538-Learn-about-the-Freelancer-Service-Fee
- Proposal submission and any identity verification prompt: https://support.upwork.com/hc/en-us/articles/211062998-How-to-submit-a-proposal-on-Upwork

## 4. International payout without an international card

The planned first route is Upwork Direct to Local Bank (VND), not an international credit card. Upwork's current help pages list Vietnam as supported, a US$0.99 withdrawal fee, and an expected arrival within four business days after setup. A newly added method takes three days to activate; the bank-account beneficiary must match the verified seller name. The page currently lists a Vietnam withdrawal limit of US$11,000. Reconfirm the amount, fees, bank details and eligibility inside the actual account and with the receiving bank before relying on it.

This gives a legitimate route to receive marketplace earnings into a domestic VND bank account; the account needs a bank payout method, not merely a local payment card. It does not automatically solve purchases or bid-credit requirements on the marketplace.

- Fees/limits/timing by country: https://support.upwork.com/hc/en-us/articles/211060578-What-are-the-fees-limits-and-timing-of-Direct-to-Local-Bank-payments
- Set up Direct to Local Bank; new method activation and beneficiary name match: https://support.upwork.com/hc/en-us/articles/211063888-How-to-withdraw-earnings-with-Direct-to-Local-Bank
- Vietnam tax treatment: https://support.upwork.com/hc/en-us/articles/18523097910675-How-do-Vietnam-taxes-work-for-freelancers-on-Upwork

A local-bank withdrawal route solves receiving money; it does not automatically solve every marketplace purchase or bid-credit requirement. Do not buy Connects, subscriptions, provider credits or ads without separate authorization.

## 5. Longer-term ecosystem sequence

After the first commercial experiment has real evidence:
1. Integrate and verify the motion-graphics renderer and measure fulfilment time.
2. Connect a licensed generative-media provider with exact buyer consent, rights checks, cost caps, and human QC.
3. Complete the multi-provider model registry and role-based router for OpenAI, Groq, DeepSeek, and other justified providers.
4. Deploy the bounded agent runtime only after evaluation, isolated execution, audit logging, and owner controls are verified.
5. Add CRM, product catalogue, fulfilment, invoicing, refund and revenue-ledger capabilities behind permissioned business workflows.
6. Expand products and channels only when customer evidence and contribution margins justify them.

## 6. Human checkpoints — notify, do not impersonate

The owner must complete seller identity/KYC, account terms, tax and payout setup, public listing publication, proposal approval/submission, contract acceptance, and any financial authorization. Never store passwords, OTPs, identity documents, card data, or full bank details in source code, issue trackers, or chat.

The system may research, write drafts, compare evidence, prepare product assets, test local code, and recommend the next action. It must not impersonate the owner, bypass platform rules, make purchases, authorize spending, sign contracts, or move money.


## 7. Generative-video integration reality check (29 November 2026)

A connected Higgsfield creator workspace is visible through this ChatGPT session, but it currently reports the Free plan, **0 paid credits**, one Genjutsu motion-transfer free generation (which requires one source/driving video plus at least one subject image), and no Marketing Studio product assets. That free allowance is not a general text-to-video or product-ad credit. No generation job has been submitted.

The connected Higgsfield web generation interface quoted a 12-second silent 720p 9:16 Seedance 2.5 text-to-video request at **84 creator credits**. This quote is not an API USD price, and the creator-plan credits and API balance are separate billing products.

Higgsfield's official API is a developer product with separate pay-as-you-go USD balance; its current docs state a minimum $5 top-up and a price-estimate endpoint. The public API catalog lists Seedance 2.5 from US$0.118 per output second, depending on mode, resolution, audio and reference inputs. At the starting rate, a 12-second output is approximately US$1.42 before any additional processing or output revisions; this is a rough lower bound, not the exact cost of the quoted creator-workspace job. A 12-second MAGI-2 clip is documented at US$0.08/second (US$0.96) in the current API documentation, while its output resolution is 1080p only and audio is generated with it. Exact quote-before-submit must be used for every job.

### Integration route

- Treat the current Higgsfield ChatGPT connector as an operator-facing production tool, not yet as an API credential that the user's own repository can call.
- To embed true generation into the ecosystem, use the official Higgsfield API and store the API key only in the deployment's secret manager. Never put it in code, GitHub issues, PRs, buyer data, or this conversation.
- Build a provider-neutral media adapter behind the same reservation/grant/reconciliation gate as Stage 14 and issue #103. A model's quoted cost is preflight only; every generation needs an atomic budget reservation before submission, a status poll, settlement from actual API usage, and a durable media asset record.
- Add an approved-client brief and a rights register before any reference media is uploaded. Do not send buyer source material to a provider without explicit per-client data-transfer permission.
- Require human approval for product claims, identity/likeness, voice, music, final QC and publication. Do not claim guaranteed views/conversions.
- Keep `Marketing Studio` one-click workflow and `Seedance 2.5` raw generation as separate adapters/recipes. Marketing Studio needs registered compatible product and optional avatar/hook/settings assets; the current workspace has no registered products.
- A commercial-use claim is not a blanket license to use third-party trademarks, likenesses, music or source media. Higgsfield's terms state output ownership/commercial use is allowed, but customer/source asset rights must still be confirmed.

Official references:
- Higgsfield API and separate US-dollar billing (minimum top-up US$5): https://higgsfield.ai/creator-hub/help-center/integrations/what-is-the-higgsfield-api
- Official API pricing catalog: https://open.higgsfield.ai/pricing?tab=videos
- Seedance 2.5 API reference: https://open.higgsfield.ai/models/bytedance/seedance-2.5/text-to-video/api-reference
- MAGI-2 API reference: https://open.higgsfield.ai/models/sand/magi-2/text-to-video/api-reference
- Higgsfield commercial-use/ownership guidance: https://higgsfield.ai/creator-hub/help-center/account/who-owns-my-generations-and-can-i-use-them-commercially

**Decision:** keep CSV Schema Guard as the first-sale pilot. Treat a true generative-video add-on as a near-term second product once the provider-neutral cost gate, a buyer-authorized product asset set, and an authorized API balance are present. Do not start an account trial, add credits or submit a video job automatically.

## 8. Dropmax (`dropmax.io`) due-diligence decision

The user's "dropmaxIO" reference appears to match Dropmax, an AI-assisted dropshipping platform. The current due-diligence review is recorded in `docs/DROPMAX_DUE_DILIGENCE_2026-11-29.md`.

**Decision: defer; no subscription, store, credit purchase or payment method will be created for the first-week sprint.** The published Dropmax Terms say payments use Stripe Connect for seller payouts; Dropmax's refund policy says payments are final and non-refundable except where law requires or to correct a billing error. Its shipping destinations are limited to selected countries, excluding Vietnam as a shopper destination. Stripe's global list also does not currently include Vietnam as a supported merchant country, so seller onboarding and payout to a Vietnam-resident operator are materially uncertain. This is not proof that Dropmax can never work; written confirmation of Vietnam seller/payout eligibility is required before it can be reconsidered.

Dropmax also has a recurring subscription and an order fee. The vendor's published content says it does not guarantee sales. The current CSV Schema Guard service is the lower-risk, deliverable first experiment.

