from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .console_io import configure_utf8_stdio

BRIEF_FORMAT = "ai-creative-brief/v1"
PACK_FORMAT = "ai-creative-pack/v1"
MAX_BRIEF_BYTES = 128 * 1024
MAX_TEXT_LENGTH = 600
MAX_ASSETS = 50
MAX_RENDERABLE_IMAGES = 4
MAX_DISPLAY_NAME_CHARS = 34
MAX_DISPLAY_CTA_CHARS = 42
MAX_CAPTION_FACT_CHARS = 42

_ALLOWED_BRIEF_FIELDS = {
    "format", "project_id", "brand_name", "product_name", "product_facts",
    "facts_approved", "audience", "platform", "goal", "offer", "cta",
    "cta_approved", "duration_seconds", "aspect_ratio", "language",
    "brand_tone", "assets",
}
_ALLOWED_ASSET_FIELDS = {
    "asset_id", "description", "asset_type", "source", "owner_or_licensor",
    "license_or_provider_plan", "commercial_use_confirmed",
    "permission_evidence_reference", "file_name", "likeness_or_voice_present",
    "likeness_permission_confirmed", "required_attribution_or_disclosure",
}
_SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,})\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"(?<!\d)\d{10,19}(?!\d)"),
)


class CreativePackError(ValueError):
    """Raised when a brief or output path violates the Workbench contract."""


