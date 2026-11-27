# Stage 04S — Explicit limits for settlement fee analysis and first paid-pilot scope

**Date:** 28 November 2026  
**Status:** merged via PR #44, commit `26ddc611a39541707333426a72d4a4c71318a82a`. Python 3.11/3.12 passed on code/test run `46074548299` and documentation run `46074736154`; post-merge run `46074816260` is the final repository check. No real seller data or live customer activity was used.

## Purpose

The settlement CLI currently infers a simple aggregate relationship from the sign convention of reported Revenue and Fees. That is an arithmetic comparison, not a fee audit. Before attempting to sell the first pilot, the report and offer must make this distinction machine-readable and visible.

## Code change

Every settlement report now contains an `analysis_scope` object:
- `settlement_summary = aggregate_export_totals`
- `fee_rate_validation = not_performed`
- `individual_transaction_fee_recalculation = not_performed`
- `fee_discount_eligibility_validation = not_performed`
- `underpayment_determination = not_performed`

The report's limitations now say that aggregate fee arithmetic is inferred from the file's sign convention, that individual fee rates and savings eligibility are not recalculated, and that any aggregate variance is not proof of underpayment, overcharging, platform error, or recoverable money.

Regression tests assert the exact scope fields and customer-safe limitations.

## Current platform fee-policy context

The official TikTok Shop Vietnam Transaction Fee article (updated 13 October 2026) states:
- standard Transaction Fee is 6% for orders created after 00:00 on 9 May 2026;
- the fee base is Customer Payment + Platform Discount − Customer Order Refund, multiplied by the applicable fee rate;
- since 21 October 2026, savings tiers are linked to shop-level L30D Ads take rate: below 4% = 0.0%; 4%–below 7% = 0.5%; 7%–below 10% = 0.7%; 10%–below 15% = 1.0%; 15%–below 20% = 1.2%; at least 20% = 1.5%;
- eligibility is updated daily at 07:00 Vietnam time and applies to eligible newly created orders in the next interval; savings are not cumulative.

Source: https://seller-vn.tiktok.com/university/essay?knowledge_id=753295858337537&lang=en

Commission rates also differ by product subcategory and seller type; tax treatment may differ based on the seller's verified tax registration. The current parser does not ingest all itemized components, historical eligibility signals, or tax context needed for transaction-level fee validation.

## Commercial decision

A generic monthly report or SaaS dashboard is not a strong wedge. Fiona AI publicly advertises a broader TikTok Shop/Shopee finance product with Starter from VND 79,000/month on annual billing (VND 99,000 monthly) and Pro from VND 239,000/month annual billing. The vendor also advertises per-order settlement, fee, advertising, cost-of-goods and tax-book workflows. Source: https://fiona.id.vn/. These vendor claims are not independent quality evidence.

The only offer to test is a one-off offline, human-reviewed **aggregate settlement-export second opinion**, without claims of auditing each fee or proving underpayment. The seller downloads and sanitizes one Finance / Settled file; the operator processes it locally and explains aggregate totals, duplicate/missing rows, warnings, and the conditional arithmetic result.

`docs/PAID_PILOT_BRIEF_VI.md` defines scope and a VND 99,000 price hypothesis for a single export. VND 149,000 and VND 199,000 are later scope-dependent experimental price points, not validated prices or a public tariff. A file that cannot be safely parsed is rejected; no charge is due for an unsupported file. The outreach copy is in `docs/SELLER_FIRST_OUTREACH_SCRIPTS_VI.md`.

## Validation state

- Synthetic-file tests: existing and expanded.
- Real seller exports validated: **0**.
- Seller interviews completed: **0 recorded in the repository**.
- Paid-pilot commitments: **0 recorded**.
- Revenue received: **0 recorded**.

These are repository-recorded states; they do not imply that no conversations occurred outside the project.

## Human-dependent next action

An operator must send a small number of discovery invitations through legitimate, permission-compliant channels and record responses with pseudonymous participant IDs. The repository does not have authorized seller-contact accounts or permission to send messages automatically. Do not upload contact lists or personal data to GitHub, model providers, or the discovery tracker.

After the first interviews, update the decision from real evidence. If sellers already solve the problem with existing tools or will not pay, stop or pivot rather than expanding infrastructure.
