from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any


class MotionMockupError(ValueError):
    """Raised when a creative-pack mockup cannot be rendered safely."""


def _load_pack(path: str | Path) -> dict[str, Any]:
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise MotionMockupError("Creative pack must be an existing JSON file.")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise MotionMockupError("Creative pack must be valid UTF-8 JSON.") from exc
    if not isinstance(payload, dict) or payload.get("format") != "ai-creative-pack/v1":
        raise MotionMockupError("Unsupported creative pack format.")
    if payload.get("status") != "concept_pack_requires_human_review":
        raise MotionMockupError("Only a concept pack requiring human review can be rendered.")
    brief = payload.get("brief")
    if not isinstance(brief, dict):
        raise MotionMockupError("Creative pack does not contain a valid brief.")
    for key in ("product_name", "brand_name", "cta", "product_facts"):
        if key not in brief:
            raise MotionMockupError(f"Creative pack is missing '{key}'.")
    return brief


def _draw_frame(
    brief: dict[str, Any],
    frame_index: int,
    total_frames: int,
    width: int,
    height: int,
    fps: int,
) -> bytes:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:  # pragma: no cover - optional dependency failure
        raise MotionMockupError(
            "Video preview requires the optional dependencies: pip install '.[video]'."
        ) from exc

    seconds = frame_index / fps
    duration = total_frames / fps
    progress = seconds / duration
    product = str(brief["product_name"])
    brand = str(brief["brand_name"])
    cta = str(brief["cta"])
    facts = brief["product_facts"]
    fact_line = "  •  ".join(str(value) for value in facts[:2])

    palettes = [
        ((22, 37, 36), (46, 83, 70)),
        ((244, 228, 197), (215, 175, 125)),
        ((221, 234, 220), (159, 191, 174)),
        ((35, 48, 45), (79, 108, 87)),
    ]
    scene = min(3, int(progress * 4))
    start, end = palettes[scene]
    image = Image.new("RGB", (width, height))
    pixels = image.load()
    for y in range(height):
        blend = y / max(1, height - 1)
        color = tuple(round(start[channel] * (1 - blend) + end[channel] * blend) for channel in range(3))
        for x in range(width):
            pixels[x, y] = color

    draw = ImageDraw.Draw(image, "RGBA")
    scale = width / 540
    font = lambda size: ImageFont.load_default(size=max(12, round(size * scale)))
    small = font(17)
    body = font(28)
    title = font(58)
    headline = font(68)

    def centered(text: str, y: int, selected_font: Any, fill: tuple[int, int, int, int] | tuple[int, int, int]) -> None:
        box = draw.textbbox((0, 0), text, font=selected_font)
        text_width = box[2] - box[0]
        draw.text(((width - text_width) / 2, y), text, font=selected_font, fill=fill)

    badge = "FICTIONAL CONCEPT  •  MOTION-GRAPHICS MOCKUP"
    badge_font = small
    badge_box = draw.textbbox((0, 0), badge, font=badge_font)
    draw.rounded_rectangle(
        (width * 0.08, height * 0.055, width * 0.92, height * 0.055 + (badge_box[3] - badge_box[1]) + 28 * scale),
        radius=18 * scale,
        fill=(255, 255, 255, 24),
        outline=(255, 255, 255, 70),
        width=max(1, round(scale)),
    )
    centered(badge, round(height * 0.055 + 13 * scale), badge_font, (255, 255, 255, 235))

    if scene == 0:
        centered("A little pause.", round(height * 0.30), headline, (255, 248, 230))
        centered("A pour of cold brew.", round(height * 0.40), title, (232, 202, 158))
        # Simple ice cubes and a glass-like outline: vector motion-graphics, not footage.
        drift = round((seconds % 3) / 3 * 24 * scale)
        glass = (width * 0.33, height * 0.57 + drift, width * 0.67, height * 0.83 + drift)
        draw.rounded_rectangle(glass, radius=26 * scale, fill=(240, 248, 244, 35), outline=(255, 255, 255, 220), width=max(2, round(5 * scale)))
        draw.rounded_rectangle((glass[0] + 10 * scale, glass[1] + 80 * scale, glass[2] - 10 * scale, glass[3] - 10 * scale), radius=18 * scale, fill=(108, 61, 34, 205))
        for offset in (0, 1, 2):
            x = width * (0.40 + 0.09 * offset)
            y = height * 0.61 + drift + (offset % 2) * 16 * scale
            draw.rounded_rectangle((x, y, x + 46 * scale, y + 52 * scale), radius=10 * scale, fill=(235, 247, 248, 155), outline=(255, 255, 255, 210), width=max(1, round(2 * scale)))
    elif scene == 1:
        centered(brand, round(height * 0.22), body, (70, 70, 56))
        centered(product, round(height * 0.29), title, (47, 55, 45))
        # Stylised, generic bottle. No source-brand logo or fabricated packaging detail.
        bottle_width = width * 0.34
        bottle_height = height * 0.39
        bx = (width - bottle_width) / 2
        by = height * 0.42
        draw.rounded_rectangle((bx + bottle_width * 0.32, by, bx + bottle_width * 0.68, by + bottle_height * 0.12), radius=10 * scale, fill=(82, 58, 41, 255))
        draw.rounded_rectangle((bx, by + bottle_height * 0.08, bx + bottle_width, by + bottle_height), radius=38 * scale, fill=(112, 67, 39, 255), outline=(255, 255, 255, 200), width=max(2, round(4 * scale)))
        draw.rounded_rectangle((bx + 12 * scale, by + bottle_height * 0.43, bx + bottle_width - 12 * scale, by + bottle_height * 0.77), radius=15 * scale, fill=(245, 235, 210, 245))
        centered("250 ml", round(by + bottle_height * 0.55), body, (55, 61, 49))
    elif scene == 2:
        centered("Cold-brew coffee.", round(height * 0.23), title, (37, 65, 53))
        centered("A simple coffee break.", round(height * 0.32), body, (52, 78, 64))
        # Abstract cup with a gentle, rotating steam/coffee accent.
        cup = (width * 0.26, height * 0.47, width * 0.72, height * 0.77)
        draw.rounded_rectangle(cup, radius=36 * scale, fill=(250, 247, 230, 235), outline=(255, 255, 255, 230), width=max(2, round(5 * scale)))
        draw.ellipse((width * 0.30, height * 0.45, width * 0.68, height * 0.53), fill=(75, 43, 29, 245), outline=(255, 255, 255, 180), width=max(2, round(3 * scale)))
        phase = seconds * 2.2
        for offset in range(3):
            x = width * (0.38 + 0.12 * offset)
            y = height * 0.39 - abs(((phase + offset) % 2.0) - 1.0) * height * 0.035
            draw.arc((x - 22 * scale, y - 30 * scale, x + 22 * scale, y + 30 * scale), 195, 345, fill=(255, 255, 255, 190), width=max(2, round(3 * scale)))
        centered(fact_line, round(height * 0.84), small, (37, 65, 53))
    else:
        centered(product, round(height * 0.28), title, (255, 247, 230))
        centered("Find your coffee break.", round(height * 0.39), headline, (237, 205, 158))
        centered("A fictional product concept", round(height * 0.50), body, (255, 255, 255, 220))
        button = (width * 0.17, height * 0.65, width * 0.83, height * 0.74)
        draw.rounded_rectangle(button, radius=28 * scale, fill=(245, 229, 199, 255))
        centered(cta, round(height * 0.675), body, (43, 57, 47))

    # Subtle progress indicator to make the cut timing visible in the concept reel.
    bar_y = round(height * 0.93)
    draw.rounded_rectangle((width * 0.08, bar_y, width * 0.92, bar_y + 5 * scale), radius=4 * scale, fill=(255, 255, 255, 80))
    draw.rounded_rectangle((width * 0.08, bar_y, width * (0.08 + 0.84 * (frame_index + 1) / total_frames), bar_y + 5 * scale), radius=4 * scale, fill=(248, 222, 183, 240))
    return image.tobytes()


