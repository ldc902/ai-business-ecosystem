from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = ROOT / "products" / "ai-shortform-ad-studio" / "creative_pack.py"
EXAMPLE_PATH = (
    ROOT / "products" / "ai-shortform-ad-studio" / "examples" / "sunbeam_cold_brew.json"
)

SPEC = importlib.util.spec_from_file_location("ai_shortform_creative_pack", TOOL_PATH)
assert SPEC is not None and SPEC.loader is not None
creative_pack = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(creative_pack)


def valid_brief() -> dict:
    return json.loads(EXAMPLE_PATH.read_text(encoding="utf-8"))


def test_fictional_sample_validates_and_is_explicitly_noncommercial():
    brief = creative_pack.load_brief(EXAMPLE_PATH)
    outputs = creative_pack.build_outputs(brief)

    assert brief["project_id"] == "sunbeam-cold-brew-demo"
    assert len(brief["scenes"]) == 4
    rights = json.loads(outputs["rights_manifest.json"])
    manifest = json.loads(outputs["package_manifest.json"])

    assert rights["status"] == "blocked_pending_rights_review"
    assert rights["production_authorized"] is False
    assert manifest["rendered_media"] == []
    assert "No model call" in outputs["generation_prompts.md"].decode("utf-8")


def test_builds_timecoded_srt_and_csv_rows():
    brief = creative_pack.validate_brief(valid_brief())
    outputs = creative_pack.build_outputs(brief)

    srt = outputs["captions.srt"].decode("utf-8")
    shot_list = outputs["shot_list.csv"].decode("utf-8")

    assert "00:00:00,000 --> 00:00:02,500" in srt
    assert "00:00:10,500 --> 00:00:15,000" in srt
    assert "Coffee break, meet your chill." in srt
    assert "generation_prompt" in shot_list
    assert shot_list.count("\n") == 5


def test_rights_clear_requires_generator_terms_and_each_asset():
    brief = valid_brief()
    brief["generation_tool"] = {
        "name": "Example Video Tool",
        "plan": "Commercial plan",
        "terms_url": "https://example.com/terms",
        "commercial_use_confirmed": True,
        "verified_on": "2026-11-30",
    }
    brief["assets"] = [{
        "asset_id": "approved-bottle",
        "asset_type": "image",
        "source": "Owner-provided licensed image",
        "rights_holder": "Brand owner",
        "license": "Written commercial permission",
        "commercial_use_confirmed": True,
        "permission_evidence": "signed-brief-2026-11-30",
        "allowed_platforms": ["tiktok", "instagram_reels", "youtube_shorts"],
    }]

    normalized = creative_pack.validate_brief(brief)
    rights = json.loads(creative_pack.build_outputs(normalized)["rights_manifest.json"])

    assert rights["status"] == "cleared_for_human_review"
    assert rights["production_authorized"] is False
    assert "human approval" in rights["reason"].lower()


def test_rights_remain_blocked_when_asset_restricts_destination():
    brief = valid_brief()
    brief["generation_tool"] = {
        "name": "Example Video Tool",
        "plan": "Commercial plan",
        "terms_url": "https://example.com/terms",
        "commercial_use_confirmed": True,
        "verified_on": "2026-11-30",
    }
    brief["assets"] = [{
        "asset_id": "approved-bottle",
        "asset_type": "image",
        "source": "Owner-provided licensed image",
        "rights_holder": "Brand owner",
        "license": "TikTok only",
        "commercial_use_confirmed": True,
        "permission_evidence": "signed-brief-2026-11-30",
        "allowed_platforms": ["tiktok"],
    }]

    normalized = creative_pack.validate_brief(brief)
    rights = json.loads(creative_pack.build_outputs(normalized)["rights_manifest.json"])
    assert rights["status"] == "blocked_pending_rights_review"


@pytest.mark.parametrize(
    ("mutator", "message"),
    [
        (lambda brief: brief.update(project_id="../escape"), "URL-safe slug"),
        (lambda brief: brief.update(duration_seconds=21), "between 10 and 20"),
        (lambda brief: brief.update(hook_options=[
            "Coffee break, meet your chill.",
            "An unapproved third hook.",
        ]), "approved_copy"),
        (lambda brief: brief["scenes"][1].update(start_seconds=2), "cannot have gaps"),
        (lambda brief: brief["scenes"][-1].update(end_seconds=14), "end exactly"),
        (lambda brief: brief["scenes"][0].update(on_screen_copy="Unapproved claim"), "approved_copy"),
        (lambda brief: brief.update(unexpected_field="not accepted"), "unsupported fields"),
    ],
)
def test_invalid_briefs_fail_closed(mutator, message):
    brief = valid_brief()
    mutator(brief)
    with pytest.raises(creative_pack.CreativePackError, match=message):
        creative_pack.validate_brief(brief)


