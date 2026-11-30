from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PIL")
ROOT = Path(__file__).resolve().parents[1]
PRODUCT_DIR = ROOT / "products" / "ai-shortform-ad-studio"
sys.path.insert(0, str(PRODUCT_DIR))

EDITOR_SPEC = importlib.util.spec_from_file_location(
    "approval_gate_test_editor", PRODUCT_DIR / "client_footage_editor.py"
)
assert EDITOR_SPEC is not None and EDITOR_SPEC.loader is not None
editor = importlib.util.module_from_spec(EDITOR_SPEC)
EDITOR_SPEC.loader.exec_module(editor)

APPROVAL_SPEC = importlib.util.spec_from_file_location(
    "shortform_delivery_approval", PRODUCT_DIR / "delivery_approval.py"
)
assert APPROVAL_SPEC is not None and APPROVAL_SPEC.loader is not None
approval = importlib.util.module_from_spec(APPROVAL_SPEC)
APPROVAL_SPEC.loader.exec_module(approval)

TEST_KEY = "test-only-hmac-secret-with-more-than-32-bytes"


def project_fixture(tmp_path: Path) -> tuple[dict, Path, Path]:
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
    final_evidence = root / "approvals" / "final-approval.txt"
    final_evidence.write_text(
        "Synthetic final-approval evidence fixture; not a real buyer approval.",
        encoding="utf-8",
    )
    raw = {
        "project_id": "test-cafe-pilot",
        "contract_reference": "TEST-CONTRACT-001",
        "brand": "Test Cafe",
        "product_name": "Iced Coffee",
        "duration_seconds": 15,
        "platforms": ["tiktok"],
        "approved_copy": ["A pause worth pouring.", "Try our iced coffee."],
        "buyer_brief_approval_evidence": "approvals/brief.txt",
        "assets": [{
            "asset_id": "camera-a",
            "asset_type": "video",
            "path": "raw/camera.mp4",
            "rights_holder": "Test fixture author",
            "license": "Synthetic test fixture only",
            "commercial_use_confirmed": True,
            "permission_evidence": "rights/camera.txt",
            "allowed_platforms": ["tiktok", "instagram_reels", "youtube_shorts"],
        }],
        "scenes": [
            {"start_seconds": 0, "end_seconds": 5, "asset_id": "camera-a",
             "source_in_seconds": 0, "on_screen_copy": "A pause worth pouring."},
            {"start_seconds": 5, "end_seconds": 15, "asset_id": "camera-a",
             "source_in_seconds": 4, "on_screen_copy": "Try our iced coffee."},
        ],
        "music_policy": "silent_only",
    }
    brief_path = tmp_path / "brief.json"
    brief_path.write_text(json.dumps(raw), encoding="utf-8")
    return raw, root, brief_path


def approval_input(root: Path) -> dict:
    return {
        "owner_id": "owner-test",
        "approval_timestamp": "2026-11-30T20:00:00+07:00",
        "buyer_final_approval_reference": "TEST-BUYER-APPROVAL-001",
        "buyer_final_approval_evidence": "approvals/final-approval.txt",
        "owner_release_authorized": True,
        "buyer_final_approval_confirmed": True,
        "human_quality_review_passed": True,
        "source_rights_review_complete": True,
        "ffmpeg_codec_review_complete": True,
        "h264_patent_review_complete": True,
        "approved_platforms": ["tiktok"],
        "legal_review_reference": "TEST-LEGAL-REVIEW-REFERENCE",
        "approval_notes": "Synthetic fixture for testing the release gate only.",
    }


