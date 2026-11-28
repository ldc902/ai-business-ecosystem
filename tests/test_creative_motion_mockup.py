from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai_company.creative_pack import build_pack
from ai_company.creative_motion_mockup import MotionMockupError, render_mockup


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
    assert result["classification"] == "motion_graphics_mockup_not_ai_generated_footage"
    assert result["ai_generated_footage"] is False
    assert result["external_provider_calls"] is False
    assert result["external_cost"] == 0
    assert result["width"] == 360
    assert result["height"] == 640
    assert result["duration_seconds"] == pytest.approx(10, abs=1 / 12)
    assert video_path.stat().st_size > 1_000
    assert video_path.read_bytes()[4:8] == b"ftyp"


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
        render_mockup(tmp_path / "missing.json", tmp_path / "out.mp4", width=640, height=360)
