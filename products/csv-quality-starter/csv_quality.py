from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterator

MAX_INPUT_BYTES = 25 * 1024 * 1024
MAX_DATA_ROWS = 250_000
MAX_COLUMNS = 500
SAMPLE_CHARACTERS = 65_536
_ALLOWED_DELIMITERS = (",", ";", "\t", "|")


class CsvQualityError(ValueError):
    """An input or output violates the CSV quality tool's safety contract."""


@dataclass(frozen=True)
class ColumnProfile:
    name: str
    non_empty_count: int
    missing_count: int
    distinct_count: int
    numeric_count: int
    maximum_length: int


@dataclass(frozen=True)
class CsvAudit:
    report_version: str
    file_name: str
    delimiter: str
    header: tuple[str, ...]
    data_rows: int
    blank_rows: int
    duplicate_rows: int
    malformed_rows: int
    formula_like_cells: int
    columns: tuple[ColumnProfile, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "report_version": self.report_version,
            "file_name": self.file_name,
            "delimiter": "TAB" if self.delimiter == "\t" else self.delimiter,
            "header": list(self.header),
            "data_rows": self.data_rows,
            "blank_rows": self.blank_rows,
            "duplicate_rows": self.duplicate_rows,
            "malformed_rows": self.malformed_rows,
            "formula_like_cells": self.formula_like_cells,
            "columns": [asdict(column) for column in self.columns],
        }


def _check_input(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise CsvQualityError("Input must be an existing regular file.")
    size = resolved.stat().st_size
    if size > MAX_INPUT_BYTES:
        raise CsvQualityError(f"Input exceeds the {MAX_INPUT_BYTES // (1024 * 1024)} MiB size limit.")
    return resolved


def _detect_delimiter(path: Path, explicit: str | None) -> str:
    if explicit is not None:
        if explicit not in _ALLOWED_DELIMITERS:
            raise CsvQualityError("Delimiter must be comma, semicolon, tab, or pipe.")
        return explicit
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            sample = handle.read(SAMPLE_CHARACTERS)
    except UnicodeError as exc:
        raise CsvQualityError("Input must be valid UTF-8 or UTF-8 with BOM.") from exc
    if not sample.strip():
        raise CsvQualityError("Input CSV is empty.")
    try:
        return csv.Sniffer().sniff(sample, delimiters="".join(_ALLOWED_DELIMITERS)).delimiter
    except csv.Error:
        return ","


def _iter_rows(path: Path, delimiter: str) -> Iterator[list[str]]:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, delimiter=delimiter, strict=True)
            for row in reader:
                yield row
    except UnicodeError as exc:
        raise CsvQualityError("Input must be valid UTF-8 or UTF-8 with BOM.") from exc
    except csv.Error as exc:
        raise CsvQualityError("Input contains invalid CSV quoting or escaping.") from exc


def _is_blank_row(row: list[str]) -> bool:
    return not row or all(not cell.strip() for cell in row)


