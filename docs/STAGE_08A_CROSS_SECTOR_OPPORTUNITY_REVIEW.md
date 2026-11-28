# Stage 08A — Cross-sector opportunity evidence docket

**Research date:** 28 November 2026  
**Status:** research and deterministic prioritization only. No buyer interviews, paid pilots, listing, account creation, external communication, or revenue are claimed.

## Executive decision

The ecosystem will not build another generic CSV cleaner or generic AI receptionist as its next major product. Both areas have functioning substitutes and weak differentiation.

The current highest-priority research hypothesis is a **local-first finance operations exception desk** for bookkeeping/accounting service providers and small businesses reconciling invoice, payment, and accounting exports across disconnected tools. The intended first deliverable would identify exceptions for human review; it would not connect to bank accounts, post journals, approve invoices, initiate payments, or move money.

This is a research priority, not a validated business decision. The willingness-to-pay signal is based on stated survey preferences and must be tested against actual purchase behavior. Financial data security and handling risk reduce the candidate's score.

## Cross-sector evidence

### 1. SMB finance operations and integration

A May 2026 Datos Insights report prepared for Fiserv describes a Q1 2026 survey of 1,014 U.S. small-business financial decision-makers. Respondents cited manual data entry/administrative effort (24%), multiple platforms that do not communicate (22%), and payment/accounting reconciliation (18%). The report also records stated willingness to pay more for outcomes such as reducing financial administration and improving reconciliation.

Important qualification: the report was sponsored by Fiserv, focuses on U.S. SMBs, and reports survey preferences—not verified purchases, product retention, or willingness to buy this proposed tool. Source: https://www.fiserv.com/content/dam/fiserv-ent/final-files/marketing-collateral/white-papers/datos-smb-case-study-0726.pdf

**Candidate wedge:** source-agnostic, local processing of sanitized invoice/payment exports, producing a prioritized exception queue for a human bookkeeper. Start with one narrow reconciliation workflow, exact decimal arithmetic, explicit currency matching, and no accounting-system writes.

**Risks:** sensitive financial records, customer/vendor identifiers, country-specific accounting expectations, competition from incumbent accounting/AP platforms, and a longer trust-building cycle. The product must minimize input data, remain local initially, and receive a privacy/security review before any hosted processing.

### 2. Human-first lead response and quote follow-up

Quo reports analysis of 16.7 million missed calls across its own customers and says 69% did not receive a callback within 48 hours. This is a substantial operational signal, but it is vendor-customer data and should not be generalized to all businesses. Source: https://www.quo.com/blog/small-business-callback-statistics/

The competitive landscape is already mature. Jobber documents quote-follow-up automations that send up to two scheduled reminders on eligible plans. Source: https://help.getjobber.com/en/articles/automations/

Community signals are mixed. A cleaning-business discussion describes a simple human-first missed-call and quote-follow-up routine, with reminders to honor promised callback times. Another small-business thread describes a spreadsheet-based lead log with only two or three inquiries per week; a reply suggests free HubSpot or task tools may be sufficient for that volume. Sources:
- https://www.reddit.com/r/cleaningbusiness/comments/1xmu551/simple-missedcall-setup-thats-been_working_for/
- https://www.reddit.com/r/smallbusiness/comments/1reuvvi/inquiries-and-then-follow_up-how_to_manage_them/

**Decision:** retain this as a service/implementation hypothesis, not another standalone auto-text or AI voice product. Any future offer should improve measurement, ownership, promised-callback reliability, or cross-system handoff—and should avoid pretending that automated messages substitute for human service.

### 3. E-commerce operations

SKU.io's Q4 2026 Ecommerce Ops Pain Index reports that 45.2% of its 135 surveyed operators described manual data entry as a current problem and 31.1% described fragile spreadsheets. The data comes from its own evaluation-call sample (135 operators, 146 calls from 2021–2026); it is not a representative survey. Source: https://www.sku.io/research/ecommerce-ops-pain-index/

**Decision:** keep e-commerce operations in the portfolio, but do not assume a new exporter/CSV utility is differentiated. Require a specific integration failure or measurable exception workflow before expanding.

### 4. Generic CSV utilities and developer productivity

OpenRefine is a free, open-source, local data-cleaning and reconciliation tool. csvkit provides a free command-line suite for CSV conversion and processing. Sources:
- https://openrefine.org/
- https://csvkit.readthedocs.io/en/latest/

**Decision:** retain CSV Schema Guard as a technical asset and possible supporting tool, but stop treating a generic CSV tool as the primary commercial thesis. The existing products have not been purchased or validated by a buyer.

## Research-priority ranking

The score model uses the repository's existing weights: customer pain 20%, willingness to pay 20%, acquisition reachability 15%, differentiation 10%, delivery feasibility 10%, gross-margin potential 15%, and risk manageability 10%. Each criterion is assigned 1–5 by the project team. The weighted score is:

\[
S_j=\sum_i w_i\frac{r_{ij}}{5}
\]

The research-confidence adjustment is:

\[
A_j=S_j\times c_j
\]

where \(c_j\in[0,1]\) is a subjective evidence-confidence factor. It is not a statistical confidence interval. Neither score predicts revenue or proves demand.

| Candidate | Weighted score | Evidence factor | Adjusted priority | Main unresolved blocker |
|---|---:|---:|---:|---|
| SMB finance-ops exception desk | 69 | 0.45 | 31.05 | Sensitive data, no real buyer or paid commitment |
| Human-first lead-response audit | 73 | 0.35 | 25.55 | Strong incumbent features, no verified purchase intent |
| E-commerce ops exception reporting | 69 | 0.30 | 20.70 | Vendor-sample evidence and no validated export |
| Generic CSV utility | 56 | 0.20 | 11.20 | Free substitutes and no differentiation |

The lead-response candidate has the highest raw score for pain and delivery ease, but finance operations leads after evidence adjustment. This is a deliberate reminder that easier coding is not the same as stronger commercial evidence.

The scores and confidence factors are review judgments. They must be revised when new independent evidence arrives.

## Stage 08B — next build candidate

Build a narrow, local-first invoice/payment exception analyzer for service firms/bookkeepers:

1. Import explicitly mapped invoice and payment CSV exports.
2. Use Decimal arithmetic and strict currency equality.
3. Flag duplicate invoice keys, missing invoice references, currency/amount mismatches, partial payments, overpayments, and overdue unpaid balances.
4. Generate an aggregate report and a row-level exception report with only the fields needed for human review.
5. Never connect to a bank, initiate or schedule payment, post accounting entries, infer tax treatment, or decide that a fraud/error occurred.
6. Include synthetic examples, privacy limits, explicit mapping configuration, and a full audit trail of transformations.

Start with one invoice-to-payment reconciliation scenario rather than claiming full accounts-payable/accounts-receivable automation.

## Commercial gates

Before hosted deployment or handling real customer financial exports:
- Validate the workflow against consented, minimized, sanitized sample exports.
- Obtain independent evidence that the same recurring reconciliation problem exists in a narrowly defined buyer segment.
- Verify that existing accounting/AP tools do not already solve it at acceptable cost.
- Review data protection, retention, deletion, contracts, and security before any hosted processing.
- Require a verified distribution/payment route and human-authorized seller identity before publication or sale.

Until those gates are met, all candidates remain hypotheses. The current revenue status remains zero verified sales in this portfolio review.
