from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

MAX_INPUT_BYTES = 25 * 1024 * 1024
MAX_DATA_ROWS = 250_000
MAX_COLUMNS = 500
MAX_BASELINE_BYTES = 2 * 1024 * 1024
ALLOWED_DELIMITERS = (",", ";", "\t", "|")
MANIFEST_FORMAT = "csv-schema-guard/v1"
_LEADING_ZERO_INTEGER = re.compile(r"^[+-]?0\d+$")


class SchemaGuardError(ValueError):
    """Input or manifest does not satisfy the schema-guard contract."""


def _input_file(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise SchemaGuardError("Input must be an existing regular file.")
    if resolved.stat().st_size > MAX_INPUT_BYTES:
        raise SchemaGuardError("Input exceeds the 25 MiB size limit.")
    return resolved


def _detect_delimiter(path: Path, explicit: str | None) -> str:
    if explicit is not None:
        if explicit not in ALLOWED_DELIMITERS:
            raise SchemaGuardError("Delimiter must be comma, semicolon, tab, or pipe.")
        return explicit
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            sample = handle.read(65_536)
    except UnicodeError as exc:
        raise SchemaGuardError("Input must be UTF-8 or UTF-8 with BOM.") from exc
    if not sample.strip():
        raise SchemaGuardError("Input CSV is empty.")
    try:
        return csv.Sniffer().sniff(sample, delimiters="".join(ALLOWED_DELIMITERS)).delimiter
    except csv.Error:
        return ","


def _cell_type(value: str) -> str:
    value = value.strip()
    if not value:
        return "empty"
    if value.casefold() in {"true", "false", "yes", "no"}:
        return "boolean"
    if _LEADING_ZERO_INTEGER.fullmatch(value):
        return "text"
    try:
        if Decimal(value).is_finite():
            return "number"
    except InvalidOperation:
        pass
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        if "T" in value or " " in value:
            return "datetime"
    except ValueError:
        pass
    try:
        date.fromisoformat(value)
        return "date"
    except ValueError:
        return "text"


def _infer_type_counts(counts: dict[str, int]) -> tuple[str, int]:
    """Infer a column type from bounded counters rather than retaining every cell."""
    total = sum(counts.values())
    if not total:
        return "unknown", 0
    winner, count = max(counts.items(), key=lambda item: (item[1], item[0]))
    return (winner if count / total >= 0.8 else "mixed"), total


def _infer_type(values: list[str]) -> tuple[str, int]:
    """Compatibility helper for callers with an in-memory sample."""
    counts: dict[str, int] = {}
    for value in values:
        category = _cell_type(value)
        if category != "empty":
            counts[category] = counts.get(category, 0) + 1
    return _infer_type_counts(counts)


def build_manifest(input_path: str | Path, *, delimiter: str | None = None) -> dict[str, Any]:
    """Create a value-free schema manifest from one representative CSV export."""
    source = _input_file(Path(input_path))
    selected_delimiter = _detect_delimiter(source, delimiter)
    type_counts_by_column: list[dict[str, int]] = []
    observed_non_empty_by_column: list[int] = []
    blank_rows = malformed_rows = data_rows = 0
    try:
        with source.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, delimiter=selected_delimiter, strict=True)
            header_raw = next(reader, None)
            if header_raw is None:
                raise SchemaGuardError("Input CSV has no header row.")
            header = [item.strip() for item in header_raw]
            if not 1 <= len(header) <= MAX_COLUMNS:
                raise SchemaGuardError(f"Header must contain 1-{MAX_COLUMNS} columns.")
            if any(not item for item in header):
                raise SchemaGuardError("Header names cannot be empty.")
            if len(set(header)) != len(header):
                raise SchemaGuardError("Header names must be unique after trimming whitespace.")
            type_counts_by_column = [{} for _ in header]
            observed_non_empty_by_column = [0 for _ in header]
            for row in reader:
                if not row or all(not cell.strip() for cell in row):
                    blank_rows += 1
                    continue
                data_rows += 1
                if data_rows > MAX_DATA_ROWS:
                    raise SchemaGuardError(f"Input exceeds the {MAX_DATA_ROWS:,} data-row limit.")
                if len(row) != len(header):
                    malformed_rows += 1
                for index in range(len(header)):
                    value = row[index] if index < len(row) else ""
                    category = _cell_type(value)
                    if category != "empty":
                        observed_non_empty_by_column[index] += 1
                        counts = type_counts_by_column[index]
                        counts[category] = counts.get(category, 0) + 1
    except UnicodeError as exc:
        raise SchemaGuardError("Input must be UTF-8 or UTF-8 with BOM.") from exc
    except csv.Error as exc:
        raise SchemaGuardError("Input contains invalid CSV quoting or escaping.") from exc

    columns: list[dict[str, Any]] = []
    for index, name in enumerate(header):
        non_empty = observed_non_empty_by_column[index]
        inferred_type, _ = _infer_type_counts(type_counts_by_column[index])
        columns.append({
            "name": name,
            "position": index,
            "inferred_type": inferred_type,
            "observed_non_empty": non_empty,
            "null_ratio": round((data_rows - non_empty) / data_rows, 6) if data_rows else 0.0,
        })
    return {
        "format": MANIFEST_FORMAT,
        "file_name": source.name,
        "delimiter": "TAB" if selected_delimiter == "\t" else selected_delimiter,
        "data_rows": data_rows,
        "blank_rows": blank_rows,
        "malformed_rows": malformed_rows,
        "columns": columns,
    }


