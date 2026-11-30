# Stage 19 — Dropmax.io dropshipping and AI-video due diligence

**Research checked:** 30 November 2026  
**Decision:** research candidate only; do not subscribe, create an account, connect a card, activate a store, publish products, or place orders without owner review.

## What Dropmax appears to sell

The official website describes a hosted dropshipping workflow that finds product candidates, builds a store, provides ready-to-post product video clips, supports supplier fulfillment, and displays sales analytics. The plans advertise different store, product, and clip allowances.

Official sources:
- Product/plan overview: https://dropmax.io/
- Terms of service (last updated 17 October 2026): https://dropmax.io/terms
- Shipping and delivery (last updated 24 November 2026): https://dropmax.io/shipping
- Privacy policy: https://dropmax.io/privacy
- Official cost explainer (4 October 2026): https://dropmax.io/blog/dropshipping-with-no-money

## Verified operating and cost conditions

The current official Terms of Service state:
- Dropmax is operated by Dropmax LLC.
- Each store is operated by an independent seller; that seller is the seller of record and is responsible for products, customers, fulfillment, shipping, delivery, and applicable compliance.
- Dropmax does not guarantee sales, earnings, or results.
- Subscriptions are billed in advance and renew automatically until canceled.
- Payments are described as final and non-refundable.
- Dropmax Payments is powered by Stripe; Stripe processes checkout and subscription charges, and Stripe Connect handles seller payouts.

The official cost explainer additionally states:
- Dropmax charges an 8% platform fee per order.
- Payment processing fees are additional.
- Product and fulfillment costs are separate.
- A seller may need cash available to pay fulfillment before a payout arrives.
- A low-cost start is not literally zero-cost; subscription, fulfillment, payment processing, returns/refunds, taxes and marketing must be considered.

The official shipping page lists delivery destinations for stores in the United States, Canada, United Kingdom, Ireland, Australia, New Zealand and many European countries. Vietnam is not among the listed shopper delivery destinations. This fact does **not** establish where sellers may reside or whether a Vietnam-based seller can complete Stripe Connect onboarding or withdraw proceeds to a Vietnamese bank.

The public plan page's extracted price text is difficult to parse reliably. Exact current plan cost, taxes, included limits, cancellation effect, payout fees, eligibility and any additional platform fee must be checked in the live checkout and account terms before any purchase. Do not treat promotional or marketing price text as a verified total cost.

## Vietnam-specific gate

No official evidence reviewed here establishes that a person resident in Vietnam can open a Dropmax seller account, pass the required Stripe Connect identity/business verification, and receive payouts to their own Vietnamese bank account. This must be confirmed directly with Dropmax and Stripe before treating Dropmax as a usable revenue channel.

A domestic-only debit card does not itself solve or disprove seller payout eligibility. Seller onboarding, the accepted payment method for the subscription, Stripe Connect availability, payout currency, settlement destination, and any currency-conversion costs are separate checks.

## Unit economics before spending

For each fulfilled order, model contribution before tax as:

\[
\text{Contribution} = P - C - S - 0.08P - F - R - A
\]

Where:
- \(P\): customer selling price;
- \(C\): supplier/product cost;
- \(S\): shipping and fulfillment cost;
- \(0.08P\): platform fee stated by Dropmax's cost explainer;
- \(F\): payment-processing and payout fees;
- \(R\): expected refunds, chargebacks, replacements and other return costs;
- \(A\): customer acquisition/ad cost allocated per order.

Fixed subscription, store/domain, tax, and any currency conversion should then be included when calculating monthly net profit. A positive gross markup alone is not enough. No product, supplier, demand, shipping-time, return-rate, or customer-acquisition data have been verified for this project, so no profit forecast is justified.

## Commercial decision

**Not the first-week cashflow priority.** Dropmax adds subscription, order-fulfillment, customer-service, return, payout-eligibility, and customer-acquisition dependencies before a sale becomes realizable cash. The service's own terms disclaim guaranteed earnings and place seller-side responsibilities on the store owner.

Near-term priority remains the already-built, local-first CSV Schema Guard setup offer because it requires no inventory, ad spend, paid model calls, or buyer-data upload to a provider. Dropmax can be reconsidered after:
1. Vietnam seller and Stripe Connect eligibility are confirmed in writing.
2. Exact recurring and per-order charges are captured from the actual checkout.
3. A sample product's supplier invoice, fulfillment times, destination coverage, return terms and product rights are verified.
4. A conservative order-level contribution model remains positive after all variable and allocated fixed costs.
5. A small, owner-approved validation experiment has a hard spend ceiling and a stop condition.

## Human-only actions

The owner must approve and perform account creation, KYC/business verification, accepting the terms, subscription/payment setup, product/store publishing, ad spending, supplier commitments, customer support commitments, refund decisions, and payout setup. Do not put card details, passwords, OTPs, identity documents or bank credentials in GitHub or chat.

This assessment is not legal, tax, financial, or investment advice. Official pages can change; reconfirm every condition in the seller account before relying on it.
