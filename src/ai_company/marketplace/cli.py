from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from ..console_io import configure_utf8_stdio
from ..console_io import configure_utf8_stdio

from .settlement_report import SettlementReportError, render_settlement_markdown
from .settlement_validation_report import (
    SettlementValidationReportError,
    render_settlement_validation_markdown,
)
from .settlement_validation import (
    SettlementValidationError,
    build_validation_record,
    load_reference_summary,
)
from .tiktok_settlement import SettlementFileError, analyze_tiktok_settlement


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError:
        raise SettlementValidationError("Could not fingerprint the source export.") from None
    return digest.hexdigest()


def main() -> int:
    configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="Analyze a TikTok Shop Seller Center settlement export locally."
    )
    parser.add_argument(
        "input_file",
        type=Path,
        help="TikTok Shop Seller Center settlement export (.xlsx or .csv)",
    )
    parser.add_argument(
        "--currency",
        help="Currency code if the exported file does not contain one, e.g. VND",
    )
    parser.add_argument(
        "--format",
        choices=("json", "markdown"),
        default="json",
        help="Output format (default: json; markdown is an operator-review draft).",
    )
    parser.add_argument(
        "--reference-summary",
        type=Path,
        help=(
            "Optional operator-entered, independently checked aggregate reference JSON. "
            "When supplied, output is a validation record; --format markdown renders an unsigned Vietnamese review draft."
        ),
    )
    parser.add_argument("--output", type=Path, help="Optional path for the report output")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Allow replacing an existing report file",
    )
    args = parser.parse_args()

    try:
        report = analyze_tiktok_settlement(
            args.input_file, currency_override=args.currency
        ).to_dict()
    except SettlementFileError as exc:
        print(f"Input rejected: {exc}", file=sys.stderr)
        return 2

    try:
        if args.reference_summary:
            reference = load_reference_summary(args.reference_summary)
            record = build_validation_record(
                report,
                reference,
                _sha256_file(args.input_file),
            )
            rendered = (
                render_settlement_validation_markdown(record)
                if args.format == "markdown"
                else json.dumps(record, ensure_ascii=False, indent=2)
            )
        elif args.format == "markdown":
            rendered = render_settlement_markdown(report)
        else:
            rendered = json.dumps(report, ensure_ascii=False, indent=2)
    except (SettlementReportError, SettlementValidationError, SettlementValidationReportError) as exc:
        print(f"Report rejected: {exc}", file=sys.stderr)
        return 2

    if args.output:
        try:
            output_path = args.output.resolve()
            protected_paths = {args.input_file.resolve()}
            if args.reference_summary:
                protected_paths.add(args.reference_summary.resolve())
            if output_path in protected_paths:
                print("Output path must not be the input file or reference file.", file=sys.stderr)
                return 2
        except OSError:
            print("Could not resolve the requested output path.", file=sys.stderr)
            return 2
        if args.output.exists() and not args.force:
            print(
                "Output file already exists. Choose another path or pass --force to replace it.",
                file=sys.stderr,
            )
            return 2
        try:
            args.output.write_text(rendered + "\n", encoding="utf-8")
        except OSError:
            print(
                "Could not write the report. Check the output path and permissions.",
                file=sys.stderr,
            )
            return 2
        output_label = "Validation report" if args.reference_summary and args.format == "markdown" else "Validation record" if args.reference_summary else "Report"
        print(f"{output_label} written to {args.output}")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
