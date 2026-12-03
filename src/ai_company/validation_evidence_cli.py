from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .validation_evidence import LocalValidationEvidenceRunner, ValidationEvidenceError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-ecosystem-validation-evidence",
        description=(
            "Run the fixed repository pytest suite against an exact clean Git checkout "
            "and save bounded local validation evidence."
        ),
    )
    parser.add_argument("--expected-branch", required=True, help="Exact current Git branch.")
    parser.add_argument("--expected-sha", required=True, help="Exact full 40-character HEAD SHA.")
    parser.add_argument(
        "--timeout-seconds",
        type=int,
        default=300,
        help="Maximum pytest runtime in seconds (default: 300; maximum: 600).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result = LocalValidationEvidenceRunner(Path.cwd()).run(
            expected_branch=args.expected_branch,
            expected_sha=args.expected_sha,
            timeout_seconds=args.timeout_seconds,
        )
    except (ValueError, ValidationEvidenceError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    print(f"Evidence status: {result.status}")
    print(f"Run ID: {result.run_id}")
    print(f"Pytest exit code: {result.pytest_exit_code}")
    if result.tests is not None:
        print(
            f"Tests: {result.tests} total, {result.passed} passed, "
            f"{result.failures} failed, {result.errors} errors, {result.skipped} skipped"
        )
    print(f"Evidence directory: {result.evidence_directory}")
    print(f"Manifest: {result.manifest_path}")
    if result.status == "passed":
        print("The pinned pytest run passed; owner acceptance and external verification remain separate.")
        return 0
    print("The validation run did not produce a passing evidence status; inspect the local manifest and log.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
