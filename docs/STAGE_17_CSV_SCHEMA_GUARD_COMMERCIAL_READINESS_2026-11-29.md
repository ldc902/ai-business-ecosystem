# Stage 17 — CSV Schema Guard commercial-readiness review

**Prepared:** 29 November 2026 (Asia/Ho_Chi_Minh)  
**Branch:** `feat/multi-agent-openai-foundation`  
**Status:** product candidate and sales experiment only. No account creation, public listing, proposal submission, buyer contact, customer file, contract, payout, or revenue is claimed.

## Executive decision

Keep **Set Up a Local CSV Export Change Guard** as the primary first-week offer. It is the most coherent match between an existing executable product, a narrow deliverable, privacy-preserving local execution, and a one-machine setup task. Treat the current **US$39** fixed-scope amount as a price experiment only.

The objective for 29 November–6 December is to obtain one qualified buyer conversation and, if the owner-operated seller account is eligible and a buyer accepts the scope, one genuinely funded fixed-price milestone. It is not responsible to promise a bank deposit in seven days: the marketplace review and payout process is outside the product's control and can take longer.

Do not launch a monthly subscription yet. The current software has no hosted monitoring, accounts, telemetry, automated alert delivery, billing, or customer support console. A recurring plan would currently be a manual service obligation, not a software subscription. First validate the one-time setup and the frequency of recurring CSV changes.

## 1. Product facts verified in the repository

The current `main` branch contains the existing CSV Schema Guard source and the product copy with matching blob `52efd22ea836f91f048b84e93f63758be50581c4`. It is an independent Python 3.11+ command-line package using only the standard library.

Current supported workflow:
1. A human selects and approves a known-good CSV export.
2. `csv-schema-guard baseline` creates a value-free JSON schema manifest.
3. `csv-schema-guard compare` compares a later export with that baseline.
4. Exit code 0 means no configured material drift, 1 means drift was detected, and 2 means invalid input/configuration/output.
5. A local PowerShell or POSIX shell runner can create a timestamped, non-overwriting JSON report for a customer-managed Windows Task Scheduler or cron job.

The tool detects added/removed/reordered columns, heuristic type changes, increased null ratios, row-count shifts, delimiter changes and malformed row widths. It does not infer business correctness, repair data, discover rotating filenames, fetch upstream exports, or send email/Slack/webhook notifications.

**Privacy boundary:** source rows and cell values stay on the local machine. The baseline and report still contain filenames and column names, which can disclose business information; keep these artifacts private. The initial pilot excludes personal/contact, payroll, financial, health, identity, credential and confidential customer data. The product's heuristic scanner is not a sensitive-data classifier.

### Engineering improvement in this stage

The prior baseline builder retained every cell string in per-column lists while calculating type counts. That made auxiliary memory grow with the number of input cells. The feature branch now computes bounded per-column type counters as each CSV record is read. The output contract is intended to remain unchanged:
- same 80% majority threshold and deterministic tie-break;
- same non-empty count and null-ratio definition;
- no source cell values added to the manifest;
- standalone product module copied byte-for-byte from the application module.

A regression test now covers the type threshold, observed non-empty count, null ratio and absence of sample cell values. This is a source-level change until a test runner executes it. Package version is advanced to candidate **0.1.1**; its private distribution workflow builds only after matching changes are merged to `main`. No merge is performed by this stage.

## 2. Offer and price test

**Offer title:** Set Up a Local CSV Export Change Guard

**One-line scope:** Configure one local daily or weekly check that compares one recurring CSV export with a human-approved baseline and saves a private drift report when the file's structure or aggregate quality changes.

**Fixed-scope pilot includes:**
- one CSV schema and one approved baseline;
- one customer-controlled local machine;
- one daily or weekly scheduled command;
- one private JSON report directory;
- one synthetic unchanged/drift acceptance demonstration;
- one short handoff guide and one clarification/revision round.

**Out of scope:** hosted SaaS, multiple feeds/machines, automatic upstream downloads, rotating-file discovery, alerts, API/CRM writes, cleanup, data repair, XLSX, multi-file joins, fuzzy matching and sensitive data processing.

