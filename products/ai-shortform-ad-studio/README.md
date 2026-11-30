# Short-Form AI Ad Studio — local creative-pack tool

**Status:** internal production tool, version 0.1.0. It creates validated production metadata, not a video.

## What it does

The standard-library-only Python tool validates a buyer-approved short-form creative brief and builds:
- `creative_brief.md` — product/audience brief, hook options and scene storyboard;
- `shot_list.csv` — timecoded visual, copy, voiceover and prompt rows;
- `captions.srt` — subtitle timing from approved on-screen copy;
- `generation_prompts.md` — separate scene prompts for a generation tool;
- `rights_manifest.json` — asset/tool rights status and required evidence;
- `quality_gate.md` — human QC checklist, initially all unchecked;
- `normalized_brief.json` — normalized input snapshot;
- `package_manifest.json` — SHA-256 digest and byte size for each generated file.

It validates a 10–20 second runtime, 2–8 contiguous scenes, exactly two distinct hooks, approved-copy matching, supported destination platforms, asset IDs and license metadata, and the generator's commercial-use status. The tool refuses to overwrite an existing output folder.

## What it deliberately does not do

- No AI/model/provider API calls.
- No image, video, voice, music, or 3D generation.
- No MP4 rendering or transcoding.
- No upload, publication, social posting, buyer contact, account creation or payment.
- No legal conclusion about whether an output is protected or commercially usable.
- No automatic approval of rights, product facts or final media.

The generated package remains **blocked for production** until generator terms and every source asset's commercial-use evidence are recorded. Even when rights metadata is complete, a human must review the generated media and the buyer must approve the final export.

## Requirements

Python 3.11 or later. No third-party package installation is required.

## Run the fictional sample

From the repository root, validate the sample without writing files:

**Windows PowerShell**

```powershell
python .\products\ai-shortform-ad-studio\creative_pack.py --brief .\products\ai-shortform-ad-studio\examples\sunbeam_cold_brew.json --validate-only
```

**macOS / Linux**

```bash
python products/ai-shortform-ad-studio/creative_pack.py \
  --brief products/ai-shortform-ad-studio/examples/sunbeam_cold_brew.json \
  --validate-only
```

Create the local production pack:

**Windows PowerShell**

```powershell
New-Item -ItemType Directory -Force -Path .\build | Out-Null
python .\products\ai-shortform-ad-studio\creative_pack.py --brief .\products\ai-shortform-ad-studio\examples\sunbeam_cold_brew.json --output .\build\sunbeam-cold-brew-pack
```

**macOS / Linux**

```bash
mkdir -p build
python products/ai-shortform-ad-studio/creative_pack.py \
  --brief products/ai-shortform-ad-studio/examples/sunbeam_cold_brew.json \
  --output build/sunbeam-cold-brew-pack
```

The parent directory `./build` must exist. The destination directory must not already exist. The script prints a JSON summary and returns exit code 2 for an invalid brief or file operation error.

The sample brief is entirely fictional. It has no source media assets and uses an unselected generation tool, so its generated rights manifest must remain blocked. It is a prompt/storyboard test only; it does not create a rendered video or a commercial portfolio piece.

## Brief schema

The example JSON is the canonical starting point. Required top-level fields are:
- `project_id`, `brand`, `product_name`, `product_description`;
- `duration_seconds` (10–20);
- `audience`, `creative_angle`, `tone`, `cta`;
- `approved_copy` and exactly two `hook_options`;
- `platforms` (TikTok, Instagram Reels, YouTube Shorts);
- `scenes` (2–8 contiguous, non-overlapping time ranges ending exactly at total duration);
- `assets` (may be empty for a fictional text-only concept);
- `generation_tool` with a verified commercial-use state;
- `music_policy` (`silent_until_licensed` or `buyer_supplied_licensed`).

All on-screen copy, voiceover lines, the CTA and hooks must exactly match buyer-approved entries in `approved_copy`. This deterministic check reduces accidental copy drift but cannot judge whether a statement is factually true; a human still has to verify each product claim.

Each asset carries source, rights holder, license, commercial-use confirmation, permission evidence and optional destination restrictions. The generator never treats missing evidence as approval.

## Output integrity

`package_manifest.json` stores SHA-256 hashes for the exact generated files. It is a local integrity aid, not a digital signature or proof of source ownership. Store customer briefs and output packages locally; do not commit confidential customer assets, private prompts or credentials to GitHub.

## Commercial next step

Use this tool to prepare an approved production packet before choosing a generation service. Compare the exact plan's commercial rights and total credit cost first. Only the owner may approve paid generation credits, subscriptions, media spend, publication or external customer communications.


