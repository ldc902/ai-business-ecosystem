# Stage 25 — buyer-footage review editor (2026-11-30)

## Goal

Move the short-form ad pilot beyond a fictional render demo by implementing a controlled, local-only editing path for buyer-authorized source footage. Version 0.1 creates a watermarked review cut only. It does not create a clean final delivery or publish media.

## New implementation

- `products/ai-shortform-ad-studio/client_footage_editor.py`
- `products/ai-shortform-ad-studio/examples/client_footage_project.template.json`
- `tests/test_ai_shortform_client_footage_editor.py`

The README includes the full setup, local folder layout, schema and command.

## Project contract

The JSON project schema requires:
- a project slug and non-secret marketplace contract reference;
- project/brand/product metadata, duration from 10–20 seconds and one or more supported destinations;
- a buyer-approved brief evidence file stored beneath the local asset root;
- 1–8 local assets of type video or font;
- per-asset rights holder, license description, explicit commercial-use confirmation, permission evidence file and allowed-platform list;
- 2–8 contiguous scene intervals, each referencing a declared video asset and in-range source in-point;
- overlay copy that exactly matches the buyer-approved copy list;
- silent-only audio policy; source audio is always discarded.

The template deliberately starts with `commercial_use_confirmed: false`. An owner must inspect the actual permission evidence before changing it. A hash of an evidence file proves which bytes were used, not that the evidence is authentic or legally sufficient.

## Local-file and processing safeguards

- Only local relative paths under `--assets-root` are accepted. Absolute paths, traversal, symlinks, unsupported file types and files outside size bounds are rejected.
- The output directory must not exist and must be outside the customer asset root.
- The program uses subprocess argument arrays (no shell) and fixed FFmpeg filter graphs; user-supplied copy is rendered into local Pillow overlay images, not interpolated into filter expressions.
- The output manifest records FFmpeg build-configuration flags and marks GPL/nonfree/x264 and H.264 patent review as human requirements; it does not make a legal compliance decision.
- FFprobe checks each source video and the finished output. Source clips are bounded to 15 minutes, each file to 750 MiB, combined assets/evidence to 2 GiB, source dimensions to 7680x4320 and 33.2 megapixels, and review output to at most 1080x1920. The callable Python renderer enforces the same output cap as the CLI, rejects non-integer dimensions/frame rates, and verifies the encoded frame rate.
- Each scene is center-cropped to 9:16 without stretching, overlays exact approved copy, and concatenates into an H.264/yuv420p MP4.
- Source audio and music are omitted by design. Licensed TTF/OTF fonts may be provided as separately permission-recorded assets.
- The editor creates a cover frame and a manifest with source/evidence SHA-256 hashes, FFprobe metadata, FFmpeg version, and output checks.

## Review-only and no-publication boundary

Every frame carries:

> CLIENT REVIEW - NOT APPROVED FOR PUBLICATION

The output contains the MP4, cover, SRT sidecar, unchecked quality checklist and manifest. The output and manifest always state:
- `production_authorized: false`
- `commercial_delivery_allowed: false`
- `buyer_final_approval: pending`
- `human_quality_review: pending`

The default review mode always carries a watermark. A separate clean final-candidate mode is available only after an HMAC-SHA256 owner receipt validates the exact reviewed MP4/manifest, unchanged project and permission evidence, the same FFmpeg binary/build, buyer final-approval evidence, and owner-attested QC/rights/codec checks. This is a symmetric owner attestation, **not a cryptographic buyer signature**: the owner must independently inspect the buyer's evidence file and attest that it is genuine. The final candidate remains silent-only, records commercial_delivery_allowed=false, and is not uploaded, delivered or published by the tool. A human must verify the evidence file contents and review visual product fidelity, crop, copy, captions, pacing and rights. The tool does not determine legal sufficiency.

## Operational security warning

FFmpeg/FFprobe parse complex media and Pillow parses font/image data; all execute with the current OS user's permissions. Path checks and timeouts do not sandbox codecs. Process only trusted, buyer-authorized footage inside a disposable, unprivileged, offline environment with no API keys or production secrets. Mount the source folder read-only and use a separate output folder. Do not put client assets, evidence, contracts, approval inputs/receipts, review manifests or outputs in Git or inside the customer source asset root.

