#!/usr/bin/env python3
"""Create/verify an owner-attested release receipt for a clean final video candidate.

HMAC-SHA256 is symmetric: any holder of the key can sign. This is not a buyer
signature or public-key non-repudiation. The owner must inspect buyer evidence
and attest to its authenticity. The key is read only from the environment.
"""


from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from client_footage_editor import (
    ClientEditError,
    _local_file,
    _reject_duplicate_keys,
    _sha256_file,
    load_project,
    project_fingerprint,
    verify_project_sources_unchanged,
)

KEY_ENV = "SHORTFORM_DELIVERY_HMAC_KEY"
APPROVAL_SCHEMA = "shortform-final-delivery-approval/v1"
MAX_JSON_BYTES = 1024 * 1024
MAX_APPROVAL_EVIDENCE_BYTES = 8 * 1024 * 1024
APPROVAL_PAYLOAD_KEYS = frozenset({
    "schema",
    "project_id",
    "contract_reference",
    "project_sha256",
    "review_manifest_sha256",
    "review_video_sha256",
    "approval",
})
SIGNED_APPROVAL_KEYS = frozenset({
    "owner_id",
    "approval_timestamp",
    "buyer_final_approval_reference",
    "buyer_final_approval_evidence",
    "owner_release_authorized",
    "buyer_final_approval_confirmed",
    "human_quality_review_passed",
    "source_rights_review_complete",
    "ffmpeg_codec_review_complete",
    "h264_patent_review_complete",
    "approved_platforms",
    "legal_review_reference",
    "approval_notes",
})
APPROVAL_INPUT_KEYS = frozenset({
    "owner_id",
    "approval_timestamp",
    "buyer_final_approval_reference",
    "buyer_final_approval_evidence",
    "owner_release_authorized",
    "buyer_final_approval_confirmed",
    "human_quality_review_passed",
    "source_rights_review_complete",
    "ffmpeg_codec_review_complete",
    "h264_patent_review_complete",
    "approved_platforms",
    "legal_review_reference",
    "approval_notes",
})


class DeliveryApprovalError(ValueError):
    """Final-export approval is missing, invalid, stale, or not signed."""


def _text(value: Any, field: str, maximum: int = 500) -> str:
    if not isinstance(value, str):
        raise DeliveryApprovalError(f"{field} must be text.")
    value = value.strip()
    if not value or len(value) > maximum:
        raise DeliveryApprovalError(f"{field} must contain 1-{maximum} characters.")
    if any(ord(char) < 32 for char in value):
        raise DeliveryApprovalError(f"{field} contains unsupported control characters.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise DeliveryApprovalError(f"{field} contains invalid Unicode.") from None
    return value


def _read_json(path: Path, field: str) -> dict[str, Any]:
    try:
        if path.is_symlink() or not path.is_file():
            raise DeliveryApprovalError(f"{field} must be a regular local file, not a symlink.")
        if path.stat().st_size > MAX_JSON_BYTES:
            raise DeliveryApprovalError(f"{field} exceeds the 1 MiB input limit.")
        raw = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_reject_duplicate_keys,
        )
    except DeliveryApprovalError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError, ClientEditError):
        raise DeliveryApprovalError(f"{field} must be readable UTF-8 JSON.") from None
    if not isinstance(raw, dict):
        raise DeliveryApprovalError(f"{field} root must be a JSON object.")
    return raw


def _key_from_environment() -> bytes:
    value = os.environ.get(KEY_ENV, "")
    encoded = value.encode("utf-8")
    if len(encoded) < 32:
        raise DeliveryApprovalError(
            f"{KEY_ENV} must be configured locally with at least 32 UTF-8 bytes."
        )
    return encoded


def _canonical_json(value: dict[str, Any]) -> bytes:
    try:
        return json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
    except (TypeError, UnicodeEncodeError):
        raise DeliveryApprovalError("Approval payload cannot be canonicalized.") from None


