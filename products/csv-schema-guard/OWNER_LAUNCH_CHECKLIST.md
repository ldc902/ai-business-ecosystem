# Owner launch checklist — CSV Schema Guard first paid experiment

**Status:** preparation only. No seller profile, marketplace listing, payout method, buyer, contract, or revenue is verified by this document. This checklist is not authority to publish, spend, contact buyers, or accept a contract on the owner's behalf.

## Offer decision

- Primary offer: one-feed local CSV schema-drift setup using CSV Schema Guard 0.1.0.
- Pilot price hypothesis: US$39 fixed price. This is not market-validated; confirm the actual fee displayed in the seller account before deciding.
- Supported buyer data: synthetic sample during setup; one eligible buyer-controlled UTF-8/UTF-8-BOM CSV only after scope and data-eligibility checks.
- Excluded: personal, payroll, health, bank/payment, identity, credential, or confidential customer data; multiple feeds; repairs; external integrations; notifications; hosted dashboards; accounting/compliance advice.
- Platform boundary: macOS/Linux may use the included POSIX runner with cron guidance. Windows is direct/manual CLI only in the current customer kit; do not promise Windows Task Scheduler.
- No claim of AI-generated video, autonomous monitoring service, perfect detection, guaranteed revenue, or automatic correction.

## 1. Owner-only seller account and identity

Complete these actions personally in the marketplace's authenticated interface:

- [ ] Create or sign in to the real seller account using the account holder's own identity and contact details.
- [ ] Complete any required identity/KYC checks and tax profile truthfully.
- [ ] Confirm the seller profile does not claim experience, qualifications, client history, or portfolio work that cannot be substantiated.
- [ ] Review the current platform Terms, seller eligibility and Project Catalog availability in the actual account.
- [ ] Do not share passwords, OTPs, identity documents, full bank details, card data, or recovery codes in GitHub, chat, or buyer messages.

## 2. Owner-only Vietnam payout verification

The local card number by itself is not necessarily a payout method. In the authenticated payout settings, check whether Direct to Local Bank (VND) is available and follow the platform's current bank-account requirements.

- [ ] Check the exact withdrawal minimum, fee, processing time, bank eligibility and any receiving-bank/FX charge shown to this account.
- [ ] Add a qualifying domestic VND bank account only through the platform's secure payout interface.
- [ ] Ensure the bank beneficiary name matches the seller identity verified by the platform.
- [ ] Complete any payout-method activation period and confirm the method is active before treating it as a usable route.
- [ ] Do not use another person's account or attempt to bypass name matching.

A newly added local-bank withdrawal method may take several days to activate, and withdrawal can take additional business days after earnings become withdrawable. A first-week bank credit is therefore a stretch goal, not a promise.

## 3. Zero-upfront listing review

**Technical release gate:** the customer starter-kit ZIP is currently in draft PR #108, not a released customer download. Do not publish the Project Catalog draft as written or promise a packaged kit until its distribution workflow passes on a runner, the Windows PowerShell installer/smoke test is validated on Windows, and the exact customer artifact is available for delivery. The mainline CLI source alone does not satisfy this packaged-delivery gate. If the account holder chooses to offer a narrower mainline-CLI-only setup instead, the listing must be rewritten to remove every customer-kit/ZIP claim and must still be checked against the tested installation path.

- [ ] Open the Project Catalog creation flow and verify the live categories, tags, fields, package constraints and publication requirements.
- [ ] Use the draft in UPWORK_PROJECT_CATALOG_DRAFT_2026-11-29.md; the UI's actual allowed options take precedence.
- [ ] Review the current customer-kit release and platform boundary before copying any claim.
- [ ] Keep the offer to one package and one feed. Use US$39 only as a test price; check the exact service fee and expected net amount in the live account.
- [ ] Set delivery time only after timing the complete synthetic install/setup/handoff path. Do not invent a delivery promise.
- [ ] Prepare gallery images from synthetic files only; inspect them for real paths, usernames, secrets, customer data, and misleading claims.
- [ ] Submit/publish only after the account holder's explicit review and action.

**Spend guard:** first listing route has a US$0 acquisition budget. Do not buy Connects, boosts, Freelancer Plus, advertisements, API credits, or external services for this experiment without a separate explicit owner decision. A Basic account or Project Catalog availability must be confirmed in the actual account; never assume every new account has identical eligibility.

## 4. Contract and fulfilment gates

Before accepting any order:

- [ ] Confirm the buyer's OS, Python 3.11+, one-feed scope, stable input path and export cadence.
- [ ] Obtain the buyer's confirmation that the feed contains none of the excluded data. Any uncertainty means stop.
- [ ] Confirm the buyer can create and retain the real baseline locally and run the tool locally.
- [ ] Write the exact acceptance tests, revision boundary, price and delivery date into the funded contract.
- [ ] Do not begin work before the milestone is shown as funded.
- [ ] Keep the real CSV, baseline, and detailed production report on the buyer's device; do not ask them to upload these to GitHub, chat, or an AI provider.
- [ ] Use only synthetic fixtures in public portfolio material.
- [ ] Obtain buyer acceptance before recording completion.

## 5. Revenue evidence — keep states separate

Record each event separately and only when independently verifiable:

1. listing submitted;
2. listing approved and publicly visible;
3. inquiry received;
4. contract accepted;
5. fixed-price milestone funded;
6. delivery submitted;
7. buyer acceptance / milestone release;
8. platform balance cleared and withdrawable;
9. withdrawal initiated;
10. bank credit received in VND.

A proposal, approved listing, funded milestone, or pending balance is not the same as realized revenue in the bank. No sales or payout should be reported until the corresponding event is verified.

## Immediate human intervention

The first human checkpoint is seller account activation/identity verification and verification of a matching-name domestic bank-account payout route in the secure marketplace interface. After those steps, the account holder must personally review and publish the listing. No credentials or banking details should be sent to the development team or stored in the repository.