## Test coverage and outstanding validation

The test module covers valid project normalization, malformed schemas, path traversal, symlinks, rights flags/platform scope, approved-copy mismatches, timeline discontinuities, font declarations, duplicate JSON keys, output-directory isolation, source pixel/dimension caps, output resolution/frame-rate bounds, overlong unbroken words, and an optional FFmpeg integration render.

The GitHub Actions hosted runners are still blocked by the account-level usage/billing limit tracked in issue #102. The test definitions are committed, but do not call them passed until Python 3.11 and 3.12 jobs actually start and execute pytest. Owner-local validation remains required.

## What is still needed for a real sale

1. Owner verifies buyer identity/contract scope and reads the actual buyer approvals and per-asset permissions.
2. A local isolated environment processes an actual authorized footage pack into a watermarked review file.
3. Human QC and buyer review are completed; edits are recorded against the agreed revision limit.
4. The owner verifies the HMAC secret is securely stored, reads the buyer-approval and license evidence, and records each required attestation only after checking it; the receipt is not proof of a buyer's identity or a legal opinion.
5. Licensed audio/voiceover, multi-format exports, real generative video providers and automated approval verification remain future work.

This stage narrows the media-rendering gap but does not make the service ready to accept an unqualified delivery obligation. No buyer has been contacted, no proposal submitted, no paid contract or final customer delivery is claimed, and no revenue is reported.


## Stage 25B — signed final-export approval extension

Added products/ai-shortform-ad-studio/delivery_approval.py and products/ai-shortform-ad-studio/examples/delivery_approval_input.template.json. A new review-to-final path requires a local HMAC-SHA256 receipt signed with SHORTFORM_DELIVERY_HMAC_KEY. The key must be at least 32 bytes and is read from the environment only; no command-line key parameter exists.

The receipt binds:
- project fingerprint, brief/copy/timeline/platform scope;
- source media, font, brief evidence and each permission-evidence file hashes;
- exact watermarked review manifest and review MP4 hashes;
- buyer final-approval evidence file hash;
- owner attestations for release authorization, QC, rights, FFmpeg codec review and H.264 patent review.

The renderer re-hashes project inputs before use, verifies the HMAC, confirms the current FFmpeg binary hash/version/build match the signed review, and requires the final render dimensions, frame rate, codec/pixel format and duration to match the buyer-reviewed profile exactly. A clean client_final_candidate.mp4 is created only after all checks pass. It has no review watermark but remains silent-only and records commercial_delivery_allowed=false plus commercial_delivery_status=owner_attested_release_checks_complete; legal sufficiency not independently assessed. It is a clean final candidate, not an autonomous publication or legal-clearance action.

Test definitions were added in tests/test_ai_shortform_delivery_approval.py for signature validation, missing keys, incomplete approvals, tampered receipt/video, changed project or buyer approval evidence, and an optional end-to-end review-to-final-candidate render. These tests remain unexecuted until GitHub Actions obtains runners.


### Approval model clarification

HMAC-SHA256 is a symmetric message-authentication code: anyone possessing the secret can create a valid receipt. The receipt therefore proves that someone with the locally configured owner key signed the recorded attestations; it is not public-key non-repudiation and it is not a buyer-originated digital signature. Buyer acceptance is represented by a locally stored evidence file and owner attestation after the owner reads and verifies that evidence. The tool hashes the evidence bytes but cannot validate the identity of the signer, the authenticity of a document, or its legal effect.

The final render must match the exact resolution, frame rate, codec/pixel format and duration in the signed review manifest. Changing the edit profile requires a new review render, human inspection and a new approval receipt.


The editor removes SHORTFORM_DELIVERY_HMAC_KEY from the environment passed to FFmpeg/FFprobe subprocesses. The Python process retains the key for receipt verification; external media executables do not inherit it. This does not replace the requirement to process untrusted media in a disposable, unprivileged, offline environment with no unrelated secrets.