def validate_manifest(manifest: Any) -> dict[str, Any]:
    if not isinstance(manifest, dict) or manifest.get("format") != MANIFEST_FORMAT:
        raise SchemaGuardError("Baseline format is unsupported or invalid.")
    file_name = manifest.get("file_name")
    if not isinstance(file_name, str) or not file_name.strip() or len(file_name) > 255:
        raise SchemaGuardError("Baseline file_name must be a non-empty filename.")
    for counter_name in ("data_rows", "blank_rows", "malformed_rows"):
        counter = manifest.get(counter_name)
        if isinstance(counter, bool) or not isinstance(counter, int) or counter < 0:
            raise SchemaGuardError(f"Baseline {counter_name} must be a non-negative integer.")
    columns = manifest.get("columns")
    if not isinstance(columns, list) or not 1 <= len(columns) <= MAX_COLUMNS:
        raise SchemaGuardError("Baseline columns must be a non-empty bounded list.")
    names: list[str] = []
    allowed_types = {"unknown", "boolean", "number", "date", "datetime", "text", "mixed"}
    for index, column in enumerate(columns):
        if not isinstance(column, dict):
            raise SchemaGuardError("Baseline contains an invalid column record.")
        name, position = column.get("name"), column.get("position")
        inferred_type, null_ratio = column.get("inferred_type"), column.get("null_ratio")
        observed_non_empty = column.get("observed_non_empty")
        if isinstance(observed_non_empty, bool) or not isinstance(observed_non_empty, int) or observed_non_empty < 0:
            raise SchemaGuardError("Baseline observed_non_empty must be a non-negative integer.")
        if not isinstance(name, str) or not name.strip() or len(name) > 256:
            raise SchemaGuardError("Baseline contains an invalid column name.")
        if isinstance(position, bool) or position != index:
            raise SchemaGuardError("Baseline column positions must be contiguous and ordered.")
        if inferred_type not in allowed_types:
            raise SchemaGuardError("Baseline contains an unsupported inferred type.")
        if isinstance(null_ratio, bool) or not isinstance(null_ratio, (int, float)) or not 0 <= null_ratio <= 1:
            raise SchemaGuardError("Baseline null ratios must be between 0 and 1.")
        names.append(name)
    if len(names) != len(set(names)):
        raise SchemaGuardError("Baseline column names must be unique.")
    if manifest.get("delimiter") not in {",", ";", "TAB", "|"}:
        raise SchemaGuardError("Baseline delimiter is invalid.")
    row_count = manifest.get("data_rows")
    if isinstance(row_count, bool) or not isinstance(row_count, int) or row_count < 0:
        raise SchemaGuardError("Baseline data_rows must be a non-negative integer.")
    return manifest


