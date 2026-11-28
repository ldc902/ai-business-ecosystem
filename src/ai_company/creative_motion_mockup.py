from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

from .console_io import configure_utf8_stdio

MAX_LOCAL_IMAGE_BYTES = 20 * 1024 * 1024
MAX_LOCAL_IMAGE_PIXELS = 40_000_000
MAX_PACK_BYTES = 2 * 1024 * 1024
MAX_OUTPUT_WIDTH = 1080
MAX_OUTPUT_HEIGHT = 1920
_ALLOWED_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


class MotionMockupError(ValueError):
    """Raised when a creative-pack preview cannot be rendered safely."""


def _load_pack(path: str | Path) -> dict[str, Any]:
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise MotionMockupError("Creative pack must be an existing JSON file.")
    if source.stat().st_size > MAX_PACK_BYTES:
        raise MotionMockupError("Creative pack exceeds the 2 MiB size limit.")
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


@lru_cache(maxsize=16)
def _gradient_background(
    width: int,
    height: int,
    start: tuple[int, int, int],
    end: tuple[int, int, int],
) -> Any:
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)
    for y in range(height):
        blend = y / max(1, height - 1)
        color = tuple(
            round(start[channel] * (1 - blend) + end[channel] * blend)
            for channel in range(3)
        )
        draw.line((0, y, width, y), fill=color)
    return image


def _load_local_images(
    brief: dict[str, Any],
    assets_dir: str | Path | None,
    width: int,
    height: int,
) -> list[Any]:
    records = brief.get("assets", [])
    if not isinstance(records, list):
        raise MotionMockupError("Creative pack asset metadata is invalid.")
    image_records = [
        item for item in records
        if isinstance(item, dict) and item.get("file_name")
    ]
    if not image_records:
        return []
    if assets_dir is None:
        raise MotionMockupError(
            "The brief references local image files; pass --assets-dir with the folder containing them."
        )
    if len(image_records) > 4:
        raise MotionMockupError("This first renderer supports up to four local still images.")
    try:
        from PIL import Image, ImageOps
    except ImportError as exc:  # pragma: no cover - optional dependency failure
        raise MotionMockupError("Image support requires the optional video dependencies.") from exc

    root = Path(assets_dir).expanduser().resolve()
    if not root.is_dir():
        raise MotionMockupError("Assets directory must be an existing directory.")
    loaded: list[Any] = []
    for item in image_records:
        filename = item["file_name"]
        if (
            not isinstance(filename, str)
            or "/" in filename
            or "\\" in filename
            or Path(filename).suffix.lower() not in _ALLOWED_IMAGE_SUFFIXES
        ):
            raise MotionMockupError("Asset filename is not a supported local image filename.")
        path = (root / filename).resolve()
        if root not in path.parents or not path.is_file():
            raise MotionMockupError(f"Local asset '{filename}' was not found inside the assets directory.")
        if path.stat().st_size > MAX_LOCAL_IMAGE_BYTES:
            raise MotionMockupError(f"Local asset '{filename}' exceeds the 20 MiB size limit.")
        try:
            with Image.open(path) as source:
                if source.width * source.height > MAX_LOCAL_IMAGE_PIXELS:
                    raise MotionMockupError(f"Local asset '{filename}' has too many pixels.")
                source.load()
                oriented = ImageOps.exif_transpose(source)
                rgba = oriented.convert("RGBA")
                fitted_rgba = ImageOps.fit(
                    rgba,
                    (width, height),
                    method=Image.Resampling.LANCZOS,
                    centering=(0.5, 0.5),
                )
                # Transparent pixels are composited on a documented, deterministic matte.
                fitted = Image.new("RGB", (width, height), (24, 36, 32))
                fitted.paste(fitted_rgba, mask=fitted_rgba.getchannel("A"))
        except MotionMockupError:
            raise
        except Exception as exc:
            raise MotionMockupError(f"Local asset '{filename}' is not a supported readable image.") from exc
        loaded.append(fitted)
    return loaded


