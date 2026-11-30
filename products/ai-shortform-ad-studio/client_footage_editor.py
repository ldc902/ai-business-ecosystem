#!/usr/bin/env python3
"""Create a watermarked review edit from buyer-authorized local video footage.

This tool is an offline editor, not a generative-video system. It accepts only
local files under an explicit asset root, requires per-asset rights evidence,
drops all source audio, and always watermarks output as a review copy.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

EDITOR_VERSION = "0.1.0"
SUPPORTED_PLATFORMS = frozenset({"tiktok", "instagram_reels", "youtube_shorts"})
VIDEO_SUFFIXES = frozenset({".mp4", ".mov", ".m4v", ".mkv", ".webm"})
FONT_SUFFIXES = frozenset({".ttf", ".otf"})
WATERMARK = "CLIENT REVIEW - NOT APPROVED FOR PUBLICATION"
PROJECT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,63}$")
ASSET_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
MAX_BRIEF_BYTES = 96 * 1024
MAX_ASSET_BYTES = 750 * 1024 * 1024
MAX_EVIDENCE_BYTES = 8 * 1024 * 1024
MAX_TOTAL_ASSET_BYTES = 2 * 1024 * 1024 * 1024
MAX_SOURCE_DURATION_SECONDS = 900
MAX_SOURCE_WIDTH = 7680
MAX_SOURCE_HEIGHT = 4320
MAX_SOURCE_PIXELS = 33_177_600
MAX_OUTPUT_WIDTH = 1080
MAX_OUTPUT_HEIGHT = 1920
BRIEF_KEYS = frozenset({
    "project_id", "contract_reference", "brand", "product_name",
    "duration_seconds", "platforms", "approved_copy",
    "buyer_brief_approval_evidence", "assets", "scenes", "music_policy",
    "font_asset_id",
})
ASSET_KEYS = frozenset({
    "asset_id", "asset_type", "path", "rights_holder", "license",
    "commercial_use_confirmed", "permission_evidence", "allowed_platforms",
})
SCENE_KEYS = frozenset({
    "start_seconds", "end_seconds", "asset_id", "source_in_seconds",
    "on_screen_copy",
})


class ClientEditError(ValueError):
    """The project is invalid, unsafe, or cannot be rendered."""


def _text(value: Any, field: str, maximum: int = 1000) -> str:
    if not isinstance(value, str):
        raise ClientEditError(f"{field} must be text.")
    value = value.strip()
    if not value or len(value) > maximum:
        raise ClientEditError(f"{field} must contain 1-{maximum} characters.")
    if any(ord(char) < 32 and char not in "\n\t" for char in value):
        raise ClientEditError(f"{field} contains unsupported control characters.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ClientEditError(f"{field} contains invalid Unicode.") from None
    return value


def _decimal(value: Any, field: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ClientEditError(f"{field} must be a finite number.")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ClientEditError(f"{field} must be a finite number.") from None
    if not number.is_finite():
        raise ClientEditError(f"{field} must be a finite number.")
    return number


def _only_keys(value: dict[str, Any], allowed: frozenset[str], field: str) -> None:
    unknown = sorted(set(value) - set(allowed))
    if unknown:
        raise ClientEditError(f"{field} contains unsupported fields: {', '.join(unknown)}")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ClientEditError(f"Brief contains a duplicate JSON field: {key}.")
        result[key] = value
    return result


def _local_file(root: Path, relative: Any, field: str, *, max_bytes: int) -> tuple[Path, dict[str, Any]]:
    """Resolve a regular file beneath root; reject absolute paths, traversal and symlinks."""
    rel = _text(relative, field, maximum=500)
    if "\\" in rel:
        raise ClientEditError(f"{field} must use portable relative paths with forward slashes.")
    rel_path = Path(rel)
    if rel_path.is_absolute() or any(part in {"", ".", ".."} for part in rel_path.parts):
        raise ClientEditError(f"{field} must be a safe relative path beneath the asset root.")
    candidate = root
    for part in rel_path.parts:
        candidate = candidate / part
        if candidate.is_symlink():
            raise ClientEditError(f"{field} cannot contain symlinks.")
    try:
        resolved_root = root.resolve(strict=True)
        resolved = candidate.resolve(strict=True)
        stat = resolved.stat()
    except OSError:
        raise ClientEditError(f"{field} does not identify a readable local file.") from None
    if not resolved.is_relative_to(resolved_root) or not resolved.is_file():
        raise ClientEditError(f"{field} must resolve to a regular file beneath the asset root.")
    if stat.st_size <= 0 or stat.st_size > max_bytes:
        raise ClientEditError(f"{field} file size must be between 1 and {max_bytes} bytes.")
    digest = _sha256_file(resolved)
    return resolved, {"relative_path": rel_path.as_posix(), "size_bytes": stat.st_size, "sha256": digest}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_project(raw: Any, assets_root: Path) -> dict[str, Any]:
    """Validate scope, buyer approval, assets, local paths, rights evidence and copy."""
    if not isinstance(raw, dict):
        raise ClientEditError("Project root must be a JSON object.")
    _only_keys(raw, BRIEF_KEYS, "project")
    root = assets_root.expanduser()
    if not root.exists() or not root.is_dir() or root.is_symlink():
        raise ClientEditError("Asset root must be an existing real directory, not a symlink.")
    root = root.resolve(strict=True)

    project_id = _text(raw.get("project_id"), "project_id", 64)
    if not PROJECT_ID_RE.fullmatch(project_id):
        raise ClientEditError("project_id must be a lowercase URL-safe slug.")
    normalized = {
        "project_id": project_id,
        "contract_reference": _text(raw.get("contract_reference"), "contract_reference", 160),
        "brand": _text(raw.get("brand"), "brand", 120),
        "product_name": _text(raw.get("product_name"), "product_name", 160),
    }
    duration = _decimal(raw.get("duration_seconds"), "duration_seconds")
    if duration < 10 or duration > 20:
        raise ClientEditError("duration_seconds must be between 10 and 20.")
    normalized["duration_seconds"] = str(duration)

    platforms = raw.get("platforms")
    if not isinstance(platforms, list) or not 1 <= len(platforms) <= 3:
        raise ClientEditError("platforms must contain 1-3 destinations.")
    platform_values = [_text(item, "platforms", 40) for item in platforms]
    if len(platform_values) != len(set(platform_values)) or any(
        item not in SUPPORTED_PLATFORMS for item in platform_values
    ):
        raise ClientEditError("platforms must be unique supported short-form destinations.")
    normalized["platforms"] = platform_values

    copy = raw.get("approved_copy")
    if not isinstance(copy, list) or not 1 <= len(copy) <= 40:
        raise ClientEditError("approved_copy must contain 1-40 approved text entries.")
    copy_values = [_text(item, "approved_copy", 240) for item in copy]
    if len(copy_values) != len(set(copy_values)):
        raise ClientEditError("approved_copy cannot contain duplicates.")
    normalized["approved_copy"] = copy_values

    _, approval_record = _local_file(
        root, raw.get("buyer_brief_approval_evidence"),
        "buyer_brief_approval_evidence", max_bytes=MAX_EVIDENCE_BYTES,
    )
    normalized["buyer_brief_approval_evidence"] = {
        **approval_record,
        "reviewer_must_verify_contents": True,
    }

    music_policy = raw.get("music_policy", "silent_only")
    if music_policy != "silent_only":
        raise ClientEditError(
            "Version 0.1 only creates silent review edits; audio/music cannot be included."
        )
    normalized["music_policy"] = "silent_only"

    assets_raw = raw.get("assets")
    if not isinstance(assets_raw, list) or not 1 <= len(assets_raw) <= 8:
        raise ClientEditError("assets must contain 1-8 local video/font asset records.")
    assets: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    total_bytes = approval_record["size_bytes"]
    for index, item in enumerate(assets_raw):
        field = f"assets[{index}]"
        if not isinstance(item, dict):
            raise ClientEditError(f"{field} must be an object.")
        _only_keys(item, ASSET_KEYS, field)
        asset_id = _text(item.get("asset_id"), f"{field}.asset_id", 64)
        if not ASSET_ID_RE.fullmatch(asset_id) or asset_id in by_id:
            raise ClientEditError(f"{field}.asset_id must be safe and unique.")
        asset_type = item.get("asset_type")
        if asset_type not in {"video", "font"}:
            raise ClientEditError(f"{field}.asset_type must be video or font.")
        relative = item.get("path")
        suffix = Path(_text(relative, f"{field}.path", 500)).suffix.lower()
        if asset_type == "video" and suffix not in VIDEO_SUFFIXES:
            raise ClientEditError(f"{field}.path must use a supported local video extension.")
        if asset_type == "font" and suffix not in FONT_SUFFIXES:
            raise ClientEditError(f"{field}.path must be a .ttf or .otf font file.")
        file_path, file_info = _local_file(
            root, relative, f"{field}.path", max_bytes=MAX_ASSET_BYTES
        )
        evidence_path, evidence_info = _local_file(
            root, item.get("permission_evidence"),
            f"{field}.permission_evidence", max_bytes=MAX_EVIDENCE_BYTES
        )
        confirmed = item.get("commercial_use_confirmed")
        if confirmed is not True:
            raise ClientEditError(
                f"{field}.commercial_use_confirmed must be true before any client footage is processed."
            )
        allowed_raw = item.get("allowed_platforms")
        if not isinstance(allowed_raw, list) or not allowed_raw:
            raise ClientEditError(f"{field}.allowed_platforms must be a non-empty list.")
        allowed = [_text(entry, f"{field}.allowed_platforms", 40) for entry in allowed_raw]
        if len(allowed) != len(set(allowed)) or any(
            entry not in SUPPORTED_PLATFORMS for entry in allowed
        ):
            raise ClientEditError(f"{field}.allowed_platforms contains an unsupported destination.")
        if not set(platform_values).issubset(set(allowed)):
            raise ClientEditError(
                f"{field} permission does not include every requested destination platform."
            )
        record = {
            "asset_id": asset_id,
            "asset_type": asset_type,
            "path": file_path,
            "file": file_info,
            "rights_holder": _text(item.get("rights_holder"), f"{field}.rights_holder", 200),
            "license": _text(item.get("license"), f"{field}.license", 300),
            "commercial_use_confirmed": True,
            "permission_evidence": {
                **evidence_info,
                "reviewer_must_verify_contents": True,
            },
            "allowed_platforms": allowed,
        }
        assets.append(record)
        by_id[asset_id] = record
        total_bytes += file_info["size_bytes"] + evidence_info["size_bytes"]
    if total_bytes > MAX_TOTAL_ASSET_BYTES:
        raise ClientEditError("Total local assets and evidence exceed the 2 GiB input limit.")
    video_assets = [asset for asset in assets if asset["asset_type"] == "video"]
    if not video_assets:
        raise ClientEditError("At least one video asset is required.")

    font_asset_id = raw.get("font_asset_id")
    if font_asset_id is not None:
        font_asset_id = _text(font_asset_id, "font_asset_id", 64)
        if font_asset_id not in by_id or by_id[font_asset_id]["asset_type"] != "font":
            raise ClientEditError("font_asset_id must reference a declared licensed font asset.")
    normalized["font_asset_id"] = font_asset_id

    scenes_raw = raw.get("scenes")
    if not isinstance(scenes_raw, list) or not 2 <= len(scenes_raw) <= 8:
        raise ClientEditError("scenes must contain 2-8 contiguous scene records.")
    scenes: list[dict[str, Any]] = []
    expected_start = Decimal("0")
    for index, scene in enumerate(scenes_raw):
        field = f"scenes[{index}]"
        if not isinstance(scene, dict):
            raise ClientEditError(f"{field} must be an object.")
        _only_keys(scene, SCENE_KEYS, field)
        start = _decimal(scene.get("start_seconds"), f"{field}.start_seconds")
        end = _decimal(scene.get("end_seconds"), f"{field}.end_seconds")
        source_in = _decimal(scene.get("source_in_seconds"), f"{field}.source_in_seconds")
        if start != expected_start:
            raise ClientEditError(f"{field} must begin at {expected_start}; no gaps or overlaps.")
        if end <= start or end > duration or source_in < 0:
            raise ClientEditError(f"{field} has invalid timeline or source in-point values.")
        asset_id = _text(scene.get("asset_id"), f"{field}.asset_id", 64)
        if asset_id not in by_id or by_id[asset_id]["asset_type"] != "video":
            raise ClientEditError(f"{field}.asset_id must reference a video asset.")
        on_screen_copy = _text(scene.get("on_screen_copy"), f"{field}.on_screen_copy", 240)
        if on_screen_copy not in copy_values:
            raise ClientEditError(f"{field}.on_screen_copy is not in approved_copy.")
        scenes.append({
            "start_seconds": str(start),
            "end_seconds": str(end),
            "duration_seconds": str(end - start),
            "asset_id": asset_id,
            "source_in_seconds": str(source_in),
            "on_screen_copy": on_screen_copy,
        })
        expected_start = end
    if expected_start != duration:
        raise ClientEditError("The final scene must end exactly at duration_seconds.")
    normalized["assets"] = assets
    normalized["scenes"] = scenes
    normalized["asset_root"] = root
    return normalized


def verify_project_sources_unchanged(project: dict[str, Any]) -> None:
    """Re-hash every source and rights-evidence file immediately before use."""
    root: Path = project["asset_root"]
    _, brief_evidence = _local_file(
        root,
        project["buyer_brief_approval_evidence"]["relative_path"],
        "buyer_brief_approval_evidence",
        max_bytes=MAX_EVIDENCE_BYTES,
    )
    expected_brief = project["buyer_brief_approval_evidence"]
    if any(
        brief_evidence.get(key) != expected_brief.get(key)
        for key in ("relative_path", "size_bytes", "sha256")
    ):
        raise ClientEditError("Buyer brief approval evidence changed after project validation.")
    for asset in project["assets"]:
        _, current_file = _local_file(
            root, asset["file"]["relative_path"], f"assets.{asset['asset_id']}.path",
            max_bytes=MAX_ASSET_BYTES,
        )
        if current_file != asset["file"]:
            raise ClientEditError(f"Asset {asset['asset_id']} changed after project validation.")
        _, current_evidence = _local_file(
            root,
            asset["permission_evidence"]["relative_path"],
            f"assets.{asset['asset_id']}.permission_evidence",
            max_bytes=MAX_EVIDENCE_BYTES,
        )
        expected_evidence = asset["permission_evidence"]
        if any(
            current_evidence.get(key) != expected_evidence.get(key)
            for key in ("relative_path", "size_bytes", "sha256")
        ):
            raise ClientEditError(
                f"Permission evidence for asset {asset['asset_id']} changed after validation."
            )


def project_fingerprint(project: dict[str, Any]) -> str:
    """Hash the exact approved project scope, local inputs, rights metadata and timeline."""
    payload = {
        "project_id": project["project_id"],
        "contract_reference": project["contract_reference"],
        "brand": project["brand"],
        "product_name": project["product_name"],
        "duration_seconds": project["duration_seconds"],
        "platforms": project["platforms"],
        "approved_copy": project["approved_copy"],
        "buyer_brief_approval_evidence": project["buyer_brief_approval_evidence"],
        "assets": [
            {
                "asset_id": asset["asset_id"],
                "asset_type": asset["asset_type"],
                "file": asset["file"],
                "rights_holder": asset["rights_holder"],
                "license": asset["license"],
                "commercial_use_confirmed": asset["commercial_use_confirmed"],
                "permission_evidence": asset["permission_evidence"],
                "allowed_platforms": asset["allowed_platforms"],
            }
            for asset in project["assets"]
        ],
        "scenes": project["scenes"],
        "music_policy": project["music_policy"],
        "font_asset_id": project["font_asset_id"],
    }
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def load_project(brief_path: Path, assets_root: Path) -> dict[str, Any]:
    try:
        if brief_path.is_symlink() or not brief_path.is_file():
            raise ClientEditError("Project brief must be a regular local file, not a symlink.")
        if brief_path.stat().st_size > MAX_BRIEF_BYTES:
            raise ClientEditError("Brief exceeds the 96 KiB input limit.")
        raw = json.loads(
            brief_path.read_text(encoding="utf-8"),
            object_pairs_hook=_reject_duplicate_keys,
        )
    except ClientEditError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise ClientEditError("Project brief must be readable UTF-8 JSON.") from None
    return validate_project(raw, assets_root)


def _run(command: list[str], timeout: int = 300) -> subprocess.CompletedProcess[str]:
    try:
        child_env = os.environ.copy()
        child_env.pop("SHORTFORM_DELIVERY_HMAC_KEY", None)
        return subprocess.run(
            command, check=True, capture_output=True, text=True,
            timeout=timeout, stdin=subprocess.DEVNULL, env=child_env,
        )
    except FileNotFoundError as exc:
        raise ClientEditError(f"Required media executable not found: {exc.filename}") from None
    except subprocess.TimeoutExpired:
        raise ClientEditError("Media process exceeded its time limit.") from None
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "unknown FFmpeg error").strip()
        raise ClientEditError(f"Media process failed: {detail[-1800:]}") from None


def _probe(ffprobe: str, path: Path) -> dict[str, Any]:
    result = _run([
        ffprobe, "-v", "error",
        "-show_entries", "stream=codec_type,codec_name,width,height:format=duration",
        "-of", "json", str(path),
    ], timeout=45)
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise ClientEditError("FFprobe returned invalid source metadata.") from None
    video_streams = [s for s in data.get("streams", []) if s.get("codec_type") == "video"]
    if len(video_streams) != 1:
        raise ClientEditError("Each source asset must contain exactly one video stream.")
    try:
        duration = float(data["format"]["duration"])
        width = int(video_streams[0]["width"])
        height = int(video_streams[0]["height"])
    except (KeyError, TypeError, ValueError):
        raise ClientEditError("Source video metadata is incomplete.") from None
    if not 0 < duration <= MAX_SOURCE_DURATION_SECONDS or width <= 0 or height <= 0:
        raise ClientEditError("Source video duration or dimensions are outside supported limits.")
    if (
        width > MAX_SOURCE_WIDTH
        or height > MAX_SOURCE_HEIGHT
        or width * height > MAX_SOURCE_PIXELS
    ):
        raise ClientEditError(
            "Source video dimensions exceed the 7680x4320 / 33.2-megapixel input limit."
        )
    return {
        "duration_seconds": duration,
        "width": width,
        "height": height,
        "codec": video_streams[0].get("codec_name"),
    }


def _font_for(font_path: Path | None, size: int):
    try:
        if font_path is not None:
            return ImageFont.truetype(str(font_path), size=size)
        return ImageFont.load_default(size=size)
    except (OSError, TypeError):
        raise ClientEditError("Could not load the selected font. Provide a licensed TTF/OTF asset.") from None


def _srt_timestamp(seconds: str) -> str:
    milliseconds = int((Decimal(seconds) * Decimal(1000)).quantize(Decimal("1")))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},{millis:03d}"


def _build_srt(scenes: list[dict[str, Any]]) -> str:
    entries: list[str] = []
    for index, scene in enumerate(scenes, start=1):
        entries.extend([
            str(index),
            f"{_srt_timestamp(scene['start_seconds'])} --> {_srt_timestamp(scene['end_seconds'])}",
            scene["on_screen_copy"],
            "",
        ])
    return "\n".join(entries)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = word if not current else f"{current} {word}"
        try:
            bounds = draw.textbbox((0, 0), candidate, font=font)
            candidate_width = bounds[2] - bounds[0]
            word_bounds = draw.textbbox((0, 0), word, font=font)
            word_width = word_bounds[2] - word_bounds[0]
        except (UnicodeEncodeError, OSError):
            raise ClientEditError(
                "The selected font cannot render this copy. Supply a licensed font asset."
            ) from None
        if word_width > max_width:
            raise ClientEditError(
                "A single word is wider than the text safe area; shorten the approved copy."
            )
        if current and candidate_width > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    if not lines or len(lines) > 3:
        raise ClientEditError("On-screen copy must fit within three lines.")
    return lines


def _overlay_image(
    output: Path,
    copy: str,
    width: int,
    height: int,
    font_path: Path | None,
    *,
    include_watermark: bool = True,
) -> None:
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    font = _font_for(font_path, max(28, int(width * 0.055)))
    small_font = _font_for(font_path, max(14, int(width * 0.020)))
    lines = _wrap(draw, copy, font, int(width * 0.84))
    line_height = int(width * 0.075)
    box_height = len(lines) * line_height + int(height * 0.045)
    box_top = int(height * 0.70)
    draw.rounded_rectangle(
        (int(width * 0.045), box_top, int(width * 0.955), box_top + box_height),
        radius=max(12, int(width * 0.025)),
        fill=(10, 24, 19, 205),
    )
    for idx, line in enumerate(lines):
        bounds = draw.textbbox((0, 0), line, font=font)
        line_width = bounds[2] - bounds[0]
        draw.text(
            ((width - line_width) / 2, box_top + int(height * 0.018) + idx * line_height),
            line, font=font, fill=(255, 250, 235, 255),
        )
    if include_watermark:
        footer_top = int(height * 0.925)
        draw.rectangle((0, footer_top, width, height), fill=(28, 45, 38, 235))
        watermark_width = draw.textbbox((0, 0), WATERMARK, font=small_font)[2]
        while watermark_width > width - 24 and small_font.size > 8:
            small_font = _font_for(font_path, small_font.size - 1)
            watermark_width = draw.textbbox((0, 0), WATERMARK, font=small_font)[2]
        if watermark_width > width - 24:
            raise ClientEditError("Output width is too small for the review watermark.")
        draw.text(
            ((width - watermark_width) / 2, footer_top + int(height * 0.020)),
            WATERMARK, font=small_font, fill=(255, 246, 225, 255),
        )
    image.save(output, format="PNG", optimize=True)


def _inspect_ffmpeg_build(ffmpeg: str) -> dict[str, Any]:
    """Capture FFmpeg binary/build identity; this is evidence, not a legal conclusion."""
    buildconf = _run([ffmpeg, "-buildconf"], timeout=20)
    version = _run([ffmpeg, "-version"], timeout=20)
    configuration = buildconf.stdout + buildconf.stderr + version.stdout + version.stderr
    flags = {
        "enable_gpl": "--enable-gpl" in configuration,
        "enable_nonfree": "--enable-nonfree" in configuration,
        "enable_libx264": "--enable-libx264" in configuration,
    }
    binary_path = shutil.which(ffmpeg) or ffmpeg
    binary = Path(binary_path)
    binary_sha256 = None
    if binary.is_file():
        binary_sha256 = _sha256_file(binary.resolve())
    version_lines = (version.stdout or version.stderr).splitlines()
    return {
        "binary_sha256": binary_sha256,
        "version": version_lines[0] if version_lines else "unknown",
        "configuration_sha256": hashlib.sha256(configuration.encode("utf-8")).hexdigest(),
        "build_flags": flags,
        "selected_h264_encoder": "libx264",
        "gpl_component_indicated": flags["enable_gpl"] or flags["enable_libx264"],
        "nonfree_component_indicated": flags["enable_nonfree"],
        "commercial_license_review": "required_before_paid_delivery",
        "h264_patent_review": "required_for_target_jurisdictions",
        "note": (
            "Build flags and binary hashes identify the FFmpeg build but do not establish legal compliance. "
            "Review enabled components, distribution/use model and applicable codec patent obligations."
        ),
    }


def _probe_output(ffprobe: str, path: Path) -> dict[str, Any]:
    result = _run([
        ffprobe, "-v", "error",
        "-show_entries", "stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate",
        "-show_entries", "format=duration",
        "-of", "json", str(path),
    ], timeout=45)
    try:
        data = json.loads(result.stdout)
        videos = [s for s in data.get("streams", []) if s.get("codec_type") == "video"]
        audios = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
        if len(videos) != 1 or audios:
            raise ClientEditError("Review MP4 must contain exactly one video stream and no audio.")
        video = videos[0]
        duration = float(data["format"]["duration"])
        return {
            "codec": video["codec_name"],
            "width": int(video["width"]),
            "height": int(video["height"]),
            "pixel_format": video["pix_fmt"],
            "frame_rate": video["r_frame_rate"],
            "duration_seconds": duration,
        }
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        raise ClientEditError("Could not verify the rendered MP4 metadata.") from None


def render_review(
    project: dict[str, Any],
    output_dir: Path,
    *,
    width: int = 720,
    height: int = 1280,
    fps: int = 24,
    ffmpeg_path: str | None = None,
    ffprobe_path: str | None = None,
    delivery_approval_path: Path | None = None,
    review_manifest_path: Path | None = None,
) -> dict[str, Any]:
    """Render a watermarked review, or a clean candidate only with a valid owner signature."""
    if (delivery_approval_path is None) != (review_manifest_path is None):
        raise ClientEditError(
            "Final export requires both --delivery-approval and --review-manifest."
        )
    verify_project_sources_unchanged(project)
    final_authorization = None
    if delivery_approval_path is not None and review_manifest_path is not None:
        try:
            from delivery_approval import verify_delivery_approval
            final_authorization = verify_delivery_approval(
                project, review_manifest_path, delivery_approval_path
            )
        except (ImportError, ValueError, OSError) as exc:
            raise ClientEditError(f"Final export authorization failed: {exc}") from None
    include_watermark = final_authorization is None
    if (
        isinstance(width, bool) or not isinstance(width, int)
        or isinstance(height, bool) or not isinstance(height, int)
    ):
        raise ClientEditError("Resolution dimensions must be integers.")
    if (
        width % 2 or height % 2
        or width < 270 or height < 480
        or width > MAX_OUTPUT_WIDTH or height > MAX_OUTPUT_HEIGHT
        or width * height > MAX_OUTPUT_WIDTH * MAX_OUTPUT_HEIGHT
        or width * 16 != height * 9
    ):
        raise ClientEditError(
            "Resolution must be an even 9:16 size between 270x480 and 1080x1920."
        )
    if isinstance(fps, bool) or not isinstance(fps, int) or fps not in {24, 30}:
        raise ClientEditError("Review renderer supports integer frame rates of 24 or 30 fps.")
    ffmpeg = ffmpeg_path or shutil.which("ffmpeg")
    ffprobe = ffprobe_path or shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise ClientEditError("FFmpeg and FFprobe must both be installed and available on PATH.")
    ffmpeg_build_review = _inspect_ffmpeg_build(ffmpeg)
    if not ffmpeg_build_review["binary_sha256"]:
        raise ClientEditError("Could not hash the active FFmpeg executable; refusing export.")
    if final_authorization is not None:
        try:
            reviewed_manifest = json.loads(
                review_manifest_path.read_text(encoding="utf-8")
            )
            reviewed_build = reviewed_manifest["ffmpeg_build_review"]
            reviewed_profile = reviewed_manifest["output_profile"]
        except (OSError, UnicodeError, KeyError, TypeError, json.JSONDecodeError):
            raise ClientEditError("Signed review manifest has no valid FFmpeg build/output record.") from None
        for field in ("binary_sha256", "configuration_sha256", "version"):
            if reviewed_build.get(field) != ffmpeg_build_review.get(field):
                raise ClientEditError(
                    "Active FFmpeg binary/build differs from the one used for the signed review."
                )
        expected_profile = {
            "codec": "h264",
            "pixel_format": "yuv420p",
            "width": width,
            "height": height,
            "frame_rate": f"{fps}/1",
        }
        if any(reviewed_profile.get(field) != value for field, value in expected_profile.items()):
            raise ClientEditError(
                "Final export profile must exactly match the buyer-reviewed resolution and frame rate."
            )
        if abs(float(reviewed_profile.get("duration_seconds", 0)) - float(project["duration_seconds"])) > 0.25:
            raise ClientEditError(
                "Final export duration must match the buyer-reviewed project duration."
            )

    root: Path = project["asset_root"]
    destination = output_dir.expanduser()
    if destination.exists():
        raise ClientEditError("Output directory already exists; refusing to overwrite it.")
    if destination.is_symlink():
        raise ClientEditError("Output directory cannot be a symlink.")
    parent = destination.parent.resolve()
    if not parent.is_dir():
        raise ClientEditError("Output parent directory must already exist.")
    if parent == root or parent.is_relative_to(root):
        raise ClientEditError("Output directory must be outside the customer asset root.")
    destination = parent / destination.name
    if destination.name in {"", ".", ".."}:
        raise ClientEditError("Output directory name is invalid.")

    asset_by_id = {asset["asset_id"]: asset for asset in project["assets"]}
    source_metadata: dict[str, dict[str, Any]] = {}
    for asset in project["assets"]:
        if asset["asset_type"] == "video":
            meta = _probe(ffprobe, asset["path"])
            source_metadata[asset["asset_id"]] = meta
    for index, scene in enumerate(project["scenes"]):
        meta = source_metadata[scene["asset_id"]]
        start = float(scene["source_in_seconds"])
        end = start + float(scene["duration_seconds"])
        if end > meta["duration_seconds"] + 0.02:
            raise ClientEditError(
                f"Scene {index + 1} reads beyond source asset {scene['asset_id']} duration."
            )

    try:
        destination.mkdir(exist_ok=False)
    except FileExistsError:
        raise ClientEditError("Output directory already exists; refusing to overwrite it.") from None

    font_path = asset_by_id[project["font_asset_id"]]["path"] if project["font_asset_id"] else None
    total_duration = float(project["duration_seconds"])
    try:
        with tempfile.TemporaryDirectory(prefix=".client-review-", dir=parent) as tmp:
            temp = Path(tmp)
            input_args: list[str] = []
            filters: list[str] = []
            output_labels: list[str] = []
            for index, scene in enumerate(project["scenes"]):
                asset = asset_by_id[scene["asset_id"]]
                scene_duration = float(scene["duration_seconds"])
                overlay_path = temp / f"overlay-{index:02d}.png"
                _overlay_image(
                    overlay_path, scene["on_screen_copy"], width, height, font_path,
                    include_watermark=include_watermark,
                )
                input_args.extend([
                    "-ss", scene["source_in_seconds"],
                    "-t", f"{scene_duration:.6f}",
                    "-i", str(asset["path"]),
                    "-loop", "1", "-framerate", str(fps),
                    "-t", f"{scene_duration:.6f}", "-i", str(overlay_path),
                ])
                video_index = index * 2
                overlay_index = video_index + 1
                filters.extend([
                    f"[{video_index}:v:0]scale={width}:{height}:"
                    f"force_original_aspect_ratio=increase,"
                    f"crop={width}:{height},fps={fps},"
                    f"trim=duration={scene_duration:.6f},"
                    f"setpts=PTS-STARTPTS,setsar=1[base{index}]",
                    f"[{overlay_index}:v:0]format=rgba,"
                    f"trim=duration={scene_duration:.6f},"
                    f"setpts=PTS-STARTPTS[ov{index}]",
                    f"[base{index}][ov{index}]overlay=0:0:shortest=1,"
                    f"format=yuv420p[v{index}]",
                ])
                output_labels.append(f"[v{index}]")
            filters.append(
                "".join(output_labels)
                + f"concat=n={len(project['scenes'])}:v=1:a=0,format=yuv420p[outv]"
            )
            video_path = destination / (
                "client_review.mp4" if include_watermark else "client_final_candidate.mp4"
            )
            command = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-filter_complex_threads", "1", *input_args,
                "-filter_complex", ";".join(filters),
                "-map", "[outv]", "-an",
                "-c:v", "libx264", "-preset", "fast", "-crf", "21",
                "-pix_fmt", "yuv420p", "-r", str(fps),
                "-map_metadata", "-1", "-movflags", "+faststart",
                "-threads", "2", str(video_path),
            ]
            _run(command, timeout=420)
            output_meta = _probe_output(ffprobe, video_path)
            if (
                output_meta["codec"] != "h264"
                or output_meta["pixel_format"] != "yuv420p"
                or output_meta["width"] != width
                or output_meta["height"] != height
                or output_meta["frame_rate"] != f"{fps}/1"
                or abs(output_meta["duration_seconds"] - total_duration) > 0.25
            ):
                raise ClientEditError("Rendered MP4 failed the expected export profile checks.")

            first_scene = project["scenes"][0]
            first_asset = asset_by_id[first_scene["asset_id"]]
            raw_cover = temp / "cover-source.png"
            _run([
                ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-ss", first_scene["source_in_seconds"], "-i", str(first_asset["path"]),
                "-frames:v", "1", "-vf",
                f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},format=rgb24",
                str(raw_cover),
            ], timeout=45)
            cover = Image.open(raw_cover).convert("RGBA")
            cover_overlay = Image.open(temp / "overlay-00.png").convert("RGBA")
            cover.alpha_composite(cover_overlay)
            cover.convert("RGB").save(destination / "cover.jpg", quality=92, optimize=True)

            # Store only local file hashes and metadata; no source footage is copied into the pack.
            (destination / "captions.srt").write_text(
                _build_srt(project["scenes"]), encoding="utf-8"
            )
            if include_watermark:
                quality_gate = """# Human review gate