def _outside_asset_root(path: Path, project: dict[str, Any], field: str) -> Path:
    expanded = path.expanduser()
    if expanded.is_symlink():
        raise DeliveryApprovalError(f"{field} cannot be a symlink.")
    try:
        resolved = expanded.resolve(strict=True)
    except OSError:
        raise DeliveryApprovalError(f"{field} must be an existing local file.") from None
    if not resolved.is_file():
        raise DeliveryApprovalError(f"{field} must be a regular local file.")
    root: Path = project["asset_root"]
    if resolved == root or resolved.is_relative_to(root):
        raise DeliveryApprovalError(f"{field} must be stored outside the customer asset root.")
    return resolved


def _review_artifacts(review_manifest_path: Path, project: dict[str, Any]) -> tuple[dict, Path, str, str]:
    verify_project_sources_unchanged(project)
    review_manifest_path = _outside_asset_root(
        review_manifest_path, project, "Review manifest"
    )
    manifest = _read_json(review_manifest_path, "review manifest")
    if manifest.get("schema_version") != 1:
        raise DeliveryApprovalError("Review manifest schema version 1 is required.")
    if manifest.get("project_id") != project["project_id"]:
        raise DeliveryApprovalError("Review manifest project_id does not match the approved project.")
    if manifest.get("contract_reference") != project["contract_reference"]:
        raise DeliveryApprovalError("Review manifest contract reference does not match.")
    if manifest.get("project_sha256") != project_fingerprint(project):
        raise DeliveryApprovalError("Source footage, brief, rights evidence or timeline changed after review.")
    if manifest.get("production_authorized") is not False:
        raise DeliveryApprovalError("Input manifest is not an unapproved watermarked review manifest.")
    if manifest.get("commercial_delivery_allowed") is not False:
        raise DeliveryApprovalError("Review manifest has an unexpected commercial-delivery state.")
    if manifest.get("watermark") != "CLIENT REVIEW - NOT APPROVED FOR PUBLICATION":
        raise DeliveryApprovalError("Review manifest watermark state is missing or unexpected.")
    if manifest.get("audio") != "omitted_by_design":
        raise DeliveryApprovalError("Review manifest must confirm that source audio was omitted.")
    profile = manifest.get("output_profile")
    if (
        not isinstance(profile, dict)
        or profile.get("codec") != "h264"
        or profile.get("pixel_format") != "yuv420p"
        or type(profile.get("width")) is not int
        or type(profile.get("height")) is not int
        or profile.get("width", 0) < 270
        or profile.get("height", 0) < 480
        or profile.get("width", 0) > 1080
        or profile.get("height", 0) > 1920
        or profile.get("width", 0) * 16 != profile.get("height", 0) * 9
        or profile.get("frame_rate") not in {"24/1", "30/1"}
        or not isinstance(profile.get("duration_seconds"), (int, float))
        or not 10 <= float(profile.get("duration_seconds", 0)) <= 20
    ):
        raise DeliveryApprovalError("Review manifest output profile is missing or unsupported.")
    if manifest.get("platforms") != project["platforms"]:
        raise DeliveryApprovalError("Review manifest platform scope differs from the approved project.")
    if abs(float(profile["duration_seconds"]) - float(project["duration_seconds"])) > 0.25:
        raise DeliveryApprovalError("Review manifest duration differs from the approved project.")
    build_review = manifest.get("ffmpeg_build_review")
    if (
        not isinstance(build_review, dict)
        or not isinstance(build_review.get("binary_sha256"), str)
        or not re.fullmatch(r"[0-9a-f]{64}", build_review["binary_sha256"])
        or not isinstance(build_review.get("configuration_sha256"), str)
        or not re.fullmatch(r"[0-9a-f]{64}", build_review["configuration_sha256"])
        or not isinstance(build_review.get("version"), str)
    ):
        raise DeliveryApprovalError("Review manifest does not identify the FFmpeg binary and build.")
    
    file_records = manifest.get("files")
    if not isinstance(file_records, dict):
        raise DeliveryApprovalError("Review manifest file inventory is missing or malformed.")
    record = file_records.get("client_review.mp4")
    if (
        not isinstance(record, dict)
        or type(record.get("size_bytes")) is not int
        or record.get("size_bytes", 0) <= 0
        or not isinstance(record.get("sha256"), str)
        or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"])
    ):
        raise DeliveryApprovalError("Review manifest does not contain a valid client_review.mp4 record.")
    review_video = review_manifest_path.parent / "client_review.mp4"
    if review_video.is_symlink() or not review_video.is_file():
        raise DeliveryApprovalError("Watermarked review MP4 is missing or is a symlink.")
    video_hash = _sha256_file(review_video)
    if video_hash != record.get("sha256") or review_video.stat().st_size != record.get("size_bytes"):
        raise DeliveryApprovalError("Watermarked review MP4 changed after the review manifest was written.")
    return manifest, review_video, _sha256_file(review_manifest_path), video_hash


