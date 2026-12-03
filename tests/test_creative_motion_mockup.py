from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai_company.creative_pack import build_pack
from ai_company.creative_motion_mockup import (
    MotionMockupError,
    _fit_font_to_width,
    _load_local_images,
    _load_pack,
    _publish_artifacts,
    _scene_copy,
    _scene_image_index,
    _verify_video_output,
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



def test_procedural_disclaimer_badge_has_contrast_on_light_scenes() -> None:
    from PIL import Image
    from ai_company.creative_motion_mockup import _draw_frame

    brief = {
        "brand_name": "Sunbeam",
        "product_name": "Sunbeam Cold Brew",
        "cta": "Find your coffee break.",
        "product_facts": ["250 ml bottle"],
    }
    frame = _draw_frame(brief, 120, 360, 540, 960, 24, [])
    image = Image.frombytes("RGB", (540, 960), frame)

    # This point is inside the badge's dark background but outside its text.
    red, green, blue = image.getpixel((70, 86))
    assert red < 180
    assert green < 180
    assert blue < 160


@pytest.mark.parametrize("frame_index", [120, 216])
def test_image_led_scene_copy_panel_contrasts_with_bright_source_stills(
    frame_index: int,
) -> None:
    from PIL import Image
    from ai_company.creative_motion_mockup import _draw_frame

    brief = {
        "brand_name": "Sunbeam",
        "product_name": "Sunbeam Cold Brew",
        "product_facts": ["250 ml bottle"],
        "cta": "Find your coffee break.",
    }
    bright_still = Image.new("RGB", (540, 960), (225, 235, 220))
    frame = _draw_frame(
        brief,
        frame_index,
        360,
        540,
        960,
        24,
        [bright_still],
    )
    rendered = Image.frombytes("RGB", (540, 960), frame)
    # A point inside the panel but outside the text must remain dark enough
    # for the white scene heading and supporting copy to meet strong contrast.
    red, green, blue = rendered.getpixel((70, 200))
    assert max(red, green, blue) < 140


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


@pytest.mark.parametrize(
    ("width", "height", "fps"),
    [
        (360.0, 640, 12),
        (360, 640.0, 12),
        (360, 640, 12.0),
        (True, 640, 12),
        (360, False, 12),
        (360, 640, True),
        ("360", 640, 12),
    ],
)
def test_renderer_rejects_non_integer_public_arguments_before_filesystem_side_effects(
    tmp_path: Path,
    width: object,
    height: object,
    fps: object,
) -> None:
    output_dir = tmp_path / "must-not-be-created"
    with pytest.raises(MotionMockupError, match="must be an integer"):
        render_mockup(
            tmp_path / "missing-pack.json",
            output_dir / "result.mp4",
            width=width,  # type: ignore[arg-type]
            height=height,  # type: ignore[arg-type]
            fps=fps,  # type: ignore[arg-type]
        )
    assert not output_dir.exists()


def test_video_verification_rejects_exactly_one_missing_frame() -> None:
    expected_frames = 10 * 24
    with pytest.raises(MotionMockupError, match="duration/frame verification"):
        _verify_video_output(
            expected_frames - 1,
            10 - (1 / 24),
            expected_frames,
            10,
            24,
        )


def test_video_verification_rejects_extra_encoded_frame() -> None:
    expected_frames = 10 * 24
    with pytest.raises(MotionMockupError, match="duration/frame verification"):
        _verify_video_output(expected_frames + 1, 10, expected_frames, 10, 24)


def _write_minimal_pack_for_renderer(tmp_path: Path) -> Path:
    brief = {
        "format": "ai-creative-brief/v1",
        "project_id": "pack-validation-test",
        "brand_name": "North Shore",
        "product_name": "Travel Mug",
        "product_facts": ["Made for daily use"],
        "facts_approved": True,
        "audience": "Commuters",
        "cta": "Explore the collection",
        "cta_approved": True,
        "duration_seconds": 10,
        "aspect_ratio": "9:16",
        "assets": [],
    }
    brief_path = tmp_path / "brief.json"
    brief_path.write_text(json.dumps(brief), encoding="utf-8")
    pack_dir = tmp_path / "pack"
    build_pack(brief_path, pack_dir)
    return pack_dir / "creative_pack.json"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("product_name", 123, "product_name"),
        ("brand_name", None, "brand_name"),
        ("cta", ["not", "text"], "cta"),
        ("product_facts", "a single string", "product_facts"),
        ("product_facts", [None], "product_facts"),
        ("product_name", "unsafe\nname", "product_name"),
        ("product_facts", ["unsafe\nfact"], "product_facts"),
    ],
)
def test_pack_loader_rejects_malformed_renderer_fields(
    tmp_path: Path,
    field: str,
    value: object,
    message: str,
) -> None:
    pack_path = _write_minimal_pack_for_renderer(tmp_path)
    payload = json.loads(pack_path.read_text(encoding="utf-8"))
    payload["brief"][field] = value
    pack_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(MotionMockupError, match=message):
        _load_pack(pack_path)