**STATUS: NOT APPROVED - REVIEW REQUIRED**

- [ ] Verify buyer approval and every asset permission document.
- [ ] Review the installed FFmpeg build flags, GPL/nonfree components, x264 terms and any distribution obligations.
- [ ] Assess H.264 patent obligations for the target jurisdictions before paid/commercial delivery.
- [ ] Confirm product identity, packaging, colors and footage continuity.
- [ ] Review every crop, frame, overlay and mobile safe area.
- [ ] Verify approved copy, spelling, captions and timing.
- [ ] Confirm no source audio or unlicensed music is present.
- [ ] Check the complete MP4 on a mobile-sized player.
- [ ] Obtain buyer's written approval for this review version.
- [ ] Record any requested changes and remain within the agreed revision scope.

This file is an unchecked checklist. The renderer does not approve the output.
"""
            else:
                approval_data = final_authorization["approval"]
                quality_gate = (
                    "# Owner-signed final export candidate\n\n"
                    "**STATUS: OWNER-ATTESTED RELEASE CHECKS COMPLETE**\n\n"
                    f"- Owner: {approval_data['owner_id']}\n"
                    f"- Buyer approval reference: {approval_data['buyer_final_approval_reference']}\n"
                    f"- Approved platforms: {', '.join(approval_data['approved_platforms'])}\n"
                    f"- Approval timestamp: {approval_data['approval_timestamp']}\n"
                    "- Source rights, human QC, buyer acceptance, FFmpeg codec review and H.264 patent review were attested by the owner in the signed receipt.\n\n"
                    "**The tool does not independently assess legal sufficiency. No upload or publication occurred.**\n"
                )
            (destination / "quality_gate.md").write_text(quality_gate, encoding="utf-8")

            source_records = []
            for asset in project["assets"]:
                source_records.append({
                    "asset_id": asset["asset_id"],
                    "asset_type": asset["asset_type"],
                    "asset": asset["file"],
                    "permission_evidence": asset["permission_evidence"],
                    "rights_holder": asset["rights_holder"],
                    "license_description": asset["license"],
                    "allowed_platforms": asset["allowed_platforms"],
                    "ffprobe": source_metadata.get(asset["asset_id"]),
                })
            manifest = {
                "project_id": project["project_id"],
                "contract_reference": project["contract_reference"],
                "editor_version": EDITOR_VERSION,
                "schema_version": 1,
                "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "purpose": (
                    "watermarked buyer review copy"
                    if include_watermark
                    else "clean final export candidate after owner-signed approval; no publication"
                ),
                "project_sha256": project_fingerprint(project),
                "platforms": (
                    project["platforms"]
                    if include_watermark
                    else final_authorization["approval"]["approved_platforms"]
                ),
                "timeline_duration_seconds": total_duration,
                "output_profile": output_meta,
                "audio": "omitted_by_design",
                "watermark": WATERMARK if include_watermark else None,
                "rights_status": (
                    "metadata_recorded_pending_human_verification"
                    if include_watermark
                    else "owner_attested_not_independently_verified"
                ),
                "buyer_brief_approval_evidence": project["buyer_brief_approval_evidence"],
                "source_assets": source_records,
                "ffmpeg_version": ffmpeg_build_review["version"],
                "ffmpeg_build_review": ffmpeg_build_review,
                "uses_model_generation": False,
                "production_authorized": not include_watermark,
                "owner_authorized_final_export": not include_watermark,
                "commercial_delivery_allowed": False,
                "commercial_delivery_status": (
                    "not_authorized"
                    if include_watermark
                    else "owner_attested_release_checks_complete; legal sufficiency not independently assessed"
                ),
                "buyer_final_approval": (
                    "pending"
                    if include_watermark
                    else final_authorization["approval"]["buyer_final_approval_reference"]
                ),
                "human_quality_review": (
                    "pending"
                    if include_watermark
                    else "owner_attested_passed"
                ),
                "delivery_approval_receipt_sha256": (
                    None if include_watermark else _sha256_file(delivery_approval_path)
                ),
                "review_manifest_sha256": (
                    None if include_watermark else _sha256_file(review_manifest_path)
                ),
                "files": {},
            }
            for path in sorted(destination.iterdir()):
                if path.is_file():
                    payload = path.read_bytes()
                    manifest["files"][path.name] = {
                        "size_bytes": len(payload),
                        "sha256": _sha256_file(path),
                    }
            verify_project_sources_unchanged(project)
            if final_authorization is not None:
                try:
                    from delivery_approval import verify_delivery_approval
                    revalidated_authorization = verify_delivery_approval(
                        project, review_manifest_path, delivery_approval_path
                    )
                except (ImportError, ValueError, OSError) as exc:
                    raise ClientEditError(
                        f"Approval/source integrity changed during rendering: {exc}"
                    ) from None
                if revalidated_authorization != final_authorization:
                    raise ClientEditError(
                        "Signed release authorization changed during rendering; output is discarded."
                    )
            final_build_check = _inspect_ffmpeg_build(ffmpeg)
            for field in ("binary_sha256", "configuration_sha256", "version"):
                if final_build_check.get(field) != ffmpeg_build_review.get(field):
                    raise ClientEditError("FFmpeg binary/build changed during rendering; output is discarded.")
            (destination / "render_manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            return {
                "rendered": True,
                "project_id": project["project_id"],
                "contract_reference": project["contract_reference"],
                "output_dir": str(destination),
                "video": str(video_path),
                "cover": str(destination / "cover.jpg"),
                "duration_seconds": output_meta["duration_seconds"],
                "resolution": f"{width}x{height}",
                "fps": fps,
                "audio": "omitted_by_design",
                "watermarked_review": include_watermark,
                "production_authorized": not include_watermark,
                "commercial_delivery_allowed": False,
                "owner_authorized_final_export": not include_watermark,
                "commercial_delivery_status": (
                    "not_authorized"
                    if include_watermark
                    else "owner_attested; legal sufficiency not independently assessed"
                ),
                "note": (
                    "Watermarked review only. Human QC and buyer approval remain pending."
                    if include_watermark
                    else "Clean final export candidate rendered after HMAC-signed owner approval. No upload or publication occurred."
                ),
            }
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render a watermarked review MP4 from local buyer-authorized footage."
    )
    parser.add_argument("--brief", required=True, type=Path, help="UTF-8 JSON project brief.")
    parser.add_argument("--assets-root", required=True, type=Path, help="Directory containing local assets and evidence.")
    parser.add_argument("--output-dir", required=True, type=Path, help="New output directory.")
    parser.add_argument("--resolution", choices=("720x1280", "1080x1920"), default="720x1280")
    parser.add_argument("--fps", type=int, choices=(24, 30), default=24)
    parser.add_argument(
        "--delivery-approval",
        type=Path,
        help="Owner-signed HMAC receipt; enables a clean final candidate only when verified.",
    )
    parser.add_argument(
        "--review-manifest",
        type=Path,
        help="Exact watermarked review manifest bound into the signed receipt.",
    )
    args = parser.parse_args(argv)
    if (args.delivery_approval is None) != (args.review_manifest is None):
        parser.error("--delivery-approval and --review-manifest must be supplied together.")
    width, height = (int(value) for value in args.resolution.split("x"))
    try:
        project = load_project(args.brief, args.assets_root)
        result = render_review(
            project, args.output_dir, width=width, height=height, fps=args.fps,
            delivery_approval_path=args.delivery_approval,
            review_manifest_path=args.review_manifest,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ClientEditError, OSError) as exc:
        print(f"client-footage-editor: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
