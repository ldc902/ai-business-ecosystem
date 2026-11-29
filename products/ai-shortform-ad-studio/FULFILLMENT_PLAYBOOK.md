# Fulfilment playbook — short-form product ad pilot

**Purpose:** deliver one small, reviewable image-led motion-graphics ad from buyer-approved static product images. This is the first-week service operation, not a claim that an autonomous marketplace business is already running.

## Product definition

**Test price:** US$25 fixed-scope hypothesis; not validated and not guaranteed.

**Included:** one 10–20 second 9:16 MP4 draft, one concept and four-scene storyboard, two opening-hook options, one selected opening, readable on-screen copy, SRT captions, one PNG cover frame, social-caption copy and one in-scope revision.

**Current local production capability:** the cross-platform Workbench creates a script/brief pack and can assemble a silent image-led motion-graphics draft from up to four buyer-supplied PNG/JPEG/WebP stills. It can also render a synthetic vector-only portfolio mockup. It does not generate AI footage, voice, music or product photos. Do not describe either output as generative-AI footage.

**Optional later capability:** licensed generative-video footage may be added only after an approved provider is connected and the exact plan, commercial rights, asset transfer and costs are confirmed and authorized. It is not part of the current base offer.

## Buyer intake

Collect only the minimum brief through the marketplace's approved channel:

- Product name and a short description.
- One to twelve precise factual product statements with their source-of-truth reference.
- Intended audience and platform.
- Objective, offer (if any), and exact CTA.
- Desired tone. The current Workbench v1 supports English briefs only, and rendered brand/product names, CTA and product facts must use printable basic ASCII. Accented letters and non-ASCII punctuation are rejected by the MP4 renderer. Decline Vietnamese-language fulfilment until localized copy and font coverage are implemented and tested.
- One to four static still images (PNG, JPEG or WebP) and a rights declaration for each.
- Any required attribution or disclosure.

Do not collect passwords, OTPs, bank/payment details, customer lists, private analytics, identity documents, confidential sales records or unnecessary personal data. Do not copy source images into GitHub. Keep them in a buyer-approved local working folder. The Workbench reads their local basenames only when the owner runs the renderer.

The buyer's rights declaration is an attestation, not independent proof. The operator must review the actual asset and supporting permission/license evidence. Exclude unclear rights. The first pilot excludes real-person likeness/voice, voice cloning, testimonials and any content requiring consent that has not been documented.

## Approval checkpoints

1. **Commercial:** confirm active order and funded milestone before work begins.
2. **Facts:** compare supplied facts to the buyer's source of truth; remove any unsupported or unverifiable claim.
3. **Rights:** review image ownership/licensing and commercial-use scope; record attribution/disclosure; confirm likeness/voice permission if applicable.
4. **Creative:** buyer approves hook, script, CTA and storyboard in writing.
5. **Production:** generate the local creative pack; read still images from the designated local folder; render MP4 and cover PNG; keep audio silent unless the buyer supplies/authorizes licensed audio.
6. **Quality:** verify exact 9:16 aspect ratio, 10–20 second duration, product-image crop, legible text, no invented product features, no visual artifacts, SRT timing, and MP4/PNG playback.
7. **Delivery:** deliver only the agreed files through the marketplace. Keep a redacted delivery reference; do not place buyer source files in GitHub.
8. **Revision:** one consolidated revision within the approved brief. Quote and approve material scope changes separately.
9. **Close-out:** distinguish submitted, delivered, accepted, platform-cleared, withdrawn and bank-credited states.

## Runbook

From the repository root, after installing the optional video dependencies:

```text
python -m venv .venv
python -m pip install -e ".[dev,video]"
```

Create a local, non-sensitive brief from `docs/templates/ai_shortform_client_brief.json`. Do not set `facts_approved` or `cta_approved` to true until the buyer approvals have been checked. Add only safe filenames for local image assets; place the images outside the repository.

Generate the creative pack to a new local directory:

```text
python -m ai_company.creative_pack --brief ./private-job/brief.json --out ./private-job/creative-pack
```

Render an image-led video draft from local source images:

```text
python -m ai_company.creative_motion_mockup --pack ./private-job/creative-pack/creative_pack.json --assets-dir ./private-job/assets --out ./private-job/final-draft.mp4 --width 1080 --height 1920 --fps 24
```

The renderer also creates `final-draft_cover.png`. It produces no audio. Do not use a public upload or model provider to process client media unless the buyer explicitly authorizes that transfer and the exact provider terms permit it.

## Revision policy

One revision is one consolidated request that keeps the approved product facts, target audience, offer, language, platform, aspect ratio, duration and overall concept. New product claims, a new audience or campaign, extra language, new aspect ratio, extra deliverable or replacement asset set is a scope change.

## Release-quality checklist

- [ ] funded order verified in the marketplace
- [ ] brief is complete and contains no secrets or sensitive personal/financial data
- [ ] product facts verified and buyer-approved
- [ ] CTA, offer and script approved
- [ ] rights evidence checked for every image and asset
- [ ] no unapproved person, voice, logo, music or trademark use
- [ ] image crop and product fidelity checked in all scenes
- [ ] text safe margins, contrast, spelling and subtitles checked on mobile
- [ ] MP4 is exactly 9:16 and between 10 and 20 seconds
- [ ] video and cover PNG open and play correctly; SRT timing verified
- [ ] silence/audio choice is intentional and licensed audio is evidenced if included
- [ ] Template-based planning, operator edits, any separately authorized media-generation elements, and required disclosures are accurately described
- [ ] buyer approved the final output before public use
- [ ] delivery and acceptance status recorded separately from funds clearance

## Do not do

No invented testimonials, fake scarcity, fabricated results, unsupported claims, deepfakes, unlicensed music, unauthorized likeness or voice use, political persuasion, medical/financial outcome claims, ad account access, media buying, guaranteed reach or conversions, or off-platform payment evasion.
