# Stage 01 — Market check and product decision

**Research date:** 27 November 2026  
**Project:** AI Business Ecosystem  
**Status:** Completed — desk research only; customer demand remains unverified.

## Executive decision

**Do not deploy or monetize the current TikTok settlement CLI yet.** Keep it as a local prototype and validate a narrower business problem. Do not spend on hosting, ads, model API subscriptions, or a public file-upload workflow at this stage.

The current prototype can summarize a Seller Center settlement export and flag arithmetic inconsistencies. That is not yet a differentiated product: TikTok itself provides the Settled transaction table, Revenue, Fees, Settlement amount, transaction detail, and an XLSX export with Order details, Reports, Withdrawal records, and Fees explanation tabs.

The 2026 changes in fee policies give a credible reason to interview sellers about fee visibility and margin planning. They do **not** prove that sellers want another reconciliation tool.

## Primary evidence

### 1. Seller Center already provides settlement data and export tools

TikTok Shop Vietnam's Seller Center guide documents:
- Finance → Transaction → Settled.
- Order/adjustment ID, settlement date, actual settlement amount, revenue and fees.
- A View Details breakdown of individual revenue and fee components.
- XLSX export with four tabs: Order details, Reports, Withdrawal records and Fees explanation.

Source: https://seller-vn.tiktok.com/university/essay?knowledge_id=2824323762210561&lang=en  
The page is labelled 11 July 2023. Treat it as evidence of the built-in workflow described there, not as proof that every current export layout is unchanged.

### 2. Fee rules changed during 2026 and are category / eligibility dependent

TikTok Shop Vietnam's Transaction Fee guide says a 6% transaction fee applies to orders created after 00:00 on 9 May 2026. It also documents a 1 percentage-point saving for sellers meeting a GMV Max spend-to-GMV condition. The fee base described by TikTok includes customer payment, platform discount and customer order refund.

Source: https://seller-vn.tiktok.com/university/essay?knowledge_id=753295858337537&lang=en  
Page updated 13 October 2026.

TikTok Shop's Platform Commission Fee guide shows category-dependent rates and a rate table effective from 20 October 2026. Seller type and product category matter; tax treatment also depends on the seller's verified tax-code status.

Source: https://seller-vn.tiktok.com/university/essay?knowledge_id=10020195&lang=en  
Page updated 30 September 2026.

TikTok's Seller Fees overview describes different fee families, including platform commission, transaction fee, shipping fee and order-processing fee.

Source: https://seller-vn.tiktok.com/university/essay?knowledge_id=8858869405370113&lang=en  
Page updated 4 August 2026.

### 3. Settlement timing is not one fixed universal interval

TikTok's Vietnam Finance 101 guide (24 July 2026) describes standard settlement as 7 days (D+6+1), express as 3 days (D+2+1), and extended as 15 days (D+14+1). A separate current Payment Settlement page may describe different eligibility-dependent timelines. The product must therefore avoid assuming every seller/order has one universal payout schedule and must use the seller's actual settlement dates and account policy.

Source: https://seller-vn.tiktok.com/university/course?content_id=825773561448193&lang=en&learning_id=8340597593622288

### 4. The problem is visible, but product demand is not proven

The Vietnam Competition Commission reported in May 2026 that it had met sellers on Shopee and TikTok Shop to hear concerns about changes to fixed fees, transaction processing fees and new service fees. It requested further fee explanations from platforms.

Source: https://en.vcc.gov.vn/default.aspx?category_id=3e729e1f-c11c-41a1-abd6-783934675014&do=detail&id=2727f054-0e3b-45d8-817f-c50ff22ad596&page=news

This is evidence of an industry-level concern, not evidence that the specific sellers we target will buy this software.

### 5. A direct Vietnamese competitor already offers broad functionality at a low public price

Fiona AI describes itself as a Vietnamese seller accounting/management tool for Shopee and TikTok Shop. Its own public page advertises connection to shops, profit-after-fees and ad spend, cost-of-goods tracking, settlement reconciliation, Revenue Book support, and Excel/CSV uploads. Its search-indexed pricing page lists Starter at VND 79,000/month on annual billing (or VND 99,000 monthly).

Source: https://fiona.id.vn/

This is vendor-published positioning and pricing, not an independent assessment of product quality or market share. Prices and features may change.

## What this means for the current MVP

The current CLI's simple reconciliation is an **arithmetic consistency check**, not a complete financial audit. It must never claim that TikTok underpaid a seller. Settlement-period boundaries, refunds, reserves, withdrawal timing, adjustments, category-specific fees, seller tax status, and changing fee policies can all affect the interpretation.

The current file parser has not been validated against a real, sanitized Seller Center workbook. A synthetic CSV passing tests is not proof of compatibility with the actual workbook's tabs, formulas, headers, currencies, or period definitions.

## Better hypotheses to test in interviews

Do not choose one before hearing sellers. Test these as competing hypotheses:

1. **Settlement exception review:** Sellers spend meaningful time explaining differences between order-level settled amounts, Reports totals, withdrawal records and available balance; a separate, independent review is valuable.
2. **Fee-change / margin impact review:** Sellers cannot easily quantify the impact of changing transaction and category fees, fee savings eligibility, ads, refunds and shipping on per-SKU contribution margin.
3. **No viable standalone need:** Seller Center, existing spreadsheets, accountants or integrated tools already solve the problem well enough. In that case, stop or pivot.

A more defensible initial offer may be a human-reviewed, productized analysis using seller-sanitized exports, rather than another low-priced SaaS subscription. This is also a hypothesis; validate delivery cost and willingness to pay before offering it.

## Stage 02 validation gate

Proceed to customer validation, not hosted software.

- Interview 10 sellers who actively manage TikTok Shop finance and settlement. Include multiple seller-size bands and product categories.
- Ask about a recent actual reconciliation/fee problem, steps taken, time spent, cash-flow or margin impact, and what they already pay for.
- Do not pitch an AI tool before understanding the current workflow.
- Validate three real Seller Center Finance/Settled workbooks from separate sellers or periods. Seller must remove buyer names, contact details, addresses, bank details and unrelated data first. Keep processing local; do not upload workbooks to an LLM or cloud service.
- Compare output field-by-field with Seller Center's Reports and Fees explanation tabs and the seller's own payout records.
- Obtain two concrete paid-pilot commitments before designing hosted software.
- Stop or pivot if existing tools solve the problem, the issue is infrequent, the file cannot be safely sanitized, or support time destroys the unit economics.

The interview guide is in `docs/SELLER_INTERVIEW_GUIDE_VI.md`; the tracking task is GitHub Issue #2.

## Stage 03 after validation

Only if Stage 02 passes:
- Define one buyer segment and one measurable promised outcome.
- Write a one-page pilot offer and a clear scope boundary.
- Price from measured manual delivery cost and verified willingness to pay; do not anchor only to a competitor's SaaS price.
- Deliver a few paid pilots manually before adding accounts, user authentication, persistent customer file storage, online payments, or automated publishing.
- Have Vietnam privacy, consumer/e-commerce, tax/accounting and contractual obligations reviewed before accepting personal data or launching a hosted service.

## Financial discipline

- Initial cash expenditure remains **0 VND** for this stage.
- Treat the previously mentioned 10,000,000 VND as a potential spending ceiling, not pre-authorization.
- No Railway service, public domain, paid AI provider, ad campaign, subscription or payment integration should be activated before the customer-validation gates pass.
