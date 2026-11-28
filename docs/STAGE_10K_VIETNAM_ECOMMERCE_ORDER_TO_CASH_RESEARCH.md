# Stage 10K — Vietnam multi-channel e-commerce order-to-cash discovery

**Research date:** 28 November 2026  
**Status:** desk research only. This is a new discovery hypothesis, not a product decision. No buyer interviews, outreach, real exports, contracts, or revenue are claimed.

## Executive decision

Keep the Stage 10J Bank & Ledger Reconciliation Workbench and the earlier TikTok settlement analyzer frozen as existing research assets. Do not add matching rules, integrations, hosting, or customer-data ingestion.

Open a separate, research-only discovery lane for **Vietnam multi-channel e-commerce order-to-cash (O2C) exception handling**. Public job descriptions show that finance operators are asked to reconcile marketplace orders, invoices, fulfilment/3PL and COD collections, platform fees/adjustments, refunds/returns, bank settlements, and accounting records. Specialist service vendors also market this work. This is evidence that the workflow exists and consumes skilled labor; it is **not** proof that companies will buy a new software product from this project.

The likely opportunity, if validated, is not another generic bank matcher or TikTok settlement calculator. It may be a narrowly scoped, human-reviewed exception workbench for finance teams whose existing platform integrations do not cover a specific hand-off between order, fulfilment, COD, settlement, and accounting sources. The exact gap must come from buyer interviews, not from the current codebase.

## What the current evidence says

### 1. The workflow is broader than two-file bank reconciliation

A Vietnamese e-commerce accounting vacancy at HORIZON VENTURE VIETNAM describes end-to-end order-to-cash work across TikTok Shop/Shopee, 3PL and COD collections, bank settlement, invoices, and accounting. The role asks for three-way checks between order, invoice, and payment records; marketplace fees, commissions, service/transaction fees, vouchers, seller discounts and shipping subsidies; and investigation of cancellations after shipping, returns/refunds, failed delivery, unremitted COD and 3PL collection gaps. The page showed a finance/accounting role, not a request to purchase software.

A Skinetiq e-commerce reconciliation role also describes reconciliation across ERP/OMS/WMS, marketplaces, banks and payment gateways. These postings are useful evidence of work and exception categories, but hiring demand cannot be converted into software demand or willingness to pay.

### 2. Existing providers already address parts of the workflow

- **MISA AMIS / MISA ASP:** public product documentation describes bank statement import/reconciliation and suggested matches. These are incumbent accounting workflows. They are not evidence that every marketplace/3PL hand-off is solved for every seller.
- **DIGITA / Xero services:** public service pages describe bank statement imports, bank rules and automated or suggested transaction matching. These are provider claims; do not assume their exact fit for a particular Vietnam seller.
- **Invoi:** publicly describes importing bank statements and matching transactions to invoices. This addresses part of invoice-to-cash, not necessarily the full marketplace-to-3PL-to-bank chain.
- **VAR eCOM (Vietnam):** markets accounting/operations services for sellers across Shopee, TikTok Shop, Lazada and other channels, including COD, bank reconciliation, inventory and invoicing. A service competitor may solve a broader workflow by human delivery.
- **SmartB Studio:** markets a regional marketplace reconciliation engine connecting marketplace payouts with orders, returns, fees, vouchers, bank and ledger data. Its public examples are not proof of Vietnam market presence; treat it as a regional product benchmark, not a confirmed local competitor.
- **Native seller/marketplace exports and spreadsheets** remain important substitutes. The Stage 01 TikTok settlement review already found that Seller Center provides finance/settled data, details, reports and fee explanation exports.

Vendor pages describe claimed capabilities; they are not independent security, accuracy, adoption, or customer-outcome audits. A buyer interview must ask which features are actually used, what is paid for, and where the operator still works manually.

## Evidence table and interpretation

