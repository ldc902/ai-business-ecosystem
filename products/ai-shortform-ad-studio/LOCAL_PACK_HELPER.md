# AI Short-Form Ad Studio — local production pack helper

This helper prepares the planning and handoff files for the fictional Sunbeam Cold Brew concept and future buyer-approved briefs. It does **not** generate images, render video, call an AI provider, upload client data, post content, or certify rights.

## Install and run

From the repository root:

```bash
python -m pip install -e .
short-video-pack products/ai-shortform-ad-studio/sample_brief.json --output-dir ./sunbeam-creative-pack
```

The output directory must not already exist. The command creates:

- `hooks.md` — two alternate opening hooks.
- `script.md` — narration/copy using only the supplied facts and CTA.
- `storyboard.csv` — four timed scenes.
- `captions.srt` — timed captions; buyer-supplied angle brackets and ampersands are escaped so copy is treated as literal text rather than SRT formatting markup.
- `scene_prompts.md` — prompt templates for a separately licensed generation tool.
- `rights_register.csv` — asset source/license/consent status.
- `quality_checklist.md` — human approval, rights and export gates.
- `pack_manifest.json` — brief hash, output inventory and explicit zero-provider-call / no-render markers.

The utility is standard-library-only. It accepts a bounded UTF-8 JSON brief, rejects unknown fields and unsupported durations, and will not overwrite the output directory. Product facts and hooks are copied from the brief; they are not independently verified. A human must approve every statement, asset, generated visual and final export.

## Brief contract

Required fields: `product_name`, `audience`, `campaign_goal`, `product_facts` (one or two buyer-approved facts), `call_to_action`, and `duration_seconds` (10–20 seconds).

Optional fields: `brand_voice`, `avoid_claims`, exactly two `hook_options`, and up to 30 `assets`. Each asset records an ID, description, source, rights status (`confirmed`, `pending`, `not_required`, or `rejected`), commercial-use confirmation and any consent requirement/confirmation. Never put credentials, customer data, private analytics, bank data or identity information in a brief.

For an asset to be marked `confirmed`, set `commercial_use_confirmed` to true and retain the actual license/consent evidence outside the generated pack in the owner's approved records. The values `pending`, `not_required` and `rejected` do not clear the commercial gate; `not_required` is only an operator note, not proof of permission. An asset with unresolved rights or required consent is flagged and blocks commercial delivery.

## Test

```bash
python -m pytest -q tests/test_creative_pack.py
```

The utility is an internal fulfillment aid for a small video-service pilot, not a stand-alone AI video generator or a claim of completed client work.
