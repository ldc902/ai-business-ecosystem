from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PIL = pytest.importorskip("PIL")
ROOT = Path(__file__).resolve().parents[1]
PRODUCT_DIR = ROOT / "products" / "ai-shortform-ad-studio"
sys.path.insert(0, str(PRODUCT_DIR))

SPEC = importlib.util.spec_from_file_location(
    "ai_shortform_client_footage_editor",
    PRODUCT_DIR / "client_footage_editor.py",
)
assert SPEC is not None and SPEC.loader is not None
editor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(editor)


def project_fixture(tmp_path: Path) -> tuple[dict, Path]:
    root = tmp_path / "assets"
    (root / "raw").mkdir(parents=True)
    (root / "rights").mkdir()
    (root / "approvals").mkdir()
    (root / "raw" / "camera.mp4").write_bytes(b"synthetic placeholder video")
    (root / "rights" / "camera.txt").write_text(
        "Synthetic test fixture; not a real license.", encoding="utf-8"
    )
    (root / "approvals" / "brief.txt").write_text(
        "Synthetic test fixture; fictional approved brief.", encoding="utf-8"
    )
    raw = {
        "project_id": "test-cafe-pilot",
        "contract_reference": "TEST-CONTRACT-001",
        "brand": "Test Cafe",
        "product_name": "Iced Coffee",
        "duration_seconds": 15,
        "platforms": ["tiktok"],
        "approved_copy": [
            "A pause worth pouring.",
            "Try our iced coffee.",
        ],
        "buyer_brief_approval_evidence": "approvals/brief.txt",
        "assets": [
            {
                "asset_id": "camera-a",
                "asset_type": "video",
                "path": "raw/camera.mp4",
                "rights_holder": "Test fixture author",
                "license": "Synthetic test fixture only",
                "commercial_use_confirmed": True,
                "permission_evidence": "rights/camera.txt",
                "allowed_platforms": ["tiktok", "instagram_reels", "youtube_shorts"],
            }
        ],
        "scenes": [
            {
                "start_seconds": 0,
                "end_seconds": 5,
                "asset_id": "camera-a",
                "source_in_seconds": 0,
                "on_screen_copy": "A pause worth pouring.",
            },
            {
                "start_seconds": 5,
                "end_seconds": 15,
                "asset_id": "camera-a",
                "source_in_seconds": 4,
                "on_screen_copy": "Try our iced coffee.",
            },
        ],
        "music_policy": "silent_only",
    }
    return raw, root


def test_valid_project_records_local_paths_and_permission_evidence(tmp_path):
    raw, root = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)

    assert project["project_id"] == "test-cafe-pilot"
    assert project["duration_seconds"] == "15"
    assert project["assets"][0]["path"] == (root / "raw" / "camera.mp4").resolve()
    assert len(project["assets"][0]["permission_evidence"]["sha256"]) == 64
    assert project["buyer_brief_approval_evidence"]["reviewer_must_verify_contents"] is True


@pytest.mark.parametrize(
    ("mutator", "message"),
    [
        (lambda p: p.update(project_id="../bad"), "URL-safe slug"),
        (lambda p: p.update(duration_seconds=21), "between 10 and 20"),
        (lambda p: p["assets"][0].update(path="../outside.mp4"), "safe relative path"),
        (lambda p: p["assets"][0].update(commercial_use_confirmed=False), "must be true"),
        (lambda p: p["assets"][0].update(allowed_platforms=["instagram_reels"]), "does not include"),
        (lambda p: p["scenes"][0].update(on_screen_copy="Unapproved claim"), "not in approved_copy"),
        (lambda p: p["scenes"][1].update(start_seconds=6), "no gaps or overlaps"),
        (lambda p: p.update(music_policy="buyer_supplied_licensed"), "only creates silent"),
    ],
)
def test_invalid_client_projects_fail_closed(tmp_path, mutator, message):
    raw, root = project_fixture(tmp_path)
    mutator(raw)
    with pytest.raises(editor.ClientEditError, match=message):
        editor.validate_project(raw, root)


def test_rejects_symlinked_asset(tmp_path):
    raw, root = project_fixture(tmp_path)
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"outside")
    link = root / "raw" / "linked.mp4"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is unavailable on this system")
    raw["assets"][0]["path"] = "raw/linked.mp4"
    with pytest.raises(editor.ClientEditError, match="symlinks"):
        editor.validate_project(raw, root)


