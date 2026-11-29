# Vietnam payout and zero-upfront acquisition review — 29 November 2026

**Status:** public-policy research only. The seller account has not been opened, verified, configured, or inspected. No listing has been submitted, no customer has been contacted, and no money has been received.

## Decision

Prioritize an owner-reviewed **Upwork Project Catalog** listing for the CSV Schema Guard local setup pilot before spending on proposal Connects, advertisements, subscriptions, paid API usage, or external payout services.

This is the best currently documented low-cash path because Upwork's public material says its Freelancer Basic plan costs $0, allows freelancers to create projects, and provides a Project Catalog workflow in which a listing is submitted for review. This does not prove that a particular seller account is eligible or that a particular listing will be approved. Verify the account's own dashboard and all displayed terms before publishing.

Do not purchase Connects for this route. Connects apply to submitting marketplace proposals; the documented Project Catalog creation flow is separate. If the inbound listing does not produce demand, reassess before using paid proposals.

## Vietnam payout findings

Upwork's official Direct to Local Bank documentation currently includes **Vietnam (VND)** in the supported-country/currency list.

Published conditions:

- Upwork's withdrawal fee is **US$0.99 per Direct to Local Bank transfer**. Some receiving banks may charge an additional fee. The documentation says receiving local currency may reduce or eliminate incoming bank fees.
- Vietnam's listed maximum is **US$11,000 per withdrawal**.
- The general minimum is **US$5 or higher depending on location**. The page does not state Vietnam's exact minimum; inspect the authenticated seller account before relying on a threshold.
- After the withdrawal method is active, transfers should arrive within **four business days**. A noon UTC processing cutoff and bank holidays may shift timing.
- A newly added withdrawal method becomes active after **three days**.
- The beneficiary name on the bank account must match the seller's verified Upwork name. Name mismatch can cause a rejection or delay.

**Important distinction:** a domestic debit card is not itself proof that the account has a supported bank-transfer payout route. The seller must have a bank account that can receive VND transfers and must check whether "Direct to Local Bank (VND)" appears in their own Upwork **Settings → Get Paid** page. The account owner must enter bank details only in Upwork's authenticated settings—not in ChatGPT, GitHub, messages, or this repository. Do not use another person's account, false identity, false residence, nominee details, or KYC workarounds.

## Project Catalog and marketplace economics

Upwork's public freelancer pricing page lists the Freelancer Basic plan at **US$0/month**. Upwork's Project Catalog instructions say freelancers can create projects, submit them for review, and can have up to 20 active projects plus 20 in review. The documented creation workflow does not describe a Connects charge for creating a catalog project. Approval is still discretionary and account-dependent.

The freelancer service fee is **0%–15% per contract**. Upwork states the exact fee is shown before the contract begins and is fixed once the contract starts. Do not model the top-of-range fee as a universal rate; use the actual fee displayed for the specific contract.

### Illustrative US$39 pilot net

The current US$39 price is a **hypothesis**, not a validated market price or a promise of revenue.

Formula, before tax, foreign-exchange spread, receiving-bank charges, labour, and other operating costs:

\[
\text{Net before other costs}
= P(1-f)-w
\]

where:
- \(P=\$39\) is the proposed pilot price;
- \(f\in[0,0.15]\) is the actual freelancer service-fee rate shown for the contract;
- \(w=\$0.99\) is one Direct to Local Bank withdrawal fee, if one withdrawal is used for this payout.

| Assumed contract fee | Contract proceeds | Less one bank withdrawal | Illustrative remainder |
|---:|---:|---:|---:|
| 0% | $39.00 | $0.99 | **$38.01** |
| 15% | $33.15 | $0.99 | **$32.16** |

The withdrawal fee is per transfer, not necessarily per order; multiple cleared orders may be combined in one withdrawal subject to platform rules and limits. The table is a simple one-order/one-withdrawal illustration, not a payout quotation. It excludes tax, FX conversion, bank fees, refunds, disputes, and the value of delivery time. Contribution margin cannot be declared positive until the actual fee, payout conversion, and delivery time/cost are known.

## Timing and release of funds

