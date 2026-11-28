# Cross-border payment readiness for a Vietnam-based operator

**Status:** design and operating guidance only; no payment account, financial credential, payment API, or money-moving action is configured.
**Research checked:** 29 November 2026.

## 1. The problem is two separate capabilities

A domestic-only bank card (for example, a NAPAS-only card) can prevent the operator from paying overseas merchants that require an internationally enabled Visa/Mastercard. It does **not**, by itself, prevent an international customer from paying a Vietnamese seller.

Keep these capabilities separate:

1. **Collect revenue:** a customer pays an invoice, payment request, hosted checkout, or bank transfer.
2. **Settle proceeds:** the provider or customer's bank transfers funds to the operator's Vietnamese bank account.
3. **Pay overseas vendors:** the operator pays for software, APIs, hosting, contractors, and other costs.

The first two can be available without an international payment card. The third may still need an international card or a bank transfer accepted by the vendor.

## 2. Recommended rails

The system must use a provider-neutral payment record and allow the operator to choose the appropriate rail per customer and product. Provider onboarding and settlement eligibility must be checked against the operator's actual legal status and account.

| Rail | Best initial use | What it solves | Important constraints |
|---|---|---|---|
| PayPal Business invoice / checkout | Small international service invoices and customer card/PayPal checkout | International customer payment and withdrawal to a linked Vietnamese bank account | Published Vietnam commercial receiving fee is 4.40% + a fixed fee (USD fixed fee: $0.30); published local-bank withdrawal fee is VND 60,000 when no currency conversion is involved. FX conversion can add cost. Account and bank verification still apply. |
| Payoneer payment request / receiving account | B2B service work, contractors, and marketplace/platform receipts | Client payment by supported card or bank routes; eligible balances can be withdrawn to a local bank account | Available methods depend on payer country, business type, and account approval. Card payments can cost up to 3.99% + $0.49; fees for bank rails vary. The public pricing page lists Vietnam among countries supported for local-currency bank withdrawals. Card issuance is conditional and must not be assumed. |
| Direct SWIFT transfer to a Vietnamese bank | Larger B2B invoices where the client accepts bank transfer | Direct overseas-to-Vietnam settlement without a card or wallet | Ask the bank for its incoming USD/foreign-currency instructions, SWIFT/BIC, correspondent-bank details, fees, processing time, required invoice/contract documents, and conversion options. Fees and availability depend on the bank and transfer corridor. |
| Paddle (Merchant of Record) | Later-stage downloadable software, SaaS, and eligible digital products sold internationally | Hosted global checkout and merchant-of-record handling for eligible software sales | Not the first rail for one-off services. Vietnam is not on Paddle's current published unsupported-supplier list, but that is not a guarantee of acceptance: supplier verification is required. Checkout is published at 5% + $0.50. Bank payouts have a $100 minimum threshold; payout currency, SWIFT, intermediary-bank and FX costs must be checked before relying on it. |
| Upwork marketplace | Freelance services sold to international clients | Upwork collects client funds and lists Direct to Local Bank in VND for Vietnam | Direct-to-local-bank withdrawal is published at $0.99 and should arrive within four days after withdrawal; a newly added method has a three-day security activation period. Contract review/security holds mean completed work is not instantly withdrawable. |
| Fiverr marketplace | Productized freelance gigs | Fiverr collects the buyer payment and offers Payoneer bank-transfer payouts to local banks | Seller receives 80% of cleared order payment. Earnings normally clear 14 days after order completion (7 days for specified eligible programs); local-bank transfer via Payoneer is typically 1–3 business days after withdrawal eligibility, subject to a $20 minimum and the fee shown at setup. |
| Gumroad | Downloadable software, templates, and other eligible digital products | Gumroad's current payout table lists Vietnam with VND local-bank payouts; no international payment card is needed merely to receive the payout | General minimum payout is US$100; weekly/monthly/quarterly payouts hold sales for at least seven days, bank payout can take 2–7 business days, and identity/address verification may be required. Gumroad says it does not pay out through Payoneer or Wise. Verify account approval and settings before listing. |

### 2.1 PayPal: direct-client service invoices

PayPal's Vietnam business pages describe international checkout, invoicing, and withdrawal to a linked bank. Its Vietnam merchant fee page currently lists 4.40% plus the fixed fee for international commercial receipts. The fixed fee depends on the received currency; for USD it is $0.30. The same page lists VND 60,000 for withdrawal to a local Vietnamese bank account when no currency conversion is involved.

