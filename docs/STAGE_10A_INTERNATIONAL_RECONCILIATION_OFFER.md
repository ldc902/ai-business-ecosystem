# Stage 10A — International reconciliation service offer and first-sale experiment

**Research checked:** 28 November 2026  
**Standalone package:** `finance-ops-exception-auditor` version `0.2.0`, including JSON and XLSX report formats.  
**Implementation status:** merged via PR #80 as commit `10c2885326c4460ac4040e7063987a519c62988d`. Post-merge CI passed on Python 3.11 and 3.12 (529 tests per version) plus Cloudflare Pages; the standalone wheel/XLSX smoke test and workflow-artifact upload passed. The artifact was publicly downloadable by repository readers and must not be treated as private storage. **Commercial status:** no seller account has been onboarded, no listing/proposal has been published or sent, no customer has been contacted, and no revenue is claimed.

## Executive decision

Add a narrowly scoped international service offer alongside the Vietnamese marketplace-settlement review. The first international offer is **invoice/payment CSV reconciliation with a privacy-minimized Excel exception workbook** for bookkeepers, outsourced finance teams, and small operations businesses.

The service does not attempt to compete with a full accounting platform. It offers a one-off export review and a bounded implementation deliverable. The existing tool matches exact invoice identifiers and validates supplier/currency equality. It is **not** a fuzzy bank-statement/ledger matcher, does not connect to banks, and does not infer matches from amounts/dates alone.

The current one-week objective is to make an accurate, portfolio-ready offer and prepare the seller profile/proposal material. A paid order inside one week remains uncertain because marketplace identity verification, buyer response, contract funding, and seller authorization are outside the repository.

## 1. Competitor and substitute comparison

| Alternative | What the buyer already gets | Advertised cost / access | Where our offer may differ | Why this is not a feature-for-feature claim |
|---|---|---|---|---|
| **Fiona AI** (Vietnam) | Shopee/TikTok integrations, per-order payout reconciliation, marketplace fees, ads, cost/profit visibility, reports, and tax-related books | Free trial; Starter advertises VND 79,000/month on annual billing or VND 99,000/month monthly | One-off offline file review; no recurring subscription or store OAuth connection required | Fiona is substantially broader and more automated. The offline service is only for a narrow one-time second opinion and does not calculate profit/tax or validate individual platform fees. |
| TikTok Shop Seller Center | Native Finance / Settled reports, downloadable exports, fees explanation and withdrawal records | Included with seller account | Independent parsing of two exports and a structured review workbook, using minimized fields | Seller Center remains the authoritative platform record. Our output does not override it or establish platform error. |
| Excel / Google Sheets / manual bookkeeping | Ad-hoc matching and formulas without a new paid product | Existing spreadsheet subscription or included tools | Deterministic exact-decimal matching, repeatable rules, duplicate/mismatch flags, and a consistent three-sheet report | A capable bookkeeper can perform the same work manually. We must demonstrate that repeatability or operator time is worth paying for. |
| Generic data-cleaning freelancers | Broad spreadsheet cleanup, deduplication, and data entry | Competitive marketplace pricing varies by scope | A defined invoice/payment schema and explicit exception semantics | No proprietary advantage or buyer demand is proven. Acquisition and reviews remain the main challenge. |

**Sources:**
- Fiona official product/pricing page: https://fiona.id.vn/ (checked 28 November 2026).
- TikTok Shop Vietnam Seller Center Finance/Fees documents: https://seller-vn.tiktok.com/university/course?content_id=825773561448193&lang=en and https://seller-vn.tiktok.com/university/essay?knowledge_id=753295858337537&lang=en.
- Upwork current reconciliation job example: https://www.upwork.com/freelance-jobs/apply/Account-Reconciliation-Automation-with-Python_~022125968759711647689/ (seen 28 November 2026).

## 2. The offer

**Working title:** Invoice & Payment CSV Reconciliation — Local Excel Exception Report

**Buyer:** bookkeepers, small service businesses, and operations teams holding separate invoice and payment exports.