**Price hypothesis:** US$39 for the fixed scope above. Keep this as a test price, not a market-validated rate. Confirm the buyer's environment, work required, platform fee shown for that specific contract, tax status and payout method before accepting the order. If setup requires unsupported remote access or a large amount of bespoke work, decline or renegotiate the scope rather than silently expanding the fixed fee.

### Competitive evidence reviewed 29 November 2026

Public Upwork Project Catalog pages show adjacent CSV services at materially different scopes:
- One listing advertises a US$35 starter for 1,000 rows / 1 sheet / 15 columns, and US$75 / US$120 higher tiers with cleaned data, issue summaries and more extensive reporting: https://www.upwork.com/services/product/admin-customer-support-cleaned-and-validated-excel-or-csv-data-with-a-quality-check-2120529437086360312
- Another advertises US$60 / US$120 / US$180 tiers for cleaned CSVs and auditable change reports, with one-file limits of 1,000 or 5,000 rows depending on tier: https://www.upwork.com/services/product/development-it-a-clean-validated-csv-with-an-auditable-change-report-2113740952289171078
- A repeatable CSV report/validation service is listed at US$99 with a five-day delivery description: https://www.upwork.com/services/product/development-it-a-repeatable-csv-report-with-validation-and-exception-tracking-2113640063952854040

These pages are seller-authored asking prices and advertised scopes, not confirmed sales, conversion rates, customer satisfaction, or evidence that buyers will purchase our offer. These products perform validation/cleaning; CSV Schema Guard monitors structural drift over time. The comparison is directional, not like-for-like. Our positioning should emphasize recurring-export drift detection and private local scheduling, not promise stronger cleaning or richer validation than these competitors.

## 3. International buyer payments and Vietnam payout

A domestic credit/debit card is not itself the same thing as a marketplace payout method. Upwork's current help pages list **Direct to Local Bank in VND for Vietnam**. The published withdrawal fee is US$0.99 per transfer, the Vietnam withdrawal limit is shown as US$11,000, and some receiving banks may impose an incoming fee. The bank-account beneficiary must match the freelancer's verified Upwork name. A new withdrawal method is stated to activate after three days; after it is active, Upwork says local-bank transfers should arrive within four business days. Owner must verify availability and the actual bank form inside their own account before relying on this route.

Official platform references:
- Withdrawal fee, timing and country limits: https://support.upwork.com/hc/en-us/articles/211060578-What-are-the-fees-limits-and-timing-of-Direct-to-Local-Bank-payments
- Direct-to-Local-Bank setup, Vietnam VND listing and name-match requirement: https://support.upwork.com/hc/en-us/articles/211063888-How-to-withdraw-earnings-with-Direct-to-Local-Bank
- Current freelancer service fee: 0–15% per contract, shown before proposal/offer and fixed once the contract begins: https://support.upwork.com/hc/en-us/articles/211062538-Learn-about-the-Freelancer-Service-Fee
- Upwork's Vietnam tax page describes 5% marketplace-facilitator VAT and 2% PIT withheld on individual freelancer earnings, and 10% VAT on taxable fees/purchases from Upwork. This is the platform's description, not personal tax advice; verify the account tax screen and local obligations: https://support.upwork.com/hc/en-us/articles/18523097910675-How-do-Vietnam-taxes-work-for-freelancers-on-Upwork

### Planning-only proceeds calculation for a US$39 contract

Let (f) be the actual freelancer service-fee rate shown for the contract, where (0 le f le 0.15). Under the platform's currently documented individual-freelancer Vietnam tax treatment, and before labour, income tax outside the platform, bank FX, receiving-bank charges, refunds or other costs:

```text
Estimated transfer remainder
= 39 - 39f - 0.10(39f) - 0.05(39) - 0.02(39) - 0.99
= 35.28 - 42.9f USD
```

That is approximately US$35.28 at a 0% service fee and US$28.85 at a 15% service fee. It is not a quote, tax assessment, or profit estimate.

### Why bank receipt is not a safe seven-day promise

For fixed-price and Project Catalog work, Upwork states that the buyer may review submitted work for up to 14 days. After approval/release there is a five-day security hold. Once the balance is available, Direct to Local Bank takes up to four business days; a newly added withdrawal method has a three-day activation period. These steps can extend beyond the first week. A buyer may approve early, but we cannot assume that.