def test_pack_loader_accepts_exact_text_and_fact_count_limits(tmp_path: Path) -> None:
    pack_path = _write_minimal_pack_for_renderer(tmp_path)
    payload = json.loads(pack_path.read_text(encoding="utf-8"))
    payload["brief"]["product_name"] = "P" * 600
    payload["brief"]["brand_name"] = "B" * 600
    payload["brief"]["cta"] = "C" * 600
    payload["brief"]["product_facts"] = [f"Fact {index}" for index in range(1, 13)]
    pack_path.write_text(json.dumps(payload), encoding="utf-8")

    loaded = _load_pack(pack_path)

    assert len(loaded["product_name"]) == 600
    assert len(loaded["brand_name"]) == 600
    assert len(loaded["cta"]) == 600
    assert len(loaded["product_facts"]) == 12


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("product_name", "P" * 601, "product_name"),
        ("brand_name", "B" * 601, "brand_name"),
        ("cta", "C" * 601, "cta"),
        ("product_facts", [f"Fact {index}" for index in range(1, 14)], "product_facts"),
    ],
)
def test_pack_loader_rejects_text_or_fact_count_over_renderer_limit(
    tmp_path: Path,
    field: str,
    value: object,
    message: str,
) -> None:
    pack_path = _write_minimal_pack_for_renderer(tmp_path)
    payload = json.loads(pack_path.read_text(encoding="utf-8"))
    payload["brief"][field] = value
    pack_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(MotionMockupError, match=message):
        _load_pack(pack_path)


@pytest.mark.parametrize(
    "assets",
    [
        [None],
        [{"asset_id": "asset-1"}],
        [{"asset_id": "asset-1", "file_name": 42}],
        [{"asset_id": "asset-1", "file_name": "../escape.png"}],
        [{"asset_id": "asset-1", "file_name": "bad.svg"}],
    ],
)
def test_pack_loader_rejects_malformed_asset_rows(tmp_path: Path, assets: list[object]) -> None:
    pack_path = _write_minimal_pack_for_renderer(tmp_path)
    payload = json.loads(pack_path.read_text(encoding="utf-8"))
    payload["brief"]["assets"] = assets
    pack_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(MotionMockupError, match="asset"):
        _load_pack(pack_path)


def test_metadata_only_asset_with_empty_filename_is_allowed(tmp_path: Path) -> None:
    pack_path = _write_minimal_pack_for_renderer(tmp_path)
    payload = json.loads(pack_path.read_text(encoding="utf-8"))
    payload["brief"]["assets"] = [{"asset_id": "metadata-only", "file_name": ""}]
    pack_path.write_text(json.dumps(payload), encoding="utf-8")
    assert _load_pack(pack_path)["assets"][0]["file_name"] == ""
    assert _load_local_images(_load_pack(pack_path), None, 360, 640) == []


def test_local_image_loader_rejects_non_object_asset_rows() -> None:
    with pytest.raises(MotionMockupError, match="asset 1 must be an object"):
        _load_local_images({"assets": [None]}, None, 360, 640)


