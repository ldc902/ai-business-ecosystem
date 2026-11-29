# Dropmax due diligence — 29 November 2026

**Reference interpreted:** the charter's "dropmaxIO" appears to refer to [Dropmax](https://dropmax.io/), an AI-assisted dropshipping service.  
**Decision:** defer. Do not create a store, subscribe, pay for credits, connect a payment method or upload product/customer data in the first-week revenue sprint.

## 1. What the service says it does

Dropmax describes an automated product-finding/store-building/video workflow and hands-off fulfilment. Its public pricing page currently displays Basic, Professional and Expert tiers (discounted monthly prices shown as $28.99, $42.99 and $99.99, respectively; confirm the actual amount, renewal and taxes at checkout). The product's own content also describes an 8% platform fee per order in addition to payment processing and product/fulfilment cost.

These are vendor descriptions, not verified sales or earnings. Dropmax's terms explicitly state it does not guarantee sales or results and that the user remains responsible for the store, products, customers and legal compliance.

## 2. Vietnam-specific payment and fulfilment risk

- Dropmax's terms say Dropmax Payments uses Stripe for subscription charges, shopper checkout and seller payouts through Stripe Connect.
- Stripe's public Global Availability page lists supported merchant countries; Vietnam is not on the current list (checked 29 November 2026). Stripe says payments are not yet supported for businesses outside supported countries. This is a material payout/onboarding issue for a Vietnam-resident seller.
- Stripe documentation says cross-border Connect payouts require both the platform and connected accounts to be in supported countries; a Global Payouts product is a separate flow with separate legal/compliance requirements. Do not assume that a domestic Vietnamese bank account can be used as a Dropmax seller payout destination.
- Dropmax's shipping policy lists the United States, Canada, the UK, Ireland, Australia, New Zealand and most of Europe as current shopper delivery destinations. Vietnam is not listed for delivery. This is a destination restriction; it does not independently prove the seller-country rule.
- Dropmax's Terms/Refund Policy say all payments are final and non-refundable except where required by law or to correct billing errors. Subscription auto-renewal is described in the Terms.

**Conclusion:** before Dropmax could be considered, Dropmax must confirm in writing that a Vietnam-resident individual/business can create and operate a seller store, complete the Stripe Connect onboarding legally, and withdraw funds to a Vietnamese bank account. No circumvention through false country/residency, borrowed identity, nominee account or unsupported entity setup is acceptable.

## 3. Unit economics and working-capital risks

A product sale is not profit. The actual contribution calculation must include:

`Contribution = customer payment - product cost - fulfilment/shipping - Dropmax order fee - payment processing - refunds/chargebacks - taxes - currency conversion - subscription allocation - advertising - support/replacement cost`

Even if no inventory is purchased in advance, the seller is responsible for customer service and fulfilment obligations. Product/fulfilment costs, refunds, chargebacks, shipping exceptions and timing mismatches can require working capital. A card that works for an international subscription would not by itself solve the seller-payout eligibility issue.

The vendor's blog describes an 8% Dropmax fee per order, while its plans add a monthly subscription. The current refund policy says subscription payments and unused credits are non-refundable. Those costs are inappropriate for an unverified first-week experiment with no evidence of buyer demand.

## 4. Comparison to the current first-sale candidate

| Criterion | Dropmax dropshipping | CSV Schema Guard local setup |
|---|---|---|
| First paid work possible without store inventory | Not necessarily; seller still owes fulfilment and refund obligations | Yes; fixed-scope service, no physical inventory |
| Recurring fixed cost | Paid subscription | No mandatory subscription to deliver the local tool |
| Per-order platform fee | Vendor states 8%, plus payment processing and product/fulfilment | Marketplace fee shown per contract; can avoid buying Connects only where account eligibility permits |
| Vietnam payout certainty | Unconfirmed because Stripe Connect is the payout rail and Stripe does not list Vietnam | Upwork documents Direct to Local Bank in VND for Vietnam |
| Delivery risk | Supplier quality, shipping, returns, disputes and cross-border logistics | One local CSV setup with explicit acceptance criteria |
| Time to validate | Requires product selection, compliant store, seller payout, supply chain and traffic | Can validate with one qualified buyer and a synthetic demo |
| Decision | Defer | Primary first-week offer |

## 5. Reconsideration gates

Reconsider Dropmax only after all of the following are demonstrated without misrepresentation:
1. Written confirmation of Vietnam-resident seller eligibility and exact Stripe Connect payout country/account requirements.
2. Verified checkout, refund and subscription terms, including total monthly and order fees.
3. A supplier and delivery route with test evidence for target markets, shipping times, tracking, returns and damaged/lost goods.
4. Product compliance and advertising-claim review for the chosen country/category.
5. A working-capital calculation that covers supplier charges, fulfilment, refunds and chargebacks without relying on pending payouts.
6. A small product test with licensed creative, organic traffic evidence and positive contribution economics.
7. Separate owner approval for any subscription, paid plan, product sample, ads or other transaction.

## 6. Sources checked

- Dropmax home and service description: https://dropmax.io/
- Dropmax public pricing: https://dropmax.io/pricing
- Dropmax Terms (updated 17 October 2026): https://dropmax.io/terms
- Dropmax Privacy Policy (updated 17 October 2026): https://dropmax.io/privacy
- Dropmax Refund Policy (updated 17 October 2026): https://dropmax.io/refunds
- Dropmax Shipping & Delivery (updated 24 November 2026): https://dropmax.io/shipping
- Stripe Global Availability: https://stripe.com/global
- Stripe Connect cross-border payouts: https://support.stripe.com/questions/pay-out-to-connected-accounts-in-other-countries?locale=en-GB
- Upwork Direct to Local Bank fees/timing: https://support.upwork.com/hc/en-us/articles/211060578-What-are-the-fees-limits-and-timing-of-Direct-to-Local-Bank-payments
- Upwork Direct to Local Bank setup and Vietnam support: https://support.upwork.com/hc/en-us/articles/211063888-How-to-withdraw-earnings-with-Direct-to-Local-Bank

**This is a product and payout due-diligence note, not legal, tax, financial or investment advice.**
