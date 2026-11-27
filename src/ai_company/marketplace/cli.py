from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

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
    parser.add_argument("--output", type=Path, help="Optional path for the JSON report")
    parser.add_argument("--force", action="store_true", help="Allow replacing an existing report file")
    args = parser.parse_args()

    try:
        report = analyze_tiktok_settlement(
            args.input_file, currency_override=args.currency
        ).to_dict()
    except SettlementFileError as exc:
        print(f"Input rejected: {exc}", file=sys.stderr)
        return 2

    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        if args.output.exists() and not args.force:
            print(
                "Output file already exists. Choose another path or pass --force to replace it.",
                file=sys.stderr,
            )
            return 2
        args.output.write_text(rendered + "\n", encoding="utf-8")
        print(f"Report written to {args.output}")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
