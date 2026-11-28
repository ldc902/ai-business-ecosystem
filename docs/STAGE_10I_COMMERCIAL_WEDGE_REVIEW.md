# Stage 10I — Commercial wedge review: pause generic CSV validation, test bank/ledger reconciliation

**Research date:** 28 November 2026  
**Status:** merged via PR #88 in commit `6cd176d92c38e4c4515cf799d8b1a3dfc4e6251e`. Post-merge CI run `46122806776` passed 569 tests on Python 3.11 and 569 tests on Python 3.12. Standalone distribution run `46122806772` built artifact `bank-ledger-reconciliation-0.1.1` (artifact ID `15254935056`; created 28 November 2026; expires 12 December 2026). The downloaded ZIP passed integrity checks; the wheel installed in a local virtual environment and the CLI generated an eight-sheet XLSX from a synthetic CSV pair. The workbook contained two accepted unique-reference matches, one review-only candidate, and zero formulas; exit code 1 correctly signaled the outstanding human-review candidate.
**Decision:** pause CSV Quality as the primary sales experiment. Prioritize a tightly scoped Bank & Ledger Reconciliation review pilot using the already implemented 0.1.1 workbench. This is a prioritization decision, not validation of demand or a claim that the first sale is likely.

## 1. Executive decision

The CSV Quality product is technically useful, but its present offer is difficult to differentiate against free local-first tools and several directly comparable paid services. The latest market scan found:
- Rowbench offers a free, browser-local CSV/Excel validator with per-column required/type/length/allowed-value/range/no-repeat rules and downloadable marked results. It advertises processing inside the browser, not uploading the user's file.
- OpenRefine is a free, open-source local data-cleaning and transformation tool with faceting, clustering, reconciliation, and undo/redo.
- Direct Upwork offers overlap with CSV Quality's current capability and in some cases include more complete deliverables: a US$25 product-data validation check (500 rows/20 columns/10 rules, value-bearing issue CSV and PDF checklist); a US$35 reusable validator (50,000 rows/20 columns, duplicate-key and required-field checks with JSON); and a US$15 cleanup tier that returns a cleaned file, with higher tiers adding rejected rows and JSON.

These are asking prices / listed feature claims, not sales or evidence of provider performance. The current privacy-minimized JSON/HTML report is a useful software property, but privacy minimization alone does not create a strong paid advantage when free tools also run locally.

The bank/ledger workbench has a clearer business artifact: an eight-sheet reconciliation review workbook with accepted unique-reference matches, control totals, candidate pairs for human review, exceptions, and unmatched records. Current Upwork listings show a recurring bank/ledger automation job and packaged reconciliation offers. This does not make the current prototype a complete solution for those jobs; the first offer must be much narrower.

## 2. Evidence reviewed

### Generic CSV validation / cleanup

| Evidence | Retrieved offer or product | Commercial implication |
|---|---|---|
| Rowbench free validator | 87 free Excel/CSV tools; column-level required, type, length, allowed-value, range and no-repeat rules; finds each broken cell and downloads a marked result; browser-local processing; file types include Excel, CSV and pasted tables, up to 20 MB | Direct substitute for many of our configurable CSV checks, without a paid service |
| OpenRefine | Free and open source; local data cleaning, transformation, faceting, clustering, reconciliation and undo/redo | A buyer can solve broader messy-data tasks without paying for our narrow validator |
| Upwork product CSV check | US$25; one UTF-8 product CSV up to 500 rows/20 columns and 10 explicit rules; row-level issue CSV includes observed values and PDF checklist | More buyer-oriented handoff than our value-free issue rows, though a smaller row cap |
| Upwork Python CSV validator | US$35; one CSV up to 50,000 records/20 columns; duplicate-key and up to five required-field checks; JSON with duplicate keys and affected record numbers | Direct reusable-script competitor with a generous stated row cap |
| Upwork CSV cleanup | US$15 starter for up to 2,000 rows/10 columns/2 simple rules; higher tiers advertise cleaned/rejected CSV and summary outputs | Competes on actual cleanup output, which our validation-only offer does not provide |

**Decision:** keep CSV Quality 0.3.0 as a portfolio asset and a secondary product candidate. Do not spend another engineering cycle on generic CSV validation, publish the US$15 service hypothesis, or describe the product as differentiated until a buyer identifies a specific unsupported rule/workflow and commits to paying for it.

### Bank / ledger reconciliation

| Evidence | Retrieved offer or request | Commercial implication |
|---|---|---|
| Upwork account reconciliation automation job | Observed 28 Nov 2026; asks for bank/ledger CSV or Excel imports, amount/date/reference matching, exception explanation, Excel workbook, and a reusable monthly tool; advertised US$10–15/hour and showed 20–50 proposals / one interview when indexed | Evidence that a real buyer request exists, but the job is broader than the current workbench and competition is substantial |
| Upwork orders/payments reconciliation service | US$29; two CSV/XLSX files, up to 1,000 rows each, shared-ID matching and amount comparison; Excel summary, matched records, exceptions and source row numbers | A concrete low-end package price for a bounded pairwise reconciliation outcome |
| Upwork reconciliation workbook service | US$89 / US$229 / US$499 tiers; exact matching with agreed tolerances, 1–5 file pairs, with larger tiers including a reusable local Python script and batch output | Indicates higher advertised price points for a more structured and repeatable reconciliation deliverable |