**Problem addressed:** manual comparison of invoice and payment CSV files, duplicate references, supplier mismatch, currency mismatch, partial/overpayments, and overdue open balances.

### Strict pilot scope

- One minimized invoice CSV and one minimized payment CSV.
- Exact documented headers only.
- ISO `YYYY-MM-DD` dates and positive decimal amounts.
- Supplier and currency matching are exact; no FX conversion or netting.
- Up to 1,000 invoice rows and 1,000 payment rows in the initial offer, even though the CLI has a higher technical row limit.
- One output workbook with **Summary**, **Exceptions**, and **Limitations** sheets.
- Optional JSON output for machine-readable evidence and a short explanation of the findings.
- Delivery target: two business days after the supported files and scope have been accepted.

### What the client receives

1. A summary workbook with row counts, matched/excluded payment counts, exception counts and SHA-256 source fingerprints.
2. An exception sheet showing source row numbers, severity, currencies, invoice/payment amounts and the open balance where it can be calculated.
3. A limitations sheet with the review-only boundary and required manual checks.
4. No raw invoice IDs, payment IDs, supplier IDs, or invoice numbers in the report.
5. A concise handoff note explaining the exception codes and what a human reviewer should inspect.

### Explicit exclusions

- No PDF or bank-statement OCR.
- No fuzzy matching or automatic match by amount/date/reference alone.
- No payment approval, bank access, payment initiation, journal posting or accounting-system write.
- No tax, legal, fraud, debt, audit, or underpayment conclusion.
- No FX conversion, credit-note/refund netting, or mixed-currency sum.
- No buyer contact data, account credentials, bank details, OTPs, tax IDs or identity documents.
- No sending of files or report contents to AI providers.

If a buyer needs bank-statement-to-ledger matching by date/amount/reference, that is a **separate custom-development scope**. The current product must not be represented as already supporting it. First inspect sanitized headers and agree matching rules; then quote a separate contract.

## 3. Pricing experiment — hypothesis, not a tariff

Initial fixed-price test: **US$35** for one invoice CSV plus one payment CSV, up to 1,000 rows per file, one currency per invoice, one Excel workbook, and one clarification round.

This is an unvalidated price experiment chosen to bound the first delivery, not an estimate of market value or a revenue forecast. If the client needs additional mappings, multiple currencies, statement matching, or automation integration, do not silently include that work. Create a separate scope and quote only after reviewing sanitized sample headers.

For a recurring automation job, a time-and-materials offer can be considered after the first fixed-scope delivery. Do not promise a recurring service before support time and edge cases are measured.

## 4. International sales and settlement route without an international card

### Preferred first marketplace route: Upwork Direct to Local Bank

Upwork's current help page lists Vietnam (VND) as supported for Direct to Local Bank. It publishes a US$0.99 withdrawal fee, a three-day security activation period for a newly added method, and arrival usually within four days after a withdrawal is sent. Bank fees may still apply, and the beneficiary name must match the verified Upwork name.

- Seller identity/KYC and account onboarding are completed by the real seller, not by the ecosystem.
- The connected Vietnamese bank account is a payout destination; an internationally enabled debit/credit card is not required to receive a completed marketplace payout.
- Upwork may hold funds according to contract type, client approval, and its security period. A proposal or funded milestone is not settled bank revenue.
- The account must be in the owner's real identity and comply with the platform's tax and service rules.

Official references:
- https://support.upwork.com/hc/en-us/articles/211063888-How-to-withdraw-earnings-with-Direct-to-Local-Bank
- https://support.upwork.com/hc/en-us/articles/211060918-How-to-get-paid-on-Upwork
- https://support.upwork.com/hc/en-us/articles/211060578-What-are-the-fees-limits-and-timing-of-Direct-to-Local-Bank-payments

### Alternative rails