def review_manifest_fixture(tmp_path: Path, project: dict) -> Path:
    review_dir = tmp_path / "review"
    review_dir.mkdir()
    video = review_dir / "client_review.mp4"
    video.write_bytes(b"synthetic watermarked review video fixture")
    import hashlib
    manifest = {
        "schema_version": 1,
        "project_id": project["project_id"],
        "contract_reference": project["contract_reference"],
        "project_sha256": editor.project_fingerprint(project),
        "production_authorized": False,
        "commercial_delivery_allowed": False,
        "watermark": editor.WATERMARK,
        "audio": "omitted_by_design",
        "output_profile": {
            "codec": "h264", "pixel_format": "yuv420p",
            "width": 720, "height": 1280, "frame_rate": "24/1",
            "duration_seconds": 15.0,
        },
        "platforms": project["platforms"],
        "ffmpeg_build_review": {
            "binary_sha256": "a" * 64,
            "configuration_sha256": "b" * 64,
            "version": "ffmpeg version test-fixture",
        },
        "files": {
            "client_review.mp4": {
                "size_bytes": video.stat().st_size,
                "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
            }
        },
    }
    path = review_dir / "render_manifest.json"
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return path


def write_approval_input(tmp_path: Path, root: Path, payload: dict | None = None) -> Path:
    path = tmp_path / "owner-approval-input.json"
    value = payload or approval_input(root)
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")
    return path


def test_project_fingerprint_changes_when_approved_copy_changes(tmp_path):
    raw, root, _ = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    before = editor.project_fingerprint(project)
    changed = dict(raw)
    changed["approved_copy"] = ["Different approved text", "Try our iced coffee."]
    changed["scenes"] = [
        {**raw["scenes"][0], "on_screen_copy": "Different approved text"},
        raw["scenes"][1],
    ]
    updated = editor.validate_project(changed, root)
    assert before != editor.project_fingerprint(updated)


def test_valid_owner_receipt_binds_exact_project_review_and_buyer_evidence(tmp_path, monkeypatch):
    raw, root, _ = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    review_manifest = review_manifest_fixture(tmp_path, project)
    approval_path = write_approval_input(tmp_path, root)
    monkeypatch.setenv(approval.KEY_ENV, TEST_KEY)

    receipt_path = tmp_path / "release-receipt.json"
    created = approval.create_delivery_approval(
        project, review_manifest, approval_path, receipt_path
    )
    verified = approval.verify_delivery_approval(project, review_manifest, receipt_path)

    assert created["created"] is True
    assert created["signature_algorithm"] == "HMAC-SHA256"
    assert verified["project_sha256"] == editor.project_fingerprint(project)
    assert verified["approval"]["owner_release_authorized"] is True
    assert verified["approval"]["approved_platforms"] == ["tiktok"]


def test_missing_hmac_key_blocks_receipt_creation(tmp_path, monkeypatch):
    raw, root, _ = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    review_manifest = review_manifest_fixture(tmp_path, project)
    input_path = write_approval_input(tmp_path, root)
    monkeypatch.delenv(approval.KEY_ENV, raising=False)

    with pytest.raises(approval.DeliveryApprovalError, match="at least 32"):
        approval.create_delivery_approval(
            project, review_manifest, input_path, tmp_path / "release-receipt.json"
        )


def test_incomplete_owner_approval_blocks_receipt(tmp_path, monkeypatch):
    raw, root, _ = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    review_manifest = review_manifest_fixture(tmp_path, project)
    incomplete = approval_input(root)
    incomplete["human_quality_review_passed"] = False
    input_path = write_approval_input(tmp_path, root, incomplete)
    monkeypatch.setenv(approval.KEY_ENV, TEST_KEY)

    with pytest.raises(approval.DeliveryApprovalError, match="human_quality_review_passed"):
        approval.create_delivery_approval(
            project, review_manifest, input_path, tmp_path / "release-receipt.json"
        )


def test_receipt_tampering_is_rejected(tmp_path, monkeypatch):
    raw, root, _ = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    review_manifest = review_manifest_fixture(tmp_path, project)
    input_path = write_approval_input(tmp_path, root)
    monkeypatch.setenv(approval.KEY_ENV, TEST_KEY)
    receipt_path = tmp_path / "release-receipt.json"
    approval.create_delivery_approval(project, review_manifest, input_path, receipt_path)

    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    receipt["payload"]["approval"]["owner_id"] = "tampered-owner"
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")

    with pytest.raises(approval.DeliveryApprovalError, match="signature verification failed"):
        approval.verify_delivery_approval(project, review_manifest, receipt_path)