def _check_for_sensitive_values(value: Any, location: str = "brief") -> None:
    """Reject likely credentials and long account/card-like number strings."""
    if isinstance(value, dict):
        for key, item in value.items():
            _check_for_sensitive_values(item, f"{location}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _check_for_sensitive_values(item, f"{location}[{index}]")
    elif isinstance(value, str):
        if any(pattern.search(value) for pattern in _SECRET_PATTERNS):
            raise CreativePackError(
                f"Sensitive credential or long-number pattern detected at {location}; "
                "remove secrets and personal financial identifiers before continuing."
            )


def _text(value: Any, field: str, *, optional: bool = False) -> str:
    if value is None and optional:
        return ""
    if not isinstance(value, str):
        raise CreativePackError(f"'{field}' must be text.")
    normalized = value.strip()
    if not normalized and not optional:
        raise CreativePackError(f"'{field}' cannot be empty.")
    if len(normalized) > MAX_TEXT_LENGTH:
        raise CreativePackError(f"'{field}' exceeds {MAX_TEXT_LENGTH} characters.")
    if any(character in normalized for character in ("\r", "\n", "\x00")):
        raise CreativePackError(f"'{field}' must be a single line of text without control characters.")
    return normalized


def _load_brief(path: str | Path) -> dict[str, Any]:
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise CreativePackError("Brief must be an existing regular JSON file.")
    if source.stat().st_size > MAX_BRIEF_BYTES:
        raise CreativePackError("Brief exceeds the 128 KiB size limit.")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CreativePackError("Brief must be valid UTF-8 JSON.") from exc
    if not isinstance(payload, dict):
        raise CreativePackError("Brief must be a JSON object.")
    if payload.get("format") != BRIEF_FORMAT:
        raise CreativePackError(f"Brief format must be '{BRIEF_FORMAT}'.")
    unknown = set(payload) - _ALLOWED_BRIEF_FIELDS
    if unknown:
        raise CreativePackError("Unsupported brief fields: " + ", ".join(sorted(unknown)))
    _check_for_sensitive_values(payload)
    return payload


def _normalize_brief(payload: dict[str, Any]) -> dict[str, Any]:
    project_id = _text(payload.get("project_id"), "project_id")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,79}", project_id):
        raise CreativePackError(
            "'project_id' must be 2-80 letters, numbers, dots, underscores, or hyphens."
        )

    facts = payload.get("product_facts")
    if not isinstance(facts, list) or not 1 <= len(facts) <= 12:
        raise CreativePackError("'product_facts' must contain 1-12 buyer-approved facts.")
    facts = [_text(item, "product_facts item") for item in facts]
    if len(set(facts)) != len(facts):
        raise CreativePackError("'product_facts' cannot contain duplicate facts.")
    if payload.get("facts_approved") is not True:
        raise CreativePackError(
            "Set 'facts_approved' to true only after a human verifies the product facts."
        )
    if payload.get("cta_approved") is not True:
        raise CreativePackError(
            "Set 'cta_approved' to true only after a human approves the exact CTA."
        )

    duration = payload.get("duration_seconds", 15)
    if isinstance(duration, bool) or not isinstance(duration, int) or not 10 <= duration <= 20:
        raise CreativePackError("'duration_seconds' must be an integer from 10 through 20.")
    if payload.get("aspect_ratio", "9:16") != "9:16":
        raise CreativePackError("This first Workbench version supports only 9:16 vertical briefs.")

    tone = payload.get("brand_tone", ["clear", "concise", "human"])
    if not isinstance(tone, list) or not 1 <= len(tone) <= 8:
        raise CreativePackError("'brand_tone' must contain 1-8 short descriptors.")
    tone = [_text(item, "brand_tone item") for item in tone]

    raw_assets = payload.get("assets", [])
    if not isinstance(raw_assets, list) or len(raw_assets) > MAX_ASSETS:
        raise CreativePackError(f"'assets' must be a list with no more than {MAX_ASSETS} entries.")
    assets: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(raw_assets):
        if not isinstance(raw, dict):
            raise CreativePackError(f"Asset {index + 1} must be a JSON object.")
        unknown_asset = set(raw) - _ALLOWED_ASSET_FIELDS
        if unknown_asset:
            raise CreativePackError(f"Asset {index + 1} contains unsupported fields.")
        asset_id = _text(raw.get("asset_id"), f"assets[{index}].asset_id")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,79}", asset_id) or asset_id in seen:
            raise CreativePackError(f"Asset {index + 1} has an invalid or duplicate asset_id.")
        seen.add(asset_id)
        likeness = raw.get("likeness_or_voice_present", False)
        likeness_permission = raw.get("likeness_permission_confirmed", False)
        commercial = raw.get("commercial_use_confirmed", False)
        if not all(isinstance(value, bool) for value in (likeness, likeness_permission, commercial)):
            raise CreativePackError(f"Asset {asset_id} permission flags must be booleans.")
        if likeness and not likeness_permission:
            raise CreativePackError(
                f"Asset '{asset_id}' includes a person or voice without confirmed permission; "
                "exclude it or verify permission first."
            )
        file_name = _text(raw.get("file_name", ""), f"assets[{index}].file_name", optional=True)
        if file_name and (
            "/" in file_name
            or "\\" in file_name
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}\.(?:png|jpe?g|webp)", file_name, re.IGNORECASE)
        ):
            raise CreativePackError(
                f"Asset {asset_id} file_name must be a simple PNG, JPEG or WebP filename without a path."
            )
        assets.append({
            "asset_id": asset_id,
            "file_name": file_name,
            "description": _text(raw.get("description"), f"assets[{index}].description"),
            "asset_type": _text(raw.get("asset_type", "visual"), f"assets[{index}].asset_type"),
            "source": _text(raw.get("source", "not stated"), f"assets[{index}].source"),
            "owner_or_licensor": _text(
                raw.get("owner_or_licensor", "not stated"),
                f"assets[{index}].owner_or_licensor",
            ),
            "license_or_provider_plan": _text(
                raw.get("license_or_provider_plan", "not stated"),
                f"assets[{index}].license_or_provider_plan",
            ),
            "commercial_use_confirmed": commercial,
            "permission_evidence_reference": _text(
                raw.get("permission_evidence_reference", ""),
                f"assets[{index}].permission_evidence_reference",
                optional=True,
            ),
            "likeness_or_voice_present": likeness,
            "likeness_permission_confirmed": likeness_permission,
            "required_attribution_or_disclosure": _text(
                raw.get("required_attribution_or_disclosure", "not assessed"),
                f"assets[{index}].required_attribution_or_disclosure",
            ),
        })

    if sum(bool(asset["file_name"]) for asset in assets) > MAX_RENDERABLE_IMAGES:
        raise CreativePackError(
            f"At most {MAX_RENDERABLE_IMAGES} local image files can be rendered in one brief."
        )

    brand_name = _text(payload.get("brand_name"), "brand_name")
    product_name = _text(payload.get("product_name"), "product_name")
    cta = _text(payload.get("cta"), "cta")
    if len(brand_name) > MAX_DISPLAY_NAME_CHARS:
        raise CreativePackError(f"'brand_name' must be no more than {MAX_DISPLAY_NAME_CHARS} characters in this renderer.")
    if len(product_name) > MAX_DISPLAY_NAME_CHARS:
        raise CreativePackError(f"'product_name' must be no more than {MAX_DISPLAY_NAME_CHARS} characters in this renderer.")
    if len(cta) > MAX_DISPLAY_CTA_CHARS:
        raise CreativePackError(f"'cta' must be no more than {MAX_DISPLAY_CTA_CHARS} characters in this renderer.")
    if len(facts[0]) > MAX_CAPTION_FACT_CHARS:
        raise CreativePackError(
            f"The first product fact must be no more than {MAX_CAPTION_FACT_CHARS} characters for subtitle readability."
        )
    language = _text(payload.get("language", "en"), "language").lower()
    if language != "en":
        raise CreativePackError("This Workbench version supports English briefs only; Vietnamese localization is not yet implemented.")

    return {
        "format": BRIEF_FORMAT,
        "project_id": project_id,
        "brand_name": brand_name,
        "product_name": product_name,
        "product_facts": facts,
        "facts_approved": True,
        "audience": _text(payload.get("audience"), "audience"),
        "platform": _text(payload.get("platform", "TikTok / Instagram Reels / YouTube Shorts"), "platform"),
        "goal": _text(payload.get("goal", "Introduce the product clearly."), "goal"),
        "offer": _text(payload.get("offer", "No offer specified."), "offer"),
        "cta": cta,
        "cta_approved": True,
        "duration_seconds": duration,
        "aspect_ratio": "9:16",
        "language": language,
        "brand_tone": tone,
        "assets": assets,
    }


