# Fictional creative pack — Sunbeam Cold Brew

**Status:** fictional concept pack with a CI-rendered procedural motion-graphics mockup. This is a fictional brand and product; no buyer/client is associated with it. The rendered MP4 is a low-resolution portfolio mockup, not a client-ready ad, product photography, or AI-generated footage.

## Objective

Create a 15-second 9:16 social product-ad concept for a fictional 250 ml bottled cold-brew coffee called Sunbeam Cold Brew. The only assumed product facts are fictional: bottled cold-brew coffee, 250 ml. No health, energy, origin, ingredient or performance claims are made.

## Verified procedural render

The repository's current `main` CI rendered this sample on 3 December 2026:

- Source revision: `04cca9e1a167a18d81080d21df6ec5b347a7f7a2`.
- Workflow: [CI run 47059931158](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47059931158), successful on all six Ubuntu/macOS/Windows × Python 3.11/3.12 matrix jobs.
- Retained Actions artifact: `sunbeam-cold-brew-motion-graphics-mockup`, artifact ID `15695528565`, scheduled to expire 17 December 2026. The artifact is downloadable from the run's **Artifacts** section; it is not a permanent release.
- MP4: H.264, 540 × 960 (9:16), 24 fps, 15.000 seconds, 99,580 bytes; SHA-256 `b70912f416164fed5463526136d0889aff8c5ee2ef3e8634dfbbbc30f5837d90`.
- Cover PNG: 540 × 960; 21,592 bytes; SHA-256 `2dc06a5f1e205cc860842b181b85645dd973ebe0578d68504db3b109952c8b91`.
- The cover and a midpoint frame were visually inspected. Both carry the clear “FICTIONAL CONCEPT / MOTION-GRAPHICS MOCKUP” label. The imagery is generated from procedural vector shapes and typography.
- The CI job installs the optional local video dependencies and invokes the repository's creative-pack and motion-mockup CLIs. No model provider, LLM, network media-generation service, API credential, or paid credit was used by this render.

The image-led buyer-still renderer is a separate path. It has automated tests using synthetic local image fixtures, but this CI artifact does **not** demonstrate a buyer-asset job, buyer approval, commercial asset rights, or final delivery quality.


## Verified local image-led QA render (synthetic source stills)

A separate local QA render exercised the buyer-still path with **four synthetic illustrations created locally**, not customer photographs:

- Proposed renderer revision: branch `fix/shortform-image-led-copy-contrast-2026-12-03`, head `626836601a3721b2e65863e2d6592f7cf86fc78b`. This branch is not merged. It contains a dark, bounded text panel for the two image-led scenes whose white copy lacked contrast on light source images.
- The local run used the `ai-business-ecosystem 0.3.4` wheel built from main `04cca9e1a167a18d81080d21df6ec5b347a7f7a2` and the changed renderer source from that branch. This was a local validation run, not a GitHub-hosted workflow artifact.
- Output: H.264 MP4, 1080 × 1920 (9:16), 24 fps, 15.000 seconds, 360 frames, 203,667 bytes; SHA-256 `82b85963df5fd60c0dd7c55302f8f4c738b68d0f9d77481fe94c8d45dba38284`.
- Cover PNG SHA-256: `72c00b0db960e22f5b7044750bbe330fb9b0ae6aad1623a46356a23363a32cb7`.
- The renderer reported `source_images_used=4`, `audio=none`, `ai_generated_footage=false`, `external_provider_calls=false`, `external_cost=0`, and `human_review_required=true`. ffprobe confirmed one H.264 video stream, 1080 × 1920, 24 fps and 15 seconds; no audio stream was present.
- Representative frames from all four scenes were inspected in the local QA contact sheet. The previous version had inadequate white-copy contrast over two light images; the revised panel makes the text readable without covering the whole image. Pixel assertions for both affected scenes passed locally.

The source stills are intentionally illustrative placeholders, not product photography or buyer assets. Each rights-manifest record leaves commercial use unconfirmed. This is evidence that the local image-led renderer can assemble four local stills at the target output dimensions; it is **not** evidence of a real buyer job, asset rights, client approval, or a commercially finished ad.

The exact-head push CI run [47065205768](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47065205768) completed successfully on 3 December 2026 for exact head `626836601a3721b2e65863e2d6592f7cf86fc78b`. All six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs completed successfully, including dependency installation, source compilation and the full test suite. The optional mockup-render step ran successfully in the Ubuntu/Python 3.12 job and was skipped in the other five matrix jobs as configured. This is code CI evidence only; it does not merge the branch, publish a product, or establish customer acceptance.

