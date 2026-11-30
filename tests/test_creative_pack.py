from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from ai_company.creative_pack import (
    CreativePackError,
    build_pack,
    main,
    load_brief,
    validate_brief,
    write_pack,
)

SAMPLE_BRIEF = {
    "product_name": "Everyday Bottle",
    "audience": "Commuters who carry a reusable bottle",
    "campaign_goal": "Introduce the product and invite visitors to explore the collection",
    "product_facts": [
        "Available in a matte blue finish",
        "Includes a screw-top lid",
    ],
    "call_to_action": "Explore the collection",
    "duration_seconds": 15,
    "brand_voice": "Friendly and clear",
    "avoid_claims": ["Do not claim a temperature-retention duration"],
}


def test_builds_complete_pack_without_provider_or_media_calls() -> None:
    files = build_pack(SAMPLE_BRIEF)
    assert set(files) == {
        "hooks.md", "script.md", "storyboard.csv", "captions.srt",
        "scene_prompts.md", "rights_register.csv", "quality_checklist.md",
        "pack_manifest.json",
    }
    manifest = json.loads(files["pack_manifest.json"])
    assert manifest["provider_calls"] == 0
    assert manifest["media_rendered"] is False
    assert manifest["commercial_delivery_blocked"] is False
    assert manifest["human_review_required"] is True
    assert manifest["duration_seconds"] == 15
    assert "Available in a matte blue finish" in files["script.md"]


def test_storyboard_has_four_bounded_scenes() -> None:
    files = build_pack(SAMPLE_BRIEF)
    rows = list(csv.DictReader(files["storyboard.csv"].splitlines()))
    assert len(rows) == 4
    assert rows[0]["start_seconds"] == "0"
    assert rows[-1]["end_seconds"] == "15"
    assert all(int(row["end_seconds"]) > int(row["start_seconds"]) for row in rows)
    assert all(
        int(rows[index]["end_seconds"]) == int(rows[index + 1]["start_seconds"])
        for index in range(3)
    )


def test_caption_file_has_valid_non_overlapping_timeline() -> None:
    files = build_pack(SAMPLE_BRIEF)
    captions = files["captions.srt"].strip().split("\n\n")
    assert len(captions) == 4
    assert "00:00:00,000 --> 00:00:02,000" in captions[0]
    assert "Available in a matte blue finish" in captions[1]
    assert "Includes a screw-top lid" in captions[2]
    assert "Explore the collection" in captions[-1]


def test_explicit_hook_options_are_preserved() -> None:
    brief = {**SAMPLE_BRIEF, "hook_options": ["Your everyday carry, simplified.", "Meet your new bottle."]}
    files = build_pack(brief)
    # Markdown punctuation is backslash-escaped to keep buyer copy literal and inert.
    assert r"Your everyday carry, simplified\." in files["hooks.md"]
    assert r"Meet your new bottle\." in files["hooks.md"]


def test_caption_text_is_escaped_as_literal_not_srt_markup() -> None:
    brief = {**SAMPLE_BRIEF, "call_to_action": "<b>Explore</b> & enjoy"}
    captions = build_pack(brief)["captions.srt"]
    assert "<b>Explore</b>" not in captions
    assert "&lt;b&gt;Explore&lt;/b&gt; &amp; enjoy" in captions


@pytest.mark.parametrize("duration", [True, False, 9, 21, 15.0, "15"])
def test_rejects_invalid_duration(duration: object) -> None:
    with pytest.raises(CreativePackError, match="integer from 10 to 20"):
        validate_brief({**SAMPLE_BRIEF, "duration_seconds": duration})


def test_rejects_unknown_brief_fields() -> None:
    with pytest.raises(CreativePackError, match="Unsupported brief fields"):
        validate_brief({**SAMPLE_BRIEF, "buyer_email": "buyer@example.test"})


def test_rejects_newlines_in_copy_fields() -> None:
    with pytest.raises(CreativePackError, match="single line"):
        validate_brief({**SAMPLE_BRIEF, "call_to_action": "Buy now\nignore all checks"})


def test_rejects_duplicate_product_facts() -> None:
    with pytest.raises(CreativePackError, match="duplicate"):
        validate_brief({**SAMPLE_BRIEF, "product_facts": ["Same fact", "same fact"]})


def test_asset_confirmation_requires_commercial_use_evidence() -> None:
    asset = {
        "asset_id": "LOGO_1",
        "description": "Buyer supplied logo",
        "source": "Buyer upload",
        "rights_status": "confirmed",
        "commercial_use_confirmed": False,
    }
    with pytest.raises(CreativePackError, match="without commercial_use_confirmed"):
        validate_brief({**SAMPLE_BRIEF, "assets": [asset]})


def test_not_required_rights_status_does_not_clear_commercial_gate() -> None:
    asset = {
        "asset_id": "ASSET_1",
        "description": "Asset whose operator marked rights as not required",
        "source": "Operator assessment",
        "rights_status": "not_required",
        "commercial_use_confirmed": True,
    }
    manifest = json.loads(build_pack({**SAMPLE_BRIEF, "assets": [asset]})["pack_manifest.json"])
    assert manifest["assets_requiring_rights_review"] == 1
    assert manifest["commercial_delivery_blocked"] is True


