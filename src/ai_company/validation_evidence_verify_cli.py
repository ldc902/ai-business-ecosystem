from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .validation_evidence_verifier import (
    LocalValidationEvidenceVerifier,
    ValidationEvidenceVerificationError,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-ecosystem-validation-verify",
        description=(
            "Read-only verification of one local validation evidence bundle. "
            "This checks local consistency, not who created the bundle."
        ),
    )
    parser.add_argument("--run-id", required=True, help="Canonical run UUID printed by the validation command.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result = LocalValidationEvidenceVerifier(Path.cwd()).verify(args.run_id)
    except (ValueError, ValidationEvidenceVerificationError) as exc:
        print(f"Evidence verification failed: {exc}", file=sys.stderr)
        return 2

    print(f"Verification: {result.verification_status}")
    print(f"Recorded test status: {result.evidence_status}")
    print(f"Run ID: {result.run_id}")
    print(f"Source: {result.source_branch} @ {result.source_sha}")
    if result.test_count is not None:
        print(
            f"Tests: {result.test_count} total, {result.passed_count} passed, "
            f"{result.failure_count} failed, {result.error_count} errors, "
            f"{result.skipped_count} skipped"
        )
    print(f"Verified files: {', '.join(result.verified_files)}")
    print("This is local consistency verification, not a signed execution attestation or owner approval.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