## Render a watermarked fictional concept MP4

The optional renderer proves the local vertical-video export path using original vector-style shapes and the fictional Sunbeam sample. It is deliberately restricted to that exact demo brief. It refuses other project IDs, changed brand identity, missing fictional disclaimer, buyer assets, and a commercially confirmed generation tool.

It does **not** call an AI model, create photographic/generative footage, use source assets, include audio, or produce a client-ready commercial ad. Every frame carries the watermark **FICTIONAL CONCEPT | NOT CLIENT WORK**. The output manifest explicitly records commercial_delivery_allowed=false and production_authorized=false.

### Requirements

- Python 3.11 or later.
- Install the optional Pillow dependency:

~~~bash
python -m pip install -e '.[video]'
~~~

- Install FFmpeg with libx264 encoding support and FFprobe, and ensure both are on PATH.

### Render

From the repository root:

**Windows PowerShell**

~~~powershell
New-Item -ItemType Directory -Force -Path .\build | Out-Null
python .\products\ai-shortform-ad-studio\render_concept_demo.py --brief .\products\ai-shortform-ad-studio\examples\sunbeam_cold_brew.json --output-dir .\build\sunbeam-concept --resolution 720x1280 --fps 24
~~~

**macOS / Linux**

~~~bash
mkdir -p build
python products/ai-shortform-ad-studio/render_concept_demo.py \
  --brief products/ai-shortform-ad-studio/examples/sunbeam_cold_brew.json \
  --output-dir build/sunbeam-concept \
  --resolution 720x1280 --fps 24
~~~

The output folder is created only if it does not already exist. It contains:
- concept_demo.mp4 — silent H.264 / yuv420p vertical video;
- cover.png — the first scene as a review cover;
- captions.srt — captions derived from the approved sample copy;
- quality_gate.md and rights_manifest.json — the human-review and rights records;
- render_manifest.json — FFprobe metadata and SHA-256 hashes.

The default resolution is 720x1280; 1080x1920 is also supported. FPS choices are 24, 30, or 60. A successful render verifies the video codec, pixel format, dimensions, duration, and absence of an audio stream. These technical checks do not approve the visuals, product truth, rights, or commercial use.

**Commercial boundary:** This is an internal concept-render test, not a marketplace portfolio claim and not a deliverable for a buyer. Do not remove the watermark or pass the sample off as AI-generated footage or client work. A real buyer project needs its own approved brief, buyer-authorized source imagery/footage, documented asset permissions, provider terms, generation/editing path, human quality review, and buyer acceptance. The demo renderer intentionally cannot process those inputs.


## Edit buyer-authorized source footage (watermarked review only)

The local footage editor can create a review cut from buyer-supplied footage after the buyer brief and per-asset permission evidence have been placed in a local project folder. It does not create AI footage, upload files, add audio, or publish a video.

### Local project structure

Create a folder outside the repository, for example:

~~~text
client-project/
  brief.json
  approvals/
    buyer-approved-brief.pdf
  footage/
    product-shot-01.mp4
  rights/
    product-shot-01-permission.pdf
~~~

Use products/ai-shortform-ad-studio/examples/client_footage_project.template.json as the schema template. Replace all placeholder text and file names. Do not set commercial_use_confirmed to true until the owner has inspected the actual permission evidence and confirmed the stated platform scope. The tool checks that evidence files exist and records their hashes; it cannot determine whether their contents are legally sufficient.

### Requirements

- Python 3.11 or later and the optional Pillow dependency.
- FFmpeg with libx264 support and FFprobe installed and available on PATH.
- Local buyer-approved source files. Only MP4, MOV, M4V, MKV and WebM video inputs are accepted.
- A licensed TTF/OTF asset is required for copy that the bundled default font cannot render. Register it as an asset and set font_asset_id.

### Render a review cut

~~~bash
python products/ai-shortform-ad-studio/client_footage_editor.py \
  --brief /absolute/path/to/client-project/brief.json \
  --assets-root /absolute/path/to/client-project \
  --output-dir /absolute/path/to/client-project-review \
  --resolution 720x1280 --fps 24
~~~