def _row_fingerprint(row: list[str]) -> str:
    canonical = json.dumps([cell.strip() for cell in row], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _is_numeric(value: str) -> bool:
    if not value.strip():
        return False
    try:
        number = Decimal(value.strip())
    except InvalidOperation:
        return False
    return number.is_finite()


def _is_formula_like(value: str) -> bool:
    candidate = value.lstrip(" \t\r\n")
    if not candidate:
        return False
    if candidate[0] in "=+@":
        return True
    if candidate[0] == "-":
        remainder = candidate[1:]
        return bool(remainder) and not (remainder[0].isdigit() or remainder[0] == ".")
    return False


def audit_csv(input_path: str | Path, *, delimiter: str | None = None) -> CsvAudit:
    """Profile a bounded CSV without changing it or exposing cell values in the report."""
    path = _check_input(Path(input_path))
    detected = _detect_delimiter(path, delimiter)
    rows = _iter_rows(path, detected)
    try:
        raw_header = next(rows)
    except StopIteration as exc:
        raise CsvQualityError("Input CSV has no header row.") from exc
    except csv.Error as exc:
        raise CsvQualityError("Input contains invalid CSV quoting or escaping.") from exc

    header = tuple(cell.strip() for cell in raw_header)
    if not header or len(header) > MAX_COLUMNS:
        raise CsvQualityError(f"Header must contain between 1 and {MAX_COLUMNS} columns.")
    if any(not name for name in header):
        raise CsvQualityError("Header names cannot be empty.")
    if len(set(header)) != len(header):
        raise CsvQualityError("Header names must be unique after trimming whitespace.")

    unique_values: list[set[str]] = [set() for _ in header]
    non_empty = [0 for _ in header]
    missing = [0 for _ in header]
    numeric = [0 for _ in header]
    maximum_length = [0 for _ in header]
    seen_rows: set[str] = set()
    data_rows = blank_rows = duplicate_rows = malformed_rows = formula_like_cells = 0

    try:
        for row in rows:
            if _is_blank_row(row):
                blank_rows += 1
                continue
            data_rows += 1
            if data_rows > MAX_DATA_ROWS:
                raise CsvQualityError(f"Input exceeds the {MAX_DATA_ROWS:,} data-row limit.")
            if len(row) != len(header):
                malformed_rows += 1
            fingerprint = _row_fingerprint(row)
            if fingerprint in seen_rows:
                duplicate_rows += 1
            else:
                seen_rows.add(fingerprint)

            for index in range(len(header)):
                value = row[index] if index < len(row) else ""
                normalized = value.strip()
                if not normalized:
                    missing[index] += 1
                    continue
                non_empty[index] += 1
                unique_values[index].add(normalized)
                maximum_length[index] = max(maximum_length[index], len(normalized))
                if _is_numeric(normalized):
                    numeric[index] += 1
                if _is_formula_like(normalized):
                    formula_like_cells += 1
    except csv.Error as exc:
        raise CsvQualityError("Input contains invalid CSV quoting or escaping.") from exc

    profiles = tuple(
        ColumnProfile(
            name=header[index],
            non_empty_count=non_empty[index],
            missing_count=missing[index],
            distinct_count=len(unique_values[index]),
            numeric_count=numeric[index],
            maximum_length=maximum_length[index],
        )
        for index in range(len(header))
    )
    return CsvAudit(
        report_version="1.0",
        file_name=path.name,
        delimiter=detected,
        header=header,
        data_rows=data_rows,
        blank_rows=blank_rows,
        duplicate_rows=duplicate_rows,
        malformed_rows=malformed_rows,
        formula_like_cells=formula_like_cells,
        columns=profiles,
    )


def clean_csv(
    input_path: str | Path,
    output_path: str | Path,
    *,
    delimiter: str | None = None,
    trim_whitespace: bool = False,
    drop_blank_rows: bool = False,
    drop_duplicates: bool = False,
    escape_formulas: bool = False,
) -> dict[str, int | str]:
    """Write a new CSV copy. The input is never modified and output is never overwritten."""
    source = _check_input(Path(input_path))
    destination = Path(output_path).expanduser().resolve()
    if source == destination:
        raise CsvQualityError("Output path must differ from input path.")
    if destination.exists():
        raise CsvQualityError("Output already exists; choose a new path to avoid overwriting data.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    detected = _detect_delimiter(source, delimiter)
    rows = _iter_rows(source, detected)
    try:
        header = next(rows)
    except StopIteration as exc:
        raise CsvQualityError("Input CSV has no header row.") from exc
    except csv.Error as exc:
        raise CsvQualityError("Input contains invalid CSV quoting or escaping.") from exc
    normalized_header = [cell.strip() if trim_whitespace else cell for cell in header]
    if not header or len(header) > MAX_COLUMNS or any(not cell.strip() for cell in header):
        raise CsvQualityError("Header must contain non-empty names within the column limit.")
    if len({cell.strip() for cell in header}) != len(header):
        raise CsvQualityError("Header names must be unique after trimming whitespace.")

    seen_rows: set[str] = set()
    rows_written = blank_rows_removed = duplicate_rows_removed = formula_cells_escaped = 0
    data_rows_seen = 0
    output_created = False
    try:
        handle = destination.open("x", encoding="utf-8-sig", newline="")
        output_created = True
        with handle:
            writer = csv.writer(handle, delimiter=detected, lineterminator="\n")
            writer.writerow(normalized_header)
            for original_row in rows:
                if _is_blank_row(original_row):
                    if drop_blank_rows:
                        blank_rows_removed += 1
                        continue
                    cleaned = [cell.strip() if trim_whitespace else cell for cell in original_row]
                    writer.writerow(cleaned)
                    rows_written += 1
                    continue
                data_rows_seen += 1
                if data_rows_seen > MAX_DATA_ROWS:
                    raise CsvQualityError(f"Input exceeds the {MAX_DATA_ROWS:,} data-row limit.")
                cleaned = [cell.strip() if trim_whitespace else cell for cell in original_row]
                fingerprint = _row_fingerprint(cleaned)
                if drop_duplicates and fingerprint in seen_rows:
                    duplicate_rows_removed += 1
                    continue
                seen_rows.add(fingerprint)
                if escape_formulas:
                    for index, cell in enumerate(cleaned):
                        if _is_formula_like(cell):
                            cleaned[index] = "'" + cell
                            formula_cells_escaped += 1
                writer.writerow(cleaned)
                rows_written += 1
    except Exception:
        if output_created:
            try:
                destination.unlink(missing_ok=True)
            except OSError:
                pass
        raise

    return {
        "output_file": destination.name,
        "rows_written": rows_written,
        "blank_rows_removed": blank_rows_removed,
        "duplicate_rows_removed": duplicate_rows_removed,
        "formula_cells_escaped": formula_cells_escaped,
    }


def _write_json_exclusive(path: Path, data: dict[str, Any]) -> None:
    destination = path.expanduser().resolve()
    if destination.exists():
        raise CsvQualityError("JSON report already exists; choose a new path to avoid overwriting data.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    report_created = False
    try:
        handle = destination.open("x", encoding="utf-8", newline="\n")
        report_created = True
        with handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except Exception:
        if report_created:
            destination.unlink(missing_ok=True)
        raise


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="csv-quality",
        description="Audit CSV quality locally and optionally create a separate cleaned copy.",
    )
    parser.add_argument("input", type=Path, help="Input CSV (UTF-8 or UTF-8 with BOM; up to 25 MiB).")
    parser.add_argument("--delimiter", choices=(",", ";", "TAB", "|"), help="Override automatic delimiter detection.")
    parser.add_argument("--json-report", type=Path, help="Write a JSON report without cell values; existing files are never overwritten.")
    parser.add_argument("--output", type=Path, help="Write a cleaned copy; the source is never modified and existing files are never overwritten.")
    parser.add_argument("--trim-whitespace", action="store_true", help="Trim leading/trailing whitespace in headers and cells.")
    parser.add_argument("--drop-blank-rows", action="store_true", help="Remove rows whose cells are all blank.")
    parser.add_argument("--drop-duplicates", action="store_true", help="Keep the first row and remove later duplicate rows.")
    parser.add_argument("--escape-formulas", action="store_true", help="Prefix formula-like text with an apostrophe in the output copy.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    delimiter = "\t" if args.delimiter == "TAB" else args.delimiter
    try:
        input_path = args.input.expanduser().resolve()
        requested_outputs = [path.expanduser().resolve() for path in (args.output, args.json_report) if path]
        if len(requested_outputs) != len(set(requested_outputs)):
            raise CsvQualityError("Cleaned output and JSON report must use different paths.")
        if input_path in requested_outputs:
            raise CsvQualityError("Output paths must differ from the input file.")
        if any(path.exists() for path in requested_outputs):
            raise CsvQualityError("An output path already exists; choose new paths to avoid overwriting data.")
        report = audit_csv(args.input, delimiter=delimiter).to_dict()
        if args.output:
            report["cleaning"] = clean_csv(
                args.input,
                args.output,
                delimiter=delimiter,
                trim_whitespace=args.trim_whitespace,
                drop_blank_rows=args.drop_blank_rows,
                drop_duplicates=args.drop_duplicates,
                escape_formulas=args.escape_formulas,
            )
        if args.json_report:
            _write_json_exclusive(args.json_report, report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (CsvQualityError, OSError) as exc:
        print(f"csv-quality: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
