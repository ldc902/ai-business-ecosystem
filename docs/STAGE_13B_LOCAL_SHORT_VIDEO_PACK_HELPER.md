# Stage 13B — Local AI short-video production pack helper

**Prepared:** 29 November 2026  
**Status:** implementation added to the isolated feature branch; runtime tests not yet confirmed because GitHub Actions has not been able to assign runners. No client data or provider calls were used.

## Objective

Reduce the time required to turn a buyer-approved, non-sensitive creative brief into a consistent, reviewable production handoff. This is an internal fulfillment tool for the Stage 12B / Stage 13A short-form ad service, not a new foundation video model or a public SaaS product.

## Implementation

- Module: `src/ai_company/creative_pack.py`
- CLI command: `short-video-pack`
- Tests: `tests/test_creative_pack.py`
- Fictional example: `products/ai-shortform-ad-studio/sample_brief.json`
- Usage guide: `products/ai-shortform-ad-studio/LOCAL_PACK_HELPER.md`

The helper is standard-library-only. It accepts bounded UTF-8 JSON and validates a strict field contract: product, audience, campaign objective, one or two approved facts, CTA, duration (10–20 seconds), optional hook variants, avoid-claims and asset-rights metadata.

It rejects duplicate JSON keys and unknown fields, converts malformed/deep/parser-limit JSON into controlled CLI errors, escapes buyer-supplied Markdown/HTML and SRT caption markup, neutralizes spreadsheet formula-like CSV cells, refuses output-directory overwrites, and marks the entire pack as commercially blocked unless every supplied asset is explicitly marked `confirmed`, has commercial-use confirmation, and has any required consent recorded; `not_required` is not treated as evidence of clearance. Human review remains required even when every asset is marked clear.

It creates a new output directory and refuses to overwrite an existing one. The output contains:
- Two alternate opening hooks.
- An approved-facts script draft.
- Four time-bounded storyboard rows.
- SRT captions aligned to the opening, fact, context and CTA scenes.
- Scene prompt templates for a separately authorized generation tool.
- A CSV rights/consent register.
- A human quality and rights checklist.
- A manifest containing a hash of the normalized brief and explicit no-provider-call / no-media-render markers.

CSV values that could be interpreted as spreadsheet formulas are prefixed defensively. Markdown copy fields are escaped; buyer caption text is escaped so it is treated as literal SRT text, not formatting markup. Client assets are not read, rendered, uploaded or sent to a model provider by this utility.

## Run locally

```bash
python -m pip install -e .
short-video-pack products/ai-shortform-ad-studio/sample_brief.json --output-dir ./sunbeam-creative-pack
python -m pytest -q tests/test_creative_pack.py
```

The sample describes a fictional cold-brew coffee product and is only a planning demonstration. The generated pack is not a rendered MP4, prior client work, or evidence of ad performance.

## Important limitations

- No AI model is invoked; this version is a deterministic brief-to-pack generator.
- It does not create image, video, voice, music or subtitle timing from media; captions are only planned against declared scene timings.
- It does not verify the truth of product facts, validate licenses, store legal evidence, or determine whether an asset is commercially cleared.
- The rights register records operator-entered status only. Human review, real license/consent evidence and buyer approval are mandatory.
- It does not publish listings, contact buyers, accept contracts, post videos, access ad accounts, or process payments.
- It is not yet packaged as a standalone customer download and should remain an internal tool until a funded pilot or repeated buyer feedback validates the workflow.

## Test and release status

The test module defines 21 test functions including validation, output safety, rights flags, script/caption generation and CLI behavior. This is a source inventory only, not a passing-test count. GitHub Actions jobs on the feature branch have exited before runner assignment (runner ID 0 and no test steps). Full test execution, packaging and a rendered video sample remain release blockers.

## Next gates

1. Obtain functioning GitHub Actions runners and execute the full Python 3.11/3.12 suite.
2. Build the fictional visual demo separately with assets/tools whose current commercial terms permit the intended portfolio use; label it as fictional concept work.
3. Measure time saved and tool cost on that example, then on one funded client pilot with explicit asset permissions.
4. Do not turn this into a multi-provider generative SaaS until demand and positive unit economics are demonstrated.
