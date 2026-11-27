# Opportunity 001 — Competitive and fee-policy update

**Checked:** 28 November 2026. This addendum supplements `OPPORTUNITY_001.md`; public prices and platform policies may change.

## Competitive reality — Fiona AI

Fiona's own website currently advertises a broader TikTok Shop/Shopee financial reporting product. Its published pricing lists Starter at VND 79,000/month on annual billing (VND 99,000 on monthly billing), Pro at VND 239,000/month annual billing, and Business at VND 439,000/month annual billing. Fiona advertises integrations, fees, ad spend, cost of goods, per-order settlement and tax-book features. These are vendor claims/prices, not independent quality testing. The site also offers a free trial/sample shop view.

Source: https://fiona.id.vn/ (checked 28 November 2026).

**Implication:** A generic finance dashboard or monthly settlement report is not a defensible wedge. This prototype is much narrower and currently only does offline aggregate export arithmetic. A possible distinction is no-OAuth, local-only second-opinion processing with human explanation, but seller preference for this has not been demonstrated. Do not imply superiority over Fiona or that its data handling is unsafe.

## Current TikTok Shop Vietnam fee-policy context

The official Seller Center transaction-fee guidance, updated 13 October 2026, states:
- the standard Transaction Fee is 6% for orders created after 00:00 on 9 May 2026;
- the transaction fee base is described as Customer Payment + Platform Discount − Customer Order Refund, multiplied by the applicable fee rate;
- from 21 October 2026, Transaction Fee Savings is tiered by the shop's last-30-day Ads take rate: below 4% = 0.0%; 4%–below 7% = 0.5%; 7%–below 10% = 0.7%; 10%–below 15% = 1.0%; 15%–below 20% = 1.2%; and at least 20% = 1.5%;
- the shop's eligibility is updated daily at 07:00 Vietnam time and applies to eligible new orders in the subsequent interval; savings are not cumulative across tiers;
- seller tax registration/verified tax code can affect tax treatment shown on fee invoices.

Official source: https://seller-vn.tiktok.com/university/essay?knowledge_id=753295858337537&lang=en (article updated 13 October 2026).

TikTok's Seller Center also documents that settled exports include transaction ID, order creation date, settlement date, actual settlement amount, revenue and fees, and that sellers can inspect detailed breakdowns in Seller Center. Source: https://seller-vn.tiktok.com/university/essay?knowledge_id=2824323762210561&lang=en.

These policies make transaction-level fee auditing more complex than a single universal percentage. Platform commission varies by product subcategory and seller type; transaction-fee savings depend on shop-level ads take rate and time eligibility. The current CLI does not have the required order-level component fields, historical eligibility data, or seller tax status. It therefore **does not calculate fee correctness or fee-rate eligibility**. It must not call an aggregate revenue-minus-fees difference a fee overcharge, missing payout, or recoverable amount.

## Revised first offer

Offer only a one-off offline aggregate settlement-export second opinion:
- one sanitized Finance / Settled CSV/XLSX file;
- one seller-selected period and one currency;
- aggregate totals, missing-data counts, duplicate-reference counts, and conditional aggregate arithmetic;
- manual explanation of warnings and a clear list of what is not checked.

The report's `analysis_scope` explicitly says transaction-level fee-rate validation, fee recalculation, fee-discount eligibility, and underpayment determination are `not_performed`.

An internal VND 99,000 one-off price hypothesis is included in `PAID_PILOT_BRIEF_VI.md` solely as a test anchor. It is not a market-validated price or public tariff. The competitor's monthly pricing is a warning that willingness to pay for a narrower service may be low. Ask about the seller's real current costs and alternatives first; decline to charge if the parser cannot safely support the file.

## Decision

Continue only with the low-cost customer discovery experiment. Do not deploy a public upload service, buy hosting, enable live paid models, buy subscriptions, or run paid ads. The first revenue gate remains actual qualified buyers, sanitized real exports, manually verified reports, and a completed paid transaction. If sellers already solve this adequately with Fiona, Seller Center or spreadsheets, stop or pivot rather than adding more features.
