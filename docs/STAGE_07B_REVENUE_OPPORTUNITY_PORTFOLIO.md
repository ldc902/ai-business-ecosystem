# Stage 07B — Multi-channel revenue portfolio and opportunity scoring

**Status:** research and deterministic ranking capability; no marketplace accounts, customer outreach, publication, billing, or payout integration is enabled.
**Research date:** 28 November 2026.

## Objective

Stop allowing one vertical to define the whole business. Maintain a portfolio of independent revenue hypotheses, compare their route to the first paid order, and preserve a separate long-term view of repeatability and scale.

The system distinguishes four events:

1. **Asset ready:** a deliverable exists and passes quality checks.
2. **Offer live:** an authorized account has published an accurate offer.
3. **Paid order:** a real customer has paid or funded a valid platform contract.
4. **Settled funds:** the platform/provider has released the balance and the destination bank records the credit.

These events must never be conflated. A generated artifact, offer draft, impression, bookmark, proposal, or unapproved contract is not revenue.

## Candidate revenue lanes

| Lane | Product / service hypotheses | Potential channels | Short-term fit | Structural limitation |
|---|---|---|---|---|
| Custom digital services | Data cleanup, Python automation, web development, reporting, research deliverables | Upwork, Fiverr, direct PayPal/Payoneer invoice | Best hypothesized path to one paid order because scope and deliverable can be small | Competitive; requires a legitimate seller account, platform approval, client discovery, and owner identity. Upwork's local-bank method does not eliminate client-finding or contract-clearance time. |
| Digital downloads | Spreadsheet packs, workflow templates, Python utilities, niche datasets, checklists | Gumroad | Good for reusable products and multiple product lines | Gumroad lists Vietnam bank payouts in VND, but its standard payout threshold is US$100, sales are subject to a minimum seven-day holding period on normal schedules, and first-account review can take 1–3 weeks. This is not a 48-hour bank-cash rail. |
| Indie software / games | Small games, game tools, browser utilities, developer assets | itch.io | Useful independent distribution path for software and game-related products | itch.io's collected-payout mode requires a tax interview, a US$5 minimum, a seven-day transaction waiting period and staff payout review (minimum seven days; typical reviews 10–14 days). Discoverability remains unproven. |
| Open-source funding | Useful developer tools, reproducible utilities, maintained libraries | GitHub Sponsors | Long-term recurring support and credibility | Vietnam is listed as a supported region for receiving sponsorships, but the maintainer must satisfy onboarding and bank-region rules. Sponsorships depend on public value and an audience; do not forecast quick revenue. |
| Stock creative assets | Commercially eligible illustrations, photos, vectors and video | Adobe Stock | Long-tail catalogue revenue across creative niches | First payout requires US$25 royalties and at least 45 days since the first sale, through an eligible payment provider. This cannot meet a short-term cash objective. |
| B2B workflow implementation | Enquiry routing, reporting automation, internal process tooling | Direct invoice, Upwork, referrals, implementation partners | Higher ticket potential if the pain and buying path are proven | Requires customer access, implementation scope, security review, and often human approval for production access. |

### Official platform evidence

- Gumroad lists Vietnam among bank-payout countries with VND settlement, a US$100 standard minimum, at least seven days before normal weekly/periodic payout eligibility, and first-account review that may take 1–3 weeks: https://gumroad.com/help/article/13-getting-paid and https://gumroad.com/help/article/160-suspension
- itch.io's collected-payout model has a US$5 minimum and a seven-day sales waiting period; payouts are reviewed for at least seven days and typically 10–14 days: https://itch.io/docs/creators/payments
- GitHub Sponsors lists Vietnam among supported regions; bank-account region must match residence region: https://docs.github.com/en/sponsors/getting-started-with-github-sponsors/about-github-sponsors and https://docs.github.com/en/sponsors/receiving-sponsorships-through-github-sponsors/setting-up-sponsorships-for-your-personal-account
- Adobe Stock requires US$25 and 45 days since first sale before the first payout request: https://helpx.adobe.com/stock/contributor/payments-earnings/payment-taxes/payment-requirements.html
- Upwork Direct to Local Bank documents a US$0.99 withdrawal fee, three-day activation for a new withdrawal method, and arrival within four days after withdrawal: https://support.upwork.com/hc/en-us/articles/211063888-How-to-withdraw-earnings-with-Direct-to-Local-Bank

