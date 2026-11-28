# Stage 10J — Buyer-validation kit and competitive re-evaluation

**Research checked:** 28 November 2026.  
**Status:** merged via PR #89 in commit `1b795d17ae6f4584b0cc962c3c44e693a2009bcc`. Post-merge CI run `46124146424` passed 569 tests on Python 3.11 and 569 on Python 3.12. Standalone distribution run `46124146439` built artifact `bank-ledger-reconciliation-0.1.1` (artifact ID `15255325874`; created 28 November 2026; expires 12 December 2026). The wheel built, installed and passed its synthetic JSON/XLSX smoke test. The separate demo pack was regenerated from the 0.1.1 wheel and verified to contain eight expected sheets, zero formulas, no synthetic source IDs/references in its outputs, matching metrics, and a valid ZIP archive.
**Decision:** keep Bank & Ledger Reconciliation Workbench 0.1.1 as a **conditional pilot candidate only**. Do not represent it as a differentiated general reconciliation product or begin another feature-development stage until buyer evidence justifies it.

## 1. Why this stage changes the previous decision

Stage 10I preferred the existing bank/ledger tool over generic CSV validation because public buyer requests and service listings show demand for reconciliation deliverables. A deeper scan found important substitutes that were missing from the first comparison:

- **OpenRecon** is described as a free MIT-licensed local CLI/library with no network calls. It accepts flexible CSV column naming, has common presets, uses Decimal, and describes a heuristic match phase for rows without shared IDs using currency, amount tolerance, and date windows.
- **Shard Tools Local Reconciliation Suite** offers free browser-local CSV and XLSX comparison, supports configurable reference/amount/date/currency rules, fee allowance and optional FX, and states that files are not uploaded.
- **Vexyn Transaction Matcher** offers free browser-local two-CSV comparison, amount/date matching, and exports to generic CSV, QuickBooks CSV, Xero CSV, QIF, and JSON.

These are direct or near-direct substitutes. Their existence means that "runs locally", "CSV reconciliation", and "an Excel exception report" are not sufficient differentiation by themselves.

The existing workbench may still appeal to a narrower operator who values conservative acceptance rules, a reproducible eight-sheet Excel review schedule, exact Decimal amount strings, and a visible separation between accepted matches and review-only candidates. But the market has not told us that this is a purchasing priority. That is now the hypothesis to test—not an established advantage.

## 2. Current market evidence and limits

### Direct substitutes

| Substitute | Publicly described capability | Implication |
|---|---|---|
| OpenRecon (free/open source) | Local CLI/library, flexible CSV header detection, Decimal arithmetic, presets, heuristic matching by currency/amount/date when IDs do not correspond | Technically broader than our rigid six-column input and conservative exact-reference matcher |
| Shard Tools Local Reconciliation Suite (free) | Browser-local CSV/XLSX reconciliation, configurable field mappings/rules, optional FX and fee allowance | A buyer may already have a no-upload, no-cost workflow without installing Python |
| Vexyn Transaction Matcher (free) | Browser-local amount/date matching and exports for generic CSV, QuickBooks, Xero, QIF, JSON | Makes generic two-file matching a commodity feature |

The competitors' pages are provider descriptions, not independent security audits or guarantees. A buyer must verify the tool's actual processing model and security claims before using financial data.

### Services and buyer requests

- An Upwork account-reconciliation automation job was crawled 28 November 2026 and described a monthly Python tool for bank/ledger CSV or Excel imports, amount/date/reference matching, exception reasons, a multi-tab Excel report, current-period completion and a user guide. It displayed a US$10–15 hourly budget, 20–50 proposals, and one interview when retrieved. The request is broader than our current software; it asks for accounting knowledge and work beyond automated report generation.
- An Upwork seller lists a US$10 single-account reconciliation starter for up to 50 transactions and one-day delivery.
- Another Upwork seller lists a bank/payment Excel service at US$75 / US$150 / US$250 tiers.
- A structured workbook/exception service lists US$89 / US$229 / US$499 tiers for 500 / 3,000 / 10,000 combined rows, with one to five file pairs across tiers. Its description excludes fuzzy matching, many-to-many matching, FX conversion and bookkeeping judgments.