def test_duplicate_asset_ids_are_rejected():
    brief = valid_brief()
    asset = {
        "asset_id": "same-asset",
        "asset_type": "image",
        "source": "licensed asset",
        "rights_holder": "Brand owner",
        "license": "Commercial license",
        "commercial_use_confirmed": True,
        "permission_evidence": "evidence-1",
        "allowed_platforms": ["tiktok", "instagram_reels", "youtube_shorts"],
    }
    brief["assets"] = [asset, {**asset}]
    with pytest.raises(creative_pack.CreativePackError, match="asset_id values must be unique"):
        creative_pack.validate_brief(brief)


def test_buyer_supplied_music_requires_a_cleared_audio_asset():
    brief = valid_brief()
    brief["music_policy"] = "buyer_supplied_licensed"
    with pytest.raises(creative_pack.CreativePackError, match="audio asset"):
        creative_pack.validate_brief(brief)


def test_write_pack_refuses_to_overwrite_existing_directory(tmp_path):
    brief = creative_pack.validate_brief(valid_brief())
    outputs = creative_pack.build_outputs(brief)
    output = tmp_path / "existing-pack"
    output.mkdir()
    (output / "keep.txt").write_text("unchanged", encoding="utf-8")

    with pytest.raises(creative_pack.CreativePackError, match="refusing to overwrite"):
        creative_pack.write_pack(output, outputs)

    assert (output / "keep.txt").read_text(encoding="utf-8") == "unchanged"


def test_write_pack_creates_hashed_metadata_but_never_an_mp4(tmp_path):
    brief = creative_pack.validate_brief(valid_brief())
    outputs = creative_pack.build_outputs(brief)
    destination = creative_pack.write_pack(tmp_path / "pack", outputs)

    manifest = json.loads((destination / "package_manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["files"]) == 7
    assert not list(destination.glob("*.mp4"))
    for name, record in manifest["files"].items():
        data = (destination / name).read_bytes()
        import hashlib

        assert len(data) == record["size_bytes"]
        assert hashlib.sha256(data).hexdigest() == record["sha256"]


def test_validate_only_cli_writes_no_files(capsys):
    result = creative_pack.main([
        "--brief", str(EXAMPLE_PATH),
        "--validate-only",
    ])
    captured = capsys.readouterr()
    status = json.loads(captured.out)

    assert result == 0
    assert status["valid"] is True
    assert status["project_id"] == "sunbeam-cold-brew-demo"
    assert status["rights_status"] == "blocked_pending_rights_review"
    assert status["production_authorized"] is False
    assert "No generation" in status["note"]


def test_cli_returns_two_for_invalid_brief(tmp_path, capsys):
    invalid = tmp_path / "invalid.json"
    invalid.write_text('{"project_id":"../bad"}', encoding="utf-8")

    result = creative_pack.main([
        "--brief", str(invalid),
        "--validate-only",
    ])
    captured = capsys.readouterr()

    assert result == 2
    assert "creative-pack:" in captured.err


def test_confirmed_asset_requires_permission_evidence():
    brief = valid_brief()
    brief["assets"] = [{
        "asset_id": "approved-bottle",
        "asset_type": "image",
        "source": "Owner-provided image",
        "rights_holder": "Brand owner",
        "license": "Commercial permission",
        "commercial_use_confirmed": True,
        "allowed_platforms": ["tiktok", "instagram_reels", "youtube_shorts"],
    }]
    with pytest.raises(creative_pack.CreativePackError, match="permission_evidence is required"):
        creative_pack.validate_brief(brief)


def test_confirmed_generation_tool_requires_a_valid_verification_date():
    brief = valid_brief()
    brief["generation_tool"] = {
        "name": "Example Video Tool",
        "plan": "Commercial plan",
        "terms_url": "https://example.com/terms",
        "commercial_use_confirmed": True,
        "verified_on": "yesterday",
    }
    with pytest.raises(creative_pack.CreativePackError, match="ISO YYYY-MM-DD"):
        creative_pack.validate_brief(brief)


def test_asset_must_declare_which_platforms_are_licensed():
    brief = valid_brief()
    brief["assets"] = [{
        "asset_id": "approved-bottle",
        "asset_type": "image",
        "source": "Owner-provided image",
        "rights_holder": "Brand owner",
        "license": "Commercial permission",
        "commercial_use_confirmed": False,
        "permission_evidence": "pending",
        "allowed_platforms": [],
    }]
    with pytest.raises(creative_pack.CreativePackError, match="allowed_platforms must contain"):
        creative_pack.validate_brief(brief)


def test_non_finite_duration_is_rejected():
    brief = valid_brief()
    brief["duration_seconds"] = float("nan")
    with pytest.raises(creative_pack.CreativePackError, match="finite number"):
        creative_pack.validate_brief(brief)


def test_unencodable_unicode_is_rejected_with_a_validation_error():
    brief = valid_brief()
    brief["brand"] = "Brand with invalid surrogate " + chr(0xD800)
    with pytest.raises(creative_pack.CreativePackError, match="UTF-8"):
        creative_pack.validate_brief(brief)


def test_json_brief_with_duplicate_fields_is_rejected(tmp_path):
    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text(
        '{"project_id":"first-value","project_id":"second-value"}',
        encoding="utf-8",
    )
    with pytest.raises(creative_pack.CreativePackError, match="duplicate JSON field"):
        creative_pack.load_brief(duplicate)