def test_font_assets_require_permission_metadata_and_a_valid_reference(tmp_path):
    raw, root = project_fixture(tmp_path)
    (root / "raw" / "brand-font.ttf").write_bytes(b"font-placeholder")
    (root / "rights" / "font.txt").write_text("font license fixture", encoding="utf-8")
    raw["assets"].append({
        "asset_id": "brand-font",
        "asset_type": "font",
        "path": "raw/brand-font.ttf",
        "rights_holder": "Font Author",
        "license": "Synthetic font fixture",
        "commercial_use_confirmed": True,
        "permission_evidence": "rights/font.txt",
        "allowed_platforms": ["tiktok"],
    })
    raw["font_asset_id"] = "brand-font"
    project = editor.validate_project(raw, root)
    assert project["font_asset_id"] == "brand-font"


def test_project_loader_rejects_duplicate_json_keys(tmp_path):
    raw, root = project_fixture(tmp_path)
    brief = tmp_path / "duplicate.json"
    brief.write_text('{"project_id":"first","project_id":"second"}', encoding="utf-8")
    with pytest.raises(editor.ClientEditError, match="duplicate JSON field"):
        editor.load_project(brief, root)


def test_renderer_requires_non_existing_output_directory(tmp_path):
    raw, root = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    target = tmp_path / "existing"
    target.mkdir()
    marker = target / "preserve.txt"
    marker.write_text("keep", encoding="utf-8")
    with pytest.raises(editor.ClientEditError, match="refusing to overwrite"):
        editor.render_review(project, target, width=270, height=480, ffmpeg_path="unused", ffprobe_path="unused")
    assert marker.read_text(encoding="utf-8") == "keep"


@pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
    reason="FFmpeg and FFprobe are optional local rendering requirements",
)
def test_integration_renders_watermarked_silent_review_mp4(tmp_path):
    raw, root = project_fixture(tmp_path)
    source = root / "raw" / "camera.mp4"
    subprocess.run(
        [
            shutil.which("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=480x640:rate=24",
            "-t", "15", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            str(source),
        ],
        check=True, capture_output=True, text=True, timeout=60,
    )
    project = editor.validate_project(raw, root)
    output = tmp_path / "review"
    result = editor.render_review(project, output, width=270, height=480, fps=24)

    assert result["rendered"] is True
    assert result["resolution"] == "270x480"
    assert result["production_authorized"] is False
    assert result["commercial_delivery_allowed"] is False
    video = output / "client_review.mp4"
    assert video.is_file() and video.stat().st_size > 10_000
    assert (output / "cover.jpg").is_file()
    assert (output / "captions.srt").is_file()
    assert (output / "quality_gate.md").is_file()
    assert "NOT APPROVED" in (output / "quality_gate.md").read_text(encoding="utf-8")
    manifest = json.loads((output / "render_manifest.json").read_text(encoding="utf-8"))
    assert manifest["watermark"] == editor.WATERMARK
    assert manifest["audio"] == "omitted_by_design"
    assert manifest["production_authorized"] is False
    assert manifest["buyer_final_approval"] == "pending"
    assert manifest["human_quality_review"] == "pending"
    assert {row["asset_type"] for row in manifest["source_assets"]} == {"video"}
    for filename, item in manifest["files"].items():
        payload = (output / filename).read_bytes()
        assert len(payload) == item["size_bytes"]
        import hashlib
        assert hashlib.sha256(payload).hexdigest() == item["sha256"]


def test_output_must_be_outside_customer_asset_root(tmp_path):
    raw, root = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    with pytest.raises(editor.ClientEditError, match="outside the customer asset root"):
        editor.render_review(project, root / "review-output", width=270, height=480, ffmpeg_path="unused", ffprobe_path="unused")


@pytest.mark.parametrize(
    ("width", "height", "fps"),
    [
        (2160, 3840, 24),
        (720.0, 1280, 24),
        (720, 1280, 24.0),
        (True, 480, 24),
    ],
)
def test_renderer_rejects_unbounded_or_non_integer_export_profiles(
    tmp_path, width, height, fps
):
    raw, root = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    with pytest.raises(editor.ClientEditError, match="Resolution|integer frame rates"):
        editor.render_review(
            project, tmp_path / "review", width=width, height=height, fps=fps,
            ffmpeg_path="unused", ffprobe_path="unused",
        )


@pytest.mark.parametrize(
    ("width", "height"),
    [
        (16384, 2160),
        (7680, 4321),
        (6000, 6000),
    ],
)
def test_probe_rejects_source_videos_over_dimension_budget(
    monkeypatch, tmp_path, width, height
):
    metadata = {
        "streams": [
            {"codec_type": "video", "codec_name": "h264", "width": width, "height": height}
        ],
        "format": {"duration": "10.0"},
    }
    monkeypatch.setattr(
        editor,
        "_run",
        lambda command, **kwargs: subprocess.CompletedProcess(
            command, 0, stdout=json.dumps(metadata), stderr=""
        ),
    )
    with pytest.raises(editor.ClientEditError, match="33.2-megapixel input limit"):
        editor._probe("ffprobe", tmp_path / "synthetic.mp4")


def test_text_wrapper_rejects_a_single_unbreakable_word_that_exceeds_safe_area():
    from PIL import Image, ImageDraw, ImageFont

    drawing = ImageDraw.Draw(Image.new("RGB", (200, 100)))
    font = ImageFont.load_default(size=20)
    with pytest.raises(editor.ClientEditError, match="single word"):
        editor._wrap(drawing, "W" * 200, font, 80)


def test_ffmpeg_build_review_detects_gpl_and_nonfree_flags(monkeypatch):
    def fake_run(command, timeout=300):
        if command[-1] == "-buildconf":
            return subprocess.CompletedProcess(
                command, 0,
                stdout="configuration: --enable-gpl --enable-libx264 --enable-nonfree",
                stderr="",
            )
        return subprocess.CompletedProcess(
            command, 0, stdout="ffmpeg version test-build", stderr=""
        )

    monkeypatch.setattr(editor, "_run", fake_run)
    result = editor._inspect_ffmpeg_build("ffmpeg")

    assert result["build_flags"]["enable_gpl"] is True
    assert result["build_flags"]["enable_libx264"] is True
    assert result["build_flags"]["enable_nonfree"] is True
    assert result["gpl_component_indicated"] is True
    assert result["nonfree_component_indicated"] is True
    assert result["commercial_license_review"] == "required_before_paid_delivery"
    assert result["h264_patent_review"] == "required_for_target_jurisdictions"
    assert len(result["configuration_sha256"]) == 64


def test_project_source_and_rights_evidence_are_rehashed_before_render(tmp_path):
    raw, root = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    editor.verify_project_sources_unchanged(project)

    (root / "rights" / "camera.txt").write_text(
        "Changed permission evidence after validation.", encoding="utf-8"
    )
    with pytest.raises(editor.ClientEditError, match="Permission evidence"):
        editor.verify_project_sources_unchanged(project)


def test_project_loader_rejects_symlinked_brief(tmp_path):
    raw, root = project_fixture(tmp_path)
    real_brief = tmp_path / "real-brief.json"
    real_brief.write_text(json.dumps(raw), encoding="utf-8")
    linked_brief = tmp_path / "linked-brief.json"
    try:
        linked_brief.symlink_to(real_brief)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is unavailable on this system")
    with pytest.raises(editor.ClientEditError, match="not a symlink"):
        editor.load_project(linked_brief, root)


def test_media_subprocesses_do_not_inherit_release_hmac_key(monkeypatch):
    captured = {}

    def fake_run(command, **kwargs):
        captured.update(kwargs)
        return subprocess.CompletedProcess(
            command, 0, stdout="ok", stderr=""
        )

    monkeypatch.setenv("SHORTFORM_DELIVERY_HMAC_KEY", "a" * 48)
    monkeypatch.setenv("PATH", "test-path")
    monkeypatch.setattr(editor.subprocess, "run", fake_run)

    result = editor._run(["ffmpeg", "-version"])

    assert result.stdout == "ok"
    assert "SHORTFORM_DELIVERY_HMAC_KEY" not in captured["env"]
    assert captured["env"]["PATH"] == "test-path"