def _publish_artifacts(
    temporary_cover_path: Path,
    temporary_video_path: Path,
    cover_destination: Path,
    destination: Path,
) -> None:
    """Publish both outputs and remove every file created if either copy fails."""
    created: list[Path] = []
    try:
        for source_path, output_path in (
            (temporary_cover_path, cover_destination),
            (temporary_video_path, destination),
        ):
            with source_path.open("rb") as source:
                with output_path.open("xb") as output:
                    created.append(output_path)
                    shutil.copyfileobj(source, output)
    except OSError:
        for output_path in reversed(created):
            try:
                output_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise


def _scene_image_index(scene_index: int, asset_count: int) -> int:
    """Map each of four storyboard scenes to an available local still image."""
    if asset_count < 1:
        raise ValueError("asset_count must be positive.")
    return min(max(scene_index, 0), asset_count - 1)


def _scene_copy(brief: dict[str, Any], scene: int) -> tuple[str, str]:
    """Build neutral scene copy from the buyer-approved brief, never a demo product."""
    product = str(brief["product_name"])
    brand = str(brief["brand_name"])
    facts = brief.get("product_facts", [])
    if scene == 0:
        return f"Meet {product}.", brand
    if scene == 1:
        return brand, product
    if scene == 2:
        first_fact = (
            str(facts[0]).strip()
            if isinstance(facts, list) and facts
            else "Product details"
        )
        if len(first_fact) > 56:
            first_fact = first_fact[:53].rstrip() + "..."
        return "Product details", first_fact
    return product, f"Explore {product}."