def test_review_video_tampering_invalidates_signed_receipt(tmp_path, monkeypatch):
    raw, root, _ = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    review_manifest = review_manifest_fixture(tmp_path, project)
    input_path = write_approval_input(tmp_path, root)
    monkeypatch.setenv(approval.KEY_ENV, TEST_KEY)
    receipt_path = tmp_path / "release-receipt.json"
    approval.create_delivery_approval(project, review_manifest, input_path, receipt_path)

    (review_manifest.parent / "client_review.mp4").write_bytes(b"changed review bytes")
    with pytest.raises(approval.DeliveryApprovalError, match="changed after the review manifest"):
        approval.verify_delivery_approval(project, review_manifest, receipt_path)


def test_project_changes_after_signing_invalidate_receipt(tmp_path, monkeypatch):
    raw, root, brief_path = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    review_manifest = review_manifest_fixture(tmp_path, project)
    input_path = write_approval_input(tmp_path, root)
    monkeypatch.setenv(approval.KEY_ENV, TEST_KEY)
    receipt_path = tmp_path / "release-receipt.json"
    approval.create_delivery_approval(project, review_manifest, input_path, receipt_path)

    raw["approved_copy"][0] = "Changed after buyer approval"
    raw["scenes"][0]["on_screen_copy"] = "Changed after buyer approval"
    brief_path.write_text(json.dumps(raw), encoding="utf-8")
    changed_project = editor.load_project(brief_path, root)

    with pytest.raises(approval.DeliveryApprovalError, match="changed after authorization"):
        approval.verify_delivery_approval(changed_project, review_manifest, receipt_path)


@pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
    reason="FFmpeg and FFprobe are optional local rendering requirements",
)
def test_final_export_requires_signed_receipt_and_removes_review_watermark_only_after_signing(
    tmp_path, monkeypatch
):
    raw, root, brief_path = project_fixture(tmp_path)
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
    project = editor.load_project(brief_path, root)
    monkeypatch.setenv(approval.KEY_ENV, TEST_KEY)

    review_dir = tmp_path / "review-output"
    review_result = editor.render_review(project, review_dir, width=270, height=480, fps=24)
    review_manifest = review_dir / "render_manifest.json"
    assert review_result["watermarked_review"] is True

    input_path = write_approval_input(tmp_path, root)
    receipt_path = tmp_path / "release-receipt.json"
    approval.create_delivery_approval(project, review_manifest, input_path, receipt_path)

    final_dir = tmp_path / "final-output"
    result = editor.render_review(
        project,
        final_dir,
        width=270,
        height=480,
        fps=24,
        delivery_approval_path=receipt_path,
        review_manifest_path=review_manifest,
    )
    manifest = json.loads((final_dir / "render_manifest.json").read_text(encoding="utf-8"))

    assert result["owner_authorized_final_export"] is True
    assert result["commercial_delivery_status"].startswith("owner_attested")
    assert result["commercial_delivery_allowed"] is False
    assert (final_dir / "client_final_candidate.mp4").is_file()
    assert manifest["watermark"] is None
    assert manifest["production_authorized"] is True
    assert manifest["commercial_delivery_status"].startswith("owner_attested")
    assert manifest["buyer_final_approval"] == "TEST-BUYER-APPROVAL-001"
    assert manifest["human_quality_review"] == "owner_attested_passed"
    assert manifest["delivery_approval_receipt_sha256"]


def test_buyer_final_approval_evidence_tampering_invalidates_receipt(tmp_path, monkeypatch):
    raw, root, _ = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    review_manifest = review_manifest_fixture(tmp_path, project)
    input_path = write_approval_input(tmp_path, root)
    monkeypatch.setenv(approval.KEY_ENV, TEST_KEY)
    receipt_path = tmp_path / "release-receipt.json"
    approval.create_delivery_approval(project, review_manifest, input_path, receipt_path)

    (root / "approvals" / "final-approval.txt").write_text(
        "Changed buyer approval evidence.", encoding="utf-8"
    )
    with pytest.raises(approval.DeliveryApprovalError, match="changed after signing"):
        approval.verify_delivery_approval(project, review_manifest, receipt_path)