Therefore keep the following events separate:
1. buyer conversation;
2. contract and milestone funded;
3. work submitted and accepted;
4. earnings cleared and available;
5. withdrawal initiated;
6. VND credited to the domestic bank.

The first-week operating target is a funded milestone, not an invented promise that the full payout will reach the bank by 6 December.

## 4. First-week experiment and stop conditions

| Window (Vietnam time) | Safe work | Evidence required |
|---|---|---|
| 29–30 Nov | Owner verifies seller eligibility, legal profile, tax screen and VND local-bank payout option; prepare synthetic demo and scope summary | Seller account and eligible payout route confirmed by the owner; no credentials stored in GitHub/chat |
| 30 Nov–2 Dec | Owner may publish the accurately reviewed Project Catalog listing or personally submit a relevant no-cost/invitation-based proposal | Public listing URL or owner-confirmed proposal receipt; never fabricate a buyer or outreach |
| 2–4 Dec | Handle only genuine enquiries; confirm OS, file shape, schedule, safe data scope and acceptance examples | Written scope and safe-input confirmation |
| 4–6 Dec | Start only after funded fixed-price milestone; fulfil locally in the buyer-approved environment | Funded milestone, unchanged source, reproducible report, buyer acceptance state |
| After 6 Dec | Track review/security hold and actual withdrawal separately | Cleared marketplace balance and actual bank credit, each with dates |

Do not buy Connects, boost proposals, subscribe to Freelancer Plus, buy ads, pay for a runner, or purchase AI credits as part of this experiment. If the account only provides a paid route to acquisition, stop and record that blocker.

Decline the work if it requires sensitive data, a feature outside scope, unsupported remote access, unfunded work, hidden automation, or a claim that a drift warning proves data corruption.

## 5. Owner-only tasks that block market launch

These steps must be performed by the legal account owner; they have not been performed by this repository work:
1. Create or use an Upwork account in the owner's true identity, accept the platform terms and complete any identity/KYC checks.
2. Inspect the actual Vietnam tax form and choose the legally accurate account classification. Do not guess a tax status or enter an unverified business TIN.
3. Check whether Direct to Local Bank (VND) appears in the account and verify the bank's incoming remittance requirements. The beneficiary name must match the verified profile.
4. Personally review and publish any listing, approve every proposal/contract, and communicate with buyers from the owner's authorized account.
5. Ensure the fixed-price milestone is actually funded before any customer work begins.

Do not send account passwords, OTPs, full card/bank credentials, identity documents or tax IDs to GitHub or chat. The AI can prepare copy and technical deliverables, but it cannot become the legal freelancer, complete KYC, accept contracts, or move money.

## 6. Release gates and remaining engineering work

- The product code, baseline fixture, changed fixture, golden JSON report and regression tests exist on `main` at the current base. This branch now carries the 0.1.1 streaming implementation and updated standalone copy.
- New regression definitions are committed but have not been executed in this environment. No local checkout is available, and recent GitHub Actions runs have failed before Python test steps because no runner was allocated. Do not treat that as a passing test or a code-level pytest failure.
- The private wheel/source ZIP workflow is configured on `main` pushes only. A new 0.1.1 private artifact is not claimed until its actual workflow run and artifact are verified. Do not merge this feature branch or change `main` as part of this stage.
- Before buyer delivery, run Python 3.11 and 3.12 tests, build/install the standalone wheel in a clean virtual environment, compare the generated sample report with the golden JSON, and test both unchanged and drift exit codes on the target operating system.
- Continue to keep customer source files, manifests, reports and buyer-specific rules out of GitHub issues, public repositories and model-provider prompts.

## 7. Decision after the first pilot

Only consider a monthly plan after at least one paid setup is delivered and the buyer confirms that the same export is checked repeatedly. Measure support time, number of runs, useful drift alerts, false alarms, renewal intent, hosting/support costs and gross margin first. The current product is a customer-operated local tool, not a hosted SaaS and not an always-on ecosystem agent.

**Revenue is recorded only when the marketplace reports cleared funds; domestic-bank revenue is recorded only when the VND deposit arrives.** A listing, proposal, interview, funded escrow or pending balance is not bank-received revenue.