| Evidence | What it supports | What it does not prove |
|---|---|---|
| HORIZON e-commerce reconciliation accounting vacancy (Vietnam; updated 19 November 2026 on the retrieved page) | An employer assigns staff to cross-system order/invoice/payment and COD/settlement exception handling | That an employer would buy our software, or that the advertised role's workflow is representative of all sellers |
| Skinetiq e-commerce reconciliation role | ERP/OMS/WMS, marketplace, bank and payment-gateway hand-offs are recognized operational responsibilities | Software budget, repeatable unmet need, or a small-seller product opportunity |
| MISA, DIGITA, Invoi product/service pages | Bank, invoice and transaction matching are incumbent capabilities | That all complex multi-channel/3PL workflows are covered or uncovered |
| VAR eCOM service page | A Vietnam specialist service provider positions itself around multi-channel seller accounting and reconciliation | Market share, service quality, or the existence of an unmet software gap |
| SmartB Studio page | A regional product illustrates a more integrated marketplace payout-to-order/ledger proposition | Confirmed Vietnam deployment, demand or commercial traction |

## Workflow hypothesis to investigate

Map the real process without assuming every seller uses every system:

1. **Order:** Shopee, TikTok Shop, Lazada, webstore or another sales channel records order, voucher, seller discount and cancellation events.
2. **Invoice:** e-invoice/accounting records are issued, amended or cancelled under the seller's applicable process.
3. **Fulfilment:** seller warehouse, OMS/WMS or third-party logistics provider records shipment, delivery, failed delivery, return and stock movement.
4. **Collection:** courier/3PL records COD collected, fees, remittance batch, short remittance and pending amount.
5. **Marketplace settlement:** platform reports gross/revenue components, commissions, transaction/service fees, shipping subsidies, vouchers, refunds, adjustments, reserves and net settlement.
6. **Payment rail:** bank or payment gateway records actual credit, transfer fee, date and reference.
7. **Accounting close:** finance staff post or review receivables, revenue, fees, VAT/e-invoice, inventory/cost and period-end balances using the accounting/ERP system.

Not every workflow contains all seven stages. Interviewees must draw their own source-to-source path, identify the legal/operational source of truth, and explain how exceptions are currently resolved. Never imply that a CSV tool can replace accounting judgment or statutory records.

## Existing project assets and fit

| Existing asset | What it actually does | Gap against this hypothesis |
|---|---|---|
| TikTok Shop settlement analyzer, `ai-ecosystem-reconcile` | Local CSV/XLSX aggregate review of a TikTok Finance/Settled export; reports aggregate actual settlement, reported revenue/fees and selected data-quality signals | Not multi-platform, not order/invoice/3PL/COD/bank matching, not per-order fee recalculation, and not proof of underpayment. A real sanitized Seller Center workbook has not been validated against the parser |
| Bank & Ledger Reconciliation Workbench 0.1.1 | Local two-CSV matcher; unique one-to-one stable references only; exact amount/currency/direction/date checks; human review for ambiguous candidates | Does not model orders, returns, COD remittance batches, invoices, marketplace settlement components or multi-source many-to-many flows |
| Finance Operations Exception Auditor 0.2.0 | Local invoice/payment CSV review; Decimal arithmetic; supplier, invoice, partial/overpayment and overdue exception flags | Does not model marketplace platform fees, order/fulfilment lifecycles, COD/3PL remittances, or return/refund events |

Do not combine these products into a new architecture before discovery. Their matching keys, event semantics, source authority, aggregation levels and exception policies are different. A shared “reconciliation engine” would be an architectural assumption without evidence.

## Narrow hypothesis to test

> Some Vietnam e-commerce finance teams that sell across multiple marketplaces or use separate 3PL/COD providers still spend recurring manual time matching settlement, delivery/return and cash-remittance records to orders and accounting records, because a specific cross-system hand-off is not reliably covered by the tools they already pay for.

Possible first service outcome, only if buyers confirm it: a **local, human-reviewed exception register** for one recurring hand-off, using agreed minimized exports and synthetic/schema-only discovery first. Do not preselect “COD”, “marketplace fee”, “returns”, or “invoice” as the winner. Identify the most common and valuable exception from independent interviews.

## Who to interview

Complete 10 qualified conversations before changing the product roadmap:

- 3 owners or finance leads at multi-channel online sellers.
- 3 in-house e-commerce accountants / O2C finance operators.
- 2 outsourced accounting or e-commerce finance service providers.
- 2 operations/finance managers who oversee marketplace + 3PL/COD hand-offs.