def _safe_csv_cell(value: Any) -> Any:
    if isinstance(value, str) and value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _srt_timestamp(milliseconds: int) -> str:
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1_000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def _storyboard(brief: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    total_ms = brief["duration_seconds"] * 1_000
    hook_end = min(3_000, total_ms // 4)
    remaining = total_ms - hook_end
    spans = [round(remaining * 0.32), round(remaining * 0.34)]
    spans.append(remaining - sum(spans))
    boundaries = [0, hook_end]
    for span in spans:
        boundaries.append(boundaries[-1] + span)

    product = brief["product_name"]
    # Keep the timed subtitle concise; all approved facts remain in the written pack.
    facts_line = brief["product_facts"][0]
    hooks = [f"Meet {product}.", f"Make room for a moment with {product}."]
    purposes = ["Opening hook", "Product reveal", "Approved product context", "Call to action"]
    visuals = [
        "Open with a close, visually clear product-context shot. Use only approved product references; keep generated logos and lettering out of footage.",
        "Show the product clearly. Match the approved reference and do not invent packaging, features, ingredients, prices, certifications, or claims.",
        "Use a supporting shot that illustrates the approved product context without implying benefits beyond the supplied facts.",
        "Close with a stable product shot and the exact buyer-approved CTA, composed as editable text in the final editor.",
    ]
    copy = [hooks[0], product, facts_line, brief["cta"]]
    voiceover = [
        hooks[0],
        f"Meet {product}.",
        "Here are the details, clearly and simply.",
        brief["cta"],
    ]
    scenes: list[dict[str, Any]] = []
    for index in range(4):
        start_ms, end_ms = boundaries[index], boundaries[index + 1]
        prompt = (
            f"Vertical 9:16 commercial scene for {product}. Audience: {brief['audience']}. "
            f"Visual tone: {', '.join(brief['brand_tone'])}. {visuals[index]} "
            f"Use buyer-approved references only. No readable generated text, invented logos, "
            "watermarks, testimonial, or identifiable person. Human review required."
        )
        scenes.append({
            "scene": index + 1,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "purpose": purposes[index],
            "visual_direction": visuals[index],
            "on_screen_copy": copy[index],
            "voiceover": voiceover[index],
            "generation_prompt": prompt,
        })
    return scenes, hooks


def _markdown_table_cell(value: Any) -> str:
    """Escape buyer text so it cannot create extra Markdown table columns."""
    return str(value).replace("\\", "\\\\").replace("|", "\\|")


def _write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _safe_csv_cell(row.get(key, "")) for key in fields})


