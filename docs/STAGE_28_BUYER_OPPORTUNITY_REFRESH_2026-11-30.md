# Stage 28 — buyer opportunity refresh and capability fit (2026-11-30)

## Purpose

Refresh the short-form ad revenue lead list using publicly indexed listings and compare requirements against the actual Stage 21/24/25 production capabilities. A live listing must be reopened by the owner before applying; search snippets and indexed pages are not proof that a job is still open.

## Current lead assessment

### A. AI Video Editor for Short-Form Restaurant Ads — USD 7 per approved video

- Listing: https://www.upwork.com/freelance-jobs/apply/Video-Editor-for-Short-Form-Restaurant-Ads-per-Video-Videos-Week-Long-Term_~022125900527493849322/
- Search snapshot on 30 Nov 2026: posted approximately 3 days earlier; worldwide; 10–20-second 9:16 restaurant ads; USD 7 per approved video; USD 0.50 for each additional approved hook; advertised 5–7 videos/week and 25–30/month.
- Buyer reportedly supplies credits through its own KIE.ai account and wants two paid tests at USD 7 each.
- Fit: runtime and vertical format align with our creative brief. It is not yet a complete fit: buyer wants AI-generated scenes; our current renderers are deterministic local FFmpeg/Pillow editors and do not generate footage. Only reconsider if the buyer accepts an editing-only scope with source footage supplied, or a buyer-operated generation workflow is separately verified and approved.
- Economics gate: very low gross unit price. Calculate effective hourly earnings using measured hours and actual contract fees before accepting even the paid test. Do not absorb generation time/cost or revisions at this rate.
- Access gate: only use an official, platform-approved collaborator invitation or buyer-operated generation flow. Never accept passwords, OTPs or recovery codes.

### B. Short-Form Video Editor — AI Product Ads, TikTok, Reels & YouTube Shorts — USD 15 fixed price

- Listing: https://www.upwork.com/freelance-jobs/apply/Short-Form-Video-Editor-Product-Ads-TikTok-Reels-YouTube-Shorts_~022127118558728867221/
- Search snapshot on 30 Nov 2026: posted approximately one day earlier; worldwide; 5–10 proposals shown; 0 interviewing at index time; ongoing collaboration; requests examples of prior work.
- Fit: closer to an editing-first agency requirement than a full AI-generation role. The public summary does not specify full deliverables or video duration.
- Gate: do not claim previous paid client work. A watermarked fictional concept may be shown only as a clearly labelled concept, not as portfolio client work. Before applying, confirm source footage, runtime, edit-project format, revision count, commercial-use scope, and whether the test is paid.

### C. Short-Form Video Editor — Paid Test, Then Ongoing Per-Video Work — USD 15 test

- Listing: https://www.upwork.com/freelance-jobs/apply/Short-Form-Video-Editor-Reels-TikTok-Shorts-Paid-Test-Then-Ongoing-Per-Video-Work_~022126255567981283446/
- Search snapshot on 30 Nov 2026: posted approximately 2 days earlier; worldwide; 20–50 proposals shown; USD 15 paid test; 30–45-second vertical 9:16 delivery; buyer supplies 6 phone clips and a short script; 48-hour deadline; one revision; no watermark; licensed/royalty-free music; asks for editable CapCut/Premiere project file.
- Capability mismatch: current client-footage editor is constrained to 10–20 seconds and silent-only, and does not export an editable CapCut/Premiere project. The signed owner-receipt gate can create a clean final candidate only after buyer evidence and owner QC/rights/codec attestations, but it does not add 30–45-second support, licensed audio, or an editable project file. This lead remains **NO APPLY** until those three capability gaps are genuinely closed and verified. Do not bypass those boundaries manually without owner review.

### D. AIDO — Remote Video Editor & AI Creative Producer — USD 50–150 per task

- Official listing: https://aidopro.live/careers/video-editor-ai-creative-producer
- Search snapshot on 30 Nov 2026: remote worldwide subject to country eligibility; paid per finished video, stated USD 50–150 with final fee agreed in writing; requires short-form portfolio and AI-assisted visual/editorial skills; shortlisted candidates may be asked for a 15–20-second creative challenge.
- Fit: potentially higher-value but requires a stronger creative portfolio, travel/AI visual capability and a country eligibility check. Do not assume Vietnam eligibility or assume the challenge is paid unless the hiring company confirms this in writing.
- Gate: secondary research lead, not the immediate first-sale target. Do not submit invented portfolio items, accept speculative unpaid production without owner approval, or claim experience/results that are not evidenced.

### Excluded / low-priority roles

- Full-time DTC ad editor roles asking for 10–15 creatives per week and prior performance-ad experience are not first-pilot targets. They require a track record and capacity not yet established.
- High-volume direct-response agency roles with 20–50 proposals and expert-level experience requirements should not distract from a small, paid, fixed-scope test.
- Health/supplement or other regulated-claim ad work is excluded until specialized compliance review is available.

## Capability truth matrix

| Requested capability | Current state | Decision |
|---|---|---|
| 10–20s, silent, watermarked review from buyer-supplied footage | Implemented in code; tests unexecuted | Can test only with authorized source files in a safe local environment |
| AI-generated footage | Not implemented | Cannot claim or promise |
| 30–45s video | Brief/editor currently capped at 10–20s | No-apply for roles requiring 30–45s |
| Licensed music / audio mix | Silent-only | No-apply where music/audio is mandatory |
| Clean final export candidate with watermark removed | HMAC-SHA256 owner receipt binds the exact reviewed MP4/manifest, source/evidence hashes, FFmpeg build and owner attestations; final profile must match review | Candidate only; silent, not uploaded/published, commercial_delivery_allowed remains false; buyer evidence is owner-verified, not cryptographically buyer-signed |
| CapCut/Premiere editable project | Not implemented | No-apply where mandatory |
| 9:16 H.264 technical export | Code implemented; hosted tests blocked; codec licensing review pending | Not production-cleared |
| Commercial FFmpeg/libx264 deployment | Exact build and legal obligations not reviewed | Must be cleared before paid production |
| Measured turnaround and effective hourly earnings | Not measured on real buyer work | Do not commit to throughput or quote until measured |

## Recommendation and execution order

1. Keep the primary revenue focus on a small, buyer-supplied-footage editing pilot, not an AI-generation promise.
2. Prioritize lead B for owner inspection because its public summary is editing-oriented and less prescriptive. Confirm paid-test terms and exact output requirements before any application.
3. Keep lead A as a conditional fallback only if the client can supply finished generated scenes or provide an approved generation workflow, and the USD 7 unit economics meet the operator's minimum.
4. Mark lead C no-apply until duration, licensed audio and editable-project requirements are honestly supported; the signed final-candidate gate does not solve those gaps.
5. Treat lead D as a higher-value but portfolio-dependent secondary opportunity; check country eligibility and test terms before any decision.
6. Build no custom unpaid sample for an individual buyer. Use only the clearly labelled fictional concept demo until a paid contract and authorized footage are in place.

## Current action status

- This is research and internal qualification only.
- No Upwork proposal has been submitted.
- No AIDO application has been submitted.
- No buyer has been contacted.
- No user account, KYC, subscription, paid generation credit, or payment flow was accessed.
- No customer assets were received or processed.
- No funded contract, approved delivery, or revenue is claimed.

Search sources consulted on 30 Nov 2026:
- Upwork restaurant AI short-form role: listing above.
- Upwork AI product-ad editor role: listing above.
- Upwork USD 15 paid test role: listing above.
- Official AIDO careers role: listing above.

All search snapshots are leads only; the owner must confirm the exact live listing page and contract terms before applying.