Use this as the first low-friction international invoice option **only after** the account owner completes the provider's own onboarding, links and verifies their own bank account, and confirms the exact fee and conversion quote shown in their account. Do not describe a payment as received until the provider balance and subsequent bank settlement are verified.

### 2.2 Payoneer: B2B alternative and possible later spending rail

Payoneer documents payment requests to clients, receiving accounts for supported bank-transfer corridors, and withdrawal to a personal or company bank account where available. Its public pricing page lists Vietnam among the countries eligible for local-currency bank withdrawals. Receiving-account approval can require identity/business documents and a questionnaire; approval time varies by location and business type.

Payoneer also offers a Mastercard, but it is not an immediate workaround for a domestic-only card. Its published eligibility guidance refers to a minimum amount of payments received in the preceding six months (the threshold can vary by country and account type), and the actual account dashboard determines whether the card can be ordered. Treat it as a possible later capability, not a prerequisite for the first sale.

### 2.3 Direct bank transfer: the card-free fallback

For a business customer willing to pay by wire, issue an invoice with the exact beneficiary name and the bank's official inward-remittance instructions. The operator must obtain these details directly from their own bank. An example of a Vietnamese bank publicly describing inbound SWIFT remittances is MSB; this does not establish the fees or availability at the operator's bank.

A wire may be uneconomical for a very small invoice because sending, intermediary, receiving, and FX charges can consume a material share of the payment. Agree who bears those costs before work begins.

### 2.4 Paddle: reserve for a validated software product

Paddle's current supplier-country page excludes a published list of unsupported locations that does not include Vietnam. However, the supplier still has to pass Paddle's verification and product review. Paddle's public checkout price is 5% + $0.50; the payout documentation sets a $100 minimum, lists payout currencies that do not include VND, and explains that international SWIFT or bank fees may apply.

Therefore, do not put Paddle in the 24–48-hour service-revenue critical path. Revisit it when the ecosystem has a real, eligible software product and enough balance to justify the payout route.


### 2.5 Upwork: the most direct card-free freelance payout path to test

Upwork's Direct to Local Bank page explicitly lists Vietnam and VND. The published withdrawal fee is $0.99 per transfer; a newly added withdrawal method takes three days to activate, and a withdrawal should arrive within four days after it is sent. Upwork also requires the bank-account beneficiary name to match the verified freelancer name.

This solves the *collection and payout rail* problem for eligible freelance work: the client pays through Upwork and Upwork pays the freelancer's Vietnamese bank account. It does not remove the marketplace's client-acquisition, tax-information, account-verification, or payout-security rules. Fixed-price work becomes withdrawable only after the client approves (or the review period expires) and the five-day security hold ends. Hourly earnings follow Upwork's weekly billing and review cycle; the help page describes the standard availability timing as ten days after the weekly work period. Therefore, Upwork is an international-market access option, not a promise of cash in the bank within 48 hours.

### 2.6 Fiverr: simple gig storefront, slower cash availability

Fiverr supports withdrawal by Payoneer bank transfer to a local bank account. Its help page lists local-currency bank transfer at one to three business days after earnings become available, with a $20 minimum. Fiverr's published order process says freelancers receive 80% of the cleared order payment and that standard earnings clear 14 days after order completion (seven days for certain eligible programs). The exact payout fee can vary by route and provider; use the fee shown in the account before selecting a method.

Fiverr can expose productized services internationally without our own card-processing integration, but the clearance period makes it a poor fit for a strict 24–48-hour cash target. Keep all orders, messages, delivery, and payment on the platform and comply with its terms.

### 2.7 Gumroad: candidate payout rail for downloadable products

Gumroad's current payout table explicitly lists Vietnam with VND bank payouts. It pays only to a local bank account in the country's listed payout currency; it does not use Payoneer or Wise as substitutes for this bank route. The general minimum payout is US$100. Weekly, monthly, and quarterly schedules impose a minimum seven-day holding period before a sale is eligible; bank transfers can take 2–7 business days after the scheduled payout is sent. Gumroad also requires legal identity and residence/business-location details and may request government ID, proof of residence, or business-registration evidence through its payment processor.

