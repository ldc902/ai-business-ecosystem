# Stage 12B — Generative AI first-revenue opportunity review

**Research checked:** 28 November 2026.  
**Status:** research decision and proposed execution track; no offer published, seller account changed, buyer contacted, contract funded, or revenue claimed.

## Decision

Prioritize a narrowly scoped **AI-assisted short-form social video ad service** as the next first-week revenue experiment. Do not build a general-purpose text-to-video model or SaaS clone first.

Use existing video-generation/editor tools for approved scenes and finishing, while the project owns the valuable production workflow: creative brief, product-safe messaging, first-second hooks, storyboard, generated scene prompts, captions, vertical editing, quality review, export variants, and organized handoff.

Keep custom generative software / AI micro-app development as the second opportunity. Build a reusable internal creative workbench only after the first deliverables prove repeatable demand and measured production cost.

Stage 12A CSV Schema Guard is a completed technical fallback offer. Keep its code and package; pause additional feature work and do not delete or overwrite it.

## 1. Market evidence

### Marketplace demand signals

- Upwork's October 2026 Monthly Hiring Insights says AI video remained the most-searched AI-related term for a second consecutive month. It reports consecutive contract growth for AI Ad Creation and AI Video Ads, and growth in AI UGC video searches. This is Upwork marketplace data, not total-market demand and not a guarantee of work for a new seller: https://www.upwork.com/research/upwork-monthly-hiring-insights-october-2026
- Upwork's September 2026 report says AI video was the most-searched AI-related marketplace term that month, while AI SaaS developer was the fastest-growing AI-related search year-over-year: https://www.upwork.com/research/upwork-monthly-hiring-insights-september-2026
- Upwork's 2026 skills release reports AI video generation/editing demand up 329% year-over-year on its marketplace dataset. The platform's own report should be treated as a directional marketplace signal, not a forecast: https://www.upwork.com/press/releases/upworks-in-demand-skills-2026-demand-for-top-ai-skills-more-than-doubles-as-ai-is-embedded-into-everyday-work
- Fiverr's 26 November 2026 pricing guide reports a US$50 median AI-video project price, a typical range of US$20–115, and a median 3-day delivery time. It says the data cover 33,021 completed AI-video/AI-videography orders over the 12 months through September 2026. For projects under 30 seconds it reports a US$25 median project value, with a typical range of US$20–60. These are observed completed orders on Fiverr, not guaranteed prices or conversion rates for this seller: https://www.fiverr.com/resources/guides/costs/ai-video-production-cost
- Public Upwork examples reviewed on 28 November show a range of buyer budgets and competition:
  - Restaurant short-form AI ads at US$7 per approved 10–20 second video, 5–7 videos weekly; the client says AI tool credits are provided after hire: https://www.upwork.com/freelance-jobs/apply/Video-Editor-for-Short-Form-Restaurant-Ads-per-Video-Videos-Week-Long-Term_~022125900527493849322/
  - One-off AI social video ads at US$10–15: https://www.upwork.com/freelance-jobs/apply/Video-Ads-for-Social-Media_~022122791189642965999/ and https://www.upwork.com/freelance-jobs/apply/Video-Ads-for-Social-Media_~022123253371925132271/
  - A more complex e-commerce AI video creator job advertised US$2,500 but displayed 50+ proposals and a large interview count. The headline budget is not comparable to a first-task price and the competition is substantial: https://www.upwork.com/freelance-jobs/apply/Video-Creator-Editor-for-commerce-Ads-TikTok-Reels_~022123470145790637039/
  - A separate AI video ads role described AI-generated B-roll, voiceovers, hook variants and performance-based creative testing, with a US$10 fixed-price test and 15–20 proposals: https://www.upwork.com/freelance-jobs/apply/AI-Video-Editor-for-High-Converting-Meta-TikTok-YouTube-Shorts-Ads-UGC_~022123385349184879626/

Interpretation: there is enough evidence to test a small paid creative service. There is also clear price pressure and competition. Do not infer that high advertised budgets are likely earnings or that a buyer will respond within seven days.

## 2. Product/tool landscape and cost discipline

Existing tools already let buyers create video without buying a new product from us:

