# Stage 23 — Buyer conversion and delivery playbook (2026-11-30)

## Purpose

Convert a qualified short-form video editing lead into a small, bounded, paid pilot without inventing a portfolio, promising outcomes, buying software, or taking control of a buyer's account.

This document is an operating playbook, not evidence that any buyer has been contacted, that a contract exists, or that revenue has been earned.

## Current offer

**Service:** AI-assisted short-form product-ad editing / production preparation.

**Pilot deliverables (one agreed video):**
- One 10–20 second vertical 9:16 MP4, only after the production path and asset rights are cleared.
- Two distinct opening-hook options for buyer selection.
- Burned-in captions plus an SRT sidecar.
- One cover-frame export.
- One consolidated revision round against the approved brief.
- Final handoff includes a rights/asset manifest and a simple delivery note.

**Important capability boundary:** The repository's Creative Pack CLI currently produces briefs, shot lists, prompts, captions, rights metadata, quality checklist and SHA-256 manifest. It does not generate or render an MP4. Do not advertise a finished-video capability until an actual, rights-cleared MP4 has been produced and inspected.

**Do not promise:** sales lift, ROAS, virality, guaranteed views, platform approval, medical/financial efficacy, or that AI-generated assets are automatically commercially licensed.

## Lead qualification

Before spending time on a proposal, check each item:

1. The job is still open and the buyer is hiring.
2. The buyer's requested format, duration, volume and deadline are explicit.
3. The buyer supplies product facts, approved claims, brand guidelines and assets, or explicitly authorizes a documented asset-generation route.
4. The buyer confirms they own or have commercial permission for every supplied logo, image, video, voice, music and font.
5. The buyer's generation/editing tool access can be provided through a platform-approved collaborator invitation or buyer-operated workflow. Never request passwords, OTPs, recovery codes or API keys in chat.
6. The buyer accepts the number of hooks, revision rounds, aspect ratio, file formats and approval checkpoints.
7. Payment is through the marketplace's supported contract/milestone system before production starts.
8. The expected effective hourly rate clears the owner's minimum acceptable rate after fees, compute and revision risk.

Reject or escalate if the buyer asks for fake testimonials, fabricated product results, impersonation, unlicensed music/celebrity likeness, misleading before/after claims, prohibited product promotion, off-platform payment that violates marketplace rules, or unpaid speculative production.

## Pricing and unit economics

Do not use a posted job's advertised budget as proof that the work is profitable. Calculate the minimum acceptable quote:

\[
P_{min} = \frac{H \times R + C + F}{1 - f}
\]

Where:
- \(H\) = expected total labor hours, including briefing, editing, review and delivery.
- \(R\) = owner's minimum acceptable gross hourly compensation.
- \(C\) = direct per-order costs (generation, rendering, storage, transfer, licensed assets).
- \(F\) = fixed per-order overhead allocation.
- \(f\) = marketplace/payment percentage fee as a decimal.

Effective hourly earnings after direct costs and fees:

\[
E = \frac{P(1-f)-C-F}{H}
\]

Accept only if \(E \ge R\), unless the owner explicitly approves a capped learning experiment. Record actual time and cost after each pilot and update the estimate.

For the public lead advertising US$7 per approved video, treat that as a low-price paid test only. Proceed only if the buyer supplies generation credits, the scope is tightly bounded, the test can be completed within the calculated time cap, and the effective rate is acceptable. Do not silently absorb unlimited revisions or tool costs.

## Buyer intake — required fields

Capture these in the marketplace contract or a project record before production:

- Buyer/company and marketplace contract ID.
- Product name, URL and target audience.
- Primary objective (awareness, click-through, product education, conversion support).
- One approved core message and exact claims allowed.
- Claims / topics that must not appear.
- Destination platforms and required export specifications.
- Runtime and language/locale.
- Brand voice, logo, fonts and brand color references.
- Asset inventory with asset IDs, source URLs or transfer references, owner, permission evidence and allowed platform scope.
- Voice/music requirements and license evidence.
- Generation/editing tools, commercial terms URL and terms verification date.
- Hook options, CTA and approved copy.
- Deadline, review owner and one consolidated revision process.
- Written buyer approval of brief, claims, assets and final export.

