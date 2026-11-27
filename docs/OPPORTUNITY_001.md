# Opportunity 001 — Marketplace Settlement Reconciliation for Vietnamese Sellers

**Status:** evidence-backed hypothesis; not yet customer-validated  
**First channel:** TikTok Shop Vietnam seller-export files  
**Prototype:** local-only XLSX/CSV reconciliation CLI  
**Version introduced:** 0.3.0

## Executive decision

Test a narrowly scoped, hands-on marketplace settlement reconciliation service before building a broad seller analytics SaaS product.

The first promise is modest: turn the seller's own Seller Center finance export into a clear summary of settled amounts, reported revenue, reported fees, missing/duplicate transaction references, and any arithmetic difference under an explicitly stated fee-sign convention.

This is not yet a profit calculator, bookkeeping system, tax tool, or claim that a marketplace underpaid the seller. Cost of goods, advertising spend, off-platform expenses, tax treatment, settlement holds, reserves and business-specific accounting may be absent from the export.

## Evidence collected — updated 28 November 2026

### 1. Sellers report pressure around costs and operational visibility

Milieu Insight's December 2025 study surveyed 300 Vietnamese online sellers. Its published summary reports operating costs as a challenge for 55%, global competition for 45%, policy/regulatory uncertainty for 40%, and logistics challenges for 33%. Nearly one-third of respondents processed more than 100 orders per month. Although 40% said they use platform AI features, only about one in five said analytics or automation was meaningfully useful. This is a directional study of 300 sellers, not proof that all Vietnamese sellers have the same needs.

Source: https://www.prnewswire.com/apac/news-releases/vietnams-young-e-commerce-sellers-are-scaling-fast-but-rapid-growth-outpaces-ecosystem-support-new-milieu-insight-study-302639846.html

### 2. Vietnamese small businesses already invest in technology, but the product must show an outcome

CPA Australia's 2025–2026 Vietnam market summary reports that 76.1% of surveyed Vietnamese small businesses said technology investment improved profitability; 42% identified CRM software as their largest technology investment in 2025; and 41% identified AI as the technology they invested in most heavily. The summary also reports that 59.7% lost time and/or money due to a cybersecurity incident in the prior 12 months and 51.9% sought advice from IT consultants/specialists. The country-level respondent count is not stated in the market summary, so these results are treated as directional evidence rather than a precise market estimate.

Source: https://www.cpaaustralia.com.au/-/media/project/cpa/corporate/documents/tools-and-resources/business-management/small-business-survey/2025-2026-market-summaries/vietnam---full-summary.pdf

### 3. The seller-export workflow exists

TikTok Shop's Vietnam Seller Center help material documents exporting settled transactions to XLSX. Its settled-transactions table describes Order/adjustment ID, order creation date, settlement date, settlement amount, revenue and fees. It describes the export as having Order details, Reports, Withdrawal records and Fees explanation tabs. A separate Vietnam Seller Center article updated 9 March 2026 documents downloadable PDF invoices and order-level Excel invoice-supporting details, with expense type, invoice amount, tax rate, tax amount, net amount and currency fields.

Sources:
- https://seller-vn.tiktok.com/university/essay?knowledge_id=2824323762210561&lang=en
- https://seller-vn.tiktok.com/university/essay?knowledge_id=10018521&lang=en
- https://seller-vn.tiktok.com/university/essay?knowledge_id=885076015728386&lang=en

These official help articles establish that downloadable reports exist; they do not prove that the current export layout is identical for every seller account or that every finance issue is visible in the exported data. The parser therefore fails closed when it cannot identify known headers and still needs verification against a real, appropriately sanitized export.

## Target customer hypothesis

Start with TikTok Shop Vietnam sellers who:
- handle roughly 100+ orders per month;
- export settlement/finance files at least monthly;
- currently reconcile payout and platform fees manually or with ad-hoc spreadsheets;
- can provide a finance-only export with customer names, phone numbers, email addresses and delivery addresses removed.

The 100-order threshold is a testable segment hypothesis informed by the 300-seller survey; it is not a proven eligibility criterion.

## Initial offer hypothesis

**One-off offline settlement-export second opinion (not an audit)**

1. The seller downloads one Finance / Settled export from their own Seller Center account and creates a finance-only copy.
2. The seller removes buyer/customer/contact/delivery columns, bank details, tax/identity identifiers, and unrelated sheets before sharing. The prototype rejects common PII headers and processes locally, but the operator must inspect the workbook first.
3. The analyzer reports aggregate actual settlement, reported revenue/fees where present, missing data, duplicate-reference counts, and an arithmetic difference only when the file's fee-sign convention is consistent.
4. A human reviewer checks the aggregate results and relevant fee explanations/invoice supporting details. The tool does not recalculate individual fee rates, savings eligibility, or prove underpayment.
5. The seller receives one clearly scoped operational report and explanation. Accounting, tax, audit and legal conclusions are out of scope.

Do not market this as a fee audit or a promise to recover money. The current parser's machine-readable `analysis_scope` explicitly labels fee-rate validation, transaction-level fee recalculation, discount eligibility validation, and underpayment determination as `not_performed`.

