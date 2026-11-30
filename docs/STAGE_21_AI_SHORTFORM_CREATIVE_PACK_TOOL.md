# Stage 21 — Local short-form AI creative-pack generator

**Implementation branch:** `feat/persistent-product-portfolio-registry`  
**Status:** code and tests committed to PR #111; hosted CI is still blocked before runner allocation. No test pass is claimed.  
**Purpose:** create a reusable, cross-platform production-preparation tool for the short-form video service without spending generation credits.

## 1. Delivered files

- `products/ai-shortform-ad-studio/creative_pack.py` — standard-library-only Python CLI.
- `products/ai-shortform-ad-studio/examples/sunbeam_cold_brew.json` — fully fictional sample brief.
- `products/ai-shortform-ad-studio/README.md` — install-free usage and input/output contract.
- `tests/test_ai_shortform_creative_pack.py` — validation, rights, output, non-overwrite and CLI tests.

Python 3.11+ is required. The tool has no third-party runtime dependency and can run on Windows, macOS and Linux.

## 2. Command-line interface

Validate a brief without writing files:

```bash
python products/ai-shortform-ad-studio/creative_pack.py \
  --brief products/ai-shortform-ad-studio/examples/sunbeam_cold_brew.json \
  --validate-only
```

Create the production metadata pack:

```bash
mkdir -p build
python products/ai-shortform-ad-studio/creative_pack.py \
  --brief products/ai-shortform-ad-studio/examples/sunbeam_cold_brew.json \
  --output build/sunbeam-cold-brew-pack
```

The output folder must not exist. The writer reserves a new directory and refuses to overwrite an existing path. The command returns code 2 for a brief validation or file-operation error.

## 3. Generated deliverables

| File | Contents |
|---|---|
| `creative_brief.md` | Product/audience brief, creative angle, hooks, scene storyboard and production boundaries |
| `shot_list.csv` | Timecoded scene, visual, copy, voiceover and generation-prompt fields |
| `captions.srt` | SRT timings derived from approved on-screen copy |
| `generation_prompts.md` | Separate text prompt for each scene |
| `rights_manifest.json` | Generator plan/terms state, asset ownership/licensing and human-review gates |
| `quality_gate.md` | Human checklist, all unchecked by default |
| `normalized_brief.json` | Validated brief snapshot |
| `package_manifest.json` | SHA-256 and byte length for the seven other files |

The sample is fictional and has no source media. Its generator is deliberately marked unselected and not commercially verified; the resulting rights manifest must remain blocked.

## 4. Fail-closed validation

The validator rejects:
- unknown top-level, scene, asset, or generation-tool fields;
- malformed project IDs, duplicate JSON keys, non-finite numbers, invalid UTF-8 text and brief files above 96 KiB;
- durations outside 10–20 seconds, or scene lists with gaps, overlap, invalid ranges or a final end time that differs from the total duration;
- fewer/more than two distinct hooks, duplicate copy entries, unsupported social destinations, or hooks/CTA/on-screen/voiceover text not included in the buyer-approved copy list;
- duplicate asset IDs, unsupported asset types, missing platform scope, unverified commercial-use evidence, or a generator marked commercial without an HTTPS terms URL and an ISO verification date;
- licensed-music mode without a separately identified commercially approved audio asset;
- any attempt to overwrite an existing output folder.

The code only checks exact text inclusion. It cannot establish that a buyer's product claims are true, a license is legally valid, or a media result is safe. Those are human review tasks.

The manifest may reach `cleared_for_human_review` only after the generator and assets are marked commercially usable for the selected platforms with recorded evidence. **`production_authorized` remains false in all cases.** A human still needs to inspect every generated frame/audio track and obtain the buyer's approval.

## 5. What this stage does not do

This is a production planning/metadata CLI, not a text-to-video product:
- No model/provider network request.
- No image/video/audio generation.
- No MP4 render, muxing, transcode or upscale.
- No social publishing, posting, buyer communication or marketplace submission.
- No account creation, subscription, credit purchase or money movement.
- No automated legal or copyright clearance.

No customer media or credentials should be committed to GitHub. Keep real briefs, source assets and generated production packs local or in an owner-approved private storage location.

## 6. Automated test coverage

The new test module contains 17 test functions covering:
- fictional sample acceptance and blocked rights status;
- scene-to-SRT timing and CSV output structure;
- rights clearance only when tool terms, asset permission evidence and platform coverage are present;
- invalid project IDs, durations, copy, hooks, scene continuity and unknown fields;
- duplicate assets and licensed-audio policy;
- no-overwrite behavior and output hashes;
- no MP4 falsely appearing in a metadata-only pack;
- validation-only and error exit codes.

**Execution status:** GitHub Actions still reports failure before either Python job starts. Python 3.11 and 3.12 jobs have `steps: null`; the suite has not run. Issue #102 identifies the private-repository Actions included-usage cap and the account's `$0.00` hard-stop budget/payment-method state. Keep PR #111 in Draft and do not describe these tests as passed. After the account's included quota resets, use a deliberate manual workflow run or a relevant source/test push to obtain real runner execution. Do not add a paid budget or payment method without the owner's decision.

## 7. Next implementation gate

Before producing an actual MP4:
1. Select a generation route that supports the desired 9:16 output and duration.
2. Verify commercial use for the exact model/provider, account, tier, region and intended ad destination.
3. Confirm total credit cost before any paid job; paid generation requires explicit owner approval.
4. Use only fictional/synthetic or buyer-authorized assets and approved product facts.
5. Inspect the generated output, then render/edit the final cut and run a human quality review.
6. Obtain the buyer's final approval before delivery or publication.

Do not use the remaining free Genjutsu motion-transfer credit as if it were a generic text-to-video credit. It requires subject images plus a driving video. Its use remains unapproved and no generation has been submitted.

## 8. CI compute protection

The PR branch also updates `.github/workflows/ci.yml` to run the Python matrix only for source, test, dependency, workflow or supported product-fixture changes; it adds `workflow_dispatch` for a deliberate manual run and a per-PR concurrency group that cancels superseded validations. This reduces unnecessary compute use but does not override the GitHub account billing hard stop or make the current test suite run. After the included quota resets, inspect a fresh workflow run and verify both Python versions execute all steps before release.