def _validate_approval_input(raw: dict[str, Any], project: dict[str, Any]) -> dict[str, Any]:
    unknown = sorted(set(raw) - APPROVAL_INPUT_KEYS)
    if unknown:
        raise DeliveryApprovalError(
            f"Approval input contains unsupported fields: {', '.join(unknown)}."
        )
    owner_id = _text(raw.get("owner_id"), "owner_id", 120)
    buyer_reference = _text(
        raw.get("buyer_final_approval_reference"),
        "buyer_final_approval_reference",
        200,
    )
    legal_reference = _text(
        raw.get("legal_review_reference"),
        "legal_review_reference",
        500,
    )
    notes = _text(raw.get("approval_notes"), "approval_notes", 1000)

    timestamp = _text(raw.get("approval_timestamp"), "approval_timestamp", 50)
    try:
        parsed_time = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        raise DeliveryApprovalError(
            "approval_timestamp must be an ISO-8601 date/time with an explicit timezone."
        ) from None
    if parsed_time.tzinfo is None or parsed_time.utcoffset() is None:
        raise DeliveryApprovalError("approval_timestamp must include a timezone offset.")

    required_checks = (
        "owner_release_authorized",
        "buyer_final_approval_confirmed",
        "human_quality_review_passed",
        "source_rights_review_complete",
        "ffmpeg_codec_review_complete",
        "h264_patent_review_complete",
    )
    for check in required_checks:
        if raw.get(check) is not True:
            raise DeliveryApprovalError(f"{check} must be explicitly true before final export.")

    platforms_raw = raw.get("approved_platforms")
    if not isinstance(platforms_raw, list) or not platforms_raw:
        raise DeliveryApprovalError("approved_platforms must be a non-empty list.")
    platforms = [_text(item, "approved_platforms", 40) for item in platforms_raw]
    if len(platforms) != len(set(platforms)):
        raise DeliveryApprovalError("approved_platforms cannot contain duplicates.")
    if not set(platforms).issubset(set(project["platforms"])):
        raise DeliveryApprovalError("approved_platforms exceed the buyer-approved project scope.")

    _, evidence = _local_file(
        project["asset_root"],
        raw.get("buyer_final_approval_evidence"),
        "buyer_final_approval_evidence",
        max_bytes=MAX_APPROVAL_EVIDENCE_BYTES,
    )
    return {
        "owner_id": owner_id,
        "approval_timestamp": timestamp,
        "buyer_final_approval_reference": buyer_reference,
        "buyer_final_approval_evidence": evidence,
        "owner_release_authorized": True,
        "buyer_final_approval_confirmed": True,
        "human_quality_review_passed": True,
        "source_rights_review_complete": True,
        "ffmpeg_codec_review_complete": True,
        "h264_patent_review_complete": True,
        "approved_platforms": platforms,
        "legal_review_reference": legal_reference,
        "approval_notes": notes,
    }