The editor:
- Resolves every input beneath --assets-root, rejecting traversal and symlinks; source video is capped at 15 minutes, 7680x4320 and 33.2 megapixels.
- Requires a buyer-approved brief evidence file, plus per-asset rights-holder, license description, permission evidence, explicit commercial-use confirmation, and coverage for all selected platforms.
- Rejects unsupported schema fields, duplicate IDs/JSON keys, unapproved overlay copy, timeline gaps/overlaps, source out-points beyond the probed source duration, oversized files, source videos above 7680x4320 or 33.2 megapixels, and unsupported media types.
- Reframes each scene to 9:16 without stretching, overlays only approved copy, and strips all audio.
- Produces client_review.mp4, cover.jpg, captions.srt, an unchecked quality_gate.md and render_manifest.json.
- Verifies H.264, yuv420p, expected duration, exact frame rate and absence of audio. The Python renderer enforces an even 9:16 output between 270x480 and 1080x1920 even when imported directly, not only through the CLI.

**The export is always watermarked:** CLIENT REVIEW - NOT APPROVED FOR PUBLICATION. The manifest hard-codes production_authorized=false and commercial_delivery_allowed=false. There is no clean/final export option in this version. Human review and explicit buyer acceptance are still required, and the tool cannot assess whether permission documents are legally adequate.

### Important boundaries

Keep source footage, contracts, rights documents and outputs outside Git. Do not add real customer assets or permission files to this repository. Use a separate local project folder for every customer. The editor does not accept URLs, fetch remote media, run arbitrary commands, access buyer accounts, use secrets, or pass source audio into the output.

A clean client delivery workflow, licensed music/voiceover, approval-record verification and real generative-video integrations are not implemented yet.


### Processing untrusted source files

FFmpeg/FFprobe parse complex media formats and Pillow parses font/image files; all run with the permissions of the current operating-system user. Do not process unknown uploads on a workstation that contains API keys, payment credentials, private customer data or production secrets. Run the editor in a disposable, unprivileged, offline environment with only the required source folder mounted read-only and a separate output folder mounted writable. Review the installed FFmpeg build and security updates before processing customer media. Path checks and timeouts reduce risk but do not sandbox media decoders.


## Price the pilot from actual unit economics

Use the dependency-free calculator before accepting a fixed price:

~~~bash
python products/ai-shortform-ad-studio/unit_economics.py \
  --labor-hours 2 \
  --target-hourly-rate 12 \
  --direct-costs 1 \
  --fixed-costs 0.50 \
  --platform-fee-percent 10 \
  --quote-price 25
~~~

It computes:

\[
P_{\min} = \frac{H \times R + C + F}{1-f}
\]

\[
E = \frac{P(1-f)-C-F}{H}
\]

where H is total labor hours, R is the target hourly rate, C is direct costs, F is fixed per-order costs, f is the fee rate as a decimal, and P is the proposed price. The minimum quote is rounded upward to the next currency cent.

For the example above, the floor is 28.34 currency units and a 25.00 quote yields only 10.50 per labor hour before tax, below the target of 12. Replace every example input with measured project-specific time, the actual marketplace fee, tool costs and any allocated payout/FX/overhead costs.

The calculator does not infer marketplace fees or taxes. Its result is not take-home pay and does not include taxes, FX spread, refunds, chargebacks or unallocated overhead unless entered in the cost inputs. It makes no external calls and does not submit a quote.


For zero-decimal currencies such as VND, specify whole-unit rounding explicitly:

~~~bash
python products/ai-shortform-ad-studio/unit_economics.py \
  --labor-hours 2 --target-hourly-rate 200000 \
  --direct-costs 10000 --fixed-costs 5000 \
  --platform-fee-percent 10 --currency VND --minor-units 0
~~~

Currency precision is an operator-supplied setting; the tool does not infer ISO 4217 minor units.


## FFmpeg / H.264 licensing gate before paid media work

The current renderers invoke FFmpeg's libx264 encoder for H.264 output. Do not assume that an arbitrary FFmpeg executable or codec build is suitable for a commercial workflow.

FFmpeg's upstream legal notes state that the project is generally LGPL v2.1-or-later, but optional GPL components can change the resulting FFmpeg build's license. Its codec documentation specifically identifies x264 as GPL-licensed and says an FFmpeg build using x264 must be GPL-enabled. The upstream legal page also flags possible codec patent issues and jurisdiction-specific uncertainty.

Before paid delivery or distributing any FFmpeg binary, identify the exact executable/build configuration, check its GPL/nonfree components and distribution obligations, assess any H.264 patent requirements for target markets, and obtain qualified legal advice where necessary. This repository records FFmpeg build flags in the client review manifest; that is evidence for a human review, not a compliance decision.