def _draw_frame(
    brief: dict[str, Any],
    frame_index: int,
    total_frames: int,
    width: int,
    height: int,
    fps: int,
    image_assets: list[Any],
) -> bytes:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:  # pragma: no cover - optional dependency failure
        raise MotionMockupError(
            "Video preview requires the optional dependencies: pip install '.[video]'."
        ) from exc

    seconds = frame_index / fps
    progress = seconds / (total_frames / fps)
    product = str(brief["product_name"])
    brand = str(brief["brand_name"])
    cta = str(brief["cta"])
    palettes = [
        ((22, 37, 36), (46, 83, 70)),
        ((244, 228, 197), (215, 175, 125)),
        ((221, 234, 220), (159, 191, 174)),
        ((35, 48, 45), (79, 108, 87)),
    ]
    scene = min(3, int(progress * 4))
    scene_heading, scene_support = _scene_copy(brief, scene)
    if image_assets:
        image_index = _scene_image_index(scene, len(image_assets))
        image = image_assets[image_index].copy()
        overlay_alpha = [125, 58, 52, 130][scene]
        overlay_color = (12, 22, 18, overlay_alpha) if scene in (0, 3) else (255, 245, 224, overlay_alpha)
    else:
        start, end = palettes[scene]
        image = _gradient_background(width, height, start, end).copy()
        overlay_color = None

    draw = ImageDraw.Draw(image, "RGBA")
    if overlay_color:
        draw.rectangle((0, 0, width, height), fill=overlay_color)

    scale = width / 540

    def font(size: int) -> Any:
        return ImageFont.load_default(size=max(12, round(size * scale)))

    small = font(17)
    body = font(28)
    title = font(58)
    headline = font(68)

    def centered(
        text: str,
        y: int,
        selected_font: Any,
        fill: tuple[int, int, int, int] | tuple[int, int, int],
    ) -> None:
        max_width = width * 0.84
        current_font = selected_font

        def wrap(value: str, active_font: Any) -> list[str]:
            words: list[str] = []
            for word in value.split():
                if draw.textlength(word, font=active_font) <= max_width:
                    words.append(word)
                    continue
                chunk = ""
                for character in word:
                    candidate = chunk + character
                    if chunk and draw.textlength(candidate, font=active_font) > max_width:
                        words.append(chunk)
                        chunk = character
                    else:
                        chunk = candidate
                if chunk:
                    words.append(chunk)
            lines: list[str] = []
            line = ""
            for word in words:
                candidate = f"{line} {word}".strip()
                if line and draw.textlength(candidate, font=active_font) > max_width:
                    lines.append(line)
                    line = word
                else:
                    line = candidate
            if line:
                lines.append(line)
            return lines

        lines = wrap(str(text), current_font)
        while len(lines) > 3 and getattr(current_font, "size", 16) > 16:
            next_size = max(16, round(current_font.size * 0.8))
            current_font = ImageFont.load_default(size=next_size)
            lines = wrap(str(text), current_font)
        line_box = draw.textbbox((0, 0), "Ag", font=current_font)
        line_height = max(1, line_box[3] - line_box[1]) + round(5 * scale)
        for line_index, line in enumerate(lines[:3]):
            text_width = draw.textlength(line, font=current_font)
            draw.text(
                ((width - text_width) / 2, y + line_index * line_height),
                line,
                font=current_font,
                fill=fill,
            )

    badge = (
        "LOCAL ASSET EDIT / HUMAN REVIEW REQUIRED"
        if image_assets
        else "FICTIONAL CONCEPT / MOTION-GRAPHICS MOCKUP"
    )
    badge_font = small
    badge_box = draw.textbbox((0, 0), badge, font=badge_font)
    badge_top = round(height * 0.055)
    badge_bottom = badge_top + (badge_box[3] - badge_box[1]) + round(28 * scale)
    draw.rounded_rectangle(
        (width * 0.06, badge_top, width * 0.94, badge_bottom),
        radius=18 * scale,
        fill=(0, 0, 0, 85) if image_assets else (255, 255, 255, 24),
        outline=(255, 255, 255, 90),
        width=max(1, round(scale)),
    )
    centered(badge, badge_top + round(13 * scale), badge_font, (255, 255, 255, 240))

    if scene == 0:
        centered(scene_heading, round(height * 0.30), headline, (255, 248, 230))
        centered(scene_support, round(height * 0.40), title, (232, 202, 158))
        if not image_assets:
            drift = round((seconds % 3) / 3 * 24 * scale)
            glass = (width * 0.33, height * 0.57 + drift, width * 0.67, height * 0.83 + drift)
            draw.rounded_rectangle(
                glass,
                radius=26 * scale,
                fill=(240, 248, 244, 35),
                outline=(255, 255, 255, 220),
                width=max(2, round(5 * scale)),
            )
            draw.rounded_rectangle(
                (glass[0] + 10 * scale, glass[1] + 80 * scale, glass[2] - 10 * scale, glass[3] - 10 * scale),
                radius=18 * scale,
                fill=(108, 61, 34, 205),
            )
            for offset in (0, 1, 2):
                x = width * (0.40 + 0.09 * offset)
                y = height * 0.61 + drift + (offset % 2) * 16 * scale
                draw.rounded_rectangle(
                    (x, y, x + 46 * scale, y + 52 * scale),
                    radius=10 * scale,
                    fill=(235, 247, 248, 155),
                    outline=(255, 255, 255, 210),
                    width=max(1, round(2 * scale)),
                )
    elif scene == 1:
        centered(
            scene_heading,
            round(height * 0.22),
            body,
            (70, 70, 56) if not image_assets else (255, 255, 255),
        )
        centered(
            scene_support,
            round(height * 0.29),
            title,
            (47, 55, 45) if not image_assets else (255, 255, 255),
        )
        if not image_assets:
            bottle_width = width * 0.34
            bottle_height = height * 0.39
            bx = (width - bottle_width) / 2
            by = height * 0.42
            draw.rounded_rectangle(
                (bx + bottle_width * 0.32, by, bx + bottle_width * 0.68, by + bottle_height * 0.12),
                radius=10 * scale,
                fill=(82, 58, 41, 255),
            )
            draw.rounded_rectangle(
                (bx, by + bottle_height * 0.08, bx + bottle_width, by + bottle_height),
                radius=38 * scale,
                fill=(112, 67, 39, 255),
                outline=(255, 255, 255, 200),
                width=max(2, round(4 * scale)),
            )
            draw.rounded_rectangle(
                (bx + 12 * scale, by + bottle_height * 0.43, bx + bottle_width - 12 * scale, by + bottle_height * 0.77),
                radius=15 * scale,
                fill=(245, 235, 210, 245),
            )
            centered("250 ml", round(by + bottle_height * 0.55), body, (55, 61, 49))
    elif scene == 2:
        centered(
            scene_heading,
            round(height * 0.23),
            title,
            (37, 65, 53) if not image_assets else (255, 255, 255),
        )
        centered(
            scene_support,
            round(height * 0.32),
            body,
            (52, 78, 64) if not image_assets else (255, 255, 255),
        )
        if not image_assets:
            cup = (width * 0.26, height * 0.47, width * 0.72, height * 0.77)
            draw.rounded_rectangle(
                cup,
                radius=36 * scale,
                fill=(250, 247, 230, 235),
                outline=(255, 255, 255, 230),
                width=max(2, round(5 * scale)),
            )
            draw.ellipse(
                (width * 0.30, height * 0.45, width * 0.68, height * 0.53),
                fill=(75, 43, 29, 245),
                outline=(255, 255, 255, 180),
                width=max(2, round(3 * scale)),
            )
            phase = seconds * 2.2
            for offset in range(3):
                x = width * (0.38 + 0.12 * offset)
                y = height * 0.39 - abs(((phase + offset) % 2.0) - 1.0) * height * 0.035
                draw.arc(
                    (x - 22 * scale, y - 30 * scale, x + 22 * scale, y + 30 * scale),
                    195,
                    345,
                    fill=(255, 255, 255, 190),
                    width=max(2, round(3 * scale)),
                )
    else:
        centered(scene_heading, round(height * 0.28), title, (255, 247, 230))
        centered(scene_support, round(height * 0.39), headline, (237, 205, 158))
        if not image_assets:
            centered("A fictional product concept", round(height * 0.50), body, (255, 255, 255, 220))
        button = (width * 0.17, height * 0.65, width * 0.83, height * 0.74)
        draw.rounded_rectangle(button, radius=28 * scale, fill=(245, 229, 199, 255))
        centered(cta, round(height * 0.675), body, (43, 57, 47))

    bar_y = round(height * 0.93)
    draw.rounded_rectangle(
        (width * 0.08, bar_y, width * 0.92, bar_y + 5 * scale),
        radius=4 * scale,
        fill=(255, 255, 255, 80),
    )
    draw.rounded_rectangle(
        (width * 0.08, bar_y, width * (0.08 + 0.84 * (frame_index + 1) / total_frames), bar_y + 5 * scale),
        radius=4 * scale,
        fill=(248, 222, 183, 240),
    )
    return image.tobytes()