These are sampling targets, not a claim about market proportions. Include different seller sizes and at least two channel configurations. At least one marketplace-only respondent group should be compared with respondents using a separate courier/3PL or COD provider.

A qualified participant must have personally performed, supervised or approved the reconciliation in the last 90 days. A general business owner who delegates all finance work and cannot describe the workflow is not a qualified workflow interview.

## Questions and evidence standard

Use `docs/VIETNAM_ECOMMERCE_ORDER_TO_CASH_INTERVIEW_GUIDE_VI.md`. Ask for the most recent completed close, the actual sequence of files/systems, exception types, processing time, current workaround, consequences, existing paid systems/services, and who approves a purchase.

Record only pseudonymous observations in `docs/templates/vietnam_ecommerce_o2c_discovery.csv`. Do not request or store live order rows, invoice files, customer/buyer personal data, account statements, bank details, platform credentials, OTPs, cookies, or screenshots containing personal/financial information.

Classify each statement:
- **Observed workflow fact:** a concrete process, system, prior reconciliation, or previously paid service described from recent experience.
- **Measured/estimated burden:** time, frequency, row volume, error or cash timing impact; label estimates clearly.
- **Opinion:** preference or feature idea without evidence of actual use or cost.
- **Buying evidence:** budget owner requests a written scoped proposal, signs a pilot scope, or funds a specific pilot. Polite interest is not a buying signal.

A job listing is not a buyer interview. A vendor feature page is not a product audit. A schema screenshot is not permission to process a real export.

## Go / pivot / stop gate

Do not start feature engineering for this lane unless all of the following internal gates pass:

1. **10 qualified interviews** across at least 8 independent businesses/service providers.
2. At least **4 participants** independently describe the same recurring cross-system exception or reconciliation hand-off.
3. At least **3 of those participants** quantify its frequency and time/cost or operational consequence from a recent period.
4. At least **3 independent organizations** can describe compatible source fields and provide a redacted header-only mapping or synthetic schema. No real customer rows are needed at discovery stage.
5. At least **one buyer with purchase authority** signs or funds a clearly scoped paid pilot; a written request for a free test does not pass.
6. The pilot can be handled lawfully and safely: seller authorization, minimum necessary data, an agreed secure transfer, local processing, access control, retention/deletion terms and human review.

**Stop or pivot** if existing MISA/accounting functions, native marketplace reports, spreadsheets or a service provider already solve the exact pain at acceptable cost; the exception is too infrequent; schemas differ too much to define a safe bounded pilot; the work requires accounting/tax/legal determinations; or manual delivery cost exceeds realistic buyer willingness to pay.

The gate counts are internal decision rules for this experiment, not statistically validated market thresholds.

## Pricing and unit economics

Do not reuse the Stage 10J US$29 hypothesis or the earlier TikTok VND 99,000 hypothesis for this different job. No price is set yet.

For each candidate pilot, measure:
- operator preparation, mapping, parsing, exception review, explanation and support time;
- variable software/payment/transfer costs;
- any reviewer/accounting specialist cost;
- buyer's current cost of labor or service, frequency, and consequence of unresolved exceptions.

A minimum one-off price can later be estimated as:

`P_min = (H × R + V) / (1 - f - m)`

where (H) is measured delivery hours, (R) is the required hourly labor rate, (V) is other fixed variable delivery cost, (f) is the proportional transaction/payment fee, and (m) is the target contribution-margin fraction. This is a cost floor model, not a market price; it is valid only when (f+m<1). Buyer willingness to pay must be tested separately.

## Safety and commercial boundaries

- No feature development, integrations, hosted uploads, or cloud financial-data processing before the go gate.
- No scraping seller contact details, mass unsolicited messaging, pretending to be a platform, or claiming a seller relationship. The user/operator must send any approved invitation from their real identity and permitted channel.
- No marketplace account creation, KYC, platform-term acceptance, seller listing, proposal, contract, invoice or payment action by the AI.
- Do not send customer financial files, invoice/order data, reference values, hashes tied to a real file, or reports to LLM providers, public GitHub, or unapproved cloud services.
- Discovery records must not contain participant names, shop IDs, emails, phone numbers, account details, buyer information or exact transaction data.
- A future pilot requires explicit scope and written authorization. This tool is not an accounting audit, tax/legal service, fraud detector, statutory record, or proof of platform underpayment.
- Keep spend at 0 VND for this desk-research stage. The previously stated 10,000,000 VND ceiling remains no spending authorization.

