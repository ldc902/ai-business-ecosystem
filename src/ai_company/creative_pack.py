from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

FORMAT = "ai-short-video-creative-pack/v1"
MAX_BRIEF_BYTES = 64 * 1024
MAX_ASSETS = 30
OUTPUT_FILES = (
    "hooks.md",
    "script.md",
    "storyboard.csv",
    "captions.srt",
    "scene_prompts.md",
    "rights_register.csv",
    "quality_checklist.md",
    "pack_manifest.json",
)
_ALLOWED_BRIEF_KEYS = {
    "product_name",
    "audience",
    "campaign_goal",
    "product_facts",
    "call_to_action",
    "duration_seconds",
    "brand_voice",
    "avoid_claims",
    "hook_options",
    "assets",
}
_ALLOWED_ASSET_KEYS = {
    "asset_id",
    "description",
    "source",
    "rights_status",
    "commercial_use_confirmed",
    "consent_required",
    "consent_confirmed",
}
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_MARKDOWN_SPECIAL = re.compile(r"([\\`*_{}\[\]()#+.!|>])")


class CreativePackError(ValueError):
    """A creative brief or output request violates the local pack contract."""


def _text(value: Any, field: str, limit: int, *, optional: bool = False) -> str:
    if optional and value is None:
        return ""
    if not isinstance(value, str):
        raise CreativePackError(f"{field} must be a string.")
    normalized = value.strip()
    if not normalized and not optional:
        raise CreativePackError(f"{field} must not be empty.")
    if len(normalized) > limit:
        raise CreativePackError(f"{field} exceeds the {limit}-character limit.")
    if "\n" in normalized or "\r" in normalized or _CONTROL_CHARS.search(normalized):
        raise CreativePackError(f"{field} must be a single line without control characters.")
    return normalized


def _text_list(
    value: Any, field: str, *, minimum: int, maximum: int, item_limit: int
) -> list[str]:
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise CreativePackError(f"{field} must contain {minimum}-{maximum} strings.")
    result = [_text(item, f"{field}[{index}]", item_limit) for index, item in enumerate(value)]
    if len(set(item.casefold() for item in result)) != len(result):
        raise CreativePackError(f"{field} must not contain duplicate entries.")
    return result


def validate_brief(value: Any) -> dict[str, Any]:
    """Validate a buyer-approved brief; this utility never calls an AI provider."""
    if not isinstance(value, dict):
        raise CreativePackError("Brief must be a JSON object.")
    unknown = sorted(set(value) - _ALLOWED_BRIEF_KEYS)
    missing = sorted(
        {"product_name", "audience", "campaign_goal", "product_facts",
         "call_to_action", "duration_seconds"} - set(value)
    )
    if unknown:
        raise CreativePackError(f"Unsupported brief fields: {', '.join(unknown)}.")
    if missing:
        raise CreativePackError(f"Missing required brief fields: {', '.join(missing)}.")

    duration = value["duration_seconds"]
    if isinstance(duration, bool) or not isinstance(duration, int) or not 10 <= duration <= 20:
        raise CreativePackError("duration_seconds must be an integer from 10 to 20.")

    product_facts = _text_list(
        value["product_facts"], "product_facts", minimum=1, maximum=2, item_limit=220
    )
    avoid_claims_value = value.get("avoid_claims", [])
    if not isinstance(avoid_claims_value, list) or len(avoid_claims_value) > 12:
        raise CreativePackError("avoid_claims must be a list with at most 12 entries.")
    avoid_claims = [
        _text(item, f"avoid_claims[{index}]", 220)
        for index, item in enumerate(avoid_claims_value)
    ]
    hook_options_value = value.get("hook_options")
    hook_options = None
    if hook_options_value is not None:
        hook_options = _text_list(
            hook_options_value, "hook_options", minimum=2, maximum=2, item_limit=120
        )

    assets_value = value.get("assets", [])
    if not isinstance(assets_value, list) or len(assets_value) > MAX_ASSETS:
        raise CreativePackError(f"assets must be a list with at most {MAX_ASSETS} entries.")
    assets: list[dict[str, Any]] = []
    seen_asset_ids: set[str] = set()
    allowed_rights_status = {"confirmed", "pending", "not_required", "rejected"}
    for index, asset in enumerate(assets_value):
        prefix = f"assets[{index}]"
        if not isinstance(asset, dict):
            raise CreativePackError(f"{prefix} must be a JSON object.")
        extra = sorted(set(asset) - _ALLOWED_ASSET_KEYS)
        absent = sorted({"asset_id", "description", "source", "rights_status"} - set(asset))
        if extra or absent:
            raise CreativePackError(f"{prefix} has unsupported or missing fields.")
        asset_id = _text(asset["asset_id"], f"{prefix}.asset_id", 32)
        if not re.fullmatch(r"[A-Za-z0-9_-]+", asset_id):
            raise CreativePackError(f"{prefix}.asset_id may contain only letters, numbers, _ and -.")
        if asset_id.casefold() in seen_asset_ids:
            raise CreativePackError("Asset IDs must be unique.")
        seen_asset_ids.add(asset_id.casefold())
        rights_status = asset["rights_status"]
        if not isinstance(rights_status, str) or rights_status not in allowed_rights_status:
            raise CreativePackError(f"{prefix}.rights_status is invalid.")
        flags = {}
        for flag in ("commercial_use_confirmed", "consent_required", "consent_confirmed"):
            item = asset.get(flag, False)
            if not isinstance(item, bool):
                raise CreativePackError(f"{prefix}.{flag} must be a boolean.")
            flags[flag] = item
        if flags["consent_confirmed"] and not flags["consent_required"]:
            raise CreativePackError(f"{prefix}.consent_confirmed requires consent_required=true.")
        source = _text(asset["source"], f"{prefix}.source", 100)
        if rights_status == "confirmed" and not flags["commercial_use_confirmed"]:
            raise CreativePackError(
                f"{prefix} cannot be marked confirmed without commercial_use_confirmed=true."
            )
        if rights_status == "rejected" and flags["commercial_use_confirmed"]:
            raise CreativePackError(f"{prefix} cannot be rejected and commercially approved.")
        assets.append({
            "asset_id": asset_id,
            "description": _text(asset["description"], f"{prefix}.description", 180),
            "source": source,
            "rights_status": rights_status,
            **flags,
        })

    return {
        "product_name": _text(value["product_name"], "product_name", 120),
        "audience": _text(value["audience"], "audience", 220),
        "campaign_goal": _text(value["campaign_goal"], "campaign_goal", 220),
        "product_facts": product_facts,
        "call_to_action": _text(value["call_to_action"], "call_to_action", 120),
        "duration_seconds": duration,
        "brand_voice": _text(value.get("brand_voice", ""), "brand_voice", 160, optional=True),
        "avoid_claims": avoid_claims,
        "hook_options": hook_options,
        "assets": assets,
    }


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CreativePackError(f"Brief contains duplicate JSON key: {key}.")
        result[key] = value
    return result


