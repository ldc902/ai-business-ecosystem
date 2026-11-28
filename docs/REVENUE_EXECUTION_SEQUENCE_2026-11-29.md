# Revenue execution sequence — 29 November 2026

**Decision:** lead with the already-released CSV Schema Guard setup service for the first paid experiment. Continue short-form creative as the next growth lane, but do not market the current helper as an AI video generator. Keep the multi-provider autonomous ecosystem as the long-term platform track.

This decision prioritizes a real, deliverable offer over the most exciting category label. The goal is a funded, bounded pilot and verified customer value—not a guaranteed sale in seven days.

## 1. Primary first-sale offer: local CSV export change-guard setup

### Why this comes first

The CSV Schema Guard is already present on `main`, has a truthful buyer listing and proposal draft, and includes Windows PowerShell and POSIX shell scheduled-runner scripts. Stage 12A records that its package build and smoke test passed, and that the ecosystem's Python 3.11/3.12 CI was green on the earlier merged mainline. This is a stronger release state than the current video work.

The service is deliberately small:
- one recurring CSV export;
- one buyer-approved known-good baseline;
- one local machine and one daily or weekly scheduled run;
- a private, non-overwriting JSON drift-report directory;
- one synthetic drift demonstration and a handoff guide.

It works locally with Python's standard library. It does not upload source CSVs, call an AI provider, modify source data, repair files, fetch exports from third-party systems, send alerts, or interpret business meaning. The initial pilot excludes personal, payroll, health, banking, financial, identity, credential, and confidential customer data.

**Price hypothesis:** US$39 for the fixed one-feed setup. It is not market-validated. The exact scope and buyer acceptance criteria must be agreed before contract start.

### Unit-economics discipline

Use the actual fee shown on the specific marketplace contract. For Upwork, the current research pack records a contract service-fee range of 0–15%; Direct to Local Bank is listed at US$0.99 per withdrawal, subject to the account's displayed terms and possible receiving-bank fees.

At a US$39 contract price, before labour, taxes, refunds, and any other costs:
- with a 0% platform fee and a US$0.99 withdrawal fee: US$38.01;
- with a 15% platform fee and a US$0.99 withdrawal fee: US$32.16.

These are arithmetic scenarios, not expected earnings. Record the actual seller time, platform fee, bank fee, support/rework time, and final VND credit. Do not confuse a funded milestone or platform balance with cleared bank cash.

## 2. Secondary growth lane: short-form creative production

There is a credible category-level demand signal:
- Upwork's October 2026 hiring report says AI Ad Creation contracts grew for three consecutive months and AI Video Ads grew for two consecutive months. Its September report says AI video was the most-searched AI-related marketplace term for that month.
- Fiverr's 2026 business trends data reports strong growth in AI videography and AI UGC video ads, while also showing continuing demand for human editing work.

These sources describe marketplace category activity, not buyer demand for this specific service or proof that our account will win a contract. Upwork's data is marketplace-specific and Fiverr's AI videography category expanded from a relatively new base.

Community reports also warn about acquisition friction: one September 2026 video freelancer self-reported 464 proposals, 67 interviews, six hires, and roughly US$1,183 in Connects over the year. This is a single anecdote, not a market-wide conversion benchmark, but it is enough to reject an unbounded paid-bidding strategy for a new seller. A separate editor discussion described low-budget competition and expectations for more complex motion graphics. Therefore, do not buy Connects, ads, or subscriptions to chase the one-week target. Prefer fixed-scope catalog discovery and only a few highly qualified opportunities if the account provides no-cost proposal capacity.

Comparable service listings also show the competitive bar: public Upwork offerings include CSV cleanup with a cleaned deliverable and change report at a US$50 starter tier, and a text-PDF-to-CSV/JSON extraction service at US$350 for a much larger 100-page scope. These are substitutes/adjacent offers, not direct price comparables for recurring schema-drift setup. The differentiator to test is the recurring local schedule, source-preserving behavior, and drift-specific exit codes—not a claim that the tool replaces full data engineering or data-quality platforms.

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

## 4. International payout without an international card

The planned first route is Upwork Direct to Local Bank (VND), not an international credit card. Upwork's help pages list Vietnam as supported, a US$0.99 withdrawal fee, and usually up to four business days after the method is active; a new method takes three days to activate and the bank-account beneficiary must match the verified seller name. Reconfirm all details inside the actual eligible account and with the receiving bank before relying on it.

- https://support.upwork.com/hc/en-us/articles/211060578-What-are-the-fees-limits-and-timing-of-Direct-to-Local-Bank-payments
- https://support.upwork.com/hc/en-us/articles/211063888-How-to-withdraw-earnings-with-Direct-to-Local-Bank

A local-bank withdrawal route solves receiving funds; it does not automatically solve every marketplace purchase or bid-credit requirement. Do not buy Connects, subscriptions, provider credits, or ads without separate authorization.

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
