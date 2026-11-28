from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai_company.creative_pack import build_pack
from ai_company.creative_motion_mockup import (
    MotionMockupError,
    _fit_font_to_width,
    _load_local_images,
    _publish_artifacts,
    _scene_copy,
    _scene_image_index,
    render_mockup,
)


def test_four_local_stills_are_used_across_four_scenes() -> None:
    assert [_scene_image_index(scene, 4) for scene in range(4)] == [0, 1, 2, 3]
    assert [_scene_image_index(scene, 2) for scene in range(4)] == [0, 1, 1, 1]
    assert [_scene_image_index(scene, 1) for scene in range(4)] == [0, 0, 0, 0]


def test_scene_copy_uses_brief_content_not_fictional_cold_brew_copy() -> None:
    brief = {
        "brand_name": "Grounded",
        "product_name": "Cork Yoga Mat",
        "product_facts": ["Natural cork surface", "Non-slip base"],
    }

    all_copy = " ".join(part for scene in range(4) for part in _scene_copy(brief, scene))
    assert "Cork Yoga Mat" in all_copy
    assert "Natural cork surface" in all_copy
    assert "coffee" not in all_copy.lower()
    assert "cold brew" not in all_copy.lower()


def test_renders_labelled_mp4_motion_graphics_mockup(tmp_path: Path) -> None:
    brief = {
        "format": "ai-creative-brief/v1",
        "project_id": "mockup-test-01",
        "brand_name": "Sunbeam",
        "product_name": "Sunbeam Cold Brew",
        "product_facts": ["250 ml bottle", "Cold-brew coffee"],
        "facts_approved": True,
        "audience": "People who enjoy a chilled coffee break",
        "cta": "Find your coffee break.",
        "cta_approved": True,
        "duration_seconds": 10,
        "aspect_ratio": "9:16",
        "assets": [],
    }
    brief_path = tmp_path / "brief.json"
    brief_path.write_text(json.dumps(brief), encoding="utf-8")
    pack_dir = tmp_path / "pack"
    build_pack(brief_path, pack_dir)

    video_path = tmp_path / "mockup.mp4"
    result = render_mockup(
        pack_dir / "creative_pack.json",
        video_path,
        width=360,
        height=640,
        fps=12,
    )

    assert result["status"] == "rendered_procedural_motion_graphics_mockup"
    assert result["classification"] == "procedural_motion_graphics_mockup_not_ai_generated_footage"
    assert result["ai_generated_footage"] is False
    assert result["external_provider_calls"] is False
    assert result["external_cost"] == 0
    assert result["width"] == 360
    assert result["height"] == 640
    assert result["duration_seconds"] == pytest.approx(10, abs=1 / 12)
    assert video_path.stat().st_size > 1_000
    assert video_path.read_bytes()[4:8] == b"ftyp"
    cover_path = Path(result["cover_frame_path"])
    assert cover_path.is_file()
    assert cover_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_renderer_refuses_to_overwrite_existing_video(tmp_path: Path) -> None:
    brief = {
        "format": "ai-creative-brief/v1",
        "project_id": "mockup-test-02",
        "brand_name": "Sunbeam",
        "product_name": "Sunbeam Cold Brew",
        "product_facts": ["250 ml bottle"],
        "facts_approved": True,
        "audience": "Coffee drinkers",
        "cta": "Find your coffee break.",
        "cta_approved": True,
        "duration_seconds": 10,
        "aspect_ratio": "9:16",
        "assets": [],
    }
    brief_path = tmp_path / "brief.json"
    brief_path.write_text(json.dumps(brief), encoding="utf-8")
    pack_dir = tmp_path / "pack"
    build_pack(brief_path, pack_dir)

    video_path = tmp_path / "existing.mp4"
    video_path.write_bytes(b"keep-me")
    with pytest.raises(MotionMockupError, match="already exists"):
        render_mockup(pack_dir / "creative_pack.json", video_path, width=360, height=640, fps=12)
    assert video_path.read_bytes() == b"keep-me"


def test_renderer_rejects_non_vertical_output(tmp_path: Path) -> None:
    with pytest.raises(MotionMockupError, match="9:16"):
        render_mockup(tmp_path / "missing.json", tmp_path / "out.mp4", width=640, height=1280)


