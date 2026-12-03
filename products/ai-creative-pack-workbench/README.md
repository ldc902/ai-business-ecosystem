# Creative Pack Workbench (local MVP)

A cross-platform, local-first Python tool that turns a **human-approved, non-sensitive** short-form video brief into a structured creative handoff pack.

## Supported platforms

- Windows 10/11, macOS, and Linux with Python 3.11 or 3.12.
- Uses Python standard-library file, path, CSV, JSON, and CLI APIs. No shell script is required. CLI output is configured as UTF-8 across Windows, macOS and Linux terminals where the active stream supports reconfiguration.
- The automated test matrix runs on Ubuntu, macOS, and Windows.
- Use a virtual environment on any platform. Commands below use `python -m`, which avoids platform-specific executable lookup differences.

## What it generates

- `creative_pack.json`: structured brief, hook options, timed storyboard, and honest execution metadata.
- `script.md`: script draft, story beats, and production guardrails.
- `storyboard.csv`: shot-by-shot table with millisecond timing.
- `generation_prompts.md`: prompt drafts for an independently selected and licensed media tool.
- `captions.srt`: timed subtitle draft.
- `caption_copy.md`: suggested social post caption using the supplied product name and approved CTA.
- `cover_frame.md`: cover-frame text/layout notes; no image is generated.
- `rights_manifest.csv`: per-asset rights and permission review record.
- `quality_checklist.md`: human quality and release checks.
- `README.md`: project-specific pack status and limitations.

The sample brief at `examples/sunbeam_cold_brew_brief.json` is fictional. The optional `video` extra adds Pillow and the cross-platform imageio-ffmpeg binary for local MP4 drafting.

## Install

From the repository root:

```text
python -m venv .venv
```

Activate the virtual environment using the instructions for your shell, then:

```text
python -m pip install -e ".[dev,video]"
```

## Build a pack

```text
python -m ai_company.creative_pack --brief products/ai-creative-pack-workbench/examples/sunbeam_cold_brew_brief.json --out ./creative-output/sunbeam-cold-brew
```

Or, after installation:

```text
creative-pack --brief products/ai-creative-pack-workbench/examples/sunbeam_cold_brew_brief.json --out ./creative-output/sunbeam-cold-brew
```

Render a labelled procedural sample MP4 (not generative-AI footage):

```text
python -m ai_company.creative_motion_mockup --pack ./creative-output/sunbeam-cold-brew/creative_pack.json --out ./creative-output/sunbeam-cold-brew-preview.mp4
```

To assemble an image-led draft using buyer-supplied local stills, add `file_name` to each image asset in the brief, place those files in one local directory, and pass that folder:

```text
python -m ai_company.creative_motion_mockup --pack ./creative-output/job-001/creative_pack.json --assets-dir ./private-local-assets/job-001 --out ./creative-output/job-001-preview.mp4
```

Only PNG, JPEG and WebP still images are supported in this first renderer; source videos, audio and AI-generated clips are not ingested. Source media is read locally and is never copied into the pack or uploaded by this tool. The output is an image-led motion-graphics draft, without audio, and still requires human QC and buyer approval.

The output directory must not already exist. Existing files are never overwritten. Relative paths are supported; paths are resolved by Python's `pathlib`.

## Brief contract

Required fields include:

- `format`: exactly `ai-creative-brief/v1`
- `project_id`, `brand_name`, `product_name`
- `product_facts`: 1–12 precise, buyer-approved factual statements
- `facts_approved`: boolean `true` only after human verification
- `audience`, `cta`
- `cta_approved`: boolean `true` only after human approval

Duration is an integer from 10 through 20 seconds; aspect ratio is currently `9:16`. Briefs must use `language: "en"`; Vietnamese and other locales are rejected until localized copy and font coverage are implemented and tested. The current MP4 renderer also requires printable basic ASCII in displayed brand/product names, CTA and product facts. Pillow’s built-in Aileron font has a limited character set, so accented letters and non-ASCII punctuation are rejected before rendering rather than silently appearing as missing-glyph boxes ([Pillow ImageFont documentation](https://pillow.readthedocs.io/en/stable/reference/ImageFont.html)). Brand/product names are limited to 34 characters, CTA to 42 characters, and the first timed subtitle fact to 42 characters. The renderer reduces font size deterministically to fit supported copy within horizontal safe margins. Output resolution is capped at 1080×1920. Optional asset records are metadata only. For local still-image rendering, add a simple `file_name` (basename only; no directory paths) for each supplied PNG/JPEG/WebP image. Keep the source files outside the pack and pass their folder through `--assets-dir`; the tool never copies them. For each asset, record its source, owner/licensor, provider plan/license, commercial-use confirmation, permission evidence reference, and whether a person/voice appears. A person or voice without confirmed permission is rejected. An asset with unconfirmed commercial-use status remains marked for human review; the Workbench does not verify owner attestations.

**Do not put passwords, API keys, OTPs, bank/card numbers, identity documents, customer lists, private analytics, or other sensitive information in a brief.** High-confidence credential and long-number patterns are rejected as a safeguard, not as a complete privacy scanner.

## Current boundaries

- Deterministic, template-based local generation only; no LLM inference, network calls, or model-provider integrations.
- The Workbench itself does not generate AI images/audio/video or call a model provider. The optional renderer can produce a procedural vector MP4 mockup or an image-led motion-graphics draft from local buyer-supplied stills. It does not synthesize footage or audio.
- No accounts, posts, listings, proposals, buyer messages, publishing, or payments are made.
- No subscription, token, stock, music, or other external costs are incurred.
- Product claims, script, creative, asset rights, likeness permissions, commercial terms, and final deliverables require human review.
- A procedural mockup is not a product shoot or AI-generated footage. An image-led MP4 is a draft made from the supplied stills; neither is a final client deliverable until a human verifies claims, rights, visual fidelity, playback and buyer approval.

## Test

```text
python -m pytest -q
```
