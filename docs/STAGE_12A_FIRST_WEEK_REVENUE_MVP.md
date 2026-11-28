# Stage 12A — First-week revenue MVP readiness

**Status:** merged via PR #93 into main as commit 0c004fd40cdcfc44e1fc873086dc82c555b5a1db. PR CI run 46134442295 and post-merge main CI run 46134552953 passed on Python 3.11 and 3.12. Standalone distribution run 46134552929 built and smoke-tested the wheel, created the source bundle, and uploaded artifact 15259246677 on 28 November 2026 (expires 12 December 2026). The offer remains unpublished and unsold.

## Objective

Build the smallest technically complete offer that can be presented to a real buyer within the first week, while postponing long-term ecosystem expansion until the first commercial gate is tested. A sale or payout within seven days is a stretch objective, not a promise: seller onboarding, buyer discovery, contract funding, payout holds, and identity verification are external dependencies.

## Chosen first offer

**Productized service:** Set Up a Local CSV Export Change Guard.

The existing csv-schema-guard 0.1.0 utility is the fulfillment engine. It creates a value-free baseline from a known-good CSV and compares recurring exports for structural/coarse-quality drift. The new delivery layer supplies Windows PowerShell and POSIX shell runners that can be invoked by Task Scheduler or cron. The runners produce uniquely named local JSON reports and preserve the CLI's three exit codes:

- 0: no material drift detected.
- 1: drift detected; human review is required.
- 2: invalid input/configuration or runner failure.

This is intentionally a small, understandable setup service rather than another general AI product. It avoids the gated Bank & Ledger feature lane, which remains conditional on buyer evidence, and does not claim to outperform free data tools.

## Scope and price hypothesis

- One recurring CSV export and one stable local path.
- One buyer-approved known-good baseline.
- One daily or weekly local scheduled check.
- One private JSON report directory.
- One synthetic drift verification and one handoff guide.
- Proposed first pilot: US$39 fixed price, unvalidated.
- Optional later digital download pricing must be tested separately; no price is established by this document.

No source data is uploaded or sent to an LLM. No source file is changed. The product does not fetch exports from external accounts, automatically repair changes, send email/Slack alerts, interpret business semantics, or certify data quality. Exclude sensitive, personal, health, payroll, bank, payment, and confidential customer files from the initial pilot.

## Minimum revenue path

1. Asset readiness: build and test the standalone product bundle, scheduled runners, accurate offer, proposal draft, acceptance test, and non-identifying pipeline tracker.
2. Seller readiness (human-only): the real owner creates/uses their own marketplace account, accepts its terms, completes any KYC, and confirms a payout method in their own name. Do not ask for identity documents, OTPs, passwords, or full bank details in this repository or chat.
3. Offer publication (human-only): the owner reviews and publishes the listing from the real seller account. No automated publishing or impersonation.
4. Buyer acquisition (human-authorized): the real owner reviews relevant jobs and personally submits any proposal/message. Drafts must be truthful and tailored to actual requirements.
5. Funded contract: accept only work that matches scope and has an actually funded milestone/contract. A proposal or interview is not revenue.
6. Fulfillment: buyer keeps source data local; seller provides the setup bundle and guided steps. No real buyer file is uploaded to GitHub, ChatGPT, or an unapproved cloud service.
7. Close and payout: record delivery, buyer acceptance, platform-cleared funds, withdrawal initiated, and actual VND bank credit as distinct events.

## First seven-day execution sequence

| Window | Work | Completion evidence |
|---|---|---|
| Day 0 | Finish bundle, scheduled runners, sample verification, offer/proposal, safe delivery checklist and CI | Passing tests and a versioned artifact |
| Day 1 | Owner-only seller account, KYC, profile and payout setup | Platform shows account/payout verification complete |
| Days 1–2 | Owner reviews and publishes the accurate fixed-scope offer | Public listing URL and captured wording |
| Days 2–5 | Owner reviews relevant buyer requests and submits only truthful, in-scope proposals | Proposal IDs/statuses, with no private contact data in GitHub |
| Days 3–7 | Screen scope, require funded contract, fulfil the pilot if an order arrives | Funded order, verified delivery and buyer acceptance |
| After day 7 | Confirm platform clearance and bank settlement separately | Platform transaction evidence and VND bank credit |

The sequence is a working plan, not a guarantee that an account will be approved, a buyer will respond, or money will clear in one week.

## Required human intervention

- Account creation, identity verification/KYC, tax forms, acceptance of legal terms, seller-profile claims, and payout-method setup.
- Approval and publication of the listing.
- Approval/submission of proposals and any buyer communications.
- Acceptance of scope, contract, and any refund/chargeback decision.
- Any spend, paid infrastructure, subscription, API activation, or financial transfer.

Do not create accounts in the owner's name, submit proposals as the owner, sign contracts, upload identity documents, handle OTPs, or move money.

## Commercial evidence gates

Track these as separate states: lead identified -> scope qualified -> proposal prepared -> owner submitted -> contract funded -> delivery complete -> buyer accepted -> platform funds cleared -> VND bank credit confirmed. Only cleared funds and confirmed bank credits count as realized revenue/cash.

A zero-sale week is a valid result; it must trigger review of acquisition, offer fit, and channel—not invented revenue or unbounded feature development.

## Deferred long-term work

Until this offer has actual buyer evidence, defer new bank/ledger functionality, broad product expansion, autonomous marketplace interactions, live provider usage, public hosting, and paid infrastructure. Core reliability and security work that protects the first-sale path remains allowed. Resume the full ecosystem roadmap after a real paid-order signal or a documented decision to change the offer.
