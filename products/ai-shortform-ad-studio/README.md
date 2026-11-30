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