def test_renders_local_image_led_draft_without_uploading_source_assets(tmp_path: Path) -> None:
    from PIL import Image

    brief = {
        "format": "ai-creative-brief/v1",
        "project_id": "mockup-local-images",
        "brand_name": "Sunbeam",
        "product_name": "Sunbeam Cold Brew",
        "product_facts": ["250 ml bottle", "Cold-brew coffee"],
        "facts_approved": True,
        "audience": "People who enjoy a chilled coffee break",
        "cta": "Find your coffee break.",
        "cta_approved": True,
        "duration_seconds": 10,
        "aspect_ratio": "9:16",
        "assets": [
            {
                "asset_id": "product-hero-01",
                "description": "Synthetic local product image fixture",
                "file_name": "hero.png",
                "source": "synthetic test fixture",
                "commercial_use_confirmed": True,
            }
        ],
    }
    brief_path = tmp_path / "brief.json"
    brief_path.write_text(json.dumps(brief), encoding="utf-8")
    pack_dir = tmp_path / "pack"
    build_pack(brief_path, pack_dir)

    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    Image.new("RGB", (320, 480), (120, 70, 40)).save(assets_dir / "hero.png")
    video_path = tmp_path / "image-led.mp4"

    result = render_mockup(
        pack_dir / "creative_pack.json",
        video_path,
        width=360,
        height=640,
        fps=12,
        assets_dir=assets_dir,
    )

    assert result["status"] == "rendered_image_led_motion_graphics_draft"
    assert result["classification"] == "image_led_motion_graphics_draft_not_ai_generated_footage"
    assert result["source_images_used"] == 1
    assert result["ai_generated_footage"] is False
    assert video_path.is_file()
    assert (assets_dir / "hero.png").is_file()


def test_renderer_requires_assets_directory_when_pack_references_image(tmp_path: Path) -> None:
    brief = {
        "format": "ai-creative-brief/v1",
        "project_id": "mockup-local-images-missing",
        "brand_name": "Sunbeam",
        "product_name": "Sunbeam Cold Brew",
        "product_facts": ["250 ml bottle"],
        "facts_approved": True,
        "audience": "Coffee drinkers",
        "cta": "Find your coffee break.",
        "cta_approved": True,
        "duration_seconds": 10,
        "aspect_ratio": "9:16",
        "assets": [
            {
                "asset_id": "product-hero-01",
                "description": "Local image",
                "file_name": "hero.png",
            }
        ],
    }
    brief_path = tmp_path / "brief.json"
    brief_path.write_text(json.dumps(brief), encoding="utf-8")
    pack_dir = tmp_path / "pack"
    build_pack(brief_path, pack_dir)

    with pytest.raises(MotionMockupError, match="pass --assets-dir"):
        render_mockup(pack_dir / "creative_pack.json", tmp_path / "out.mp4", width=360, height=640, fps=12)


def test_renderer_refuses_to_overwrite_existing_cover_frame(tmp_path: Path) -> None:
    brief = {
        "format": "ai-creative-brief/v1",
        "project_id": "mockup-test-cover",
        "brand_name": "Sunbeam",
        "product_name": "Sunbeam Cold Brew",
        "product_facts": ["250 ml bottle"],
        "facts_approved": True,
        "audience": "Coffee drinkers",
        "cta": "Find your coffee break.",
        "cta_approved": True,
        "duration_seconds": 10,
        "aspect_ratio": "9:16",
        "assets": [],
    }
    brief_path = tmp_path / "brief.json"
    brief_path.write_text(json.dumps(brief), encoding="utf-8")
    pack_dir = tmp_path / "pack"
    build_pack(brief_path, pack_dir)

    cover = tmp_path / "existing_cover.png"
    cover.write_bytes(b"keep-cover")
    with pytest.raises(MotionMockupError, match="video or cover frame already exists"):
        render_mockup(pack_dir / "creative_pack.json", tmp_path / "existing.mp4", width=360, height=640, fps=12)
    assert cover.read_bytes() == b"keep-cover"