## Audience and angle

- Audience: people who enjoy a chilled coffee break.
- Angle: show a cold, ready-to-pour product in a clean, bright everyday setting.
- CTA: “Find your coffee break.”
- Tone: calm, tactile, modern, friendly.
- Visual direction: warm amber coffee, condensation, ice, sunlight, clean counter, no visible brand/logo text generated inside footage.

## Hook options (first 1–3 seconds)

**Hook A:** “Coffee break, meet your chill.”

**Hook B:** “A little pause. A pour of cold brew.”

The procedural mockup is a visual layout demonstration and does not prove that either hook was tested with an audience.

## 15-second storyboard

| Time | Visual / edit direction | On-screen copy | Voiceover concept (not included in render) |
|---|---|---|---|
| 0.0–2.5 s | Macro shot: ice drops into a clear glass; amber coffee pours in slow motion; close crop and crisp sound | Coffee break, meet your chill. | “Make a little room for a coffee break.” |
| 2.5–6.0 s | Hero product shot of the fictional 250 ml bottle beside the glass; bright window light; label remains blank or uses a separately composited approved design | Sunbeam Cold Brew · 250 ml | “Meet Sunbeam Cold Brew.” |
| 6.0–10.5 s | Clean close-up of coffee swirling with ice; gentle camera push-in; keep colour and bottle shape consistent | Pour. Pause. Enjoy. | “Pour it over ice and take a moment.” |
| 10.5–15.0 s | End card with approved bottle asset, simple background and CTA | Find your coffee break. | “Find your coffee break.” |

## Scene-generation prompt drafts

These are prompt drafts, not evidence that a video model has generated the scenes. They are not used by the procedural mockup renderer.

**Scene 1 — ice and pour**

A premium commercial macro shot of dark amber cold-brew coffee pouring into a clear glass filled with large transparent ice cubes. Bright natural morning window light, realistic liquid motion, fine condensation, shallow depth of field, clean neutral kitchen background, slow-motion feel, product-commercial cinematography, vertical 9:16 composition, no text, no logo, no watermark, no human face or identifiable person.

**Scene 2 — bottle hero**

A clean commercial product shot of one simple 250 ml amber glass bottle of cold-brew coffee standing beside a clear glass with ice on a pale stone counter. Soft natural side light, subtle condensation, warm minimal kitchen, slow camera push-in, premium but believable product photography, vertical 9:16 composition. Leave the bottle label blank for a separately approved real brand label overlay. No generated text, no extra bottles, no additional product claims, no watermark.

**Scene 3 — coffee swirl**

Close-up of dark amber cold-brew coffee swirling gently around clear ice in a transparent glass, tactile highlights and natural reflections, calm bright background, subtle slow camera movement, consistent coffee colour, premium beverage commercial, vertical 9:16 crop, no words, no logo, no human, no watermark.

## Editing and caption notes

- Current procedural sample export: 540 × 960, 9:16, H.264 MP4, 24 fps, 15 seconds.
- The production target in the draft service remains up to 1080 × 1920 where source assets and export quality support it; the CI mockup is intentionally lower resolution.
- Keep important copy inside platform-safe margins; avoid the bottom UI region.
- Captions: one short thought per line, high contrast, no tiny text.
- Keep the actual logo/label as a separately approved overlay rather than asking a video model to render exact brand lettering.
- The current Workbench render is silent. Keep music/sound effects out until a commercially licensed track or buyer-supplied licensed audio is confirmed.
- Do not add testimonial footage, a spokesperson or claims.

## Quality-control checklist

- [ ] The buyer confirms product facts and CTA.
- [ ] The buyer owns/licenses every supplied image, logo, product shot and audio file.
- [ ] The generation account/tier permits the intended commercial use, where generation is separately authorized.
- [ ] Every buyer-supplied source image is checked for correct format, crop, product fidelity, rights and permission.
- [ ] On-screen text and captions are proofread.
- [ ] No unsupported feature, health benefit, endorsement or performance claim appears.
- [ ] Final MP4 opens, plays, has the agreed aspect ratio and is within the buyer's duration limit.
- [ ] Rights record and source-asset note are complete.
- [ ] Buyer approves the final before use.

This fictional pack and its procedural mockup demonstrate local creative planning and rendering capability only. They are not a finished AI video, client delivery, tested advertisement, or evidence of campaign performance.
