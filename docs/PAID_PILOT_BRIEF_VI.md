# Paid pilot brief — Offline TikTok Shop settlement review

**Internal experiment brief — 28 November 2026**  
**Status:** offer hypothesis only. No seller has accepted, no real export has been validated, no price has been market-tested, and no revenue has been earned.

## Positioning

Offer a one-off, local, human-reviewed **settlement-export second opinion**. Do not call it a financial audit, fee audit, profit calculator, tax service, bookkeeping service, or recovery service.

The value hypothesis is narrow: a seller gets a clear, independently prepared summary of one sanitized Seller Center Finance / Settled export, plus a human explanation of data-quality issues and aggregate arithmetic. The tool does not connect to Seller Center and does not need account access.

The privacy/local-processing story is a product hypothesis, not a proven buyer preference. Test whether sellers actually value it.

## Exact first-pilot scope

One pilot includes:
- one seller-provided Finance / Settled CSV or XLSX export;
- one seller-selected period and one currency;
- a pilot handling ceiling of 20,000 transaction rows and 25 MB;
- local-only parsing by the CLI;
- aggregate totals for actual settlement amount, reported revenue and reported fees where present;
- counts of missing amounts/IDs and duplicate order/adjustment references;
- an arithmetic difference only when the file's fee sign convention is internally consistent;
- one human-reviewed summary and one 20–30 minute explanation call.

The seller downloads the export and removes buyer/customer names, phones, email addresses, addresses, bank details, tax/identity information and unrelated columns/sheets. The service operator inspects the file before running the CLI. The original workbook is not retained. The local report is delivered directly to the seller through an agreed private channel; it is not submitted to AI providers or public infrastructure.

## Explicit exclusions — essential

The existing analyzer does **not**:
- recalculate each transaction's fee from the current platform formula;
- validate the platform commission rate for each product subcategory or seller type;
- establish whether the seller qualified for transaction-fee savings;
- recalculate GMV Max / L30D ad-take-rate eligibility;
- reconcile to the bank statement or seller account balance unless a separate source is explicitly and safely provided in a later validated scope;
- calculate profit, cost of goods, advertising ROI, inventory, tax liability, accounting entries or legal entitlement;
- determine that TikTok Shop underpaid or overcharged a seller;
- recover money, open a platform ticket, or represent the seller in a dispute.

The machine-readable report explicitly marks `fee_rate_validation`, `individual_transaction_fee_recalculation`, `fee_discount_eligibility_validation`, and `underpayment_determination` as `not_performed`.

## Pricing experiment — not a public tariff

The current competitor anchor is Fiona AI Starter at VND 79,000/month on annual billing or VND 99,000/month on monthly billing; Pro is VND 239,000/month on annual billing. These are vendor-advertised prices, not an independent quality comparison. The product is broader than this offline service. Do not claim to beat Fiona or compete feature-for-feature.

Test a single, clearly stated one-off pilot price after the discovery interview. Initial internal price hypotheses:
- VND 99,000 for the tightly scoped first export review;
- VND 149,000 if the seller requests a second export or an additional comparison period;
- VND 199,000 only if additional manual review time and a measurable business question justify it.

These are experimental price points, not evidence of willingness to pay and not yet approved public prices. Do not show a menu of all prices to one prospect. Ask about their current workflow, tools, time, and costs before presenting one specific scope and price. Record the exact price offered and the buyer's actual response. A verbal compliment, “sounds useful,” or a free trial is not a paid-pilot commitment.

If a file cannot be safely parsed within the agreed scope, stop and do not charge for a result that cannot be delivered. If the file is supported, explain precisely what was and was not checked before accepting payment. Confirm invoice/tax handling and lawful service requirements with a qualified Vietnam professional before the first paid engagement.

## Seller workflow

1. Conduct a neutral discovery interview using `SELLER_INTERVIEW_GUIDE_VI.md`.
2. Confirm that the participant makes or influences the buying decision and has a recurring reconciliation workflow.
3. Ask what the seller currently does, what tools they pay for, how long it takes, and the most recent unresolved exception. Do not lead with AI or a claim of underpayment.
4. Only after the interview, explain the offline prototype's exact limits.
5. If the seller requests a pilot, agree in writing on one export, one period, one currency, the deliverable, the one-off price, privacy handling, and what happens if the file is unsupported.
6. The seller creates a finance-only copy and shares it through a mutually agreed private channel. Never request Seller Center credentials, passwords, OTPs, or buyer data.
7. Inspect the workbook's sheets and headers before analysis. Reject it if sensitive columns/sheets remain.
8. Run the CLI locally. Keep JSON for the audit trail and use `--format markdown --output review-draft.md` for the Vietnamese seller-readable draft. Manually cross-check all interpreted figures against the relevant Finance / Fees Explanation and invoice supporting details available to that seller. Do not infer a fee-rate breach from aggregate arithmetic.
9. The Markdown draft must still say `CHỜ NGƯỜI VẬN HÀNH RÀ SOÁT` and `Kết luận của con người: CHƯA ĐƯỢC GHI NHẬN`. Complete the manual checklist, record reviewer/date/findings separately, and only then prepare a clearly identified reviewed copy for the agreed recipient. Never delete the pending-review language without completing the review.
10. Deliver the reviewed report with caveats, measure actual operator time and issues, and ask whether the seller would pay again or refer another seller.
11. Record the invoice/payment only after cleared payment is actually confirmed; do not record a promise as revenue.

## Pilot acceptance and stop rules

The pilot is deliverable only when:
- the export was safely sanitized and accepted by the parser;
- the selected period/currency are clearly identified;
- aggregate totals are reproduced and manually checked;
- every warning is explained or explicitly left unresolved;
- the limitations above are included in the report;
- the seller receives the agreed report and explanation.

Pause or decline the pilot when:
- the file contains customer/buyer PII, bank details, tax/identity details, or unknown sensitive fields;
- the export mixes currencies or has unsupported/ambiguous headers;
- Seller Center tabs needed to interpret fees are missing;
- the result would require making a claim of underpayment, tax, profit or legal compliance;
- human review time exceeds the agreed scope or destroys unit economics.

## Evidence to record

Use pseudonymous participant IDs only. Record:
- seller segment and buying role;
- problem frequency and time spent;
- current workaround and real paid alternatives;
- the latest specific reconciliation issue;
- the one-off scope and exact price offered;
- whether the buyer accepts, declines, negotiates or asks for a free test;
- actual paid amount and cleared-payment date (if any);
- processing time, manual review time, unsupported headers, false-positive flags, unresolved questions and refund status.

Never put seller names, shop IDs, transaction IDs, buyer information, account credentials or bank details in the discovery tracker.

## First-revenue definition

First revenue is counted only after a real customer has paid and the payment is confirmed as received and not immediately reversed. Do not count pipeline value, a verbal commitment, a draft invoice, a screenshot of an initiated transfer, or synthetic test data as revenue.

## Current blocker and operator action

The repository cannot identify or contact prospective sellers by itself. It has no authorized seller-contact account, no outreach permission list, and no human-approved business identity/payment method configured. An operator must send respectful, permission-compliant discovery invitations through a legitimate channel and record responses. The outreach script is in `SELLER_FIRST_OUTREACH_SCRIPTS_VI.md`.

No outreach is sent automatically by this project.
