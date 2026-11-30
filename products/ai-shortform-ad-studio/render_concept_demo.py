#!/usr/bin/env python3
"""Render a watermarked, fictional vector-motion concept from the demo brief.

This is an offline export-pipeline proof, not an AI video generator and not a
commercial client-delivery renderer. It accepts only the repository's fictional
Sunbeam demo, adds a visible non-client-work watermark, and never calls a model.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from creative_pack import CreativePackError, build_outputs, load_brief

RENDERER_VERSION = "0.1.0"
DEMO_PROJECT_ID = "sunbeam-cold-brew-demo"
DEMO_BRAND = "Sunbeam Cold Brew"
FICTIONAL_MARKER = "does not describe a real product or seller"
WATERMARK = "FICTIONAL CONCEPT  |  NOT CLIENT WORK"
PALETTES = (
    ((246, 237, 216), (226, 205, 168)),
    ((230, 238, 225), (190, 214, 195)),
    ((239, 229, 214), (216, 188, 155)),
    ((226, 235, 227), (190, 211, 194)),
)


class ConceptRenderError(ValueError):
    """The demo cannot be rendered safely or the export could not be verified."""


def _load_pillow():
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        raise ConceptRenderError(
            "Pillow is required. Install the optional extra with: "
            "python -m pip install -e '.[video]'"
        ) from None
    return Image, ImageDraw, ImageFont


def _approved_demo_only(brief: dict[str, Any]) -> None:
    """Hard-stop anything except the unchanged fictional repository sample."""
    if brief["project_id"] != DEMO_PROJECT_ID:
        raise ConceptRenderError("This renderer is restricted to the fictional Sunbeam demo.")
    if brief["brand"] != DEMO_BRAND:
        raise ConceptRenderError("The demo brand does not match the protected fictional sample.")
    description = brief["product_description"].casefold()
    if FICTIONAL_MARKER not in description:
        raise ConceptRenderError(
            "The brief must retain the explicit fictional-product disclaimer."
        )
    if brief["assets"]:
        raise ConceptRenderError(
            "The concept renderer cannot process real or buyer-supplied assets."
        )
    if brief["generation_tool"]["commercial_use_confirmed"]:
        raise ConceptRenderError(
            "This renderer is not approved for commercial production or delivery."
        )


def _font(ImageFont, size: int):
    """Use a scalable Pillow default font so no external font file is required."""
    try:
        return ImageFont.load_default(size=max(12, size))
    except TypeError:
        return ImageFont.load_default()


def _wrap_text(draw, text: str, font, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if current and draw.textlength(candidate, font=font) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines or [""]


def _draw_bottle(draw, width: int, height: int, *, x_center: int, y_top: int, scale: float) -> None:
    body_w = int(width * 0.30 * scale)
    body_h = int(height * 0.30 * scale)
    neck_w = int(body_w * 0.40)
    neck_h = int(body_h * 0.14)
    left = x_center - body_w // 2
    right = left + body_w
    body_top = y_top + neck_h
    body_bottom = body_top + body_h
    radius = max(16, int(body_w * 0.12))

    # A soft cast shadow and a simple, clearly illustrative bottle silhouette.
    draw.ellipse(
        (left - body_w * 0.15, body_bottom - 4, right + body_w * 0.15, body_bottom + body_h * 0.12),
        fill=(104, 91, 69),
    )
    draw.rounded_rectangle(
        (x_center - neck_w // 2, y_top, x_center + neck_w // 2, body_top + neck_h // 3),
        radius=max(8, int(neck_w * 0.18)),
        fill=(100, 52, 29),
    )
    draw.rounded_rectangle(
        (x_center - neck_w // 2 - 4, y_top - 10, x_center + neck_w // 2 + 4, y_top + 16),
        radius=7,
        fill=(35, 46, 39),
    )
    draw.rounded_rectangle(
        (left, body_top, right, body_bottom),
        radius=radius,
        fill=(118, 57, 28),
        outline=(67, 44, 29),
        width=max(2, int(width * 0.004)),
    )
    draw.rounded_rectangle(
        (left + int(body_w * 0.10), body_top + int(body_h * 0.36),
         right - int(body_w * 0.10), body_top + int(body_h * 0.72)),
        radius=max(8, int(body_w * 0.05)),
        fill=(236, 218, 181),
    )
    draw.line(
        (left + int(body_w * 0.12), body_top + 22,
         left + int(body_w * 0.12), body_bottom - 24),
        fill=(218, 155, 93),
        width=max(3, int(body_w * 0.035)),
    )


def _draw_glass(draw, width: int, height: int, *, x_center: int, y_top: int, scale: float) -> None:
    glass_w = int(width * 0.24 * scale)
    glass_h = int(height * 0.20 * scale)
    left = x_center - glass_w // 2
    right = left + glass_w
    bottom = y_top + glass_h
    top = y_top
    draw.ellipse(
        (left - 12, bottom - 2, right + 12, bottom + int(glass_h * 0.12)),
        fill=(126, 110, 82),
    )
    draw.rounded_rectangle(
        (left, top, right, bottom),
        radius=max(14, int(glass_w * 0.12)),
        fill=(225, 238, 231),
        outline=(92, 122, 113),
        width=max(3, int(width * 0.006)),
    )
    coffee_top = top + int(glass_h * 0.31)
    draw.rounded_rectangle(
        (left + 8, coffee_top, right - 8, bottom - 8),
        radius=max(10, int(glass_w * 0.08)),
        fill=(104, 53, 29),
    )
    ice_w = int(glass_w * 0.31)
    for offset in (-0.22, 0.18):
        ice_x = int(x_center + glass_w * offset)
        ice_y = coffee_top + int(glass_h * 0.08)
        draw.rounded_rectangle(
            (ice_x - ice_w // 2, ice_y, ice_x + ice_w // 2, ice_y + ice_w),
            radius=max(5, int(ice_w * 0.12)),
            fill=(220, 238, 231),
            outline=(173, 205, 199),
            width=3,
        )
    draw.arc(
        (left + 10, top + 8, right - 10, bottom - 10),
        start=195,
        end=260,
        fill=(255, 255, 255),
        width=max(3, int(width * 0.008)),
    )


def _make_scene_image(brief: dict[str, Any], scene_index: int, width: int, height: int, path: Path) -> None:
    Image, ImageDraw, ImageFont = _load_pillow()
    top, bottom = PALETTES[scene_index % len(PALETTES)]
    image = Image.new("RGB", (width, height))
    pixels = image.load()
    for y in range(height):
        ratio = y / max(1, height - 1)
        row = tuple(int(top[c] * (1 - ratio) + bottom[c] * ratio) for c in range(3))
        for x in range(width):
            pixels[x, y] = row

    draw = ImageDraw.Draw(image)
    margin = int(width * 0.075)
    draw.ellipse(
        (int(width * 0.63), int(height * 0.12), int(width * 1.08), int(height * 0.42)),
        fill=(255, 248, 228),
    )
    draw.ellipse(
        (-int(width * 0.25), int(height * 0.38), int(width * 0.40), int(height * 0.73)),
        fill=(212, 222, 199),
    )

    # The visuals are original vector-style shapes, not photographs or AI output.
    if scene_index == 0:
        _draw_glass(
            draw, width, height,
            x_center=int(width * 0.40), y_top=int(height * 0.32), scale=1.20,
        )
        _draw_bottle(
            draw, width, height,
            x_center=int(width * 0.76), y_top=int(height * 0.30), scale=0.76,
        )
    elif scene_index == 1:
        _draw_bottle(
            draw, width, height,
            x_center=int(width * 0.50), y_top=int(height * 0.25), scale=1.15,
        )
        _draw_glass(
            draw, width, height,
            x_center=int(width * 0.79), y_top=int(height * 0.48), scale=0.68,
        )
    elif scene_index == 2:
        _draw_glass(
            draw, width, height,
            x_center=int(width * 0.50), y_top=int(height * 0.31), scale=1.42,
        )
        draw.arc(
            (int(width * 0.18), int(height * 0.25), int(width * 0.82), int(height * 0.62)),
            start=205, end=335, fill=(244, 250, 235), width=max(5, width // 65),
        )
    else:
        _draw_bottle(
            draw, width, height,
            x_center=int(width * 0.40), y_top=int(height * 0.30), scale=0.92,
        )
        _draw_glass(
            draw, width, height,
            x_center=int(width * 0.76), y_top=int(height * 0.48), scale=0.76,
        )

    brand_font = _font(ImageFont, max(18, int(width * 0.035)))
    tiny_font = _font(ImageFont, max(12, int(width * 0.018)))
    headline_font = _font(ImageFont, max(32, int(width * 0.073)))
    draw.text(
        (margin, int(height * 0.055)),
        brief["brand"].upper(),
        font=brand_font,
        fill=(32, 58, 49),
    )
    draw.text(
        (margin, int(height * 0.105)),
        "A FICTIONAL 15-SECOND CONCEPT",
        font=tiny_font,
        fill=(66, 83, 69),
    )

    copy = brief["scenes"][scene_index]["on_screen_copy"]
    lines = _wrap_text(draw, copy, headline_font, int(width * 0.84))
    line_height = int(width * 0.095)
    text_height = len(lines) * line_height
    text_top = int(height * 0.72) - text_height // 2
    for line_number, line in enumerate(lines):
        draw.text(
            (margin, text_top + line_number * line_height),
            line,
            font=headline_font,
            fill=(27, 52, 44),
            stroke_width=1,
            stroke_fill=(246, 237, 216),
        )

    # High-contrast watermark stays visible in every frame.
    banner_top = int(height * 0.925)
    draw.rectangle((0, banner_top, width, height), fill=(30, 48, 41))
    watermark_font = _font(ImageFont, max(14, int(width * 0.023)))
    watermark_width = draw.textlength(WATERMARK, font=watermark_font)
    draw.text(
        ((width - watermark_width) / 2, banner_top + int(height * 0.022)),
        WATERMARK,
        font=watermark_font,
        fill=(255, 245, 222),
    )
    image.save(path, format="PNG", optimize=True)


def _run(command: list[str], *, timeout: int) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise ConceptRenderError(f"Required media executable was not found: {exc.filename}") from None
    except subprocess.TimeoutExpired:
        raise ConceptRenderError("Media rendering exceeded its execution time limit.") from None
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "unknown FFmpeg error").strip()
        raise ConceptRenderError(f"Media command failed: {detail[-1600:]}") from None
    return result


def _probe_video(ffprobe: str, path: Path) -> dict[str, Any]:
    result = _run([
        ffprobe, "-v", "error",
        "-show_entries", "stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate",
        "-show_entries", "format=duration",
        "-of", "json", str(path),
    ], timeout=30)
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise ConceptRenderError("FFprobe returned invalid JSON.") from None
    videos = [stream for stream in data.get("streams", []) if stream.get("codec_type") == "video"]
    audios = [stream for stream in data.get("streams", []) if stream.get("codec_type") == "audio"]
    if len(videos) != 1 or audios:
        raise ConceptRenderError("The MP4 must contain exactly one video stream and no audio.")
    video = videos[0]
    if video.get("codec_name") != "h264" or video.get("pix_fmt") != "yuv420p":
        raise ConceptRenderError("The MP4 codec or pixel format did not match the export profile.")
    try:
        duration = float(data["format"]["duration"])
    except (KeyError, TypeError, ValueError):
        raise ConceptRenderError("The MP4 duration could not be verified.") from None
    return {
        "codec": video["codec_name"],
        "width": int(video["width"]),
        "height": int(video["height"]),
        "pixel_format": video["pix_fmt"],
        "frame_rate": video["r_frame_rate"],
        "duration_seconds": duration,
    }


def render_demo(
    brief_path: Path,
    output_dir: Path,
    *,
    width: int = 720,
    height: int = 1280,
    fps: int = 24,
    ffmpeg_path: str | None = None,
    ffprobe_path: str | None = None,
) -> dict[str, Any]:
    """Render the one protected fictional demo and return its verified manifest."""
    if width < 270 or height < 480 or width % 2 or height % 2 or width * 16 != height * 9:
        raise ConceptRenderError("Resolution must be an even 9:16 size of at least 270x480.")
    if fps not in {24, 30, 60}:
        raise ConceptRenderError("FPS must be 24, 30, or 60.")

    brief = load_brief(brief_path)
    _approved_demo_only(brief)
    ffmpeg = ffmpeg_path or shutil.which("ffmpeg")
    ffprobe = ffprobe_path or shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise ConceptRenderError("FFmpeg and FFprobe must both be installed and available on PATH.")

    destination = output_dir.expanduser()
    if destination.exists():
        raise ConceptRenderError("Output directory already exists; refusing to overwrite it.")
    parent = destination.parent.resolve()
    if not parent.is_dir():
        raise ConceptRenderError("Output parent directory must already exist.")
    destination = parent / destination.name
    if destination.name in {"", ".", ".."}:
        raise ConceptRenderError("Output directory name is invalid.")

    try:
        destination.mkdir(exist_ok=False)
    except FileExistsError:
        raise ConceptRenderError("Output directory already exists; refusing to overwrite it.") from None

    try:
        with tempfile.TemporaryDirectory(prefix=".concept-render-", dir=parent) as temp_name:
            temp_dir = Path(temp_name)
            scene_files: list[Path] = []
            for index in range(len(brief["scenes"])):
                frame_path = temp_dir / f"scene-{index + 1:02d}.png"
                _make_scene_image(brief, index, width, height, frame_path)
                scene_files.append(frame_path)

            duration = sum(float(scene["end_seconds"]) - float(scene["start_seconds"])
                           for scene in brief["scenes"])
            filter_parts: list[str] = []
            input_args: list[str] = []
            for index, scene in enumerate(brief["scenes"]):
                scene_duration = float(scene["end_seconds"]) - float(scene["start_seconds"])
                input_args.extend([
                    "-loop", "1", "-framerate", str(fps),
                    "-t", f"{scene_duration:.6f}", "-i", str(scene_files[index]),
                ])
                filter_parts.append(
                    f"[{index}:v]zoompan=z='min(zoom+0.0005,1.045)':"
                    f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                    f"d=1:s={width}x{height}:fps={fps},setsar=1,format=yuv420p[v{index}]"
                )
            joined = "".join(f"[v{index}]" for index in range(len(scene_files)))
            filter_parts.append(
                f"{joined}concat=n={len(scene_files)}:v=1:a=0,format=yuv420p[outv]"
            )
            mp4_path = temp_dir / "concept_demo.mp4"
            _run([
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                *input_args,
                "-filter_complex", ";".join(filter_parts),
                "-map", "[outv]", "-an", "-c:v", "libx264",
                "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", "-r", str(fps), str(mp4_path),
            ], timeout=300)

            probe = _probe_video(ffprobe, mp4_path)
            if probe["width"] != width or probe["height"] != height:
                raise ConceptRenderError("The rendered MP4 has unexpected dimensions.")
            if abs(probe["duration_seconds"] - duration) > max(0.20, len(scene_files) / fps):
                raise ConceptRenderError("The rendered MP4 duration differs from the approved demo brief.")

            cover_path = destination / "cover.png"
            shutil.copy2(scene_files[0], cover_path)
            video_path = destination / "concept_demo.mp4"
            shutil.copy2(mp4_path, video_path)

            package = build_outputs(brief)
            for name in ("captions.srt", "quality_gate.md", "rights_manifest.json"):
                (destination / name).write_bytes(package[name])

            files = {}
            for path in sorted(destination.iterdir()):
                if path.is_file():
                    payload = path.read_bytes()
                    files[path.name] = {
                        "size_bytes": len(payload),
                        "sha256": hashlib.sha256(payload).hexdigest(),
                    }

            manifest = {
                "project_id": brief["project_id"],
                "renderer_version": RENDERER_VERSION,
                "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "purpose": "watermarked fictional concept; export-pipeline demonstration only",
                "visual_source": "original vector-style shapes rendered locally; no source photos",
                "uses_model_generation": False,
                "commercial_delivery_allowed": False,
                "production_authorized": False,
                "watermark": WATERMARK,
                "rights_status": "blocked_pending_rights_review",
                "human_quality_review": "pending",
                "video_probe": probe,
                "files": files,
            }
            manifest_path = destination / "render_manifest.json"
            manifest_path.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            return {
                "rendered": True,
                "output_dir": str(destination),
                "project_id": brief["project_id"],
                "video": str(video_path),
                "cover": str(cover_path),
                "duration_seconds": probe["duration_seconds"],
                "resolution": f"{width}x{height}",
                "fps": fps,
                "codec": probe["codec"],
                "audio": "none",
                "commercial_delivery_allowed": False,
                "production_authorized": False,
                "note": "Watermarked fictional concept only; not client work or a commercially cleared ad.",
            }
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render only the watermarked fictional Sunbeam concept demo."
    )
    parser.add_argument("--brief", required=True, type=Path, help="Fictional Sunbeam demo brief.")
    parser.add_argument("--output-dir", required=True, type=Path,
                        help="New output directory; existing directories are never overwritten.")
    parser.add_argument("--resolution", choices=("720x1280", "1080x1920"), default="720x1280")
    parser.add_argument("--fps", type=int, choices=(24, 30, 60), default=24)
    args = parser.parse_args(argv)
    width, height = (int(item) for item in args.resolution.split("x"))
    try:
        summary = render_demo(args.brief, args.output_dir, width=width, height=height, fps=args.fps)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    except (CreativePackError, ConceptRenderError, OSError) as exc:
        print(f"concept-render: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
