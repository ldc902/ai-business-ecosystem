from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai_company.creative_pack import build_pack
from ai_company.creative_motion_mockup import (
    MotionMockupError,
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
