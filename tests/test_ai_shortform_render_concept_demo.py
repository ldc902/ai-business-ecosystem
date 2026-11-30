from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
PRODUCT_DIR = ROOT / "products" / "ai-shortform-ad-studio"
BRIEF_PATH = PRODUCT_DIR / "examples" / "sunbeam_cold_brew.json"

pytest.importorskip("PIL")
sys.path.insert(0, str(PRODUCT_DIR))

SPEC = importlib.util.spec_from_file_location(
    "ai_shortform_render_concept_demo",
    PRODUCT_DIR / "render_concept_demo.py",
)
assert SPEC is not None and SPEC.loader is not None
renderer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(renderer)


def load_brief() -> dict:
    return json.loads(BRIEF_PATH.read_text(encoding="utf-8"))


def test_demo_gate_accepts_only_the_protected_fictional_example():
    brief = renderer.load_brief(BRIEF_PATH)
    renderer._approved_demo_only(brief)


@pytest.mark.parametrize(
    ("mutator", "message"),
    [
        (lambda brief: brief.update(project_id="client-product-001"), "restricted to the fictional"),
        (lambda brief: brief.update(brand="Real Brand"), "does not match"),
        (
            lambda brief: brief.update(
                product_description="A real product sold by a real company."
            ),
            "fictional-product disclaimer",
        ),
        (
            lambda brief: brief.update(assets=[{"asset_id": "buyer-photo"}]),
            "cannot process real or buyer-supplied",
        ),
        (
            lambda brief: brief["generation_tool"].update(commercial_use_confirmed=True),
            "not approved for commercial",
        ),
    ],
)
def test_demo_gate_rejects_client_or_commercial_briefs(mutator, message):
    brief = renderer.load_brief(BRIEF_PATH)
    mutator(brief)
    with pytest.raises(renderer.ConceptRenderError, match=message):
        renderer._approved_demo_only(brief)


@pytest.mark.parametrize(
    ("width", "height", "fps", "message"),
    [
        (720, 720, 24, "9:16"),
        (269, 478, 24, "at least 270x480"),
        (720, 1280, 25, "FPS must be"),
    ],
)
def test_resolution_and_fps_are_constrained(tmp_path, width, height, fps, message):
    with pytest.raises(renderer.ConceptRenderError, match=message):
        renderer.render_demo(BRIEF_PATH, tmp_path / "out", width=width, height=height, fps=fps)


def test_renderer_refuses_to_overwrite_destination(tmp_path):
    destination = tmp_path / "existing"
    destination.mkdir()
    sentinel = destination / "keep.txt"
    sentinel.write_text("unchanged", encoding="utf-8")

    with pytest.raises(renderer.ConceptRenderError, match="refusing to overwrite"):
        renderer.render_demo(BRIEF_PATH, destination, width=270, height=480, fps=24)

    assert sentinel.read_text(encoding="utf-8") == "unchanged"


@pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
    reason="FFmpeg and FFprobe are optional local rendering requirements",
)
def test_render_creates_verified_watermarked_mp4_and_integrity_manifest(tmp_path):
    destination = tmp_path / "concept"
    result = renderer.render_demo(
        BRIEF_PATH,
        destination,
        width=270,
        height=480,
        fps=24,
    )

    assert result["rendered"] is True
    assert result["resolution"] == "270x480"
    assert result["codec"] == "h264"
    assert result["audio"] == "none"
    assert result["commercial_delivery_allowed"] is False
    assert result["production_authorized"] is False

    video = destination / "concept_demo.mp4"
    cover = destination / "cover.png"
    manifest_path = destination / "render_manifest.json"
    assert video.is_file() and video.stat().st_size > 10_000
    assert cover.is_file()
    assert (destination / "captions.srt").is_file()
    assert (destination / "quality_gate.md").is_file()
    assert (destination / "rights_manifest.json").is_file()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["watermark"] == renderer.WATERMARK
    assert manifest["uses_model_generation"] is False
    assert manifest["commercial_delivery_allowed"] is False
    assert manifest["production_authorized"] is False
    assert manifest["rights_status"] == "blocked_pending_rights_review"

    for filename, item in manifest["files"].items():
        payload = (destination / filename).read_bytes()
        assert len(payload) == item["size_bytes"]
        assert hashlib.sha256(payload).hexdigest() == item["sha256"]