### MVP currently implemented

- Local command-line analyzer for .xlsx and .csv settlement exports.
- Header matching for documented English labels and selected Vietnamese equivalents.
- Exact decimal arithmetic for monetary totals.
- Formula inference only when fee signs are consistent and all required amounts are numeric; machine-readable scope now states that transaction-level fee-rate validation is not performed.
- Duplicate ID count, missing amount/ID checks, mixed-currency warnings, and a 25 MB / 200,000-row safety cap.
- No raw order/adjustment IDs in the report; no source workbook or database persistence by the analyzer.
- Files with common buyer contact/address columns are rejected. This is header-based screening, not a complete PII detector; the operator must inspect the export before processing.
- Synthetic sample data and automated tests; no real seller workbook has yet been validated.

Example command after installing the project:

    ai-ecosystem-reconcile examples/tiktok_settlement_synthetic.csv --currency VND

The sample is fictional. Its 315,000 VND actual settlement equals 350,000 VND reported revenue minus 35,000 VND reported fees under the example's positive-fee convention. This is not a forecast or a customer result.

## Why not build a generic AI analytics dashboard first?

The Milieu study suggests that sellers already encounter platform AI features, while only around one in five respondents find analytics or automation meaningfully useful. The first differentiator should therefore be a specific, human-checkable financial outcome rather than another dashboard or generic AI assistant. The initial workflow uses no LLM at all; deterministic arithmetic is safer for financial totals. An LLM may later explain already-verified results, but must never invent or independently calculate money amounts.

## Commercial model to test

Start as a one-off productized service, not recurring SaaS. Do not publish a price before buyer discovery. The internal pilot brief tests VND 99,000 for one supported export, with VND 149,000/199,000 only as later scope-dependent hypotheses; none is validated willingness to pay. The competitor Fiona advertises a broader integrated product from VND 79,000/month annual billing or VND 99,000/month monthly billing, so a manual second opinion must demonstrate a specific reason to pay rather than compete on feature count. See `PAID_PILOT_BRIEF_VI.md`.

## Customer validation plan

1. Interview 10 sellers in the target segment about their monthly settlement workflow, how long it takes, what they cross-check, what they miss, and what they currently pay an employee/accountant to do.
2. Ask to observe a redacted/finance-only export workflow; do not collect seller passwords or access their account directly.
3. Run the local analyzer on at least three real but sanitized sample exports from distinct accounts and periods. Validate every supported column against Seller Center's official Fees Explanation tab.
4. Produce two or three manually reviewed pilot reports. Measure processing time, exceptions found, false-positive variance flags, and whether the seller takes a resulting action.
5. Seek at least two paid pilots before building a hosted dashboard or paid infrastructure.

### Kill or revise criteria

- Fewer than 3 of 10 interviewed sellers describe a recurring reconciliation problem worth solving.
- Sellers cannot obtain a stable finance export or the export lacks fields needed for a useful reconciliation.
- More than 10% of tested files require manual column remapping or produce unexplained false-positive variances after the parser has been calibrated.
- Fewer than 2 of the first 10 qualified prospects agree to a paid pilot after seeing a sample result.
- Human review and support costs exceed the amount sellers are willing to pay.

These thresholds are experiment design choices, not external market facts.

## Privacy, security and regulatory guardrails

- The prototype is local-only. It does not upload files to AI provider APIs, store workbooks in the SQLite application database, or send reports to third parties. The analyzer only uses a small set of known finance columns; it does not claim to automatically discover every possible sensitive field.
- Use finance settlement and invoice-supporting exports only. Do not process buyer names, phone numbers, emails, full addresses, bank account numbers, identity documents or order-level chat data in the initial pilot.
- Order/adjustment IDs are omitted from reports; duplicate counting happens in memory only.
- The Vietnamese Law on Personal Data Protection No. 91/2025/QH15 and Decree 356/2025/ND-CP both took effect on 1 January 2026. If the service later handles personal data or sends it to foreign model/cloud providers, the roles, purposes, processing contracts, cross-border transfer obligations, impact assessments and retention/deletion processes must be reviewed before launch.
- The Law on E-commerce No. 122/2025/QH15 took effect on 1 July 2026 and contains a chapter on organizations providing e-commerce support services. Whether this specific report service falls within any registration, reporting or other support-service obligations requires a Vietnam-qualified legal review; this memo does not make that legal classification.
- Never use the generated payout variance as proof of marketplace wrongdoing or as a tax declaration. Refer accounting and tax questions to qualified professionals.

Primary legal references:
- Government portal — Law No. 91/2025/QH15 on Personal Data Protection: https://vanban.chinhphu.vn/?docid=214590&pageid=27160
- Government portal — Decree No. 356/2025/ND-CP: https://vanban.chinhphu.vn/?docid=216387&pageid=27160
- Vietnam Government News — Law on E-commerce: https://en.baochinhphu.vn/viet-nams-law-on-e-commerce-111260825143234285.htm

## Decision

Proceed with the offline prototype and seller interviews. Do not deploy a public upload service, activate paid AI models, buy subscriptions, or collect real customer datasets yet. Revisit the product direction after real export validation and the first paid pilot.