def build_pack(brief_path: str | Path, output_dir: str | Path) -> dict[str, Any]:
    source = Path(brief_path).expanduser().resolve()
    brief = _normalize_brief(_load_brief(source))
    destination = Path(output_dir).expanduser().resolve()
    if destination == source or destination in source.parents:
        raise CreativePackError("Output directory cannot be the brief file or one of its parent directories.")
    if destination.exists():
        raise CreativePackError("Output directory already exists; choose a new path to avoid overwrites.")

    scenes, hooks = _storyboard(brief)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rights_rows: list[dict[str, Any]] = []
    if not brief["assets"]:
        rights_rows.append({
            "asset_id": "no-media-provided",
            "asset_file_name": "",
            "project_id": brief["project_id"],
            "asset_description": "No media supplied; creative directions and prompt drafts only.",
            "source": "none",
            "license_or_provider_plan": "not applicable",
            "commercial_use_status": "not assessed",
            "permission_evidence_reference": "",
            "likeness_or_voice": "none supplied",
            "decision": "do_not_publish_until_assets_are_added_and_reviewed",
        })
    for asset in brief["assets"]:
        rights_rows.append({
            "asset_id": asset["asset_id"],
            "asset_file_name": asset["file_name"],
            "project_id": brief["project_id"],
            "asset_description": asset["description"],
            "source": asset["source"],
            "license_or_provider_plan": asset["license_or_provider_plan"],
            "commercial_use_status": (
                "owner_or_buyer_attested_unverified"
                if asset["commercial_use_confirmed"] else "not_confirmed"
            ),
            "permission_evidence_reference": asset["permission_evidence_reference"],
            "likeness_or_voice": (
                "present_permission_attested"
                if asset["likeness_or_voice_present"] else "not_declared"
            ),
            "decision": "human_rights_review_required",
        })

    pack = {
        "format": PACK_FORMAT,
        "workbench_version": "0.1.0",
        "project_id": brief["project_id"],
        "created_at_utc": now,
        "status": "concept_pack_requires_human_review",
        "brief": brief,
        "hook_options": [{"id": "A", "text": hooks[0]}, {"id": "B", "text": hooks[1]}],
        "selected_hook_for_script": "A",
        "post_caption_draft": f"{brief['product_name']}. {brief['cta']}",
        "cover_frame_copy": brief["product_name"],
        "storyboard": scenes,
        "rights_review_required": True,
        "external_provider_calls": False,
        "media_generated": False,
        "mp4_rendered": False,
        "external_cost": 0,
        "limitations": [
            "This Workbench creates text and structured planning files only.",
            "It does not render images, audio, or video, and it does not publish or contact anyone.",
            "Human review is required for factual claims, creative quality, licenses, consent, and final use.",
        ],
    }

    facts_md = "\n".join(f"- {fact}" for fact in brief["product_facts"])
    script_lines = [
        f"# Creative script — {brief['product_name']}",
        "",
        "**Status:** concept script; human review required. No media was generated and no MP4 was rendered.",
        "",
        f"**Duration:** {brief['duration_seconds']} seconds  ",
        f"**Aspect ratio:** {brief['aspect_ratio']}  ",
        f"**Platform:** {brief['platform']}",
        "",
        "## Alternate opening hooks",
        f"- Hook A (selected): {hooks[0]}",
        f"- Hook B: {hooks[1]}",
        "",
        "## Approved facts supplied in the brief",
        facts_md,
        "",
        "## Script and storyboard",
        "| Time | Purpose | Visual direction | On-screen copy | Voiceover draft |",
        "|---|---|---|---|---|",
    ]
    for scene in scenes:
        start = scene["start_ms"] / 1_000
        end = scene["end_ms"] / 1_000
        row_values = [
            f"{start:.2f}–{end:.2f}s",
            scene["purpose"],
            scene["visual_direction"],
            scene["on_screen_copy"],
            scene["voiceover"],
        ]
        script_lines.append("| " + " | ".join(_markdown_table_cell(value) for value in row_values) + " |")
    script_lines.extend([
        "",
        "## Production guardrails",
        "- Use only buyer-approved facts and licensed/authorized assets.",
        "- Composite exact logos, labels, and CTA text in an editor; do not rely on generated lettering.",
        "- Do not add unsupported claims, testimonials, guarantees, or performance statements.",
        "- Human-review every scene and final export before delivery or publication.",
    ])

    srt_lines: list[str] = []
    for index, scene in enumerate(scenes, start=1):
        srt_lines.extend([
            str(index),
            f"{_srt_timestamp(scene['start_ms'])} --> {_srt_timestamp(scene['end_ms'])}",
            scene["on_screen_copy"],
            "",
        ])

    checklist = f"""# Human review checklist — {brief['product_name']}

- [ ] Confirm product facts against a source of truth.
- [ ] Confirm offer, CTA, audience, platform, language, and duration.
- [ ] Approve the script and storyboard before generation or editing.
- [ ] Verify every asset's owner, license, plan, commercial-use scope, and attribution.
- [ ] Obtain explicit permission for any identifiable person's likeness or voice.
- [ ] Check the exact provider plan and commercial-use terms before paid client use.
- [ ] Inspect generated media for artifacts, product inconsistency, misleading depiction, and watermarks.
- [ ] Proofread all on-screen text and captions; check mobile-safe margins and readability.
- [ ] Confirm no unsupported claims, testimonials, guarantees, or regulated claims were added.
- [ ] Render separately in an editor and verify the final 9:16 video plays and meets the agreed duration.
- [ ] Obtain buyer approval of the actual final deliverable before delivery/use.

**Current state:** this Workbench generated text files only. No image/audio/video was generated; no MP4 was rendered; nothing was published.
"""

    prompts_md = "\n\n".join(
        f"## Scene {scene['scene']} — {scene['purpose']}\n\n{scene['generation_prompt']}"
        for scene in scenes
    ) + "\n"
    readme = f"""# Creative pack — {brief['product_name']}

Project ID: `{brief['project_id']}`  
Created (UTC): `{now}`  
Status: `concept_pack_requires_human_review`

This local Workbench generated structured creative text only. It made no external provider calls, incurred no external cost, generated no image/audio/video, rendered no MP4, and performed no publication or outreach. Asset ownership, licenses, consent, claims, and final creative require human review.
"""

    output_files: dict[str, str] = {
        "creative_pack.json": json.dumps(pack, ensure_ascii=False, indent=2) + "\n",
        "script.md": "\n".join(script_lines) + "\n",
        "generation_prompts.md": prompts_md,
        "captions.srt": "\n".join(srt_lines),
        "quality_checklist.md": checklist,
        "caption_copy.md": (
            f"# Suggested post caption — {brief['product_name']}\n\n"
            f"{brief['product_name']}. {brief['cta']}\n\n"
            "Draft only. Confirm brand voice, factual accuracy, and CTA approval before use.\n"
        ),
        "cover_frame.md": (
            f"# Cover-frame copy — {brief['product_name']}\n\n"
            f"**Primary text:** {brief['product_name']}\n\n"
            f"**CTA:** {brief['cta']}\n\n"
            "Text/layout specification only; no image was generated.\n"
        ),
        "README.md": readme,
    }

    created = False
    try:
        destination.mkdir(parents=True, exist_ok=False)
        created = True
        for filename, content in output_files.items():
            with (destination / filename).open("x", encoding="utf-8", newline="") as handle:
                handle.write(content)
        _write_csv(
            destination / "storyboard.csv",
            scenes,
            ["scene", "start_ms", "end_ms", "purpose", "visual_direction", "on_screen_copy", "voiceover", "generation_prompt"],
        )
        _write_csv(
            destination / "rights_manifest.csv",
            rights_rows,
            ["asset_id", "asset_file_name", "project_id", "asset_description", "source", "license_or_provider_plan",
             "commercial_use_status", "permission_evidence_reference", "likeness_or_voice", "decision"],
        )
    except (OSError, UnicodeError):
        if created:
            shutil.rmtree(destination, ignore_errors=True)
        raise

    return {
        "status": pack["status"],
        "project_id": brief["project_id"],
        "output_dir": str(destination),
        "files": sorted([*output_files, "storyboard.csv", "rights_manifest.csv"]),
        "media_generated": False,
        "mp4_rendered": False,
        "external_provider_calls": False,
        "external_cost": 0,
    }


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="Build a local short-form ad creative pack from a human-approved JSON brief."
    )
    parser.add_argument("--brief", required=True, help="Path to an ai-creative-brief/v1 JSON file.")
    parser.add_argument("--out", required=True, help="New output directory; existing folders are never overwritten.")
    args = parser.parse_args(argv)
    try:
        result = build_pack(args.brief, args.out)
    except (CreativePackError, OSError) as exc:
        print(f"creative-pack: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