Do not put secrets, payment card data, bank credentials, identity documents, private API keys or one-time codes into the repository.

## Production gates

### Gate A — brief accepted
The buyer has approved the product facts, target audience, claims, CTA, runtime, platform and exact scope.

### Gate B — rights and tool terms cleared
Every asset has explicit permission evidence and platform scope. The generation tool's commercial terms URL and verification date are recorded. Music and voice rights are checked independently. An empty field is a blocker, not implied permission.

### Gate C — pack validated
Run the Creative Pack CLI in validation-only mode first. Generate the package only after validation passes. Preserve the output manifest and hashes. The manifest is evidence of file integrity, not evidence of copyright ownership or legal clearance.

### Gate D — human quality review
A human checks factual accuracy, spelling, captions, timing, audio, visual defects, platform-safe zones, brand consistency, rights records and export playback. Automated checks do not replace this review.

### Gate E — buyer approval and delivery
Send a watermarked or otherwise protected review version only if allowed by the contract and workflow. Apply the single agreed revision round. Obtain buyer approval, then deliver the agreed final files through the marketplace. Keep delivery and acceptance evidence.

## Suggested buyer message templates

Use only after the owner reviews the live listing and chooses to apply. Do not send automatically.

### Short proposal for a relevant paid test

> Hi — I can help with the short-form editing scope you described. I suggest starting with the paid test and confirming the runtime, hook options, caption style, source assets, revision limit and delivery format before work begins.
>
> I work from buyer-approved product facts and assets, and I can provide the editable caption/shot-list handoff alongside the agreed exports. I won't invent product claims or use unlicensed assets. If your workflow uses a generation platform, please add me through its supported collaborator access or keep the account owner in control of generation.
>
> Before accepting, I'd like to confirm the exact test scope, deadline, supplied assets/credits and approval process so the test stays within budget.

### Clarifying question when the listing is vague

> Thanks for sharing the project. Could you confirm the target runtime and platforms, whether source footage/product assets and approved copy are supplied, how many hook variants you expect, and whether the quoted test includes one revision? I can then confirm a realistic delivery plan and fixed scope.

### Decline when economics or rights do not work

> Thanks for considering me. I can't responsibly accept this scope at the current rate / with the current asset permissions because it would require unpriced production time or rights I cannot verify. I would be happy to reconsider a smaller, clearly scoped paid test with buyer-approved assets and a defined revision limit.

## Seven-day execution cadence

- Day 1: Recheck the listing status, buyer history, budget, requirements and proposal count. Do not rely on an indexed search snapshot.
- Day 1–2: Select at most two highly relevant opportunities. Prepare honest, listing-specific proposals. Owner reviews and submits.
- Day 2–3: If a paid test is offered, verify the contract, escrow/milestone, scope, assets, access method and deadline before accepting.
- Day 3–5: Produce only after Gates A and B. Record time and costs. Run technical checks and human review.
- Day 5–7: Deliver through the contract, request acceptance, and calculate actual unit economics. Ask for a repeat order only after successful delivery.
- If no suitable paid opportunity appears, pause rather than buy tools or produce unpaid custom work. Use the existing CSV Schema Guard offer as the fallback experiment.

## Metrics to record

| Metric | Definition |
|---|---|
| Qualified leads | Listings passing all qualification checks |
| Proposals submitted | Owner-approved applications actually sent |
| Reply rate | Buyer replies / proposals submitted |
| Paid-test conversion | Funded paid tests / proposals submitted |
| Delivery on time | Accepted deliveries by agreed deadline / deliveries |
| Revision load | Actual revision hours per order |
| Effective hourly earnings | Formula above using actual fees and costs |
| Repeat-order rate | Buyers with a second paid order / buyers with a first paid order |
| Realized revenue | Funds actually released and available, not quoted budget or pending escrow |

## Current status / no false claims

As of this document's creation:
- Public job listings were researched, but their live status must be rechecked.
- No proposal has been submitted and no buyer has been contacted.
- No funded contract, completed client video, marketplace delivery or revenue is claimed.
- The Creative Pack CLI is a preparation tool; actual MP4 generation/rendering is still a separate capability gap.
- Paid subscriptions, credits, ads, account creation, KYC and payment setup require the owner's explicit approval.
