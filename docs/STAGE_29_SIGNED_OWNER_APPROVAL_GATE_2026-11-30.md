# Stage 29 — signed owner approval gate for clean final candidates (2026-11-30)

## Purpose

Keep the buyer-footage editor's default output as a watermarked review copy, while adding an explicit owner-controlled path to render a clean final candidate only after the exact reviewed output, customer inputs and required release checks are bound into an approval receipt.

This is a local export authorization mechanism. It is not an upload, marketplace delivery, publication, legal opinion, or proof that a customer contract or license is enforceable.

## Added implementation

- `products/ai-shortform-ad-studio/delivery_approval.py`
- `products/ai-shortform-ad-studio/examples/delivery_approval_input.template.json`
- `tests/test_ai_shortform_delivery_approval.py`
- Updated `products/ai-shortform-ad-studio/client_footage_editor.py`
- Updated product README and portfolio seed criteria.

## Default and approved paths

### Default review

Without both approval arguments, the editor produces `client_review.mp4` with the fixed watermark:

> CLIENT REVIEW - NOT APPROVED FOR PUBLICATION

It remains silent-only and sets:
- `production_authorized: false`
- `commercial_delivery_allowed: false`
- buyer final approval and human QC as pending.

### Clean final candidate

A clean `client_final_candidate.mp4` may be rendered only when both:
- the HMAC-signed owner approval receipt; and
- the exact watermarked review manifest

are supplied and verified. The output removes only the review watermark; it does not change the approved copy, source clips, timeline or export profile. It remains silent-only. The manifest records `owner_authorized_final_export: true` and `commercial_delivery_allowed: false`. There is no upload, buyer-account action, marketplace delivery or publication.

The final render requires a version-1 review manifest with valid 9:16 H.264/yuv420p dimensions, valid duration and exact approved platform scope. It must match the exact reviewed:
- resolution and dimensions;
- frame rate;
- codec and pixel format;
- project duration.

The approval input, receipt and review manifest must be stored outside the customer source asset root; the project brief itself cannot be a symlink. Source/evidence hashes are checked before and after render, and the HMAC receipt, review manifest/video and FFmpeg build are re-verified after FFmpeg finishes but before the final manifest is written. A changed export profile requires a fresh watermarked review render and a new approval receipt.

## Approval receipt contents

The receipt is canonical JSON with an HMAC-SHA256 signature over:
- schema version, project identifier and contract reference;
- project fingerprint covering product metadata, duration, target platforms, approved copy, scene timeline, source hashes, permission evidence hashes, rights-holder/license descriptions and buyer-brief evidence hash;
- exact watermarked review-manifest SHA-256 and review MP4 SHA-256;
- buyer final-approval reference and evidence file path/size/SHA-256;
- owner identifier and timezone-aware approval timestamp;
- approved platform subset;
- explicit owner attestations for release authorization, buyer final approval, human QC, source rights, FFmpeg codec licensing review and H.264 patent review;
- legal-review reference and approval notes.

At the time of rendering the candidate, the editor requires review-manifest schema version 1, validates its H.264/yuv420p 9:16 profile and confirms duration/platform scope against the project. It re-hashes all project sources and rights evidence, verifies the receipt, review manifest and review MP4, and compares the active FFmpeg executable hash/version/build configuration with the approved review manifest. It repeats source, receipt/review and FFmpeg identity checks after FFmpeg finishes and before writing the final manifest. If any file, evidence, project metadata, review artifact, export profile or FFmpeg build changes during the process, the output directory is removed and no final manifest is written.

## Critical cryptographic limitation

HMAC-SHA256 is a **symmetric** message-authentication code. Anyone who possesses `SHORTFORM_DELIVERY_HMAC_KEY` can create a valid receipt. This is an owner-controlled local attestation, not public-key non-repudiation and **not a cryptographic signature from the buyer**.

Buyer acceptance is represented by a local evidence file, a buyer approval reference and the owner's Boolean attestation after the owner reads and verifies the evidence. The program hashes the evidence bytes; it does not establish the identity of the author, authenticity of a PDF/email, or legal effect of the document. A future independent two-party approval system would need a separate buyer-authenticated signature or marketplace-verifiable acceptance record.

## Secret handling

The key is read only from the process environment variable `SHORTFORM_DELIVERY_HMAC_KEY` and must be at least 32 UTF-8 bytes. The CLI has no key argument and never writes the key to a file or repository.

Generate a high-entropy secret locally and keep it in a password manager or OS secret store. Do not put it in:
- Git or GitHub issues/PRs;
- a JSON approval file;
- source code or shell scripts committed to Git;
- chat messages or customer folders.

The receipt, approval input and review manifest are local customer/owner records and must remain outside Git and outside the source asset root. The signer enforces that boundary for its input/output paths.

## Owner workflow

1. Process buyer-authorized local assets into a watermarked review cut in the isolated/offline environment required by Stage 25.
2. Human-review every frame, product claim, caption, crop, timing, output profile, rights record, FFmpeg build and H.264 patent requirements.
3. Obtain buyer final acceptance through the agreed marketplace/project process. Save the actual approval evidence locally, then read and verify it; do not merely rely on a buyer reference string.
4. Copy the approval template to a private local path; set each Boolean to true only after completing that check.
5. Set `SHORTFORM_DELIVERY_HMAC_KEY` from the local secret store and run `delivery_approval.py` to create the signed receipt.
6. Re-run the client-footage editor with the receipt and exact review manifest. The editor refuses changes to the project, source evidence, review MP4, review manifest or FFmpeg build, and refuses a different resolution/FPS/profile.
7. Inspect the clean final candidate and manifest manually. The program does not send or publish the output.

## Test coverage and release status

The new tests define cases for:
- stable project fingerprinting and valid HMAC receipt generation/verification;
- missing or short HMAC key and incomplete owner attestations;
- receipt tampering, review-video tampering, source/project changes and buyer-evidence changes;
- export profile mismatch;
- optional end-to-end review-to-clean-candidate rendering with FFmpeg/FFprobe, exact reviewed-profile matching, and duration-mismatch rejection.

These tests have **not been executed** on hosted GitHub Actions because the account-level runner-allocation block remains open in issue #102. The latest observed branch-head run is `46412933674` on `8ee1030833239de98885091a8a64429a95c0ac14`; both Python jobs stopped before runner allocation with `runner_id=0`, blank runner names and zero steps. A test definition is not test evidence. Keep PR #111 Draft and unmerged until both Python 3.11 and 3.12 jobs actually execute and pass, followed by owner-local verification in an isolated environment.

## Commercial status and boundaries

- No real buyer assets or evidence have been supplied or processed.
- No buyer has been contacted; no proposal has been submitted.
- No paid contract, clean customer delivery or revenue is claimed.
- The current editor still supports only 10–20 seconds, silent output and no editable CapCut/Premiere project.
- The owner HMAC receipt does not establish independent buyer signature, commercial rights or codec/patent clearance.
- `commercial_delivery_allowed` remains false even on a clean candidate; the tool does not publish, transfer or invoice.

The next valid milestone is a controlled local test using buyer-authorized source footage and genuine approval documents only after the hosted suite and codec/legal release gates are resolved.


### HMAC secret isolation from media subprocesses

The editor's subprocess wrapper now copies the local environment and removes SHORTFORM_DELIVERY_HMAC_KEY before invoking FFmpeg or FFprobe. The Python process can verify the owner receipt, but media executables do not inherit the signing key. A regression test captures the subprocess environment and asserts that the HMAC key is absent while PATH remains available. Continue to run in an unprivileged, isolated, offline environment with no unrelated API keys or credentials.