def render_mockup(
    pack_path: str | Path,
    output_path: str | Path,
    *,
    width: int = 540,
    height: int = 960,
    fps: int = 24,
) -> dict[str, Any]:
    if width < 360 or height < 640 or width % 2 or height % 2:
        raise MotionMockupError("Width/height must be even numbers and at least 360×640.")
    if width * 16 != height * 9:
        raise MotionMockupError("The mockup renderer supports only a 9:16 aspect ratio.")
    if not 12 <= fps <= 30:
        raise MotionMockupError("Frame rate must be between 12 and 30 fps.")
    brief = _load_pack(pack_path)
    duration = brief.get("duration_seconds", 15)
    if isinstance(duration, bool) or not isinstance(duration, int) or not 10 <= duration <= 20:
        raise MotionMockupError("Creative pack duration must be an integer from 10 to 20 seconds.")

    try:
        import imageio_ffmpeg
    except ImportError as exc:  # pragma: no cover - optional dependency failure
        raise MotionMockupError(
            "Video preview requires the optional dependency: pip install '.[video]'."
        ) from exc

    destination = Path(output_path).expanduser().resolve()
    if destination.suffix.lower() != ".mp4":
        raise MotionMockupError("Output filename must end with .mp4.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise MotionMockupError("Output video already exists; choose a new path to avoid overwriting.")

    temporary_path: Path | None = None
    writer = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix="creative-mockup-",
            suffix=".mp4",
            dir=destination.parent,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
        writer = imageio_ffmpeg.write_frames(
            str(temporary_path),
            (width, height),
            fps=fps,
            codec="libx264",
            pix_fmt_in="rgb24",
            output_params=["-crf", "22", "-movflags", "+faststart"],
        )
        writer.send(None)
        total_frames = duration * fps
        for frame in range(total_frames):
            writer.send(_draw_frame(brief, frame, total_frames, width, height, fps))
        writer.close()
        writer = None

        frame_count, actual_duration = imageio_ffmpeg.count_frames_and_secs(str(temporary_path))
        if frame_count <= 0 or abs(actual_duration - duration) > 1 / fps:
            raise MotionMockupError("Rendered video failed duration/frame verification.")
        if destination.exists():
            raise MotionMockupError("Output video appeared during rendering; refusing to overwrite it.")
        with temporary_path.open("rb") as source, destination.open("xb") as output:
            shutil.copyfileobj(source, output)
        return {
            "status": "rendered_procedural_motion_graphics_mockup",
            "classification": "motion_graphics_mockup_not_ai_generated_footage",
            "output_path": str(destination),
            "width": width,
            "height": height,
            "aspect_ratio": "9:16",
            "fps": fps,
            "duration_seconds": round(actual_duration, 3),
            "frame_count": frame_count,
            "audio": "none",
            "ai_generated_footage": False,
            "external_provider_calls": False,
            "external_cost": 0,
            "human_review_required": True,
        }
    except (OSError, RuntimeError, ValueError) as exc:
        if isinstance(exc, MotionMockupError):
            raise
        raise MotionMockupError("Could not render the motion-graphics mockup.") from exc
    finally:
        if writer is not None:
            try:
                writer.close()
            except Exception:
                pass
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render a clearly labelled procedural motion-graphics mockup from a creative pack."
    )
    parser.add_argument("--pack", required=True, help="Path to creative_pack.json.")
    parser.add_argument("--out", required=True, help="New MP4 output path.")
    parser.add_argument("--width", type=int, default=540, help="Even width; default 540.")
    parser.add_argument("--height", type=int, default=960, help="Even height; default 960.")
    parser.add_argument("--fps", type=int, default=24, help="Frame rate from 12 to 30; default 24.")
    args = parser.parse_args(argv)
    try:
        result = render_mockup(args.pack, args.out, width=args.width, height=args.height, fps=args.fps)
    except (MotionMockupError, OSError) as exc:
        print(f"creative-mockup: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
