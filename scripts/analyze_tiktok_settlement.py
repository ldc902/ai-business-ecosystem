#!/usr/bin/env python3
"""Run a local, privacy-conscious reconciliation of a TikTok Shop settlement export."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ai_company.marketplace.tiktok_settlement import SettlementFileError, analyze_tiktok_settlement
from ai_company.marketplace.settlement_report import (
    SettlementReportError,
    render_settlement_markdown,
 )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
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
        "--output",
        type=Path,
        help="Optional output path; parent directories are not created",
    )
    args = parser.parse_args()

    try:
        report = analyze_tiktok_settlement(
            args.input_file,
            currency_override=args.currency,
        ).to_dict()
        rendered = (
            render_settlement_markdown(report)
            if args.format == "markdown"
            else json.dumps(report, ensure_ascii=False, indent=2)
        )
    except (SettlementFileError, SettlementReportError) as exc:
        print(f"Input or report rejected: {exc}", file=sys.stderr)
        return 2

    try:
        if args.output:
            args.output.write_text(rendered + "\n", encoding="utf-8")
            print(f"Report written to {args.output}")
        else:
            print(rendered)
    except OSError as exc:
        print(f"Could not write report: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