| Tool | Public plan information seen 28 Nov 2026 | Strategic implication |
|---|---|---|
| CapCut | Free tier has basic editing/templates; displayed Pro plan at US$19.99/month with AI credits; final price depends on region/account: https://www.capcut.com/pricing | Editing and templates are commoditized; our offer must sell finished creative judgment and a usable deliverable. |
| Runway | Standard listed at US$15/month monthly or US$12/month when billed annually, with 625 monthly credits; free plan has a one-time 125-credit deposit: https://app.runwayml.com/ and https://help.runwayml.com/hc/en-us/articles/15124877443219-How-do-credits-work | Strong generation/creative workflow platform; paid credits are not approved project spend. |
| HeyGen | Free plan lists 3 watermarked videos/month; Creator is US$29/month with 600 credits and 1080p/no watermark: https://www.heygen.com/pricing | Avatar/presenter videos are accessible but credit/likeness rights and commercial terms need care. Avoid making avatars the first deliverable. |
| Lovable | Free plan; Pro lists US$25/month and 100 monthly credits: https://lovable.dev/pricing | AI app building is accessible, but a build subscription is not a distribution or customer acquisition channel. |
| Bolt | Free plan; Pro lists US$25/month with 10M tokens/month: https://bolt.new/pricing | Another mature prompt-to-app competitor; a generic app builder would be a difficult first product to differentiate. |

Prices/features can vary by market, billing term and account and must be checked at checkout before use. No project subscription or paid generation credit is authorized. Start with a buyer-provided licensed account/credits or a suitable free tier only after checking commercial-use, watermark and output rights. Never use a free-tier output commercially unless its current terms explicitly allow that use.


## 2A. Commercial-rights check from provider/platform terms

Reviewed on 28 November 2026; recheck the live terms for the exact account, region, tier and asset before each paid job:

- **Runway:** its help centre says users retain rights to uploaded/generated content and may use generated content for product advertising and monetized short-form social posts, subject to the Terms of Use and Usage Policy. Its general Terms state that the user is responsible for holding rights/licenses/permissions to inputs and for content made available through the service. Sources: https://help.runwayml.com/hc/en-us/articles/18927776141715-Usage-rights and https://runway.com/terms-of-use
- **HeyGen:** its Terms say output created under the Free Plan is licensed only for personal, non-commercial and internal evaluation. It may not be sold, monetized or used for client advertising. A paid plan is required before considering HeyGen-generated output for this commercial service. Source: https://www.heygen.com/terms
- **CapCut:** CapCut says templates/materials may be used commercially only when expressly labeled “Commercial Use”. Do not assume every built-in template, sound, effect, font or asset is commercially cleared. Source: https://www.capcut.com/trust/legal
- **Fiverr:** AI is permitted as a support for the freelancer's own skill and effort; final work must be original, high quality and meaningfully customized. Unauthorized likeness/voice, deceptive synthetic media, privacy violations and misrepresentation are prohibited. Source: https://help.fiverr.com/hc/en-us/articles/34998793899665-Using-AI-Fiverr-Guidelines-for-freelancers-and-clients

This summary is not legal advice and does not replace the full provider/license terms. Rights in an AI output do not automatically establish rights in the buyer's input images, music, trademarks, people, or the copyright status of purely machine-generated elements. Store a per-asset rights record: source, owner/licensor, applicable license/tier, permission evidence, intended channels, and any required disclosure. If any essential asset lacks clear rights, replace it or decline the job.

## 3. First offer to test

**Working name:** Short-Form AI Product Ad — One-Video Paid Pilot.

**Target buyers:** small e-commerce brands and local businesses with a clear product/service, product images or video they own, and a concrete social campaign. Prioritize simple products with non-regulated claims and enough brand assets for a credible 9:16 video.

**Suggested pilot deliverable:**
- One 10–20 second vertical 9:16 MP4 for one product/campaign.
- One agreed concept and concise storyboard.
- Two alternate first 1–3 second text/visual hooks using the same core body.
- Captions/subtitles and a clear buyer-approved CTA.
- One thumbnail/cover frame and a short caption/copy suggestion.
- One revision for edits within the approved brief.
- Delivery only after written asset/brand approvals.

**Price test:** US$25 fixed-price for the first tightly bounded paid sample is the starting hypothesis, not a validated rate. This is consistent with Fiverr's reported US$25 median for under-30-second completed projects, but that dataset covers a broad mix of service types. After production time, rights checks and revision burden are measured, test a US$40–60 three-creative pack. Do not quote the higher pack until the pilot is reproducible.

**Cost rule:** Generation subscription/credits, paid stock, music licenses or advertising spend are excluded. The buyer should provide approved licensed assets and, where required, their own licensed generation account/credits. Any project-owned spending requires separate explicit owner authorization and a written margin calculation first.