The platform facts above establish payout mechanics only. They do not establish buyer demand, account approval, marketplace visibility, customer conversion, or expected sales volume.

## Immediate prioritization

1. **First paid-order hypothesis:** small fixed-scope custom service sold through an established marketplace. It has a concrete deliverable and avoids waiting for a new standalone SaaS product to gain users. It still needs account onboarding and buyer discovery.
2. **Reusable-product hypothesis:** publish a bundle of business/data templates and small utilities through a storefront that explicitly supports local VND bank payouts for Vietnam. Gumroad is a candidate only after its identity review, US$100 threshold, hold and payout terms are accepted.
3. **Longer-tail software lane:** package a small, genuinely useful developer utility or game-related tool for itch.io. Do not count it as a short-term revenue plan because of discovery and payout review delays.
4. **Recurring funding lane:** develop open-source tools with public documentation and useful maintenance; evaluate GitHub Sponsors only after the project is genuinely public and demonstrates value.
5. **Catalogue lane:** create original, policy-compliant stock assets selectively. Treat Adobe Stock as long-term catalogue revenue due to its 45-day first-sale wait and US$25 threshold.

These are hypotheses ranked by execution characteristics, not forecasts. No lane is proven to generate a sale within 48 hours.

## Why the requested fully unattended two-day sale is currently blocked

The current repository has no connected seller account, marketplace publishing credential, approved merchant-of-record account, customer list, ad account, or payout account. The system can research public information, prepare products, create code, and verify deliverables. It cannot truthfully create an account in the owner's legal identity, accept platform contracts, submit KYC documents, impersonate a seller, publish under another person's identity, message buyers as the owner, or move money.

This is not solved by adding another LLM. Marketplace identity checks, legal acceptance, payment onboarding, and custody of funds are external authority boundaries. A source repository—public or private—is not, by itself, a distribution channel.

Consequently, with no human participation and no existing authorized seller/distribution identity connected, **the ecosystem cannot currently complete the final steps that turn an asset into a real paid order**. It can still make all internal progress that does not cross those boundaries. A promise that it will earn money in 48 hours under these conditions would be misleading.

## Deterministic scoring model

Implementation: `src/ai_company/opportunity_portfolio.py`; tests: `tests/test_opportunity_portfolio.py`.

Each criterion is scored from 1 (weak) to 5 (strong); higher risk-manageability means lower, more manageable risk. Weights:

| Criterion | Weight |
|---|---:|
| Customer pain | 20 |
| Willingness to pay | 20 |
| Acquisition reachability | 15 |
| Differentiation | 10 |
| Delivery feasibility | 10 |
| Gross-margin potential | 15 |
| Risk manageability | 10 |
| **Total** | **100** |

For opportunity (j), weighted score is:

`S_j = Σ_i w_i (r_{ij}/5)`

where (w_i) is a percentage weight summing to 100 and (r_{ij} in \{1,2,3,4,5\}).

Confidence-adjusted research score is:

`A_j = S_j × c_j`

where (c_j in [0,1]) is the evidence-confidence factor. Evidence-free hypotheses are forced to confidence zero. The score ranks research priorities; it does not certify demand, profit, account eligibility, or execution readiness.

Hard blockers (for example, no authorized seller account, no supported payout path, required KYC, or no permission to publish) remain visible and are never erased by a high numeric score.

## Acceptance criteria

- Score weights sum to exactly 100.
- Invalid or incomplete criteria fail closed.
- Non-finite confidence values are rejected.
- Evidence-free hypotheses receive no positive confidence-adjusted score.
- Hard blockers remain visible to downstream ranking.
- Ranking is deterministic and does not create a false "ready to sell" status.
- The tests run on Python 3.11 and 3.12.

## Next phase

Stage 07C will prepare and quality-check a small portfolio of original products across at least three distinct sectors (for example, business/data operations, developer productivity, and game/creative tooling). Publishing, account creation, customer communication, contract acceptance, and money movement remain disabled unless the owner provides an explicitly authorized identity/account workflow.