def test_renderer_rejects_oversized_pack_before_json_parsing(tmp_path: Path) -> None:
    oversized = tmp_path / "oversized.json"
    oversized.write_bytes(b" " * (2 * 1024 * 1024 + 1))
    with pytest.raises(MotionMockupError, match="2 MiB size limit"):
        render_mockup(oversized, tmp_path / "out.mp4", width=360, height=640, fps=12)


def test_renderer_rejects_resolution_above_1080x1920(tmp_path: Path) -> None:
    with pytest.raises(MotionMockupError, match="cannot exceed 1080x1920"):
        render_mockup(
            tmp_path / "not-read-before-resolution-check.json",
            tmp_path / "out.mp4",
            width=1098,
            height=1952,
            fps=12,
        )


@pytest.mark.parametrize("failure_call", [1, 2])
def test_failed_artifact_copy_removes_all_partial_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure_call: int,
) -> None:
    import ai_company.creative_motion_mockup as renderer

    temporary_cover = tmp_path / "temporary-cover.png"
    temporary_video = tmp_path / "temporary-video.mp4"
    cover_destination = tmp_path / "result_cover.png"
    destination = tmp_path / "result.mp4"
    temporary_cover.write_bytes(b"cover-content")
    temporary_video.write_bytes(b"video-content")
    real_copy = renderer.shutil.copyfileobj
    calls = 0

    def fail_during_selected_copy(source, output) -> None:
        nonlocal calls
        calls += 1
        if calls == failure_call:
            output.write(source.read(4))
            raise OSError("simulated mid-copy failure")
        real_copy(source, output)

    monkeypatch.setattr(renderer.shutil, "copyfileobj", fail_during_selected_copy)
    with pytest.raises(OSError, match="simulated mid-copy failure"):
        _publish_artifacts(
            temporary_cover,
            temporary_video,
            cover_destination,
            destination,
        )
    assert not cover_destination.exists()
    assert not destination.exists()


def test_local_image_loading_applies_exif_orientation(tmp_path: Path) -> None:
    from PIL import Image

    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    image = Image.new("RGB", (80, 40))
    for x in range(80):
        for y in range(40):
            image.putpixel((x, y), (255, 0, 0) if x < 40 else (0, 0, 255))
    exif = Image.Exif()
    exif[274] = 6
    image.save(assets_dir / "rotated.jpg", exif=exif, quality=100)

    loaded = _load_local_images(
        {"assets": [{"file_name": "rotated.jpg"}]},
        assets_dir,
        360,
        640,
    )
    top = loaded[0].getpixel((180, 100))
    bottom = loaded[0].getpixel((180, 540))
    assert top[0] > top[2]
    assert bottom[2] > bottom[0]


def test_local_transparent_images_use_a_deterministic_matte(tmp_path: Path) -> None:
    from PIL import Image

    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    image = Image.new("RGBA", (80, 80), (255, 0, 0, 0))
    for x in range(25, 55):
        for y in range(20, 60):
            image.putpixel((x, y), (255, 0, 0, 255))
    image.save(assets_dir / "transparent.png")

    loaded = _load_local_images(
        {"assets": [{"file_name": "transparent.png"}]},
        assets_dir,
        360,
        640,
    )
    assert loaded[0].getpixel((0, 320)) == (24, 36, 32)
    center = loaded[0].getpixel((180, 320))
    assert center[0] > center[1] and center[0] > center[2]



def test_renderer_wraps_long_but_allowed_product_copy_without_clipping() -> None:
    from ai_company.creative_motion_mockup import _draw_frame

    brief = {
        "brand_name": "North Shore Workshop",
        "product_name": "Handmade Ceramic Travel Mug",
        "cta": "Discover the everyday collection",
        "product_facts": ["Made for daily use"],
    }
    frame = _draw_frame(brief, 0, 120, 360, 640, 12, [])
    assert len(frame) == 360 * 640 * 3



def test_font_is_reduced_until_long_supported_copy_fits_safe_width() -> None:
    from PIL import Image, ImageDraw, ImageFont

    canvas = Image.new("RGB", (360, 640))
    draw = ImageDraw.Draw(canvas)
    text = "Discover the everyday collection today"
    fitted = _fit_font_to_width(draw, text, ImageFont.load_default(size=68), 360 * 0.84)
    assert draw.textlength(text, font=fitted) <= 360 * 0.84