This makes Gumroad a plausible card-free international storefront candidate for the already packaged CSV Quality Starter download, provided the seller's identity and Vietnamese bank account pass onboarding and the product/content passes current platform review. It is not a 24–48-hour cash route, and listing eligibility, fee impact, tax treatment, refund exposure, and the exact payout settings must be checked before publication. Do not use a Payoneer or Wise account as a substitute for the Vietnamese local bank details.

## 3. Routes not to rely on as the initial solution

- **Stripe direct merchant account:** Vietnam is not in Stripe's current published supported-country list. Do not use a false address, borrowed identity, VPN, or nominee account to bypass eligibility. Forming and operating a foreign company is a separate legal, tax, banking, and recurring-cost decision; it is not a quick card workaround.
- **Wise receiving details:** Wise currently states that Vietnam does not have account details available. Do not treat it as the default account for receiving business payouts from foreign platforms.
- **Lemon Squeezy:** its current documentation says it is no longer accepting new sign-ups and plans to shut down on 31 March 2027. Do not start a new payment integration around it.

## 4. Solving outbound vendor payments

The operator's current domestic card should be treated as domestic-only until the issuing bank confirms otherwise.

Preferred order:

1. Ask the issuing bank whether the existing account can be paired with an **international Visa or Mastercard debit card**, including a virtual card if the bank officially offers one. Confirm international e-commerce activation, 3-D Secure, foreign-currency conversion, limits, and transaction fees.
2. For a vendor that accepts bank wires, ask the bank about a compliant outward remittance against the vendor invoice/contract and the required supporting documents.
3. Use an eligible Payoneer card or provider balance only if the account itself offers that capability and the vendor accepts it; do not assume eligibility.
4. Until one of these routes is verified, keep nonessential overseas subscriptions and paid infrastructure disabled. Continue with free/local tooling and customer-funded work.

Never borrow someone else's card, use mismatched billing identity/address details, or route payments through an unverified intermediary.

## 5. Payment architecture for the AI business ecosystem

This is the target design; it is **not implemented or enabled by this ADR**.

### Provider-neutral payment record

A payment record should store only operational metadata:

- internal payment ID and immutable invoice/order reference;
- customer reference (pseudonymous where feasible);
- provider and provider-side payment ID;
- product/service, invoice amount, invoice currency, and due date;
- status and timestamps;
- gross amount, provider fee, fixed fee, FX conversion, payout/wire/intermediary fees, refund/chargeback amounts, and net settlement amount;
- settlement currency, destination bank reference (masked/non-secret), and reconciliation status;
- evidence references for provider events and bank statement reconciliation.

Never store card PAN, CVV, bank login details, OTPs, full bank credentials, or raw identity documents in this application.

### Lifecycle

Use explicit, auditable states:

`draft → invoice_issued → pending → paid_unsettled → settled`

Exceptional outcomes must be represented separately: `failed`, `expired`, `partially_refunded`, `refunded`, and `disputed`.

A screenshot, customer message, redirect page, or locally generated success flag is not proof of payment. For an automated adapter, verify the provider's signed server-to-server event, validate amount/currency/reference, enforce idempotency, and reconcile the resulting settlement against the provider ledger and bank statement. Until those checks exist, the operator manually verifies the provider dashboard and bank statement.

### Net-revenue calculation

For a single invoice, express all amounts in one reporting currency using the actual settlement conversion:

`net_settled = gross_received - variable_fee - fixed_fee - fx_cost - withdrawal_fee - wire_and_intermediary_fees - refunds - chargebacks`

`effective_payment_cost_rate = (gross_in_reporting_currency - net_settled) / gross_in_reporting_currency × 100%`

Do not use gross checkout value as realized revenue. Record the exchange rate and the actual bank credit so the calculation can be audited.

### Permission boundary

- The AI may research payment providers, draft invoices, calculate fee scenarios, prepare reconciliation reports, and flag mismatches.
- The AI must not create or verify financial accounts, accept legal terms, enter identity documents, access banking credentials, charge a customer, issue a refund, transfer funds, or make a purchase.
- Every external financial action remains human-authorized for the exact merchant, purpose, amount, currency, and time window.
- Use provider-hosted checkout pages; do not build or store raw payment-card details.

## 6. First-revenue operating sequence