def test_final_candidate_must_keep_the_exact_buyer_reviewed_export_profile(
    tmp_path, monkeypatch
):
    raw, root, _ = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    review_manifest = review_manifest_fixture(tmp_path, project)
    input_path = write_approval_input(tmp_path, root)
    monkeypatch.setenv(approval.KEY_ENV, TEST_KEY)
    receipt_path = tmp_path / "release-receipt.json"
    approval.create_delivery_approval(project, review_manifest, input_path, receipt_path)

    monkeypatch.setattr(
        editor,
        "_inspect_ffmpeg_build",
        lambda path: {
            "binary_sha256": "a" * 64,
            "configuration_sha256": "b" * 64,
            "version": "ffmpeg version test-fixture",
        },
    )
    with pytest.raises(editor.ClientEditError, match="must exactly match the buyer-reviewed"):
        editor.render_review(
            project,
            tmp_path / "different-profile",
            width=540,
            height=960,
            fps=24,
            ffmpeg_path="unused",
            ffprobe_path="unused",
            delivery_approval_path=receipt_path,
            review_manifest_path=review_manifest,
        )


def test_receipt_signing_rejects_review_duration_different_from_project(
    tmp_path, monkeypatch
):
    raw, root, _ = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    review_manifest = review_manifest_fixture(tmp_path, project)
    manifest = json.loads(review_manifest.read_text(encoding="utf-8"))
    manifest["output_profile"]["duration_seconds"] = 14.0
    review_manifest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    input_path = write_approval_input(tmp_path, root)
    monkeypatch.setenv(approval.KEY_ENV, TEST_KEY)
    with pytest.raises(approval.DeliveryApprovalError, match="duration differs"):
        approval.create_delivery_approval(
            project, review_manifest, input_path, tmp_path / "release-receipt.json"
        )


def test_owner_approval_input_must_be_outside_asset_root(tmp_path, monkeypatch):
    raw, root, _ = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    review_manifest = review_manifest_fixture(tmp_path, project)
    input_path = root / "approvals" / "owner-approval.json"
    input_path.write_text(json.dumps(approval_input(root)), encoding="utf-8")
    monkeypatch.setenv(approval.KEY_ENV, TEST_KEY)

    with pytest.raises(approval.DeliveryApprovalError, match="outside the customer asset root"):
        approval.create_delivery_approval(
            project, review_manifest, input_path, tmp_path / "release-receipt.json"
        )


def test_signed_receipt_rejects_unsupported_payload_fields_even_with_valid_hmac(
    tmp_path, monkeypatch
):
    raw, root, _ = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    review_manifest = review_manifest_fixture(tmp_path, project)
    input_path = write_approval_input(tmp_path, root)
    monkeypatch.setenv(approval.KEY_ENV, TEST_KEY)
    receipt_path = tmp_path / "release-receipt.json"
    approval.create_delivery_approval(project, review_manifest, input_path, receipt_path)

    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    receipt["payload"]["unreviewed_override"] = True
    receipt["signature"] = approval.hmac.new(
        TEST_KEY.encode("utf-8"),
        approval._canonical_json(receipt["payload"]),
        approval.hashlib.sha256,
    ).hexdigest()
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")

    with pytest.raises(approval.DeliveryApprovalError, match="missing or unsupported fields"):
        approval.verify_delivery_approval(project, review_manifest, receipt_path)


def test_signer_rejects_malformed_review_manifest_file_inventory(
    tmp_path, monkeypatch
):
    raw, root, _ = project_fixture(tmp_path)
    project = editor.validate_project(raw, root)
    review_manifest = review_manifest_fixture(tmp_path, project)
    manifest = json.loads(review_manifest.read_text(encoding="utf-8"))
    manifest["files"] = []
    review_manifest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    input_path = write_approval_input(tmp_path, root)
    monkeypatch.setenv(approval.KEY_ENV, TEST_KEY)
    with pytest.raises(approval.DeliveryApprovalError, match="file inventory is missing or malformed"):
        approval.create_delivery_approval(
            project, review_manifest, input_path, tmp_path / "release-receipt.json"
        )
