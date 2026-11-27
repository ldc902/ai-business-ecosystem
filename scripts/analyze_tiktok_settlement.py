#!/usr/bin/env python3
"""Run a local, privacy-conscious reconciliation of a TikTok Shop settlement export."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ai_company.marketplace.tiktok_settlement import SettlementFileError, analyze_tiktok_settlement


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_file", type=Path, help="TikTok Shop Seller Center settlement export (.xlsx or .csv)")
    parser.add_argument("--currency", help="Currency code if the exported file does not contain one, e.g. VND")
    parser.add_argument("--output", type=Path, help="Optional path for the JSON report")
    args = parser.parse_args()

    try:
        report = analyze_tiktok_settlement(args.input_file, currency_override=args.currency).to_dict()
    except SettlementFileError as exc:
        print(f"Input rejected: {exc}", file=sys.stderr)
        return 2

    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
        print(f"Report written to {args.output}")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