def test_local_image_loader_rejects_mismatched_decoded_format(tmp_path: Path) -> None:
    from PIL import Image

    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    Image.new("RGB", (20, 20), (20, 40, 60)).save(assets_dir / "actual.jpg", format="JPEG")
    (assets_dir / "mismatch.png").write_bytes((assets_dir / "actual.jpg").read_bytes())
    with pytest.raises(MotionMockupError, match="does not match"):
        _load_local_images({"assets": [{"file_name": "mismatch.png"}]}, assets_dir, 360, 640)


def test_local_image_loader_rejects_png_bytes_named_jpeg(tmp_path: Path) -> None:
    from PIL import Image

    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    Image.new("RGB", (20, 20), (20, 40, 60)).save(assets_dir / "actual.png", format="PNG")
    (assets_dir / "mismatch.jpg").write_bytes((assets_dir / "actual.png").read_bytes())

    with pytest.raises(MotionMockupError, match="does not match"):
        _load_local_images({"assets": [{"file_name": "mismatch.jpg"}]}, assets_dir, 360, 640)


def test_local_image_loader_rejects_oversized_image_before_decode(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PIL import Image
    import ai_company.creative_motion_mockup as renderer

    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    Image.new("RGB", (10, 10), (20, 40, 60)).save(assets_dir / "large.png")
    monkeypatch.setattr(renderer, "MAX_LOCAL_IMAGE_PIXELS", 99)

    def fail_if_decoded(self, *args, **kwargs):
        raise AssertionError("oversized image was decoded before the pixel cap check")

    monkeypatch.setattr(Image.Image, "load", fail_if_decoded)
    with pytest.raises(MotionMockupError, match="pixel limit"):
        _load_local_images({"assets": [{"file_name": "large.png"}]}, assets_dir, 360, 640)


def test_local_image_loader_accepts_image_exactly_at_pixel_cap(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PIL import Image
    import ai_company.creative_motion_mockup as renderer

    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    Image.new("RGB", (10, 10), (20, 40, 60)).save(assets_dir / "exact.png")
    monkeypatch.setattr(renderer, "MAX_LOCAL_IMAGE_PIXELS", 100)
    loaded = _load_local_images({"assets": [{"file_name": "exact.png"}]}, assets_dir, 360, 640)
    assert len(loaded) == 1
    assert loaded[0].size == (360, 640)


def test_local_image_loader_rejects_animated_webp(tmp_path: Path) -> None:
    from PIL import Image, features

    if not features.check("webp_anim"):
        pytest.skip("Pillow was built without animated WebP support")
    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    first = Image.new("RGB", (20, 20), (20, 40, 60))
    second = Image.new("RGB", (20, 20), (60, 40, 20))
    try:
        first.save(
            assets_dir / "animated.webp",
            format="WEBP",
            save_all=True,
            append_images=[second],
            duration=100,
            loop=0,
        )
    except OSError:
        pytest.skip("Pillow could not encode an animated WebP fixture")
    with pytest.raises(MotionMockupError, match="single-frame still"):
        _load_local_images(
            {"assets": [{"file_name": "animated.webp"}]},
            assets_dir,
            360,
            640,
        )


def test_font_fit_fails_when_text_cannot_fit_at_minimum_size() -> None:
    from PIL import Image, ImageDraw, ImageFont

    canvas = Image.new("RGB", (360, 640))
    draw = ImageDraw.Draw(canvas)
    with pytest.raises(MotionMockupError, match="minimum readable font size"):
        _fit_font_to_width(draw, "Very long product text " * 100, ImageFont.load_default(size=12), 100)

@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("brand_name", "Café Company"),
        ("product_name", "München Mug"),
        ("cta", "Discover crème brûlée"),
        ("product_facts", ["Made in Đà Nẵng"]),
    ],
)
def test_pack_loader_rejects_non_ascii_display_copy_for_preview_font(
    tmp_path: Path,
    field: str,
    value: object,
) -> None:
    pack_path = _write_minimal_pack_for_renderer(tmp_path)
    payload = json.loads(pack_path.read_text(encoding="utf-8"))
    payload["brief"][field] = value
    pack_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(MotionMockupError, match="printable basic ASCII"):
        _load_pack(pack_path)