- Direct customer in Vietnam: bank transfer to the real seller's own account, following local invoicing/tax rules.
- International direct customer: only use PayPal Business or Payoneer after the seller's own account is approved and linked/verified. Do not assume onboarding, receiving, or FX is instant.
- Gumroad may support a VND bank payout for Vietnam but imposes a standard payout threshold/hold and new-account review; it is not the first-week cash route.
- Paddle is reserved for a later eligible software product; supplier verification and its payout threshold/currency must be checked first.
- Lemon Squeezy is not selected for new onboarding: its current documentation says sign-ups are closed and it plans to shut down on 31 March 2027.

The domestic-only card issue and the ability to receive an international bank payout are separate. This offer does not need paid overseas subscriptions, paid APIs, or cloud hosting to deliver the first job.

## 5. Current marketplace evidence — and its limits

A public Upwork listing titled “Account Reconciliation Automation with Python” was visible on 28 November 2026. It requested bank-statement/ledger export automation, CSV/Excel cleanup, transaction matching, an exception report, and a reusable tool; it advertised US$10–15/hour and displayed 20–50 proposals and one interview at the time checked.

This supports the existence of at least one buyer request for reconciliation automation. It does **not** prove the current tool satisfies that job's bank-statement matching requirement, that the listing is still open, that our seller profile would rank, or that we could win the contract. The correct response is an honest proposal for a bounded discovery phase/custom scope—not a claim that the existing invoice matcher already implements every requested matching rule.

## 6. First-week experiment plan

| Day | Internal work | Evidence gate |
|---|---|---|
| 1 | Build and test the client-ready XLSX workbook; generate a synthetic sample; make the product README and scope explicit | Workbook passes tests and contains no raw identifiers or formulas |
| 2 | Prepare an honest Upwork profile summary, fixed-scope service description, portfolio sample, and one tailored proposal draft | No false credentials, customer results, or unsupported capability claims |
| 3 | The real seller completes any marketplace identity/onboarding and payout-bank steps in their own account | Account approved and payout route shown as eligible; never share the login or OTP |
| 4–5 | Review live, suitable jobs; send only tailored proposals through the authorized seller account; assess responses | A buyer funds a milestone or accepts a fixed-price contract |
| 6–7 | Deliver only the agreed, supported scope; record actual time and client feedback | Record a paid order only when the platform confirms cleared funds; bank settlement is a separate event |

**No automatic outreach is enabled.** The project does not hold an authorized Upwork account, the owner's verified identity, or a payment profile. It will not create an account in someone else's name, accept platform terms on the owner's behalf, buy Connects, submit KYC, send proposals as the owner, or move money. These tasks need the real seller's authorization.

## 7. Prepared proposal draft

> Hello — I can help create a repeatable CSV/Excel reconciliation workflow and a review-ready workbook. My existing local tool performs exact invoice-ID matching, supplier and currency checks, and flags duplicates, partial/overpayments, missing invoice references, and overdue balances. It produces Summary, Exceptions, and Limitations sheets and omits raw IDs from the report.
>
> One scope point to confirm before committing: the current tool does not yet perform fuzzy bank-statement/ledger matching by amount/date/reference or import PDFs. I would first review sanitized column headers and a small synthetic/sample mapping, agree the exact match rules and tolerance policy, and then quote the additional bank/ledger matching work separately. I do not need bank logins, account access, or OTPs.
>
> If that staged approach fits, I can outline the input schema, acceptance tests, and a small first milestone before any larger automation build.

This draft is not submitted. Edit it to match the seller's real experience and platform profile before use.

## 8. Current status and stop conditions

- Product code: implemented locally in the repository; XLSX workbook generation is being added in Stage 10A.
- Synthetic data: present; no real client export has been validated.
- Public offer: not published.
- Upwork/PayPal/Payoneer account: not connected or verified in the ecosystem.
- Customer outreach: none sent.
- Paid order: zero.
- Bank settlement: zero.

Do not treat tests, sample files, listings, proposals, interviews, or platform balances as bank revenue. No paid infrastructure or AI-provider usage is required for this experiment. Stop and re-scope if the client's files need unsupported matching, contain sensitive data, or require accounting conclusions.