def load_brief(path: str | Path) -> dict[str, Any]:
    source = Path(path).expanduser()
    try:
        if not source.is_file():
            raise CreativePackError("Brief must be an existing regular file.")
        if source.stat().st_size > MAX_BRIEF_BYTES:
            raise CreativePackError("Brief exceeds the 64 KiB size limit.")
        raw = source.read_text(encoding="utf-8")
    except UnicodeError as exc:
        raise CreativePackError("Brief must be UTF-8 JSON.") from exc
    except OSError as exc:
        raise CreativePackError("Could not read the brief file.") from exc
    try:
        parsed = json.loads(raw, object_pairs_hook=_unique_json_object)
    except CreativePackError:
        # Preserve the explicit duplicate-key rejection from the object hook.
        raise
    except json.JSONDecodeError as exc:
        raise CreativePackError("Brief is not valid JSON.") from exc
    except (ValueError, RecursionError) as exc:
        # Python may reject oversized integer tokens or excessively nested JSON
        # before returning a JSONDecodeError. Keep the CLI fail-closed and usable.
        raise CreativePackError("Brief exceeds JSON parser limits.") from exc
    return validate_brief(parsed)


def _md(value: str) -> str:
    html_safe = html.escape(value, quote=False)
    return _MARKDOWN_SPECIAL.sub(r"\\\1", html_safe)


def _csv_cell(value: Any) -> str:
    text_value = str(value)
    if text_value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + text_value
    return text_value


