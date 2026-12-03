from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from ai_company.creative_pack import (
    CreativePackError,
    _safe_csv_cell,
    build_pack,
)


def write_brief(tmp_path: Path, **overrides: object) -> Path:
    brief = {
        "format": "ai-creative-brief/v1",
        "project_id": "sunbeam-demo-001",
        "brand_name": "Sunbeam",
        "product_name": "Sunbeam Cold Brew",
        "product_facts": ["250 ml bottle", "Cold-brew coffee"],
        "facts_approved": True,
        "audience": "People who enjoy a chilled coffee break",
        "platform": "Instagram Reels",
        "goal": "Introduce the product",
        "offer": "No offer",
        "cta": "Find your coffee break.",
        "cta_approved": True,
        "duration_seconds": 15,
        "aspect_ratio": "9:16",
        "language": "en",
        "brand_tone": ["calm", "bright", "friendly"],
        "assets": [],
    }
    brief.update(overrides)
    path = tmp_path / "brief.json"
    path.write_text(json.dumps(brief, ensure_ascii=False), encoding="utf-8")
    return path


def test_builds_cross_platform_text_pack_without_media_or_provider_calls(tmp_path: Path) -> None:
    brief = write_brief(tmp_path)
    out = tmp_path / "pack"
    result = build_pack(brief, out)

    assert result["status"] == "concept_pack_requires_human_review"
    assert result["media_generated"] is False
    assert result["mp4_rendered"] is False
    assert result["external_provider_calls"] is False
    assert result["external_cost"] == 0
    assert set(result["files"]) == {
        "README.md", "captions.srt", "creative_pack.json", "generation_prompts.md",
        "caption_copy.md", "cover_frame.md", "quality_checklist.md", "rights_manifest.csv",
        "script.md", "storyboard.csv",
    }
    pack = json.loads((out / "creative_pack.json").read_text(encoding="utf-8"))
    assert len(pack["hook_options"]) == 2
    assert len(pack["storyboard"]) == 4
    assert pack["storyboard"][-1]["end_ms"] == 15_000
    assert "Find your coffee break." in (out / "captions.srt").read_text(encoding="utf-8")
    assert (out / "caption_copy.md").read_text(encoding="utf-8").splitlines()[0] == "# Suggested post caption — Sunbeam Cold Brew"
    assert (out / "cover_frame.md").read_text(encoding="utf-8").splitlines()[0] == "# Cover-frame copy — Sunbeam Cold Brew"



def test_does_not_overwrite_existing_output_directory(tmp_path: Path) -> None:
    brief = write_brief(tmp_path)
    out = tmp_path / "existing"
    out.mkdir()
    marker = out / "keep.txt"
    marker.write_text("keep", encoding="utf-8")

    with pytest.raises(CreativePackError, match="already exists"):
        build_pack(brief, out)

    assert marker.read_text(encoding="utf-8") == "keep"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("facts_approved", False, "facts_approved"),
        ("cta_approved", False, "cta_approved"),
        ("aspect_ratio", "16:9", "only 9:16"),
        ("duration_seconds", 30, "10 through 20"),
        ("unknown_field", "surprise", "Unsupported brief fields"),
    ],
)
def test_rejects_unapproved_or_unsupported_brief_values(
    tmp_path: Path, field: str, value: object, message: str
) -> None:
    brief = write_brief(tmp_path, **{field: value})
    with pytest.raises(CreativePackError, match=message):
        build_pack(brief, tmp_path / "out")


def test_rejects_person_or_voice_without_permission(tmp_path: Path) -> None:
    asset = {
        "asset_id": "portrait-01",
        "description": "Person in a product testimonial clip",
        "likeness_or_voice_present": True,
        "likeness_permission_confirmed": False,
    }
    brief = write_brief(tmp_path, assets=[asset])
    with pytest.raises(CreativePackError, match="without confirmed permission"):
        build_pack(brief, tmp_path / "out")