def render_mockup(
    pack_path: str | Path,
    output_path: str | Path,
    *,
    width: int = 540,
    height: int = 960,
    fps: int = 24,
    assets_dir: str | Path | None = None,
) -> dict[str, Any]:
    if width < 360 or height < 640 or width % 2 or height % 2:
        raise MotionMockupError("Width/height must be even numbers and at least 360x640.")
    if width * 16 != height * 9:
        raise MotionMockupError("The mockup renderer supports only a 9:16 aspect ratio.")
    if width > MAX_OUTPUT_WIDTH or height > MAX_OUTPUT_HEIGHT:
        raise MotionMockupError("Output resolution cannot exceed 1080x1920 in this MVP.")
    if not 12 <= fps <= 30:
        raise MotionMockupError("Frame rate must be between 12 and 30 fps.")
    brief = _load_pack(pack_path)
    duration = brief.get("duration_seconds", 15)
    if isinstance(duration, bool) or not isinstance(duration, int) or not 10 <= duration <= 20:
        raise MotionMockupError("Creative pack duration must be an integer from 10 to 20 seconds.")
    if assets_dir is not None and not isinstance(assets_dir, (str, Path)):
        raise MotionMockupError("Assets directory must be a local filesystem path.")

    try:
        import imageio_ffmpeg
    except ImportError as exc:  # pragma: no cover - optional dependency failure
        raise MotionMockupError(
            "Video preview requires imageio-ffmpeg; install with pip install '.[video]'."
        ) from exc

    destination = Path(output_path).expanduser().resolve()
    if destination.suffix.lower() != ".mp4":
        raise MotionMockupError("Output filename must end with .mp4.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    cover_destination = destination.with_name(f"{destination.stem}_cover.png")
    if destination.exists() or cover_destination.exists():
        raise MotionMockupError("Output video or cover frame already exists; choose new paths to avoid overwriting.")

    image_assets = _load_local_images(brief, assets_dir, width, height)
    temporary_path: Path | None = None
    temporary_cover_path: Path | None = None
    writer = None
    cover_frame: bytes | None = None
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
            macro_block_size=1,
            pix_fmt_in="rgb24",
            output_params=["-crf", "22", "-movflags", "+faststart"],
        )
        writer.send(None)
        total_frames = duration * fps
        cover_frame_index = min(4 * fps, total_frames - 1)
        for frame in range(total_frames):
            frame_bytes = _draw_frame(brief, frame, total_frames, width, height, fps, image_assets)
            if frame == cover_frame_index:
                cover_frame = frame_bytes
            writer.send(frame_bytes)
        writer.close()
        writer = None

        frame_count, actual_duration = imageio_ffmpeg.count_frames_and_secs(str(temporary_path))
        if frame_count <= 0 or abs(actual_duration - duration) > 1 / fps:
            raise MotionMockupError("Rendered video failed duration/frame verification.")
        if destination.exists() or cover_destination.exists():
            raise MotionMockupError("Output video or cover frame appeared during rendering; refusing to overwrite it.")
        if cover_frame is None:
            raise MotionMockupError("Could not capture the cover frame.")
        try:
            with tempfile.NamedTemporaryFile(
                prefix="creative-cover-",
                suffix=".png",
                dir=destination.parent,
                delete=False,
            ) as cover_temporary:
                temporary_cover_path = Path(cover_temporary.name)
            from PIL import Image

            Image.frombytes("RGB", (width, height), cover_frame).save(
                temporary_cover_path,
                format="PNG",
                optimize=True,
            )
            _publish_artifacts(
                temporary_cover_path,
                temporary_path,
                cover_destination,
                destination,
            )
        classification = (
            "image_led_motion_graphics_draft_not_ai_generated_footage"
            if image_assets else "procedural_motion_graphics_mockup_not_ai_generated_footage"
        )
        return {
            "status": "rendered_image_led_motion_graphics_draft" if image_assets else "rendered_procedural_motion_graphics_mockup",
            "classification": classification,
            "output_path": str(destination),
            "cover_frame_path": str(cover_destination),
            "width": width,
            "height": height,
            "aspect_ratio": "9:16",
            "fps": fps,
            "duration_seconds": round(actual_duration, 3),
            "frame_count": frame_count,
            "source_images_used": len(image_assets),
            "audio": "none",
            "ai_generated_footage": False,
            "external_provider_calls": False,
            "external_cost": 0,
            "human_review_required": True,
        }
    except (OSError, RuntimeError, ValueError) as exc:
        if isinstance(exc, MotionMockupError):
            raise
        raise MotionMockupError("Could not render the motion-graphics video draft.") from exc
    finally:
        if writer is not None:
            try:
                writer.close()
            except Exception:
                pass
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        if temporary_cover_path is not None:
            temporary_cover_path.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="Render a procedural mockup or local image-led 9:16 motion-graphics draft."
    )
    parser.add_argument("--pack", required=True, help="Path to creative_pack.json.")
    parser.add_argument("--out", required=True, help="New MP4 output path.")
    parser.add_argument("--assets-dir", help="Optional local folder containing images named in the brief.")
    parser.add_argument("--width", type=int, default=540, help="Even width; default 540.")
    parser.add_argument("--height", type=int, default=960, help="Even height; default 960.")
    parser.add_argument("--fps", type=int, default=24, help="Frame rate from 12 to 30; default 24.")
    args = parser.parse_args(argv)
    try:
        result = render_mockup(
            args.pack,
            args.out,
            width=args.width,
            height=args.height,
            fps=args.fps,
            assets_dir=args.assets_dir,
        )
    except (MotionMockupError, OSError) as exc:
        print(f"creative-mockup: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