These pages are public buyer/provider listings. They do not establish completed sales, customer satisfaction, or a reliable market average. The $29 offer is a closer entry-level comparison than the larger $89+ package; neither proves our own achievable price.

## 3. Product fit: what exists today

The standalone Bank & Ledger Reconciliation Workbench is version 0.1.1. It currently:
- Accepts two UTF-8 CSV exports with exact normalized six-column schemas; it does not accept native XLSX source files directly.
- Requires ISO dates, positive decimal amount strings, uppercase three-letter currencies, and DEBIT/CREDIT direction values.
- Accepts a match only when a non-empty reference occurs exactly once among eligible rows on both sides and the pair also passes currency, direction, amount-tolerance, date-window, and unique one-to-one checks.
- Never auto-accepts amount/date-only candidates; those are review-only.
- Flags duplicate IDs, duplicated references, mismatches, ambiguous candidates, and unmatched rows.
- Produces JSON or an eight-sheet XLSX review workbook: Summary, Control Totals, Matched, Review Candidates, Exceptions, Unmatched Ledger, Unmatched Bank, and Limitations.
- Omits raw entry IDs, transaction IDs, references and descriptions from the workbook; shows row numbers, amounts, dates, currencies and directions. Amounts are kept as text and there are no workbook formulas.
- Runs locally without bank APIs, model-provider calls, cloud upload, accounting writes, or payment functions.

It is not a full accounting reconciliation system. It does not provide fuzzy description/payee matching, split/merged or many-to-many matching, FX conversion, fee netting, chargeback/reversal/refund processing, opening/closing balance roll-forward, direct bank/ERP integration, journal posting, payment actions, tax/audit advice, fraud detection, or sign-off.

## 4. Recommended first pilot offer

**Working offer:** Bank & Ledger CSV Reconciliation Review Pack.

**Buyer hypothesis:** an independent bookkeeper, outsourced finance operator, or small business team that already exports a bank CSV and a ledger CSV with a stable shared reference and wants a repeatable pre-review workbook before a human closes the period.

**First-pilot boundary:**
- One bank CSV and one ledger CSV.
- UTF-8 / UTF-8-BOM only, exactly the documented six-column schemas.
- One reporting period and one currency for the first pilot.
- Initial commercial cap: 1,000 data records per file, despite the higher software limit.
- Stable, unique shared references are needed for automatic accepted matches.
- Date window and amount tolerance must be agreed in writing before processing.
- No automatic acceptance for amount/date-only candidates; all such pairs remain for a human.
- One eight-sheet XLSX review workbook and a short handoff note.
- Delivery target: two business days after funded contract, safe file receipt, and written matching rules are complete. This is a target, not an SLA.

**Price hypothesis:** US$29 fixed price for this first tightly bounded pair of CSV files. This is anchored to one currently advertised US$29 order/payment reconciliation offer, but is not a validated tariff, expected conversion rate, or revenue forecast. Do not quote the $29 tier when extra mapping, unsupported matching, source cleanup, period-close accounting, or custom automation is required.

**Acceptance gates:**
1. The source files match the agreed exact schema and caps.
2. The input SHA-256 hashes are recorded before and after; source files remain unchanged.
3. Every accepted match satisfies the documented unique-reference, amount, currency, direction and date-window rules.
4. Every ambiguous, candidate, mismatch and unmatched record remains visible for human review.
5. Workbook privacy, row references, control totals, no-formula behavior and pending-review status are checked.
6. Buyer confirms the workbook follows the agreed rules; platform-cleared funds and actual VND bank settlement are recorded separately.

## 5. Proposal draft — not submitted

A copy-ready, honest draft is in `products/bank-ledger-reconciliation/UPWORK_PROPOSAL_DRAFT.md`. It offers a discovery/scope-confirmation milestone first and clearly states the current constraints. It does not claim bookkeeping credentials, accounting certification, a prior client result, or full support for the broad public job.

Do not submit it unchanged. The real seller must ensure that any statement about their experience, profile, availability, identity, or skill is true. A request for amount/date-only auto-matching, fuzzy payee descriptions, XLSX-native imports, split transactions, fees, reversals, or accounting sign-off is outside the current pilot and must be declined or separately scoped only after engineering and domain review.

## 6. Data handling and seller boundaries

