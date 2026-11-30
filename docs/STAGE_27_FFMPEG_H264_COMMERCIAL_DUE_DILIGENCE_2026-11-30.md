# Stage 27 — FFmpeg and H.264 commercial-use due diligence (2026-11-30)

## Why this is a release gate

Both current renderers request H.264 output through FFmpeg's `libx264` encoder. That choice is technically useful for common short-form delivery, but it introduces a licensing review requirement. The project must not assume that every FFmpeg binary is suitable for a paid workflow or can be redistributed with this code.

## Official upstream findings

FFmpeg's upstream legal page describes FFmpeg as generally LGPL v2.1-or-later, while noting that optional GPL components can change the resulting FFmpeg license. The official general documentation identifies x264 as GPL v2-or-later and states that FFmpeg must be built with GPL enabled when using libx264.

FFmpeg's legal notes also flag possible codec patent issues and explain that applicability can depend on jurisdiction and use case.

Sources:
- https://www.ffmpeg.org/legal.html
- https://www.ffmpeg.org/general.html#x264

These statements summarize upstream documentation, not legal advice or a conclusion about any particular downloaded binary.

## Code change

The client-footage review editor now invokes `ffmpeg -buildconf` and `ffmpeg -version`, records a SHA-256 digest of the configuration output, and stores booleans for:
- `--enable-gpl`
- `--enable-nonfree`
- `--enable-libx264`

The manifest also identifies the selected H.264 encoder as libx264 and marks:
- commercial license review: required before paid delivery;
- H.264 patent review: required for target jurisdictions.

The unchecked human quality checklist includes the same review gates. This code captures evidence only. It does not approve a build, validate legal obligations, assess patents, or determine that a customer deliverable is cleared.

## Required human review before paid work

1. Record the exact FFmpeg executable, version and build configuration used.
2. Review applicable LGPL/GPL obligations for the exact build and how FFmpeg is used or distributed.
3. Verify whether GPL or nonfree components are enabled and whether the business model can comply.
4. Review H.264 patent obligations for the target markets and usage.
5. Obtain qualified advice for uncertain licensing or patent questions.
6. Preserve the review outcome and only then authorize a paid production workflow.

Do not distribute an FFmpeg binary or bundle it into a proprietary application on the assumption that it is permissively licensed. The current repository does not redistribute an FFmpeg binary.

## Current status

- The client-footage editor still produces watermarked review copies only.
- `production_authorized` and `commercial_delivery_allowed` remain hard-coded false.
- No FFmpeg binary was downloaded or bundled by this stage.
- No legal opinion or codec patent clearance has been obtained.
- This release gate must be completed before any paid client production or clean final export.