1. Keep the first sale independent of paid infrastructure and AI API spend.
2. For international freelance service work, test Upwork Direct to Local Bank (Vietnam/VND) as the clearest card-free payout route; consider Fiverr only for productized offers and account for its clearance period.
3. For downloadable software sold internationally, assess Gumroad's Vietnam VND bank payout as a separate card-free route; account for identity verification, its US$100 payout threshold, and the seven-day minimum holding period.
4. For a direct international customer, offer a verified PayPal Business invoice or Payoneer payment request when the account is approved and the customer's country/payment method is supported.
5. For a larger B2B invoice, offer direct SWIFT only after the customer's acceptance and the bank's exact instructions and fees are confirmed.
6. Continue to accept domestic bank transfer for domestic customers; this remains a useful fallback rather than a geographic limit.
7. Record only payment evidence actually visible in the platform/provider account and the corresponding bank settlement. A proposal, contract, completed order, cleared platform balance, and bank credit are different funnel stages.

A 24–48-hour international payment is not guaranteed: account KYC, customer payment choice, holds, payout schedules, bank processing, and intermediary review can all extend the timeline. The card issue is solvable independently, but account approval and the first completed settlement must be demonstrated before we mark the capability ready.

## 7. Operator checklist before enabling a rail

- [ ] Confirm legal account holder type and name; provider and bank records must match.
- [ ] Review the provider's current Vietnam eligibility, prohibited-business rules, fee schedule, reserve/hold policy, dispute rules, and payout schedule.
- [ ] Verify the linked Vietnamese bank account and obtain the official SWIFT/inward-remittance instructions if using wires.
- [ ] Run a low-value, legitimate customer payment and verify the provider-side receipt and bank settlement; do not use self-payments or circular transfers to simulate revenue.
- [ ] Save the invoice/contract, provider transaction record, fee/FX statement, bank credit advice, and applicable tax/accounting evidence in the owner's controlled records.
- [ ] Have a qualified local accountant or adviser confirm the applicable business registration, tax, invoice, foreign-exchange, and record-retention obligations for the operator's actual circumstances.
- [ ] Only after a real provider account is approved should we choose whether a narrow API adapter is justified.

## 8. Official references checked on 28 November 2026

- PayPal Vietnam Business: https://www.paypal.com/vn/business
- PayPal Vietnam merchant fees: https://www.paypal.com/vn/business/paypal-business-fees?locale.x=en_VN
- Payoneer receiving accounts: https://www.payoneer.com/receiving-accounts/
- Payoneer payment requests: https://www.payoneer.com/payment-request/
- Payoneer pricing: https://www.payoneer.com/pricing/
- Payoneer card eligibility FAQ: https://payoneer.custhelp.com/app/answers/detail/a_id/18226/kw/prepaid%20card%20eligibility
- Upwork Direct to Local Bank: https://support.upwork.com/hc/en-us/articles/211063888-How-to-withdraw-earnings-with-Direct-to-Local-Bank
- Upwork payout timing: https://support.upwork.com/hc/en-us/articles/211060918-How-to-get-paid-on-Upwork
- Fiverr payout methods: https://help.fiverr.com/hc/en-us/articles/360010530058-Withdrawing-your-earnings-managing-payout-methods
- Fiverr order and earnings clearance: https://help.fiverr.com/hc/en-us/articles/360010639617-A-freelancer-s-guide-to-the-Fiverr-order-process
- Gumroad creator payouts (includes Vietnam/VND, minimums and payout timing): https://gumroad.com/help/article/13-getting-paid
- Gumroad payout identity/settings requirements: https://gumroad.com/help/article/260-your-payout-settings-page
- Gumroad Payoneer/ Wise payout restrictions: https://gumroad.com/help/article/223-payoneer-and-gumroad
- MSB inbound SWIFT example: https://www.msb.com.vn/en/retail-banking/international-transfers-remittances/inbound-international-remittances-via-swift/
- Paddle supplier-country eligibility: https://www.paddle.com/help/start/intro-to-paddle/which-countries-are-supported-by-paddle
- Paddle pricing: https://www.paddle.com/pricing
- Paddle payout threshold and methods: https://www.paddle.com/help/manage/get-paid/when-and-how-do-i-get-paid
- Paddle payout currencies: https://www.paddle.com/help/manage/get-paid/can-i-be-paid-in-my-local-currency
- Stripe country availability: https://stripe.com/global
- Wise Vietnam receiving availability: https://wise.com/vn/receive-money/
- Lemon Squeezy signup/shutdown notice: https://docs.lemonsqueezy.com/help/getting-started/getting-paid

Provider features, supported locations, terms, and fees can change. Recheck the live provider terms before account setup, quoting a customer, or accepting a payment.