Bank and ledger exports can contain sensitive financial information. A strict header schema does not prove that a file is safe. Before any real file is accepted:
- The seller must have authorization and a lawful basis to handle it.
- The file must be reviewed by the human operator for names, account numbers, card data, addresses, identifiers, free-text descriptions, credentials, and unrelated columns.
- Only the marketplace-approved secure channel and an access-controlled local work directory may be used.
- Do not upload buyer data to ChatGPT, model providers, public repositories, public issues, unapproved cloud drives, or portfolio examples.
- Agree retention/deletion terms before file transfer, then carry them out and record completion truthfully.
- Stop if the buyer requires unsupported processing or the file exceeds the agreed scope.

The real seller alone must create/verify their seller account, complete KYC, accept terms, submit proposals, agree contracts, and configure a payout method. No account or seller identity is connected to this project. No buyer has been contacted, no proposal has been submitted, no contract has been funded, no customer export has been processed, and no revenue or payout is claimed.

## 7. Go / pivot / stop gates

**GO to a first pilot only when:**
- A real buyer accepts the exact CSV schema and reference-match policy.
- A funded contract exists before the buyer file is received or work starts.
- The seller has personally completed marketplace onboarding and can receive an eligible payout.
- The file passes the privacy and scope preflight.

**PIVOT the offer when:**
- Multiple interested buyers need stable reference matching but different export headers. Consider a separately quoted mapping step only after a redacted synthetic schema and acceptance tests are supplied.
- Buyers consistently require a different rule such as approved one-to-many matching. Do not silently approximate it; create a new specification and test suite.

**STOP this offer when:**
- Buyers expect automatic fuzzy/many-to-many accounting decisions, FX, fee/reversal treatment, a certified reconciliation, or accounting sign-off.
- No suitable buyer signal appears after a small, bounded marketplace test.
- Privacy, authorization, secure transfer, or retention cannot be satisfied.

**No more product engineering is authorized by this review alone.** Do not add fuzzy matching or widen input schemas on speculation. A paid, clearly scoped pilot or repeated qualified buyer evidence must justify the next engineering stage.

## 8. Source register (checked 28 November 2026)

1. Rowbench, “Validate a CSV or Excel file online — required fields, types and lengths”: https://rowbench.clsl.net/en/validate-csv/
2. Rowbench tool directory (87 local browser tools): https://rowbench.clsl.net/en/tools/
3. OpenRefine official homepage and feature overview: https://openrefine.org/
4. Upwork, product CSV data quality check ($25, 500 rows / 20 columns / 10 rules): https://www.upwork.com/services/product/admin-customer-support-a-product-csv-data-quality-check-before-your-import-2125289862691591979
5. Upwork, reusable Python CSV validator ($35, up to 50,000 rows / 20 columns): https://www.upwork.com/services/product/development-it-a-python-script-to-validate-csv-files-and-report-duplicate-records-2123156077911001262
6. Upwork, CSV cleanup ($15 starter; $30 / $50 tiers with rejected-row and summary outputs): https://www.upwork.com/services/product/development-it-a-cleaned-deduplicated-and-validated-utf-8-csv-file-2119382951229180461
7. Upwork, Account Reconciliation Automation with Python (US$10–15/hour, 6+ months; indexed activity showed 20–50 proposals / one interview): https://www.upwork.com/freelance-jobs/apply/Account-Reconciliation-Automation-with-Python_~022125968759711647689/
8. Upwork, Excel reconciliation for orders and payments ($29, one pair, up to 1,000 rows per file): https://www.upwork.com/services/product/admin-customer-support-an-excel-reconciliation-report-for-your-orders-and-payments-2125407371154263960
9. Upwork, Excel reconciliation with matched records and exception report ($89 / $229 / $499 tiers): https://www.upwork.com/services/product/development-it-excel-reconciliation-with-matched-records-and-an-exception-report-2120775250799820381

Market pages may change, and listed prices/features are provider claims, not audited completed transactions.


## Stage 10J competitive re-evaluation (28 November 2026)

A broader current substitute scan found free local reconciliation tools that were not included in the original Stage 10I decision: OpenRecon (free/open-source CLI with flexible headers and heuristic amount/date matching), Shard Tools Local Reconciliation Suite (browser-local CSV/XLSX with configurable rules, fee tolerance and optional FX), and Vexyn (browser-local amount/date matching with exports to common accounting formats). These tools weaken any claim that local CSV reconciliation or an Excel report alone is differentiated.

The Stage 10I choice is therefore **provisional**. Keep the existing workbench as a conditional pilot candidate, but do not publish a general reconciliation offer or build more matching features until discovery establishes a buyer who values conservative unique-reference acceptance and the eight-sheet exception workbook. The US$29 price remains a test hypothesis, not a validated tariff. See \`docs/STAGE_10J_BUYER_VALIDATION_KIT.md\` and \`docs/BANK_LEDGER_BUYER_DISCOVERY_GUIDE.md\`.

A synthetic portfolio sample ZIP is prepared locally outside the repository; it contains fabricated input CSVs, the corresponding JSON and XLSX report, pilot scope, run metadata and hashes. No customer data is used. The discovery guide prohibits collection of real financial rows during early interviews.