def test_unverified_asset_rights_are_marked_for_human_review(tmp_path: Path) -> None:
    asset = {
        "asset_id": "product-photo-01",
        "description": "Buyer-supplied product photo",
        "commercial_use_confirmed": False,
    }
    brief = write_brief(tmp_path, assets=[asset])
    out = tmp_path / "out"
    build_pack(brief, out)

    with (out / "rights_manifest.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["commercial_use_status"] == "not_confirmed"
    assert rows[0]["decision"] == "human_rights_review_required"


def test_csv_cells_are_safe_from_spreadsheet_formula_execution() -> None:
    assert _safe_csv_cell("=1+1") == "'=1+1"
    assert _safe_csv_cell("  @SUM(A1:A2)") == "'  @SUM(A1:A2)"
    assert _safe_csv_cell("ordinary text") == "ordinary text"
    assert _safe_csv_cell(123) == 123


def test_rejects_long_number_and_credential_patterns(tmp_path: Path) -> None:
    brief = write_brief(tmp_path, goal="Call me at 12345678901")
    with pytest.raises(CreativePackError, match="Sensitive credential"):
        build_pack(brief, tmp_path / "out")


def test_rejects_invalid_json_and_does_not_create_output(tmp_path: Path) -> None:
    brief = tmp_path / "bad.json"
    brief.write_text("{broken", encoding="utf-8")
    out = tmp_path / "out"

    with pytest.raises(CreativePackError, match="valid UTF-8 JSON"):
        build_pack(brief, out)

    assert not out.exists()


def test_rejects_multiline_text_that_could_break_generated_documents(tmp_path: Path) -> None:
    brief = write_brief(tmp_path, product_name="Product" + chr(10) + "Injected heading")
    with pytest.raises(CreativePackError, match="single line"):
        build_pack(brief, tmp_path / "out")


def test_rejects_unsafe_local_asset_filename(tmp_path: Path) -> None:
    asset = {
        "asset_id": "product-image-01",
        "description": "Buyer-supplied product image",
        "file_name": "../outside.png",
    }
    brief = write_brief(tmp_path, assets=[asset])
    with pytest.raises(CreativePackError, match="simple PNG, JPEG or WebP filename"):
        build_pack(brief, tmp_path / "out")


def test_records_local_asset_filename_without_copying_customer_media(tmp_path: Path) -> None:
    asset = {
        "asset_id": "product-image-01",
        "description": "Buyer-supplied product image",
        "file_name": "product-hero.png",
        "source": "buyer-supplied",
        "commercial_use_confirmed": False,
    }
    brief = write_brief(tmp_path, assets=[asset])
    out = tmp_path / "pack"
    build_pack(brief, out)

    pack = json.loads((out / "creative_pack.json").read_text(encoding="utf-8"))
    assert pack["brief"]["assets"][0]["file_name"] == "product-hero.png"
    with (out / "rights_manifest.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["asset_file_name"] == "product-hero.png"
    assert not (out / "product-hero.png").exists()



def test_rejects_more_than_four_renderable_images_at_brief_preflight(tmp_path: Path) -> None:
    assets = [
        {
            "asset_id": f"product-image-{index:02d}",
            "description": "Buyer-supplied product image",
            "file_name": f"image-{index:02d}.png",
        }
        for index in range(1, 6)
    ]
    brief = write_brief(tmp_path, assets=assets)
    with pytest.raises(CreativePackError, match="At most 4 local image files"):
        build_pack(brief, tmp_path / "out")


def test_escapes_pipes_in_markdown_storyboard_cells(tmp_path: Path) -> None:
    brief = write_brief(tmp_path, product_name="Tea | Cup", cta="Shop | Today")
    out = tmp_path / "pack"
    build_pack(brief, out)
    script = (out / "script.md").read_text(encoding="utf-8")
    assert "Tea \\| Cup" in script
    assert "Shop \\| Today" in script



def test_rejects_non_english_locale_until_localization_is_implemented(tmp_path: Path) -> None:
    brief = write_brief(tmp_path, language="vi")
    with pytest.raises(CreativePackError, match="English briefs only"):
        build_pack(brief, tmp_path / "out")


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("brand_name", "B" * 35, "brand_name.*34 characters"),
        ("product_name", "P" * 35, "product_name.*34 characters"),
        ("cta", "C" * 43, "cta.*42 characters"),
    ],
)
def test_rejects_unreadable_display_copy_limits(
    tmp_path: Path, field: str, value: str, message: str
) -> None:
    brief = write_brief(tmp_path, **{field: value})
    with pytest.raises(CreativePackError, match=message):
        build_pack(brief, tmp_path / "out")


def test_rejects_long_first_fact_used_in_timed_subtitle(tmp_path: Path) -> None:
    brief = write_brief(tmp_path, product_facts=["F" * 43, "Another approved fact"])
    with pytest.raises(CreativePackError, match="first product fact.*42 characters"):
        build_pack(brief, tmp_path / "out")


def test_subtitles_use_one_concise_approved_fact_not_all_facts(tmp_path: Path) -> None:
    brief = write_brief(tmp_path, product_facts=["Small-batch roasted", "Second detailed fact"])
    out = tmp_path / "pack"
    build_pack(brief, out)
    captions = (out / "captions.srt").read_text(encoding="utf-8")
    assert "Small-batch roasted" in captions
    assert "Second detailed fact" not in captions
    script = (out / "script.md").read_text(encoding="utf-8")
    assert "Second detailed fact" in script