def create_delivery_approval(
    project: dict[str, Any],
    review_manifest_path: Path,
    approval_input_path: Path,
    output_path: Path,
) -> dict[str, Any]:
    """Create a signed final-export authorization tied to exact reviewed inputs."""
    key = _key_from_environment()
    _, _, manifest_hash, video_hash = _review_artifacts(review_manifest_path, project)
    approval_input_path = _outside_asset_root(
        approval_input_path, project, "Owner approval input"
    )
    approval_input = _read_json(approval_input_path, "owner approval input")
    approval = _validate_approval_input(approval_input, project)

    destination = output_path.expanduser()
    parent = destination.parent.resolve()
    if parent == project["asset_root"] or parent.is_relative_to(project["asset_root"]):
        raise DeliveryApprovalError("Approval receipt must be stored outside the customer asset root.")
    if not parent.is_dir():
        raise DeliveryApprovalError("Approval output parent directory must already exist.")
    if destination.name in {"", ".", ".."}:
        raise DeliveryApprovalError("Approval output filename is invalid.")
    destination = parent / destination.name
    if destination.exists() or destination.is_symlink():
        raise DeliveryApprovalError("Approval output already exists; refusing to overwrite it.")

    payload = {
        "schema": APPROVAL_SCHEMA,
        "project_id": project["project_id"],
        "contract_reference": project["contract_reference"],
        "project_sha256": project_fingerprint(project),
        "review_manifest_sha256": manifest_hash,
        "review_video_sha256": video_hash,
        "approval": approval,
    }
    signature = hmac.new(key, _canonical_json(payload), hashlib.sha256).hexdigest()
    receipt = {
        "payload": payload,
        "signature_algorithm": "HMAC-SHA256",
        "signature": signature,
        "key_env_var": KEY_ENV,
    }
    try:
        with destination.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(receipt, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except FileExistsError:
        raise DeliveryApprovalError("Approval output already exists; refusing to overwrite it.") from None
    except OSError as exc:
        raise DeliveryApprovalError(f"Could not write approval receipt: {exc}") from None
    return {
        "created": True,
        "approval_file": str(destination),
        "project_id": project["project_id"],
        "contract_reference": project["contract_reference"],
        "project_sha256": payload["project_sha256"],
        "review_manifest_sha256": manifest_hash,
        "review_video_sha256": video_hash,
        "approved_platforms": approval["approved_platforms"],
        "signature_algorithm": "HMAC-SHA256",
        "note": "This receipt authorizes a clean local export only; it does not publish or transfer any file.",
    }


def _validate_signed_payload(
    payload: dict[str, Any],
    project: dict[str, Any],
) -> None:
    if set(payload) != APPROVAL_PAYLOAD_KEYS:
        raise DeliveryApprovalError("Signed approval payload contains missing or unsupported fields.")
    for field in ("project_id", "contract_reference"):
        _text(payload.get(field), field, 200)
    for field in ("project_sha256", "review_manifest_sha256", "review_video_sha256"):
        value = payload.get(field)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise DeliveryApprovalError(f"Signed approval {field} must be a SHA-256 digest.")
    if payload.get("schema") != APPROVAL_SCHEMA:
        raise DeliveryApprovalError("Delivery approval payload schema is invalid.")
    if payload.get("project_id") != project["project_id"]:
        raise DeliveryApprovalError("Signed approval project_id does not match.")
    if payload.get("contract_reference") != project["contract_reference"]:
        raise DeliveryApprovalError("Signed approval contract reference does not match.")

    approval = payload.get("approval")
    if not isinstance(approval, dict) or set(approval) != SIGNED_APPROVAL_KEYS:
        raise DeliveryApprovalError("Signed approval data contains missing or unsupported fields.")
    _text(approval.get("owner_id"), "owner_id", 120)
    _text(approval.get("buyer_final_approval_reference"), "buyer_final_approval_reference", 200)
    _text(approval.get("legal_review_reference"), "legal_review_reference", 500)
    _text(approval.get("approval_notes"), "approval_notes", 1000)

    timestamp = _text(approval.get("approval_timestamp"), "approval_timestamp", 50)
    try:
        parsed_time = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        raise DeliveryApprovalError("Signed approval timestamp is invalid.") from None
    if parsed_time.tzinfo is None or parsed_time.utcoffset() is None:
        raise DeliveryApprovalError("Signed approval timestamp must include a timezone.")

    for check in (
        "owner_release_authorized",
        "buyer_final_approval_confirmed",
        "human_quality_review_passed",
        "source_rights_review_complete",
        "ffmpeg_codec_review_complete",
        "h264_patent_review_complete",
    ):
        if approval.get(check) is not True:
            raise DeliveryApprovalError(f"Signed approval is missing {check}.")

    platforms = approval.get("approved_platforms")
    if (
        not isinstance(platforms, list)
        or not platforms
        or any(not isinstance(item, str) for item in platforms)
        or len(platforms) != len(set(platforms))
        or not set(platforms).issubset(set(project["platforms"]))
    ):
        raise DeliveryApprovalError("Signed approval platform scope is invalid.")

    evidence = approval.get("buyer_final_approval_evidence")
    if (
        not isinstance(evidence, dict)
        or set(evidence) != {"relative_path", "size_bytes", "sha256"}
        or not isinstance(evidence.get("relative_path"), str)
        or type(evidence.get("size_bytes")) is not int
        or evidence.get("size_bytes", 0) <= 0
        or not isinstance(evidence.get("sha256"), str)
        or not re.fullmatch(r"[0-9a-f]{64}", evidence["sha256"])
    ):
        raise DeliveryApprovalError("Signed buyer final-approval evidence record is malformed.")


def verify_delivery_approval(
    project: dict[str, Any],
    review_manifest_path: Path,
    approval_path: Path,
) -> dict[str, Any]:
    """Verify owner signature, project fingerprint, reviewed video and buyer evidence."""
    key = _key_from_environment()
    approval_path = _outside_asset_root(
        approval_path, project, "Delivery approval receipt"
    )
    receipt = _read_json(approval_path, "delivery approval receipt")
    if set(receipt) != {"payload", "signature_algorithm", "signature", "key_env_var"}:
        raise DeliveryApprovalError("Delivery approval receipt contains an unsupported shape.")
    if receipt.get("signature_algorithm") != "HMAC-SHA256" or receipt.get("key_env_var") != KEY_ENV:
        raise DeliveryApprovalError("Delivery approval signature metadata is unsupported.")
    payload = receipt.get("payload")
    if not isinstance(payload, dict):
        raise DeliveryApprovalError("Delivery approval payload schema is invalid.")
    _validate_signed_payload(payload, project)
    signature = receipt.get("signature")
    if not isinstance(signature, str) or not re.fullmatch(r"[0-9a-f]{64}", signature):
        raise DeliveryApprovalError("Delivery approval signature is malformed.")
    expected = hmac.new(key, _canonical_json(payload), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise DeliveryApprovalError("Delivery approval signature verification failed.")

    if payload.get("project_sha256") != project_fingerprint(project):
        raise DeliveryApprovalError("Current source files or approved project changed after authorization.")

    _, _, manifest_hash, video_hash = _review_artifacts(review_manifest_path, project)
    if payload.get("review_manifest_sha256") != manifest_hash:
        raise DeliveryApprovalError("Review manifest changed after approval was signed.")
    if payload.get("review_video_sha256") != video_hash:
        raise DeliveryApprovalError("Review video changed after approval was signed.")

    approval = payload["approval"]
    evidence = approval["buyer_final_approval_evidence"]
    _, current_evidence = _local_file(
        project["asset_root"],
        evidence.get("relative_path"),
        "buyer_final_approval_evidence",
        max_bytes=MAX_APPROVAL_EVIDENCE_BYTES,
    )
    if any(
        current_evidence.get(field) != evidence.get(field)
        for field in ("relative_path", "sha256", "size_bytes")
    ):
        raise DeliveryApprovalError("Buyer final-approval evidence changed after signing.")
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Sign a local owner-approved receipt for a clean final video export."
    )
    parser.add_argument("--brief", required=True, type=Path)
    parser.add_argument("--assets-root", required=True, type=Path)
    parser.add_argument("--review-manifest", required=True, type=Path)
    parser.add_argument("--approval-input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        project = load_project(args.brief, args.assets_root)
        result = create_delivery_approval(
            project, args.review_manifest, args.approval_input, args.output
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ClientEditError, DeliveryApprovalError, OSError) as exc:
        print(f"delivery-approval: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
