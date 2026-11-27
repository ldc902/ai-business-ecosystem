from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .settlement_report import SettlementReportError, render_settlement_markdown
from .tiktok_settlement import SettlementFileError, analyze_tiktok_settlement


def main() -> int:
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
        rendered = (
            render_settlement_markdown(report)
            if args.format == "markdown"
            else json.dumps(report, ensure_ascii=False, indent=2)
        )
    except SettlementReportError as exc:
        print(f"Report rejected: {exc}", file=sys.stderr)
        return 2
    if args.output:
        try:
            if args.output.resolve() == args.input_file.resolve():
                print("Output path must not be the input file path.", file=sys.stderr)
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
        print(f"Report written to {args.output}")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