These are current public listing prices and scope claims—not verified purchases, completed sales, provider quality, or our achievable price. The US$29 pilot is retained only as a price-test hypothesis, not a benchmark or recommendation to publish.

### Evidence that the underlying pain exists

A Fiserv-sponsored Datos Insights survey of 1,014 US small-business financial decision-makers, fielded in Q1 2026, reports that 24% cited too much time spent on manual data-entry/administrative tasks and 18% cited reconciling payments with accounting records among their top cash-flow/invoice/payment challenges. The study suggests the general problem exists in its US SMB sample, but it does not validate demand for this product, identify our target buyer, or establish willingness to pay. Sponsorship and geographic scope must be kept in mind.

## 3. Revised product position to test

**Do not sell "automated bank reconciliation".** The existing software is a local export-pair review generator with deliberately limited auto-acceptance.

Potentially test this narrower proposition:

> A repeatable local Excel review pack for two structured bank and ledger CSV exports, where only a unique one-to-one reference pair that also satisfies currency, direction, amount and date rules is accepted automatically. Similar amount/date pairs remain review-only instead of being guessed.

The value proposition to test is *conservative, inspectable treatment of exceptions*, not feature breadth, AI, full accounting automation, or a claim that our tool is safer than alternatives.

### Actual capability boundary

- Two UTF-8 / UTF-8-BOM CSV inputs with exact six-column schemas.
- Unique reference on each side, same currency and direction, within explicit amount tolerance and date window, and reciprocal one-to-one pairing for an accepted match.
- Amount/date-only candidates are never auto-accepted.
- Eight-sheet XLSX review report: Summary, Control Totals, Matched, Review Candidates, Exceptions, Unmatched Ledger, Unmatched Bank, Limitations.
- Amount strings remain text; workbook has no formulas; raw source IDs and references are omitted from the workbook.
- Local execution only. No provider calls, bank APIs, cloud upload, accounting writes, or payments.

Not supported: native XLSX input, flexible header mapping, fuzzy payee/description matching, split/merged/many-to-many transactions, FX, fees, chargebacks, reversals/refunds, statement balance roll-forward, ERP/bank connectivity, journal posting, or accounting sign-off.

## 4. Synthetic portfolio sample prepared

A downloadable sample pack is generated outside the repository at `/mnt/data/bank-ledger-reconciliation-demo-pack-0.1.1.zip`. It includes synthetic ledger/bank CSVs, the corresponding JSON and eight-sheet XLSX report, the pilot scope, run metadata, and SHA-256 checksums.

The sample fixture has four ledger records and five bank records. It demonstrates one accepted unique-reference match, three review-only amount/date candidate pairs, two exception groups, split control totals, and pending human review. The generated workbook was checked to contain the eight expected sheets, zero formulas, and no input IDs or reference values.

This is a portfolio asset, not evidence of a customer delivery. It must remain marked synthetic; do not imply that a client used it.

## 5. Buyer discovery experiment — no real financial files

The attached guide is `docs/BANK_LEDGER_BUYER_DISCOVERY_GUIDE.md`. It is designed for five qualified bookkeepers, outsourced finance operators, or small-business finance owners. The objective is to discover their current reconciliation process, exception types, time cost, existing tools, export compatibility, and whether strict no-guess matching is valuable.

Do not ask interviewees to send account statements, real transaction rows, bank login details, passwords, OTPs, full account numbers, customer names, or other live financial data. Ask only for redacted headers, field labels, and synthetic examples during initial discovery.

Record anonymized, pseudonymous observations in `docs/templates/bank_ledger_pilot_metrics.csv`. Do not enter names, emails, phone numbers, bank information, account credentials, or customer file contents into the repository.

## 6. Go / pivot / stop criteria

**Proceed to a funded pilot only if:**
1. At least five qualified buyer conversations are completed by the real seller or an authorized human.
2. At least three buyers independently describe a recurring bank/ledger export comparison problem with a measurable time or exception burden.
3. At least two confirm their current files already have stable shared references and fit the exact six-column CSV boundary, or are willing to map them outside the paid pilot.
4. At least one buyer is willing to fund the proposed bounded US$29 test (or explicitly negotiate a paid scope) before sharing any real file.
5. A secure platform file channel, lawful authorization, local processing, and retention/deletion agreement are in place.