## 4. What makes the service valuable

Do not sell "we use AI". Sell a finished, publish-ready creative package and dependable production:
1. Translate the buyer's actual offer into an audience-specific hook.
2. Maintain fidelity to actual product appearance and approved product claims.
3. Create a coherent short storyboard and shot prompts.
4. Generate/select scenes; reject obvious artifacts and inconsistent packaging.
5. Edit for pacing, mobile legibility, captions, audio levels and CTA.
6. Check platform aspect ratio, duration, encoding, rights and spelling.
7. Deliver source/usage notes and a revision boundary.

The generation tool alone is not differentiation. The human-reviewed marketing angle, product accuracy, visual continuity, editing and handoff are the sellable workflow.

## 5. Hard boundaries and production quality gates

- Use only buyer-owned/licensed assets or original generated assets whose current tool terms permit the intended commercial use.
- Obtain explicit authorization for any real person's likeness, voice, testimonial, or avatar; do not clone a person without their informed permission.
- Do not fabricate customer testimonials, endorsements, product features, prices, results, before/after images, scarcity, or performance claims.
- No medical/health efficacy claims, financial-return claims, political persuasion ads, or regulated product advertising in the first pilot.
- No copyrighted character, celebrity likeness, branded music, or other protected identity/content without permission.
- Do not upload client confidential data or personal information to third-party model tools unless the buyer has authorized that exact data transfer and the applicable terms permit it. Prefer public product facts and buyer-provided non-sensitive creative assets.
- A human must approve factual script, product appearance, and final video before delivery.
- No guaranteed views, engagement, leads, sales, conversion lift, or ROAS.

## 6. Generative software opportunity — second track

The longer-term product candidate is an **AI Creative Pack Workbench** that transforms an approved product brief into:
- audience/offer summary;
- hook and CTA variants;
- 10–20 second script and shot-by-shot storyboard;
- prompts for approved video/image generators;
- on-screen captions and SRT;
- aspect-ratio/export checklist;
- quality-control checklist and versioned deliverable bundle.

Initially it should orchestrate existing tools and prepare structured assets, not train or host a foundation video model. It can begin as a local application and later become a multi-provider service after provider-consent, budget, rights and security gates are in place. This workflow gives the ecosystem reusable intellectual property while keeping generation cost external and explicit.

A generic prompt-to-app builder or general-purpose AI video generator is not the first build: Lovable, Bolt, Runway, CapCut and HeyGen already have substantial capabilities and low-cost entry plans. Build only a narrow workflow where buyer evidence reveals a repeated unmet need.

## 7. First seven-day experiment

| Day | Work | Evidence required |
|---|---|---|
| 0 | Build one original synthetic brand/product demo; create 2 hook versions and one fully edited 9:16 sample; record tool, license/terms check, time and estimated cost | MP4 sample, script/storyboard, QC record, exact production time and cost |
| 1 | Prepare accurate offer, sample portfolio and proposal draft; owner verifies seller account and payout availability | Owner-approved listing/proposal pack; human account status |
| 2–4 | Review suitable current public job posts and buyer requirements; tailor proposal drafts; owner personally submits approved proposals | Job URLs, fit score, owner submission status; no contact scraping or automated messages |
| 3–7 | If a funded paid test is obtained, deliver only within scope and after rights/brief approval | Funded milestone, approved brief/assets, quality-checked MP4, buyer acceptance |
| After delivery | Record platform-cleared funds, withdrawal and actual VND bank credit separately | Platform record and actual bank credit |

This is a one-week sales experiment, not a forecast or promise of income or bank settlement. A new seller without platform approval, portfolio evidence or a buyer response may not earn during this period.

## 8. Go/no-go gates

Proceed to a reusable Creative Pack Workbench only when:
- at least one funded paid video pilot has been completed, or at least three qualified buyers independently describe the same repeated creative-production bottleneck;
- actual edit/generation time and tool cost are measured;
- the buyer's rights/approval path is workable;
- unit economics remain positive after platform fees, revisions and tool costs.

Stop or revise the offer if buyers expect free AI generation, large ad-production portfolios, paid software subscriptions without reimbursement, unsupported likeness/voice use, fabricated claims, or unlimited revisions.

## 9. Current verified commercial state

No AI video seller account, listing, message, proposal, customer, funded pilot, revenue, or payout has been created or verified by this research. Existing CSV Schema Guard Stage 12A remains a technically complete fallback package, also unpublished and unsold.