For fixed-price and Project Catalog work, Upwork states that funds clear **five days after the client approves** a milestone or project. This is not five days from listing publication or order receipt. The project still must be delivered, reviewed, and approved, and the money must then be withdrawn using a configured, active method. Do not promise immediate cash flow.

A new Direct to Local Bank method has a three-day activation period, with transfers generally arriving within four business days once active. These are platform estimates, not a guarantee of settlement by a particular date.

## Zero-spend launch sequence

1. Owner reviews the current listing copy, profile facts, product package, platform rules, and displayed seller service fee.
2. Owner checks whether the real seller account can create a Project Catalog listing on the Basic plan and whether the listing category/requirements fit the one-feed offer.
3. Owner checks the authenticated **Get Paid** page for Direct to Local Bank in VND, the actual minimum, displayed bank details/fees, beneficiary-name requirements, and eligibility. No banking credentials are recorded in the repository.
4. Only after the seller explicitly approves the exact listing content does the owner submit it for review. Submission is a public-facing action and is not delegated to the AI.
5. Accept only a funded fixed-price Project Catalog order whose requirements pass the existing buyer-intake, privacy, acceptance and scope checks.
6. Deliver using the customer starter kit. The buyer keeps real CSV data, baseline manifests and reports locally. No sensitive data or remote access.
7. Record the actual fee, cleared proceeds, local-bank receipt, delivery minutes, support time, and any additional charges before changing the price hypothesis.

**Stop conditions:** no VND payout route visible in the account; name mismatch; unsupported buyer data; scope beyond one feed/one machine; unfunded milestone; material platform rule uncertainty; request for credentials, remote access, sensitive data, or unsupported Windows scheduling; or an actual fee structure that makes the offer uneconomic.

## Alternatives not selected for the zero-spend first attempt

- **Upwork proposals:** Connects cost US$0.15 each and the amount required varies by job. Some new freelancers must make a qualifying Connects purchase or join Freelancer Plus before submitting proposals. Keep proposal spend at zero unless a specific opportunity and bounded budget are approved.
- **Fiverr:** its official payout guidance lists PayPal and Payoneer-mediated bank withdrawals, with location/provider restrictions and minimums. It is a possible future channel, but adds a second marketplace/payout setup and is not needed while Upwork lists Vietnam VND local-bank transfer.
- **Direct off-platform payment:** do not move a marketplace lead off-platform contrary to that marketplace's terms. Use only a lawful, account-verified payment route and a documented contract.

## Source register

All findings below were checked against official Upwork/Fiverr help or pricing pages on **29 November 2026**. Availability and fee schedules can change; refresh the page and verify the logged-in account before action.

1. Upwork — [Direct to Local Bank fees, limits and timing](https://support.upwork.com/hc/en-us/articles/211060578-What-are-the-fees-limits-and-timing-of-Direct-to-Local-Bank-payments)
2. Upwork — [How to withdraw earnings with Direct to Local Bank](https://support.upwork.com/hc/en-us/articles/211063888-How-to-withdraw-earnings-with-Direct-to-Local-Bank)
3. Upwork — [Freelancer Basic and Plus pricing](https://www.upwork.com/pricing/freelancer)
4. Upwork — [How to create a Project Catalog project](https://support.upwork.com/hc/en-us/articles/360057397533-How-to-create-a-project-for-Project-Catalog)
5. Upwork — [Getting started with Project Catalog as a freelancer](https://support.upwork.com/hc/en-us/articles/360058234233-How-to-get-started-with-Project-Catalog-as-a-freelancer)
6. Upwork — [Freelancer Service Fee](https://support.upwork.com/hc/en-us/articles/211062538-Learn-about-the-Freelancer-Service-Fee)
7. Upwork — [How freelancers get paid](https://support.upwork.com/hc/en-us/articles/211060918-How-to-get-paid-on-Upwork)
8. Upwork — [Connects cost and uses](https://support.upwork.com/hc/en-us/articles/211062898-About-Connects-costs-balances-and-expiration)
9. Fiverr — [Withdrawal methods and payout requirements](https://help.fiverr.com/hc/en-us/articles/360010530058-Withdrawing-your-earnings-managing-payout-methods)

No account has been accessed or configured to produce these findings. Public documentation cannot confirm the seller's individual KYC status, exact bank eligibility, exact Vietnam minimum, or account-specific service fee.