**Pivot if:** buyers value an export mapping or audit-style exception pack but the current schema is too rigid. Only then specify a paid schema-mapping task, with synthetic examples and a new regression suite before implementation.

**Stop if:** buyers expect full accounting close, false-positive-free fuzzy matching, statement balance certification, FX/fees/reversals, or accounting judgments; free local tools meet their needs; or no concrete buying signal appears after five qualified conversations.

No engineering work on fuzzy matching or expanded schemas is authorized by this document. A qualified buyer's funded scope or repeated independent evidence must precede it.

## 7. Unit economics: measure before setting a tariff

The discovery and operating-time template is `docs/templates/bank_ledger_pilot_metrics.csv`; the fee, delivery-cost, and settlement template is `docs/templates/bank_ledger_delivery_costs.csv`. Calculate using real platform charges and realized exchange rates at the time of a completed transaction, not generic fee assumptions.

For gross contract value \(P\) USD, actual percentage platform fee \(f\), fixed platform/withdrawal charges \(F\) USD, direct delivery costs \(C\) USD, delivery hours \(h\), actual realized VND-per-USD exchange rate \(r\), and bank-side VND charges \(B\):

\[
\text{Net USD before tax} = P(1-f)-F-C
\]

\[
\text{Net VND before tax} = \text{Net USD before tax}\times r-B
\]

\[
\text{Net effective hourly USD} = \frac{\text{Net USD before tax}}{h}
\]

Taxes and seller-specific obligations are not estimated in this model; the seller must determine them independently. Do not count a proposal, funded milestone, pending withdrawal, or gross platform balance as settled bank revenue.

At the US$29 hypothesis, gross hourly yield before all fees/costs is US$29/hour at one hour, US$14.50/hour at two hours, and about US$9.67/hour at three hours. This is simple arithmetic, not a pricing recommendation. Record all time, including discovery, messaging, setup, file preflight, exception review, delivery, and revisions.

## 8. Human-only and privacy boundary

The seller account owner alone completes identity/KYC, platform terms, proposals, contracts, and payout setup. The ecosystem has not published an offer, contacted a buyer, submitted a proposal, received a real customer financial file, completed a paid order, or collected revenue.

For any later real file: authorization and lawful basis must be confirmed; the seller must inspect it for sensitive fields before acceptance; files must be received through the marketplace-approved secure channel; work must remain local and access-controlled; data must not be uploaded to LLM providers or public repositories; and retention/deletion terms must be agreed and honored.

## 9. Source register — checked 28 November 2026

1. OpenRecon project page: https://naresh-paturi-community.github.io/openrecon/
2. Shard Tools Local Reconciliation Suite: https://shard.tools/tools/local-reconciliation-studio
3. Vexyn Transaction Matcher: https://vexyn.app/transaction-matcher
4. Upwork Account Reconciliation Automation with Python: https://www.upwork.com/freelance-jobs/apply/Account-Reconciliation-Automation-with-Python_~022125968759711647689/
5. Upwork US$10 reconciliation starter / 50 transactions: https://www.upwork.com/services/product/admin-customer-support-i-will-provide-expert-bank-reconciliation-using-ms-excel-and-csv-data-2052833116509925290
6. Upwork Bank & Payment Reconciliation in Excel ($75 / $150 / $250): https://www.upwork.com/services/product/admin-customer-support-bank-payment-reconciliation-in-excel-2006573705529726870
7. Upwork Excel reconciliation workbook ($89 / $229 / $499): https://www.upwork.com/services/product/development-it-excel-reconciliation-with-matched-records-and-an-exception-report-2120775250799820381
8. Upwork bookkeeping cleanup/reconciliation job ($40/hr, estimated 10–20 hours): https://www.upwork.com/freelance-jobs/apply/Bookkeeping-Cleanup-and-Account-Reconciliations_~022125339495129630239/
9. Fiserv/Datos Insights, Too Many Tools, Not Enough Bank (Q1 2026 survey of 1,014 US SMB decision-makers): https://www.fiserv.com/content/dam/fiserv-ent/final-files/marketing-collateral/white-papers/datos-smb-case-study-0726.pdf

Prices and capabilities can change. Listing prices are not verified transactions, and the sponsored survey does not validate our offer.
