# Stage 24 — watermarked concept video export pipeline (2026-11-30)

## Objective

Close one narrow production-readiness gap in the AI-assisted short-form ad pilot: create a real, locally playable vertical MP4 from the existing fictional Sunbeam brief, while keeping the sample impossible to mistake for client work or a commercially cleared deliverable.

## What was added

- `products/ai-shortform-ad-studio/render_concept_demo.py`
  - Reads and validates the existing creative brief using the Creative Pack validator.
  - Hard-restricts rendering to the protected fictional Sunbeam sample.
  - Rejects a changed project ID, changed brand, missing fictional-product disclaimer, any supplied assets, and a generation tool marked commercially confirmed.
  - Draws original vector-style bottle/glass artwork and approved sample copy with Pillow.
  - Uses FFmpeg for subtle motion, H.264 encoding via libx264, vertical output and fast-start MP4 packaging. The exact FFmpeg build and codec licensing must be reviewed before any paid/commercial use.
  - Uses FFprobe to verify codec, dimensions, pixel format, frame rate, duration and the absence of audio.
  - Refuses an existing output folder and removes partial output after an error.
  - Writes a cover frame, captions, unchecked QC checklist, rights manifest and SHA-256 render manifest.
- Added optional `video` dependency extra and made Pillow available in the `dev` extra.
- Added `tests/test_ai_shortform_render_concept_demo.py` for the allowlist, negative cases, resolution/FPS validation, overwrite protection, MP4 metadata and hash manifest.
- Documented installation and usage in the Short-Form AI Ad Studio README.

## Safety and commercial boundary

The renderer is a deterministic graphics compositor. It is **not** an AI video model, does not call a provider, does not use photos or buyer assets, does not generate footage, and exports silent video only.

Every frame visibly carries:

> FICTIONAL CONCEPT | NOT CLIENT WORK

The manifest hard-codes:

- `uses_model_generation: false`
- `commercial_delivery_allowed: false`
- `production_authorized: false`
- `rights_status: blocked_pending_rights_review`
- `human_quality_review: pending`

This renderer is useful for verifying a vertical MP4 export, a cover image, captions and integrity records. It is not a portfolio claim, paid client sample, or deliverable for a buyer. Its allowlist is a deliberate restriction, not an invitation to modify it to accept real projects.

## Output contract

A successful run creates a new output directory containing:
- `concept_demo.mp4` — H.264 / yuv420p, 9:16, silent;
- `cover.png` — first scene;
- `captions.srt` — from approved sample copy;
- `quality_gate.md` — all checks remain unchecked;
- `rights_manifest.json` — commercial rights remain blocked;
- `render_manifest.json` — FFprobe metadata and SHA-256 records for the output files.

The render manifest hashes the video, cover, captions, QC checklist and rights manifest. The manifest does not hash itself.

## How to run

Install Pillow with `python -m pip install -e '.[video]'`. Install FFmpeg with libx264 support and FFprobe, both on `PATH`. Then follow the platform-specific commands in `products/ai-shortform-ad-studio/README.md`.

The default output is 720x1280 at 24 fps. 1080x1920 is supported, as are 24, 30 and 60 fps. The output directory must not already exist.

## Test and release state

Test definitions were added, including an optional end-to-end test that runs FFmpeg/FFprobe when installed. A separate local FFmpeg filter-graph smoke experiment confirmed that the selected zoompan/concat/H.264 pipeline can produce a 9:16 silent MP4 with the expected codec and dimensions. This is not execution of the new Python renderer or its pytest suite.

The GitHub Actions account-level runner-allocation issue tracked in #102 remains unresolved. Do not claim the new renderer tests passed until the Python 3.11 and 3.12 jobs actually start and finish. PR #111 remains Draft and unmerged.

## Remaining real-client production gap

A commercial client project still needs a separate production path that:
1. accepts only buyer-authorized local source assets and exact per-asset commercial permission evidence;
2. verifies terms for the selected generation/editing tool, account, region and plan;
3. creates or edits footage using an actually available, approved generation/editing service;
4. validates product fidelity, claims, safe areas, captions, audio and platform exports;
5. receives human review and buyer approval before delivery.

No paid credits, subscriptions, marketplace applications, buyer messages, account creation, KYC, publication or payments were performed by this change.

## Independent local concept artifact check (2026-11-30)

A separate local Pillow/FFmpeg script generated a 15.0-second fictional Sunbeam vector-motion MP4 for visual inspection. FFprobe reported H.264, 720x1280, yuv420p, 24 fps, 15.0 seconds and exactly one video stream with no audio. Every scene is watermarked `FICTIONAL CONCEPT | NOT CLIENT WORK`; the package labels the asset as not AI-generated and not commercially cleared. It includes a cover, SRT and SHA-256 manifest.

**Important distinction:** this artifact was generated with a separate local script, not by running `render_concept_demo.py` from the repository. It proves that the local environment can encode the selected MP4 profile, but it does not establish that the repository's Python renderer passes its tests. The source images and rendered MP4 were not committed to Git. The output was shared separately in the ChatGPT conversation for visual review.