References: FFmpeg License and Legal Considerations (https://www.ffmpeg.org/legal.html) and General Documentation — x264 (https://www.ffmpeg.org/general.html#x264). This is not legal advice.


## Owner-signed clean final export candidate (separate approval gate)

The review editor still defaults to the watermarked review copy. A clean **final export candidate** can be rendered only after the owner creates a signed HMAC approval receipt. This is an owner attestation backed by a symmetric secret, not a cryptographic signature from the buyer. This is a separate action after the buyer has accepted the review edit and the owner has completed QC, rights and codec/legal review.

### Step 1 — prepare owner approval input

Copy products/ai-shortform-ad-studio/examples/delivery_approval_input.template.json to a local file outside the repository and outside Git. Fill in:
- the owner identifier and timezone-aware approval timestamp;
- the buyer's final approval reference and a local evidence file under the customer asset root;
- every required Boolean release attestation (true only after it was actually checked);
- the exact approved platform scope;
- a legal/codec review reference and a concise scope/revision note.

The template defaults every release Boolean to false. Do not set them to true merely to make the command run. The approval evidence file is hashed, but its content must be read and verified by the owner.

### Step 2 — sign the receipt locally

Create a strong random key of at least 32 bytes in a local password manager/secret manager. Set it in the shell environment under SHORTFORM_DELIVERY_HMAC_KEY; do not put it in a JSON file, repository, issue, PR, or ChatGPT message.

**PowerShell**

~~~powershell
$env:SHORTFORM_DELIVERY_HMAC_KEY = "<load the locally stored secret here>"
python products/ai-shortform-ad-studio/delivery_approval.py --brief C:\client-project\brief.json --assets-root C:\client-project --review-manifest C:\client-project-review\render_manifest.json --approval-input C:\private-approvals\owner-approval.json --output C:\private-approvals\delivery-approval.json
~~~

**macOS / Linux**

~~~bash
export SHORTFORM_DELIVERY_HMAC_KEY="<load the locally stored secret here>"
python products/ai-shortform-ad-studio/delivery_approval.py \
  --brief /path/client-project/brief.json \
  --assets-root /path/client-project \
  --review-manifest /path/client-project-review/render_manifest.json \
  --approval-input /path/private-approvals/owner-approval.json \
  --output /path/private-approvals/delivery-approval.json
~~~

The signer verifies the project fingerprint, exact review manifest and MP4 hashes, per-asset evidence hashes, buyer final-approval evidence, and the owner's required attestations. The owner must personally inspect the buyer evidence; the hash records which bytes were inspected but does not authenticate the buyer or prove legal sufficiency. HMAC-SHA256 is symmetric: anyone with the secret can create a valid receipt, so it is an owner-controlled local release gate, not public-key non-repudiation. The signer never writes the HMAC key to disk.

### Step 3 — render the clean final candidate

Use the same brief, assets, FFmpeg binary and review manifest. The editor verifies the owner receipt, checks that the source files and FFmpeg binary/build are unchanged, and requires the final resolution, frame rate, codec and duration to match the exact buyer-reviewed profile:

~~~bash
python products/ai-shortform-ad-studio/client_footage_editor.py \
  --brief /path/client-project/brief.json \
  --assets-root /path/client-project \
  --output-dir /path/client-project-final-candidate \
  --review-manifest /path/client-project-review/render_manifest.json \
  --delivery-approval /path/private-approvals/delivery-approval.json \
  --resolution 720x1280 --fps 24
~~~

A successful result writes client_final_candidate.mp4 without the review watermark, plus cover, captions, a release record and manifest. It remains silent-only. The output records owner_authorized_final_export=true, but keeps commercial_delivery_allowed=false and records that legal sufficiency is not independently assessed. This does not create a buyer-signed receipt, and it does not upload, deliver or publish the file. No upload, buyer-account action, marketplace delivery or publication occurs.

### What invalidates a signed receipt

The receipt becomes unusable if any of these change after signing:
- project brief, approved copy, scene timing, project metadata or target platform scope;
- source video, font, buyer brief evidence or per-asset permission evidence bytes;
- buyer final-approval evidence bytes;
- review MP4 or review manifest;
- FFmpeg executable, version or build-configuration hash.

Create a new review and owner signature after any change. The signature is a local authorization control, not a certificate that permission documents, codec licensing, patent status or ad claims are legally sufficient. Store the HMAC key and approval receipt outside the repository. Do not commit customer files or signed receipts to Git.


**Secret isolation:** When the editor invokes FFmpeg or FFprobe, it removes SHORTFORM_DELIVERY_HMAC_KEY from the child-process environment. The key remains available to the Python approval verifier only. This does not sandbox media parsing or remove other environment variables; use the isolated no-secrets environment described above.