def compare_manifests(
    baseline: dict[str, Any],
    current: dict[str, Any],
    *,
    null_increase_tolerance: float = 0.15,
    row_count_change_tolerance: float = 0.50,
) -> dict[str, Any]:
    """Report structural and coarse quality drift; never infer business correctness."""
    baseline, current = validate_manifest(baseline), validate_manifest(current)
    for name, value in (
        ("null_increase_tolerance", null_increase_tolerance),
        ("row_count_change_tolerance", row_count_change_tolerance),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise SchemaGuardError(f"{name} must be between 0 and 1.")
    old = {item["name"]: item for item in baseline["columns"]}
    new = {item["name"]: item for item in current["columns"]}
    old_names = [item["name"] for item in baseline["columns"]]
    new_names = [item["name"] for item in current["columns"]]
    added = [name for name in new_names if name not in old]
    removed = [name for name in old_names if name not in new]
    old_common = [name for name in old_names if name in new]
    new_common = [name for name in new_names if name in old]
    type_changes, null_increases = [], []
    for name in old_common:
        before, after = old[name], new[name]
        old_type, new_type = before["inferred_type"], after["inferred_type"]
        if old_type not in {"unknown", "mixed"} and new_type not in {"unknown", "mixed"} and old_type != new_type:
            type_changes.append({"column": name, "before": old_type, "after": new_type})
        delta = round(after["null_ratio"] - before["null_ratio"], 6)
        if delta > null_increase_tolerance:
            null_increases.append({
                "column": name, "before": before["null_ratio"],
                "after": after["null_ratio"], "increase": delta,
            })
    baseline_rows, current_rows = baseline["data_rows"], current["data_rows"]
    row_change = (
        0.0 if current_rows == 0 else 1.0
    ) if baseline_rows == 0 else abs(current_rows - baseline_rows) / baseline_rows
    row_count_changed = row_change > row_count_change_tolerance
    delimiter_changed = baseline["delimiter"] != current["delimiter"]
    reordered = old_common != new_common
    drift = {
        "added_columns": added,
        "removed_columns": removed,
        "columns_reordered": reordered,
        "type_changes": type_changes,
        "null_rate_increases": null_increases,
        "row_count_change_ratio": round(row_change, 6),
        "row_count_changed": row_count_changed,
        "delimiter_changed": delimiter_changed,
        "malformed_rows": current["malformed_rows"],
    }
    has_drift = bool(
        added or removed or reordered or type_changes or null_increases
        or row_count_changed or delimiter_changed or current["malformed_rows"]
    )
    return {
        "report_format": "csv-schema-guard/report-v1",
        "status": "drift_detected" if has_drift else "no_material_drift",
        "has_drift": has_drift,
        "baseline_file": baseline.get("file_name"),
        "current_file": current.get("file_name"),
        "baseline_rows": baseline_rows,
        "current_rows": current_rows,
        "drift": drift,
        "thresholds": {
            "null_increase_tolerance": null_increase_tolerance,
            "row_count_change_tolerance": row_count_change_tolerance,
        },
        "limitations": "A detected change is a review signal, not proof of data corruption or business impact. Validate expected changes with the source-system owner.",
    }


def _read_manifest(path: Path) -> dict[str, Any]:
    resolved = path.expanduser().resolve()
    if not resolved.is_file() or resolved.stat().st_size > MAX_BASELINE_BYTES:
        raise SchemaGuardError("Baseline must be an existing JSON file no larger than 2 MiB.")
    try:
        return validate_manifest(json.loads(resolved.read_text(encoding="utf-8")))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SchemaGuardError("Baseline JSON cannot be read or parsed.") from exc


def _write_new_json(path: Path, payload: dict[str, Any]) -> None:
    destination = path.expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with destination.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except FileExistsError:
        raise SchemaGuardError("Output already exists; choose a new path to avoid overwriting it.") from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="csv-schema-guard",
        description="Detect schema and quality drift in recurring CSV exports.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    baseline = subparsers.add_parser("baseline", help="Create a value-free schema manifest.")
    baseline.add_argument("input", type=Path)
    baseline.add_argument("--out", required=True, type=Path)
    baseline.add_argument("--delimiter", choices=(",", ";", "TAB", "|"))
    compare = subparsers.add_parser("compare", help="Compare an export with a saved baseline.")
    compare.add_argument("input", type=Path)
    compare.add_argument("--baseline", required=True, type=Path)
    compare.add_argument("--report", type=Path)
    compare.add_argument("--delimiter", choices=(",", ";", "TAB", "|"))
    compare.add_argument("--null-increase-tolerance", type=float, default=0.15)
    compare.add_argument("--row-count-change-tolerance", type=float, default=0.50)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    delimiter = "\t" if args.delimiter == "TAB" else args.delimiter
    try:
        if args.command == "baseline":
            manifest = build_manifest(args.input, delimiter=delimiter)
            _write_new_json(args.out, manifest)
            print(json.dumps({"status": "baseline_created", "manifest": manifest}, ensure_ascii=False, indent=2))
            return 0
        baseline_path, input_path = args.baseline.expanduser().resolve(), args.input.expanduser().resolve()
        if baseline_path == input_path:
            raise SchemaGuardError("Input CSV and baseline paths must differ.")
        report_path = args.report.expanduser().resolve() if args.report else None
        if report_path and report_path in {baseline_path, input_path}:
            raise SchemaGuardError("Report path must differ from input and baseline paths.")
        if report_path and report_path.exists():
            raise SchemaGuardError("Report already exists; choose a new path to avoid overwriting it.")
        baseline = _read_manifest(args.baseline)
        current = build_manifest(args.input, delimiter=delimiter)
        report = compare_manifests(
            baseline, current,
            null_increase_tolerance=args.null_increase_tolerance,
            row_count_change_tolerance=args.row_count_change_tolerance,
        )
        if report_path:
            _write_new_json(report_path, report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1 if report["has_drift"] else 0
    except (SchemaGuardError, OSError) as exc:
        print(f"csv-schema-guard: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