def _csv_text(headers: list[str], rows: list[list[Any]]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow([_csv_cell(item) for item in row])
    return buffer.getvalue()


def _srt_time(seconds: int) -> str:
    return f"00:00:{seconds:02d},000"


def _srt_text(value: str) -> str:
    """Keep buyer-supplied caption text literal rather than treating it as SRT markup."""
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _split_middle(total: int) -> tuple[int, int]:
    first = total // 2
    return first, total - first


def build_pack(brief: dict[str, Any]) -> dict[str, str]:
    """Build deterministic handoff files from approved facts and creative choices."""
    brief = validate_brief(brief)
    duration = brief["duration_seconds"]
    product = brief["product_name"]
    facts = brief["product_facts"]
    hooks = brief["hook_options"] or [
        f"Meet {product}.",
        f"A closer look at {product}.",
    ]
    middle_a, middle_b = _split_middle(duration - 5)
    scene_two_end = 2 + middle_a
    scene_three_end = 2 + middle_a + middle_b
    scenes = [
        {
            "scene": "Opening hook",
            "start": 0,
            "end": 2,
            "visual": "Open on the buyer-approved product reference; use a clean close-up and restrained camera movement.",
            "text": hooks[0],
            "narration": hooks[0],
        },
        {
            "scene": "Product fact 1",
            "start": 2,
            "end": scene_two_end,
            "visual": "Show the same product and only the approved visible features. Keep packaging, shape and colors consistent.",
            "text": facts[0],
            "narration": facts[0],
        },
        {
            "scene": "Product context",
            "start": scene_two_end,
            "end": scene_three_end,
            "visual": "Show a simple context shot suitable for the stated audience. Do not invent product performance or endorsements.",
            "text": facts[1] if len(facts) > 1 else f"For {brief['audience']}.",
            "narration": facts[1] if len(facts) > 1 else f"For {brief['audience']}.",
        },
        {
            "scene": "Call to action",
            "start": scene_three_end,
            "end": duration,
            "visual": "Finish on a clear product hero frame with enough negative space for the approved CTA.",
            "text": brief["call_to_action"],
            "narration": brief["call_to_action"],
        },
    ]
    avoid = brief["avoid_claims"] or ["Any product performance, comparison or outcome not explicitly approved."]
    voice = brief["brand_voice"] or "Clear, concise and faithful to the approved brief."
    hooks_md = (
        "# Opening hook options\n\n"
        "Use one hook per creative variant; do not combine both into a single opening.\n\n"
        f"1. {_md(hooks[0])}\n"
        f"2. {_md(hooks[1])}\n\n"
        "The hook options are creative copy, not independently verified product claims. "
        "Obtain buyer approval before export.\n"
    )
    script_lines = [
        "# Approved-facts script draft",
        "",
        f"**Product:** {_md(product)}",
        f"**Audience:** {_md(brief['audience'])}",
        f"**Campaign goal:** {_md(brief['campaign_goal'])}",
        f"**Target duration:** {duration} seconds",
        "",
        "## Draft narration / on-screen copy",
        "",
        f"**Opening:** {_md(hooks[0])}",
    ]
    script_lines.extend(f"- {_md(fact)}" for fact in facts)
    script_lines.extend([
        f"**CTA:** {_md(brief['call_to_action'])}",
        "",
        "## Claims to avoid",
        "",
        *[f"- {_md(claim)}" for claim in avoid],
        "",
        "Human buyer approval is required before generation and delivery. This script repeats supplied facts; it does not verify them.",
        "",
    ])
    storyboard_rows = [
        [scene["scene"], scene["start"], scene["end"], scene["visual"], scene["text"], scene["narration"]]
        for scene in scenes
    ]
    srt_rows = [
        (1, 0, 2, hooks[0]),
        (2, 2, scene_two_end, facts[0]),
        (
            3,
            scene_two_end,
            scene_three_end,
            facts[1] if len(facts) > 1 else f"For {brief['audience']}.",
        ),
        (4, scene_three_end, duration, brief["call_to_action"]),
    ]
    srt = "\n\n".join(
        f"{index}\n{_srt_time(start)} --> {_srt_time(end)}\n{_srt_text(text_value)}"
        for index, start, end, text_value in srt_rows if end > start and text_value
    ) + "\n"
    prompt_lines = [
        "# Scene prompt pack",
        "",
        "These are prompt templates for a licensed generation tool, not generated media. "
        "Insert only buyer-approved, rights-cleared reference assets.",
        "",
    ]
    for index, scene in enumerate(scenes, start=1):
        prompt_lines.extend([
            f"## Scene {index}: {scene['scene']} ({scene['start']}–{scene['end']} s)",
            "",
            f"Visual direction: {_md(scene['visual'])}",
            f"Approved on-screen copy: {_md(scene['text'])}",
            f"Brand voice: {_md(voice)}",
            (
                "Prompt: Create an original vertical 9:16 commercial shot of the exact "
                f"buyer-approved {_md(product)} reference. {_md(scene['visual'])} "
                "Preserve the same visible product design and details. Natural realistic lighting, "
                "consistent materials, no added logos, no fabricated text, no people unless separately "
                "authorized, no unsupported product feature. Leave copy space; add text in the editor."
            ),
            "",
        ])
    rights_rows = [
        [
            asset["asset_id"], asset["description"], asset["source"], asset["rights_status"],
            asset["commercial_use_confirmed"], asset["consent_required"], asset["consent_confirmed"],
            "REVIEW REQUIRED" if (
                asset["rights_status"] != "confirmed"
                or not asset["commercial_use_confirmed"]
                or (asset["consent_required"] and not asset["consent_confirmed"])
            ) else "DOCUMENT EVIDENCE",
        ]
        for asset in brief["assets"]
    ]
    checklist = [
        "# Human quality and rights checklist",
        "",
        "- [ ] Buyer approved the script, product facts, offer and CTA in writing.",
        "- [ ] Each supplied asset has an owner/source, current commercial-use license and evidence recorded.",
        "- [ ] Required person/voice/likeness consents are recorded; no unapproved identity or testimonial is used.",
        "- [ ] No fabricated feature, result, discount, comparison, testimonial, scarcity or performance promise.",
        "- [ ] Product appearance, packaging, labels and proportions remain consistent with approved references.",
        "- [ ] Captions, spelling, timing, mobile legibility, CTA and language are checked.",
        "- [ ] Audio/music has documented rights for each intended platform and territory.",
        "- [ ] Export is 9:16, 1080 × 1920, MP4 and within the agreed duration.",
        "- [ ] All AI generation/editor tool terms and account-tier commercial rights are rechecked.",
        "- [ ] Human reviewer recorded name/role, review date and approval before delivery.",
        "- [ ] One included revision and excluded work are recorded in the contract.",
        "",
        "**STOP:** Any unchecked rights, factual-approval or consent item blocks commercial delivery.",
        "",
        "This utility does not render or validate a video file and is not legal or advertising-compliance advice.",
        "",
    ]
    canonical_brief = json.dumps(brief, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    manifest = {
        "format": FORMAT,
        "brief_sha256": hashlib.sha256(canonical_brief.encode("utf-8")).hexdigest(),
        "duration_seconds": duration,
        "asset_count": len(brief["assets"]),
        "assets_requiring_rights_review": sum(
            1 for asset in brief["assets"]
            if asset["rights_status"] != "confirmed"
            or not asset["commercial_use_confirmed"]
            or (asset["consent_required"] and not asset["consent_confirmed"])
        ),
        "commercial_delivery_blocked": any(
            asset["rights_status"] != "confirmed"
            or not asset["commercial_use_confirmed"]
            or (asset["consent_required"] and not asset["consent_confirmed"])
            for asset in brief["assets"]
        ),
        "human_review_required": True,
        "provider_calls": 0,
        "media_rendered": False,
        "artifacts": list(OUTPUT_FILES[:-1]),
    }
    return {
        "hooks.md": hooks_md,
        "script.md": "\n".join(script_lines),
        "storyboard.csv": _csv_text(
            ["scene", "start_seconds", "end_seconds", "visual_direction", "on_screen_text", "narration"],
            storyboard_rows,
        ),
        "captions.srt": srt,
        "scene_prompts.md": "\n".join(prompt_lines),
        "rights_register.csv": _csv_text(
            ["asset_id", "description", "source", "rights_status", "commercial_use_confirmed",
             "consent_required", "consent_confirmed", "next_action"],
            rights_rows,
        ),
        "quality_checklist.md": "\n".join(checklist),
        "pack_manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
    }


def write_pack(brief: dict[str, Any], output_dir: str | Path) -> Path:
    """Write a new output directory; refuse existing paths and never overwrite."""
    files = build_pack(brief)
    target = Path(output_dir).expanduser()
    try:
        parent = target.parent.resolve()
        destination = parent / target.name
        if not target.name or target.name in {".", ".."}:
            raise CreativePackError("Output directory name is invalid.")
        parent.mkdir(parents=True, exist_ok=True)
        destination.mkdir(exist_ok=False)
    except FileExistsError as exc:
        raise CreativePackError("Output directory already exists; choose a new path.") from exc
    except OSError as exc:
        raise CreativePackError("Could not create the output directory.") from exc

    try:
        for filename, content in files.items():
            with (destination / filename).open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
    except OSError as exc:
        shutil.rmtree(destination, ignore_errors=True)
        raise CreativePackError("Could not write the complete production pack.") from exc
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create a local, deterministic short-video production pack from an approved JSON brief."
    )
    parser.add_argument("brief", type=Path, help="Path to the buyer-approved UTF-8 JSON brief")
    parser.add_argument("--output-dir", type=Path, required=True, help="New output directory (must not exist)")
    args = parser.parse_args(argv)
    try:
        brief = load_brief(args.brief)
        destination = write_pack(brief, args.output_dir)
    except CreativePackError as exc:
        print(f"Creative pack rejected: {exc}", file=sys.stderr)
        return 2
    print(f"Creative pack written to {destination}")
    print("No AI provider was called. No video was rendered. Human rights and content review is required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