## Sources checked on 28 November 2026

1. CareerViet / Tuoi Tre Jobs, HORIZON VENTURE VIETNAM, “Accounting Officer (E-Commerce Reconciliation)” — https://vieclam.tuoitre.vn/en/search-job/accounting-officer-e-commerce-reconciliation.35C8E3EA.html
2. Skinetiq, “E-commerce Reconciliation Accountant” — https://vn.linkedin.com/jobs/view/e-commerce-reconciliation-accountant-at-skinetiq-4386135952
3. VAR eCOM, Vietnam e-commerce accounting services — https://varecom.vn/
4. SmartB Studio, Marketplace Reconciliation Engine — https://smartb.studio/reconciliation-engine/
5. MISA AMIS, bank reconciliation functionality — https://amis.misa.vn/ (feature-specific documentation pages were checked during this review)
6. MISA ASP, accounting and bank-statement workflow — https://asp.misa.vn/
7. DIGITA, Xero implementation and bank reconciliation services — https://www.digita.com.vn/
8. Invoi, invoice and bank-statement matching — https://invoi.vn/
9. TikTok Shop Vietnam Seller Center finance/settlement guide and fee documentation, as previously captured in `docs/STAGE_01_MARKET_CHECK_2026-11-27.md`.

**Source limitations:** job postings may expire and reflect one employer's role design. Vendor sites describe their own offerings and may change. SmartB is treated as a regional benchmark, not a confirmed Vietnam competitor. This desk research has no interviews, independently tested products, representative survey, observed purchases, or evidence of our ability to win a customer.


## Stage 10L evidence update — incumbent coverage checked again (28 November 2026)

A closer review of primary vendor documentation increases the competitive bar:

- MISA eShop's own help center documents direct Shopee, TikTok Shop and Lazada workflows, including channel connection, order synchronization, cancellation/return/refund handling, adjustment invoices and order reconciliation: https://helpeshop.misa.vn/kb/ban-tren-san-thuong-mai-dien-tu
- MISA's marketplace revenue report describes per-channel revenue, fees, shipping, transaction fees, return fees and tax components: https://helpeshop.misa.vn/kb/bao-cao-chuoi-doanh-thu-theo-san-tmdt
- BOMAX describes a Vietnam marketplace-operations service in which its team reconciles marketplace payout files against delivered orders, separates fees/vouchers/affiliate commissions/returns, and provides weekly gap reports and SKU/channel profit reports: https://bomax.vn/en/dich-vu/doi-soat-du-lieu
- BOMAX's ecosystem page labels several capabilities as live, in development or coming soon; it must not be assumed that every roadmap item is available today: https://bomax.vn/en/he-sinh-thai
- A current CareerViet vacancy for HORIZON VENTURE VIETNAM, updated 25 November 2026, explicitly describes multi-channel order-to-cash across Shopee, TikTok Shop, Meta, warehouse, 3PL/COD, invoices, fees, returns/refunds and MISA: https://vieclam.tuoitre.vn/en/search-job/accounting-officer-e-commerce-reconciliation.35C8E3EA.html

**Interpretation:** This strengthens the evidence that the work exists, but also strengthens the incumbent/service competition. MISA appears to cover more marketplace workflow than the earlier high-level review acknowledged; BOMAX markets a managed reconciliation service directly adjacent to the hypothesized gap. Do not pitch a general marketplace reconciliation engine, and do not assume a seller using MISA still has an unmet problem. Interviews must test actual feature adoption, integration coverage, manual exceptions, service spend, and the exact hand-off left unresolved. A vacancy is not a buyer, and vendor feature claims have not been independently audited.

**Updated discovery emphasis:** recruit finance operators who can compare their current MISA/accounting setup and any marketplace-operations provider with the actual remaining manual work. Ask for one recent exception that survived the existing system. If participants cannot name such an exception with measurable frequency/cost, close this opportunity rather than inventing a software gap.