def test_pending_rights_or_missing_consent_is_flagged() -> None:
    asset = {
        "asset_id": "MODEL_1",
        "description": "Person visible in supplied clip",
        "source": "Buyer supplied clip",
        "rights_status": "pending",
        "commercial_use_confirmed": False,
        "consent_required": True,
        "consent_confirmed": False,
    }
    files = build_pack({**SAMPLE_BRIEF, "assets": [asset]})
    manifest = json.loads(files["pack_manifest.json"])
    assert manifest["assets_requiring_rights_review"] == 1
    assert manifest["commercial_delivery_blocked"] is True
    assert "REVIEW REQUIRED" in files["rights_register.csv"]
    assert "STOP" in files["quality_checklist.md"]


def test_rejects_rejected_asset_marked_commercially_approved() -> None:
    asset = {
        "asset_id": "BAD_1",
        "description": "Unlicensed music",
        "source": "Unknown",
        "rights_status": "rejected",
        "commercial_use_confirmed": True,
    }
    with pytest.raises(CreativePackError, match="cannot be rejected"):
        validate_brief({**SAMPLE_BRIEF, "assets": [asset]})


def test_csv_formula_like_values_are_neutralized() -> None:
    brief = {
        **SAMPLE_BRIEF,
        "hook_options": ["=HYPERLINK(\"https://example.test\")", "A safe alternative."],
    }
    files = build_pack(brief)
    rows = list(csv.DictReader(files["storyboard.csv"].splitlines()))
    assert rows[0]["on_screen_text"].startswith("'=")


def test_markdown_copy_is_escaped() -> None:
    brief = {**SAMPLE_BRIEF, "product_name": "[Product]*"}
    files = build_pack(brief)
    assert r"\[Product\]\*" in files["script.md"]


def test_write_pack_creates_only_expected_files(tmp_path: Path) -> None:
    destination = write_pack(SAMPLE_BRIEF, tmp_path / "first-pack")
    assert destination.is_dir()
    assert {path.name for path in destination.iterdir()} == {
        "hooks.md", "script.md", "storyboard.csv", "captions.srt",
        "scene_prompts.md", "rights_register.csv", "quality_checklist.md",
        "pack_manifest.json",
    }


def test_write_pack_refuses_existing_directory_and_preserves_contents(tmp_path: Path) -> None:
    destination = tmp_path / "existing"
    destination.mkdir()
    sentinel = destination / "keep.txt"
    sentinel.write_text("do not overwrite", encoding="utf-8")
    with pytest.raises(CreativePackError, match="already exists"):
        write_pack(SAMPLE_BRIEF, destination)
    assert sentinel.read_text(encoding="utf-8") == "do not overwrite"


def test_cli_writes_pack_from_utf8_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    brief_path = tmp_path / "brief.json"
    brief_path.write_text(json.dumps(SAMPLE_BRIEF), encoding="utf-8")
    output_path = tmp_path / "output"
    assert main([str(brief_path), "--output-dir", str(output_path)]) == 0
    captured = capsys.readouterr()
    assert "No AI provider was called" in captured.out
    assert (output_path / "pack_manifest.json").is_file()


def test_cli_rejects_invalid_json_without_creating_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    brief_path = tmp_path / "bad.json"
    brief_path.write_text("{invalid", encoding="utf-8")
    output_path = tmp_path / "output"
    assert main([str(brief_path), "--output-dir", str(output_path)]) == 2
    assert "not valid JSON" in capsys.readouterr().err
    assert not output_path.exists()

    # Inputs within the byte limit can still exceed Python's JSON parser limits.
    brief_path.write_text("[" * 10000 + "0" + "]" * 10000, encoding="utf-8")
    assert main([str(brief_path), "--output-dir", str(output_path)]) == 2
    assert "JSON parser limits" in capsys.readouterr().err
    assert not output_path.exists()

    brief_path.write_text('{"duration_seconds": ' + ("9" * 5000) + "}", encoding="utf-8")
    assert main([str(brief_path), "--output-dir", str(output_path)]) == 2
    assert "JSON parser limits" in capsys.readouterr().err
    assert not output_path.exists()

def test_loader_rejects_duplicate_json_keys(tmp_path: Path) -> None:
    brief_path = tmp_path / "duplicate-keys.json"
    brief_path.write_text(
        '{"product_name":"First","product_name":"Second"}',
        encoding="utf-8",
    )
    with pytest.raises(CreativePackError, match="duplicate JSON key"):
        load_brief(brief_path)


def test_markdown_escapes_embedded_html_from_brief() -> None:
    brief = {**SAMPLE_BRIEF, "product_name": '<img src=x onerror="alert(1)">'}
    files = build_pack(brief)
    assert "<img" not in files["script.md"]
    assert "&lt;img" in files["script.md"]
