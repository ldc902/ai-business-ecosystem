#!/usr/bin/env python3
"""Build a local, deterministic short-form creative production pack.

This tool prepares briefs and production metadata only. It does not generate,
edit, render, upload, publish, or distribute media and it never calls a model.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import sys
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlsplit


MAX_BRIEF_BYTES = 96 * 1024
PROJECT_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{2,63}$")
SAFE_ASSET_ID_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
SUPPORTED_PLATFORMS = frozenset({"tiktok", "instagram_reels", "youtube_shorts"})
SUPPORTED_ASSET_TYPES = frozenset({"image", "video", "audio", "logo", "font", "template"})
BRIEF_KEYS = frozenset({
    "project_id", "brand", "product_name", "product_description",
    "duration_seconds", "audience", "creative_angle", "tone", "cta",
    "approved_copy", "hook_options", "platforms", "scenes", "assets",
    "generation_tool", "music_policy",
})
SCENE_KEYS = frozenset({
    "start_seconds", "end_seconds", "visual", "on_screen_copy",
    "voiceover", "generation_prompt",
})
ASSET_KEYS = frozenset({
    "asset_id", "asset_type", "source", "rights_holder", "license",
    "commercial_use_confirmed", "permission_evidence", "allowed_platforms",
})
TOOL_KEYS = frozenset({
    "name", "plan", "terms_url", "commercial_use_confirmed", "verified_on",
})


class CreativePackError(ValueError):
    """The creative brief is incomplete, unsafe, or inconsistent."""


def _text(value: Any, field: str, *, minimum: int = 1, maximum: int = 1200) -> str:
    if not isinstance(value, str):
        raise CreativePackError(f"{field} must be text.")
    value = value.strip()
    if not minimum <= len(value) <= maximum:
        raise CreativePackError(f"{field} must contain {minimum}-{maximum} characters.")
    if any(ord(char) < 32 and char not in "\n\t" for char in value):
        raise CreativePackError(f"{field} contains unsupported control characters.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise CreativePackError(f"{field} contains text that cannot be encoded as UTF-8.") from None
    return value


def _only_keys(value: dict[str, Any], allowed: Iterable[str], field: str) -> None:
    unexpected = sorted(set(value) - set(allowed))
    if unexpected:
        raise CreativePackError(f"{field} contains unsupported fields: {', '.join(unexpected)}")


def _decimal(value: Any, field: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise CreativePackError(f"{field} must be a number.")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise CreativePackError(f"{field} must be a finite number.") from None
    if not number.is_finite():
        raise CreativePackError(f"{field} must be a finite number.")
    return number


def _list_of_text(
    value: Any,
    field: str,
    *,
    minimum_items: int = 0,
    maximum_items: int = 30,
    maximum_text: int = 500,
) -> list[str]:
    if not isinstance(value, list):
        raise CreativePackError(f"{field} must be a list.")
    if not minimum_items <= len(value) <= maximum_items:
        raise CreativePackError(
            f"{field} must contain {minimum_items}-{maximum_items} entries."
        )
    result = [_text(item, field, maximum=maximum_text) for item in value]
    if len(result) != len(set(result)):
        raise CreativePackError(f"{field} cannot contain duplicate entries.")
    return result


def _validate_https_url(value: str, field: str) -> str:
    url = _text(value, field, maximum=500)
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise CreativePackError(f"{field} must be an HTTPS URL without embedded credentials.")
    return url


def _validate_asset(raw: Any, index: int) -> dict[str, Any]:
    field = f"assets[{index}]"
    if not isinstance(raw, dict):
        raise CreativePackError(f"{field} must be an object.")
    _only_keys(raw, ASSET_KEYS, field)

    asset_id = _text(raw.get("asset_id"), f"{field}.asset_id", maximum=64)
    if not SAFE_ASSET_ID_PATTERN.fullmatch(asset_id):
        raise CreativePackError(f"{field}.asset_id is not a safe identifier.")

    asset_type = _text(raw.get("asset_type"), f"{field}.asset_type", maximum=20)
    if asset_type not in SUPPORTED_ASSET_TYPES:
        raise CreativePackError(f"{field}.asset_type is not supported.")

    confirmed = raw.get("commercial_use_confirmed")
    if not isinstance(confirmed, bool):
        raise CreativePackError(f"{field}.commercial_use_confirmed must be a boolean.")

    platforms = _list_of_text(
        raw.get("allowed_platforms", []),
        f"{field}.allowed_platforms",
        minimum_items=1,
        maximum_items=3,
        maximum_text=40,
    )
    if any(platform not in SUPPORTED_PLATFORMS for platform in platforms):
        raise CreativePackError(f"{field}.allowed_platforms contains an unsupported platform.")

    permission_evidence = _text(
        raw.get("permission_evidence", "not_recorded"),
        f"{field}.permission_evidence",
        maximum=500,
    )
    if confirmed and permission_evidence.lower() in {"not_recorded", "none", "pending"}:
        raise CreativePackError(
            f"{field}.permission_evidence is required when commercial use is confirmed."
        )

    return {
        "asset_id": asset_id,
        "asset_type": asset_type,
        "source": _text(raw.get("source"), f"{field}.source", maximum=500),
        "rights_holder": _text(raw.get("rights_holder"), f"{field}.rights_holder", maximum=200),
        "license": _text(raw.get("license"), f"{field}.license", maximum=300),
        "commercial_use_confirmed": confirmed,
        "permission_evidence": permission_evidence,
        "allowed_platforms": platforms,
    }


def _validate_tool(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise CreativePackError("generation_tool must be an object.")
    _only_keys(raw, TOOL_KEYS, "generation_tool")
    confirmed = raw.get("commercial_use_confirmed")
    if not isinstance(confirmed, bool):
        raise CreativePackError("generation_tool.commercial_use_confirmed must be a boolean.")

    tool = {
        "name": _text(raw.get("name"), "generation_tool.name", maximum=120),
        "plan": _text(raw.get("plan"), "generation_tool.plan", maximum=120),
        "commercial_use_confirmed": confirmed,
        "verified_on": _text(
            raw.get("verified_on", "not_verified"),
            "generation_tool.verified_on",
            maximum=40,
        ),
        "terms_url": None,
    }
    terms_url = raw.get("terms_url")
    if terms_url:
        tool["terms_url"] = _validate_https_url(terms_url, "generation_tool.terms_url")
    if confirmed and (not terms_url or tool["verified_on"] == "not_verified"):
        raise CreativePackError(
            "A commercially approved generation tool requires terms_url and verified_on."
        )
    if confirmed:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", tool["verified_on"]):
            raise CreativePackError(
                "generation_tool.verified_on must use the exact ISO YYYY-MM-DD format."
            )
        try:
            date.fromisoformat(tool["verified_on"])
        except ValueError:
            raise CreativePackError(
                "generation_tool.verified_on must be an ISO YYYY-MM-DD date."
            ) from None
    return tool


def validate_brief(raw: Any) -> dict[str, Any]:
    """Validate and normalize an owner/buyer-approved creative brief."""
    if not isinstance(raw, dict):
        raise CreativePackError("The brief root must be a JSON object.")
    _only_keys(raw, BRIEF_KEYS, "brief")

    project_id = _text(raw.get("project_id"), "project_id", maximum=64)
    if not PROJECT_ID_PATTERN.fullmatch(project_id):
        raise CreativePackError("project_id must be a lowercase URL-safe slug of 3-64 characters.")

    duration = _decimal(raw.get("duration_seconds"), "duration_seconds")
    if duration < 10 or duration > 20:
        raise CreativePackError("duration_seconds must be between 10 and 20.")

    brand = _text(raw.get("brand"), "brand", maximum=120)
    product_name = _text(raw.get("product_name"), "product_name", maximum=160)
    product_description = _text(raw.get("product_description"), "product_description", maximum=1200)
    audience = _text(raw.get("audience"), "audience", maximum=500)
    creative_angle = _text(raw.get("creative_angle"), "creative_angle", maximum=500)
    tone = _text(raw.get("tone"), "tone", maximum=300)
    cta = _text(raw.get("cta"), "cta", maximum=240)

    approved_copy = _list_of_text(
        raw.get("approved_copy"),
        "approved_copy",
        minimum_items=1,
        maximum_items=40,
        maximum_text=240,
    )
    hooks = _list_of_text(
        raw.get("hook_options"),
        "hook_options",
        minimum_items=2,
        maximum_items=2,
        maximum_text=160,
    )
    if hooks[0] == hooks[1]:
        raise CreativePackError("hook_options must be two distinct options.")

    copy_set = set(approved_copy)
    unapproved = [copy for copy in [cta, *hooks] if copy not in copy_set]
    if unapproved:
        raise CreativePackError("CTA and both hooks must exactly match an entry in approved_copy.")

    platforms = _list_of_text(
        raw.get("platforms"),
        "platforms",
        minimum_items=1,
        maximum_items=3,
        maximum_text=40,
    )
    if len(set(platforms)) != len(platforms) or any(
        platform not in SUPPORTED_PLATFORMS for platform in platforms
    ):
        raise CreativePackError("platforms must be unique supported destinations.")

    raw_scenes = raw.get("scenes")
    if not isinstance(raw_scenes, list) or not 2 <= len(raw_scenes) <= 8:
        raise CreativePackError("scenes must contain between 2 and 8 scene objects.")

    scenes: list[dict[str, Any]] = []
    expected_start = Decimal("0")
    for index, scene in enumerate(raw_scenes):
        field = f"scenes[{index}]"
        if not isinstance(scene, dict):
            raise CreativePackError(f"{field} must be an object.")
        _only_keys(scene, SCENE_KEYS, field)

        start = _decimal(scene.get("start_seconds"), f"{field}.start_seconds")
        end = _decimal(scene.get("end_seconds"), f"{field}.end_seconds")
        if start != expected_start:
            raise CreativePackError(
                f"{field} must begin at {expected_start}; scenes cannot have gaps or overlap."
            )
        if end <= start or end > duration:
            raise CreativePackError(f"{field} has an invalid time range.")

        on_screen = _text(
            scene.get("on_screen_copy", ""),
            f"{field}.on_screen_copy",
            minimum=0,
            maximum=240,
        )
        voiceover = _text(
            scene.get("voiceover", ""),
            f"{field}.voiceover",
            minimum=0,
            maximum=500,
        )
        for copy_field, copy_value in (("on_screen_copy", on_screen), ("voiceover", voiceover)):
            if copy_value and copy_value not in copy_set:
                raise CreativePackError(
                    f"{field}.{copy_field} is not present in the approved_copy list."
                )

        scenes.append({
            "start_seconds": str(start),
            "end_seconds": str(end),
            "visual": _text(scene.get("visual"), f"{field}.visual", maximum=1000),
            "on_screen_copy": on_screen,
            "voiceover": voiceover,
            "generation_prompt": _text(
                scene.get("generation_prompt"), f"{field}.generation_prompt", maximum=3000
            ),
        })
        expected_start = end

    if expected_start != duration:
        raise CreativePackError("The last scene must end exactly at duration_seconds.")

    assets_raw = raw.get("assets", [])
    if not isinstance(assets_raw, list) or len(assets_raw) > 30:
        raise CreativePackError("assets must be a list with at most 30 entries.")
    assets = [_validate_asset(asset, index) for index, asset in enumerate(assets_raw)]
    asset_ids = [asset["asset_id"] for asset in assets]
    if len(asset_ids) != len(set(asset_ids)):
        raise CreativePackError("asset_id values must be unique.")

    generation_tool = _validate_tool(raw.get("generation_tool"))
    music_policy = _text(
        raw.get("music_policy", "silent_until_licensed"),
        "music_policy",
        maximum=40,
    )
    if music_policy not in {"silent_until_licensed", "buyer_supplied_licensed"}:
        raise CreativePackError(
            "music_policy must be silent_until_licensed or buyer_supplied_licensed."
        )
    if music_policy == "buyer_supplied_licensed" and not any(
        asset["asset_type"] == "audio" and asset["commercial_use_confirmed"] for asset in assets
    ):
        raise CreativePackError(
            "buyer_supplied_licensed requires a recorded commercially approved audio asset."
        )

    return {
        "project_id": project_id,
        "brand": brand,
        "product_name": product_name,
        "product_description": product_description,
        "duration_seconds": str(duration),
        "audience": audience,
        "creative_angle": creative_angle,
        "tone": tone,
        "cta": cta,
        "approved_copy": approved_copy,
        "hook_options": hooks,
        "platforms": platforms,
        "scenes": scenes,
        "assets": assets,
        "generation_tool": generation_tool,
        "music_policy": music_policy,
    }


def _srt_timestamp(seconds: str) -> str:
    milliseconds = int((Decimal(seconds) * Decimal(1000)).quantize(Decimal("1")))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},{millis:03d}"


def _build_srt(scenes: list[dict[str, Any]]) -> str:
    entries: list[str] = []
    counter = 1
    for scene in scenes:
        caption = scene["on_screen_copy"]
        if not caption:
            continue
        entries.append(
            f"{counter}\n"
            f"{_srt_timestamp(scene['start_seconds'])} --> "
            f"{_srt_timestamp(scene['end_seconds'])}\n"
            f"{caption.replace(chr(10), ' ').strip()}\n"
        )
        counter += 1
    return "\n".join(entries) + ("\n" if entries else "")


def build_outputs(brief: dict[str, Any]) -> dict[str, bytes]:
    """Create a deterministic set of UTF-8 production metadata files."""
    rights_clear = (
        brief["generation_tool"]["commercial_use_confirmed"]
        and all(asset["commercial_use_confirmed"] for asset in brief["assets"])
        and all(
            not asset["allowed_platforms"]
            or set(brief["platforms"]).issubset(set(asset["allowed_platforms"]))
            for asset in brief["assets"]
        )
    )
    rights_status = "cleared_for_human_review" if rights_clear else "blocked_pending_rights_review"

    scene_rows = []
    for scene in brief["scenes"]:
        scene_rows.append({
            "start_seconds": scene["start_seconds"],
            "end_seconds": scene["end_seconds"],
            "visual": scene["visual"],
            "on_screen_copy": scene["on_screen_copy"],
            "voiceover": scene["voiceover"],
            "generation_prompt": scene["generation_prompt"],
        })

    from io import StringIO

    csv_buffer = StringIO(newline="")
    writer = csv.DictWriter(
        csv_buffer,
        fieldnames=[
            "start_seconds", "end_seconds", "visual", "on_screen_copy",
            "voiceover", "generation_prompt",
        ],
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(scene_rows)

    storyboard = [
        f"# Production brief — {brief['brand']} / {brief['product_name']}",
        "",
        f"**Project:** {brief['project_id']}",
        f"**Target duration:** {brief['duration_seconds']} seconds",
        f"**Platforms:** {', '.join(brief['platforms'])}",
        f"**Rights status:** {rights_status}",
        "",
        "## Product and audience",
        "",
        brief["product_description"],
        "",
        f"**Audience:** {brief['audience']}",
        f"**Creative angle:** {brief['creative_angle']}",
        f"**Tone:** {brief['tone']}",
        f"**Approved CTA:** {brief['cta']}",
        "",
        "## Hook options",
        "",
        f"1. {brief['hook_options'][0]}",
        f"2. {brief['hook_options'][1]}",
        "",
        "## Scenes",
        "",
    ]
    for index, scene in enumerate(brief["scenes"], start=1):
        storyboard.extend([
            f"### Scene {index} — {scene['start_seconds']}–{scene['end_seconds']} s",
            "",
            f"**Visual:** {scene['visual']}",
            "",
            f"**On-screen copy:** {scene['on_screen_copy'] or '(none)'}",
            "",
            f"**Voiceover draft:** {scene['voiceover'] or '(none)'}",
            "",
        ])
    storyboard.extend([
        "## Production boundaries",
        "",
        "- This package contains prompts and production metadata only; no media is rendered.",
        "- Do not add unapproved product facts, claims, endorsements or testimonials.",
        "- Keep music silent until its commercial license is recorded.",
        "- A human must approve the script, generated scenes, product fidelity and final export.",
        "- No posting, media buying, performance guarantee or customer-account access is included.",
        "",
    ])

    prompts = [
        f"# Generation prompt drafts — {brief['brand']}",
        "",
        "**Status:** text prompts only. No model call or generation has occurred.",
        "",
    ]
    for index, scene in enumerate(brief["scenes"], start=1):
        prompts.extend([
            f"## Scene {index} ({scene['start_seconds']}–{scene['end_seconds']} s)",
            "",
            scene["generation_prompt"],
            "",
        ])

    rights_manifest = {
        "project_id": brief["project_id"],
        "status": rights_status,
        "production_authorized": False,
        "reason": (
            "Commercial-use rights are not confirmed for the generator and/or all supplied assets."
            if not rights_clear
            else "Rights metadata is recorded; human approval and output inspection remain required."
        ),
        "generation_tool": brief["generation_tool"],
        "assets": brief["assets"],
        "music_policy": brief["music_policy"],
        "required_human_checks": [
            "Confirm provider terms for the exact account, plan, region and advertising use.",
            "Confirm rights and permission evidence for every source asset.",
            "Confirm all approved copy matches the buyer-approved factual brief.",
            "Inspect every rendered frame and audio track before delivery.",
            "Obtain buyer approval for the final export.",
        ],
    }

    quality_lines = [
        f"# Human quality gate — {brief['project_id']}",
        "",
        "**STATUS: NOT APPROVED — HUMAN REVIEW REQUIRED**",
        "",
        "- [ ] Rights manifest is complete and no item remains blocked.",
        "- [ ] Provider terms and commercial rights are verified for the exact account/tier.",
        "- [ ] Buyer has approved product facts, script, CTA and storyboard.",
        "- [ ] Every generated frame is free of visual defects and incorrect product details.",
        "- [ ] Product appearance, packaging, color and continuity match approved references.",
        "- [ ] Captions, spelling, timing and safe margins are reviewed on a mobile-sized preview.",
        "- [ ] Audio is silent or uses a commercially licensed approved track.",
        "- [ ] Output is 9:16 and the agreed duration, codec and resolution are verified.",
        "- [ ] No misleading claims, fabricated social proof or unauthorized likeness appears.",
        "- [ ] Final MP4, SRT, cover image and handoff note are opened and checked.",
        "- [ ] Buyer approves the final version before publication or use.",
        "",
        "**This checklist is a template. No item is marked complete by this generator.**",
        "",
    ]

    outputs_text = {
        "creative_brief.md": "\n".join(storyboard),
        "shot_list.csv": csv_buffer.getvalue(),
        "captions.srt": _build_srt(brief["scenes"]),
        "generation_prompts.md": "\n".join(prompts),
        "rights_manifest.json": json.dumps(rights_manifest, ensure_ascii=False, indent=2) + "\n",
        "quality_gate.md": "\n".join(quality_lines),
        "normalized_brief.json": json.dumps(brief, ensure_ascii=False, indent=2) + "\n",
    }
    outputs = {name: text.encode("utf-8") for name, text in outputs_text.items()}
    manifest = {
        "project_id": brief["project_id"],
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "generator_version": "0.1.0",
        "purpose": "creative production metadata; not a rendered video",
        "rendered_media": [],
        "files": {
            name: {
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
            for name, data in sorted(outputs.items())
        },
    }
    outputs["package_manifest.json"] = (
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    ).encode("utf-8")
    return outputs


def _reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CreativePackError(f"Brief contains a duplicate JSON field: {key}.")
        result[key] = value
    return result


def load_brief(path: Path) -> dict[str, Any]:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise CreativePackError(f"Cannot read brief file: {exc}") from None
    if size > MAX_BRIEF_BYTES:
        raise CreativePackError(f"Brief exceeds the {MAX_BRIEF_BYTES}-byte limit.")
    try:
        raw = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_reject_duplicate_json_keys,
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CreativePackError(f"Brief is not readable UTF-8 JSON: {exc}") from None
    return validate_brief(raw)


def write_pack(output_dir: Path, outputs: dict[str, bytes]) -> Path:
    """Write a complete pack without overwriting an existing destination."""
    destination = output_dir.expanduser()
    if destination.exists():
        raise CreativePackError("Output directory already exists; refusing to overwrite it.")
    parent = destination.parent.resolve()
    destination = parent / destination.name
    if destination.name in {"", ".", ".."}:
        raise CreativePackError("Output directory name is invalid.")

    try:
        # Reserve the destination first so concurrent calls cannot overwrite one another.
        destination.mkdir(exist_ok=False)
    except FileExistsError:
        raise CreativePackError(
            "Output directory already exists; refusing to overwrite it."
        ) from None

    try:
        for name, content in outputs.items():
            if Path(name).name != name:
                raise CreativePackError("Generated output filename is not safe.")
            (destination / name).write_bytes(content)
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        raise
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a short-form video brief and create a local production pack."
    )
    parser.add_argument(
        "--brief",
        required=True,
        type=Path,
        help="Path to the UTF-8 JSON creative brief.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="New output directory; existing directories are never overwritten.",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate the brief and print a compact status report without writing files.",
    )
    args = parser.parse_args(argv)

    if not args.validate_only and args.output is None:
        parser.error("--output is required unless --validate-only is used.")

    try:
        brief = load_brief(args.brief)
        outputs = build_outputs(brief)
        rights_manifest = json.loads(outputs["rights_manifest.json"].decode("utf-8"))
        if args.validate_only:
            print(json.dumps({
                "valid": True,
                "project_id": brief["project_id"],
                "scene_count": len(brief["scenes"]),
                "duration_seconds": brief["duration_seconds"],
                "platforms": brief["platforms"],
                "rights_status": rights_manifest["status"],
                "production_authorized": False,
                "output_files_preview": sorted(outputs),
                "note": "Validation only. No generation, render, upload or publish occurred.",
            }, ensure_ascii=False, indent=2))
            return 0

        written = write_pack(args.output, outputs)
        print(json.dumps({
            "created": True,
            "output_dir": str(written),
            "file_count": len(outputs),
            "project_id": brief["project_id"],
            "rights_status": rights_manifest["status"],
            "production_authorized": False,
            "note": "Production metadata only. No MP4 was rendered and no model was called.",
        }, ensure_ascii=False, indent=2))
        return 0
    except CreativePackError as exc:
        print(f"creative-pack: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"creative-pack: file operation failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
