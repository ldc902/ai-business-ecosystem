from __future__ import annotations

import argparse
import csv
import hashlib
from html import escape as html_escape
import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterator

MAX_INPUT_BYTES = 25 * 1024 * 1024
MAX_DATA_ROWS = 250_000
MAX_COLUMNS = 500
# Aggregate ceilings bound the in-memory dictionaries/sets used for profile and key checks.
MAX_PROFILE_DISTINCT_ENTRIES = 500_000
MAX_DUPLICATE_KEY_ENTRIES = 100_000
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


def _row_fingerprint(row: list[str]) -> bytes:
    canonical = json.dumps([cell.strip() for cell in row], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).digest()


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



MAX_RULES_BYTES = 64 * 1024
MAX_REPORTED_ISSUES = 10_000
RULES_FORMAT = "csv-quality-rules/v1"


def load_validation_rules(path: str | Path) -> dict[str, Any]:
    """Load a strict, bounded JSON validation-rules document."""
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise CsvQualityError("Rules file must be an existing regular file.")
    if source.stat().st_size > MAX_RULES_BYTES:
        raise CsvQualityError("Rules file exceeds the 64 KiB size limit.")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CsvQualityError("Rules file must be valid UTF-8 JSON.") from exc
    if not isinstance(payload, dict):
        raise CsvQualityError("Rules document must be a JSON object.")
    allowed_top_level = {
        "format",
        "required_columns",
        "required_values",
        "duplicate_keys",
        "numeric_ranges",
        "allowed_values",
    }
    unknown = set(payload) - allowed_top_level
    if unknown:
        raise CsvQualityError("Rules document contains unsupported top-level fields.")
    if payload.get("format") != RULES_FORMAT:
        raise CsvQualityError(f"Rules format must be {RULES_FORMAT}.")

    def string_list(value: Any, label: str, *, maximum: int = MAX_COLUMNS) -> list[str]:
        if not isinstance(value, list) or len(value) > maximum:
            raise CsvQualityError(f"{label} must be a bounded list of column names.")
        result: list[str] = []
        for item in value:
            if not isinstance(item, str) or not item.strip() or len(item) > 256:
                raise CsvQualityError(f"{label} contains an invalid column name.")
            normalized = item.strip()
            if normalized in result:
                raise CsvQualityError(f"{label} contains duplicate column names.")
            result.append(normalized)
        return result

    required_columns = string_list(payload.get("required_columns", []), "required_columns")
    required_values = string_list(payload.get("required_values", []), "required_values")

    raw_duplicate_keys = payload.get("duplicate_keys", [])
    if not isinstance(raw_duplicate_keys, list) or len(raw_duplicate_keys) > 10:
        raise CsvQualityError("duplicate_keys must contain no more than 10 key groups.")
    duplicate_keys: list[list[str]] = []
    for group in raw_duplicate_keys:
        columns = string_list(group, "duplicate key group", maximum=10)
        if not columns:
            raise CsvQualityError("Each duplicate key group must name at least one column.")
        duplicate_keys.append(columns)

    raw_numeric = payload.get("numeric_ranges", [])
    if not isinstance(raw_numeric, list) or len(raw_numeric) > 100:
        raise CsvQualityError("numeric_ranges must contain no more than 100 rules.")
    numeric_ranges: list[dict[str, Any]] = []
    numeric_columns: set[str] = set()
    for rule in raw_numeric:
        if not isinstance(rule, dict) or set(rule) - {"column", "min", "max"}:
            raise CsvQualityError("Each numeric range rule must contain only column, min, and max.")
        column = rule.get("column")
        if not isinstance(column, str) or not column.strip() or len(column) > 256:
            raise CsvQualityError("A numeric range rule has an invalid column.")
        column = column.strip()
        if column in numeric_columns:
            raise CsvQualityError("Only one numeric range rule is allowed per column.")
        numeric_columns.add(column)
        if "min" not in rule and "max" not in rule:
            raise CsvQualityError("A numeric range rule must define min, max, or both.")

        def decimal_bound(value: Any, bound_name: str) -> Decimal | None:
            if value is None:
                return None
            if isinstance(value, bool) or not isinstance(value, (str, int, float)):
                raise CsvQualityError(f"Numeric {bound_name} must be a finite decimal.")
            try:
                parsed = Decimal(str(value))
            except InvalidOperation as exc:
                raise CsvQualityError(f"Numeric {bound_name} must be a finite decimal.") from exc
            if not parsed.is_finite():
                raise CsvQualityError(f"Numeric {bound_name} must be a finite decimal.")
            return parsed

        minimum = decimal_bound(rule.get("min"), "minimum")
        maximum = decimal_bound(rule.get("max"), "maximum")
        if minimum is None and maximum is None:
            raise CsvQualityError("A numeric range rule must define a finite minimum or maximum.")
        if minimum is not None and maximum is not None and minimum > maximum:
            raise CsvQualityError("A numeric range minimum cannot exceed its maximum.")
        numeric_ranges.append({"column": column, "min": minimum, "max": maximum})

    raw_allowed = payload.get("allowed_values", [])
    if not isinstance(raw_allowed, list) or len(raw_allowed) > 100:
        raise CsvQualityError("allowed_values must contain no more than 100 rules.")
    allowed_values: list[dict[str, Any]] = []
    allowed_columns: set[str] = set()
    for rule in raw_allowed:
        if not isinstance(rule, dict) or set(rule) - {"column", "values", "case_sensitive"}:
            raise CsvQualityError("Each allowed-values rule contains unsupported fields.")
        column = rule.get("column")
        if not isinstance(column, str) or not column.strip() or len(column) > 256:
            raise CsvQualityError("An allowed-values rule has an invalid column.")
        column = column.strip()
        if column in allowed_columns:
            raise CsvQualityError("Only one allowed-values rule is allowed per column.")
        allowed_columns.add(column)
        values = rule.get("values")
        if not isinstance(values, list) or not 1 <= len(values) <= 1000:
            raise CsvQualityError("An allowed-values rule must contain 1-1000 values.")
        if any(not isinstance(item, str) or not item.strip() or len(item) > 256 for item in values):
            raise CsvQualityError("Allowed values must be non-empty strings of at most 256 characters.")
        normalized_values = [item.strip() for item in values]
        case_sensitive = rule.get("case_sensitive", True)
        if not isinstance(case_sensitive, bool):
            raise CsvQualityError("case_sensitive must be a boolean.")
        comparable = normalized_values if case_sensitive else [item.casefold() for item in normalized_values]
        if len(set(comparable)) != len(comparable):
            raise CsvQualityError("An allowed-values rule contains duplicate values.")
        allowed_values.append({
            "column": column,
            "values": normalized_values,
            "case_sensitive": case_sensitive,
            "comparable_values": frozenset(comparable),
        })

    return {
        "format": RULES_FORMAT,
        "required_columns": required_columns,
        "required_values": required_values,
        "duplicate_keys": duplicate_keys,
        "numeric_ranges": numeric_ranges,
        "allowed_values": allowed_values,
    }


def validate_csv_rules(
    input_path: str | Path,
    rules_path: str | Path,
    *,
    delimiter: str | None = None,
) -> dict[str, Any]:
    """Validate bounded CSV rows and return row-numbered findings without source values."""
    source = _check_input(Path(input_path))
    rules = load_validation_rules(rules_path)
    detected = _detect_delimiter(source, delimiter)

    issues: list[dict[str, Any]] = []
    issue_counts: dict[str, int] = {}
    issue_count = 0
    rows_checked = 0
    blank_rows_skipped = 0

    def add_issue(
        row_number: int,
        code: str,
        columns: list[str],
        message: str,
        *,
        related_rows: list[int] | None = None,
    ) -> None:
        nonlocal issue_count
        issue_count += 1
        issue_counts[code] = issue_counts.get(code, 0) + 1
        if len(issues) < MAX_REPORTED_ISSUES:
            item: dict[str, Any] = {
                "row_number": row_number,
                "code": code,
                "columns": columns,
                "message": message,
            }
            if related_rows:
                item["related_rows"] = related_rows
            issues.append(item)

    try:
        with source.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, delimiter=detected, strict=True)
            raw_header = next(reader, None)
            if raw_header is None:
                raise CsvQualityError("Input CSV has no header row.")
            header = [item.strip() for item in raw_header]
            if not header or len(header) > MAX_COLUMNS:
                raise CsvQualityError(f"Header must contain between 1 and {MAX_COLUMNS} columns.")
            if any(not name for name in header):
                raise CsvQualityError("Header names cannot be empty.")
            if len(set(header)) != len(header):
                raise CsvQualityError("Header names must be unique after trimming whitespace.")

            positions = {name: index for index, name in enumerate(header)}
            referenced_columns = set(rules["required_columns"]) | set(rules["required_values"])
            for group in rules["duplicate_keys"]:
                referenced_columns.update(group)
            referenced_columns.update(rule["column"] for rule in rules["numeric_ranges"])
            referenced_columns.update(rule["column"] for rule in rules["allowed_values"])
            missing_headers = sorted(referenced_columns - set(header))
            if missing_headers:
                raise CsvQualityError(
                    "Rules reference columns that are missing from the CSV header: "
                    + ", ".join(missing_headers)
                )

            seen_keys: list[dict[tuple[str, ...], int]] = [
                {} for _ in rules["duplicate_keys"]
            ]
            tracked_duplicate_keys = 0
            for row_number, row in enumerate(reader, start=2):
                if _is_blank_row(row):
                    blank_rows_skipped += 1
                    continue
                rows_checked += 1
                if rows_checked > MAX_DATA_ROWS:
                    raise CsvQualityError(f"Input exceeds the {MAX_DATA_ROWS:,} data-row limit.")

                if len(row) != len(header):
                    add_issue(
                        row_number,
                        "row_width_mismatch",
                        [],
                        "Row field count differs from the header field count.",
                    )

                def cell(column: str) -> str:
                    index = positions[column]
                    return row[index].strip() if index < len(row) else ""

                for column in rules["required_values"]:
                    if not cell(column):
                        add_issue(
                            row_number,
                            "required_value_missing",
                            [column],
                            "A required value is blank or missing.",
                        )

                for group_index, columns in enumerate(rules["duplicate_keys"]):
                    key = tuple(cell(column) for column in columns)
                    # Incomplete keys are not compared. Add the column to required_values
                    # when blank key components should also be reported as errors.
                    if any(not value for value in key):
                        continue
                    first_row = seen_keys[group_index].get(key)
                    if first_row is None:
                        if tracked_duplicate_keys >= MAX_DUPLICATE_KEY_ENTRIES:
                            raise CsvQualityError(
                                "Validation exceeds the aggregate 100,000 unique duplicate-key entry limit; "
                                "reduce the number of rows or duplicate-key groups."
                            )
                        seen_keys[group_index][key] = row_number
                        tracked_duplicate_keys += 1
                    else:
                        add_issue(
                            row_number,
                            "duplicate_key",
                            columns,
                            "Duplicate key; see the first occurrence row number.",
                            related_rows=[first_row],
                        )

                for rule in rules["numeric_ranges"]:
                    column = rule["column"]
                    value = cell(column)
                    if not value:
                        continue
                    try:
                        number = Decimal(value)
                    except InvalidOperation:
                        number = Decimal("NaN")
                    if not number.is_finite():
                        add_issue(
                            row_number,
                            "invalid_numeric",
                            [column],
                            "Value is not a finite numeric value.",
                        )
                        continue
                    if rule["min"] is not None and number < rule["min"]:
                        add_issue(
                            row_number,
                            "numeric_below_min",
                            [column],
                            "Numeric value is below the configured minimum.",
                        )
                    if rule["max"] is not None and number > rule["max"]:
                        add_issue(
                            row_number,
                            "numeric_above_max",
                            [column],
                            "Numeric value is above the configured maximum.",
                        )

                for rule in rules["allowed_values"]:
                    column = rule["column"]
                    value = cell(column)
                    if not value:
                        continue
                    candidate = value if rule["case_sensitive"] else value.casefold()
                    if candidate not in rule["comparable_values"]:
                        add_issue(
                            row_number,
                            "value_not_allowed",
                            [column],
                            "Value is not in the configured allowed set.",
                        )

    except UnicodeError as exc:
        raise CsvQualityError("Input must be valid UTF-8 or UTF-8 with BOM.") from exc
    except csv.Error as exc:
        raise CsvQualityError("Input contains invalid CSV quoting or escaping.") from exc

    return {
        "format": "csv-quality-validation/v1",
        "rules_format": RULES_FORMAT,
        "status": "issues_found" if issue_count else "passed",
        "rows_checked": rows_checked,
        "blank_rows_skipped": blank_rows_skipped,
        "issue_count": issue_count,
        "issue_counts": issue_counts,
        "issues_truncated": issue_count > len(issues),
        "issues": issues,
        "limitations": (
            "Rows are logical CSV records; the header is record 1 and the first data record is record 2. "
            "Cell values are never included. Incomplete duplicate keys are skipped. "
            "Findings are review signals, not proof of business error."
        ),
    }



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
    tracked_distinct_values = 0
    non_empty = [0 for _ in header]
    missing = [0 for _ in header]
    numeric = [0 for _ in header]
    maximum_length = [0 for _ in header]
    seen_rows: set[bytes] = set()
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

            # Count formula-like values across the complete logical row, including overflow
            # cells beyond the header width. The separate malformed-row counter still flags them.
            formula_like_cells += sum(1 for value in row if _is_formula_like(value))

            for index in range(len(header)):
                value = row[index] if index < len(row) else ""
                normalized = value.strip()
                if not normalized:
                    missing[index] += 1
                    continue
                non_empty[index] += 1
                if normalized not in unique_values[index]:
                    if tracked_distinct_values >= MAX_PROFILE_DISTINCT_ENTRIES:
                        raise CsvQualityError(
                            "CSV exceeds the aggregate 500,000 distinct-value profile limit; "
                            "split the file or reduce the number of unique values."
                        )
                    unique_values[index].add(normalized)
                    tracked_distinct_values += 1
                maximum_length[index] = max(maximum_length[index], len(normalized))
                if _is_numeric(normalized):
                    numeric[index] += 1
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

    seen_rows: set[bytes] = set()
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
                if drop_duplicates:
                    fingerprint = _row_fingerprint(cleaned)
                    if fingerprint in seen_rows:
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



def render_validation_html(
    validation: dict[str, Any],
    *,
    file_name: str | None = None,
) -> str:
    """Render a standalone, escaped HTML view of a privacy-minimized validation result."""
    if not isinstance(validation, dict):
        raise CsvQualityError("Validation result must be an object.")

    status = validation.get("status")
    if status not in {"passed", "issues_found"}:
        raise CsvQualityError("Validation result has an unsupported status.")

    def count_value(value: Any, label: str) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise CsvQualityError(f"Validation result has an invalid {label}.")
        return value

    issue_count = count_value(validation.get("issue_count"), "issue count")
    rows_checked = count_value(validation.get("rows_checked"), "row count")
    blank_rows_skipped = count_value(validation.get("blank_rows_skipped"), "blank-row count")
    issue_counts = validation.get("issue_counts")
    issues = validation.get("issues")
    if not isinstance(issue_counts, dict) or not isinstance(issues, list):
        raise CsvQualityError("Validation result has an invalid issue summary.")

    def escaped(value: Any) -> str:
        return html_escape(str(value), quote=True)

    count_rows: list[str] = []
    for code, count in sorted(issue_counts.items()):
        if not isinstance(code, str):
            raise CsvQualityError("Validation result contains an invalid issue code.")
        normalized_count = count_value(count, "issue-category count")
        count_rows.append(
            f"<tr><th scope=\"row\">{escaped(code)}</th><td>{normalized_count:,}</td></tr>"
        )
    if not count_rows:
        count_rows.append('<tr><td colspan="2">No configured findings.</td></tr>')

    detail_rows: list[str] = []
    for issue in issues:
        if not isinstance(issue, dict):
            raise CsvQualityError("Validation result contains an invalid issue detail.")
        row_number = count_value(issue.get("row_number"), "record number")
        code = issue.get("code")
        columns = issue.get("columns")
        message = issue.get("message")
        related_rows = issue.get("related_rows", [])
        if not isinstance(code, str) or not isinstance(message, str):
            raise CsvQualityError("Validation result contains invalid issue text.")
        if not isinstance(columns, list) or any(not isinstance(column, str) for column in columns):
            raise CsvQualityError("Validation result contains invalid column names.")
        if not isinstance(related_rows, list):
            raise CsvQualityError("Validation result contains invalid related record numbers.")
        related_values = [
            count_value(value, "related record number") for value in related_rows
        ]
        column_text = ", ".join(escaped(column) for column in columns) if columns else "Row structure"
        related_text = (
            "First occurrence: record " + ", ".join(f"{value:,}" for value in related_values)
            if related_values else "—"
        )
        detail_rows.append(
            "<tr>"
            f"<td>{row_number:,}</td>"
            f"<td><code>{escaped(code)}</code></td>"
            f"<td>{column_text}</td>"
            f"<td>{escaped(message)}<br><small>{escaped(related_text)}</small></td>"
            "</tr>"
        )
    if not detail_rows:
        detail_rows.append('<tr><td colspan="4">No issue details to review.</td></tr>')

    shown_count = len(issues)
    truncated = validation.get("issues_truncated") is True or shown_count < issue_count
    if truncated:
        detail_notice = (
            '<p class="notice">This report displays '
            f"{shown_count:,} of {issue_count:,} findings. "
            "The detailed issue list is truncated; use the total counts above and do not treat "
            "the displayed rows as a complete list.</p>"
        )
    else:
        detail_notice = (
            f'<p class="muted">All {shown_count:,} reported issue details are displayed.</p>'
        )

    status_label = "Validation passed" if status == "passed" else "Issues found"
    status_class = "passed" if status == "passed" else "issues-found"
    source_line = (
        f'<p class="source">Source file: <code>{escaped(file_name)}</code></p>'
        if file_name else ""
    )
    limitation = validation.get("limitations", "")
    if not isinstance(limitation, str):
        raise CsvQualityError("Validation result has an invalid limitation message.")

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>CSV validation report</title>
<style>
:root {{ color-scheme: light; font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }}
body {{ margin: 0; padding: 2rem; background: #f5f7fa; color: #17212b; line-height: 1.5; }}
main {{ max-width: 1000px; margin: 0 auto; background: #fff; padding: 2rem; border: 1px solid #dce3ea; border-radius: 12px; }}
h1, h2 {{ line-height: 1.2; }} h1 {{ margin-top: 0; }}
.status {{ display: inline-block; padding: .35rem .7rem; border-radius: 5px; font-weight: 700; }}
.passed {{ background: #e7f6ed; color: #17643a; }}
.issues-found {{ background: #fff0dc; color: #8b4d08; }}
.summary {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: .8rem; margin: 1.3rem 0; }}
.metric {{ border: 1px solid #dce3ea; border-radius: 8px; padding: .9rem; }}
.metric strong {{ display: block; font-size: 1.5rem; }}
table {{ width: 100%; border-collapse: collapse; margin: .8rem 0 1.5rem; }}
th, td {{ text-align: left; vertical-align: top; border-bottom: 1px solid #e4e9ee; padding: .65rem; }}
thead th {{ background: #f0f3f6; }}
code {{ overflow-wrap: anywhere; }}
.notice {{ border-left: 4px solid #b66a13; padding: .65rem .9rem; background: #fff7eb; }}
.muted, small {{ color: #5b6671; }}
.source {{ color: #46515c; }}
footer {{ margin-top: 2rem; border-top: 1px solid #e4e9ee; padding-top: 1rem; }}
@media (max-width: 600px) {{ body {{ padding: .5rem; }} main {{ padding: 1rem; }} }}
</style>
</head>
<body>
<main>
<h1>CSV validation report</h1>
<p><span class="status {status_class}">{status_label}</span></p>
{source_line}
<section class="summary" aria-label="Validation summary">
<div class="metric"><span>Records checked</span><strong>{rows_checked:,}</strong></div>
<div class="metric"><span>Blank records skipped</span><strong>{blank_rows_skipped:,}</strong></div>
<div class="metric"><span>Total findings</span><strong>{issue_count:,}</strong></div>
<div class="metric"><span>Details displayed</span><strong>{shown_count:,}</strong></div>
</section>
<h2>Findings by rule</h2>
<table>
<thead><tr><th scope="col">Rule code</th><th scope="col">Findings</th></tr></thead>
<tbody>{''.join(count_rows)}</tbody>
</table>
<h2>Record-level details</h2>
{detail_notice}
<table>
<thead><tr><th scope="col">CSV record</th><th scope="col">Rule</th><th scope="col">Column</th><th scope="col">Explanation</th></tr></thead>
<tbody>{''.join(detail_rows)}</tbody>
</table>
<footer>
<p>Source cell values, complete source rows, duplicate-key values, and configured allowed values are intentionally omitted.</p>
<p>Rows are logical CSV records: the header is record 1 and the first data record is record 2. Findings are rule-based review signals, not proof of business error or a certification of data correctness.</p>
<p class="muted">{escaped(limitation)}</p>
</footer>
</main>
</body>
</html>
"""


def _write_text_exclusive(path: Path, content: str) -> None:
    destination = path.expanduser().resolve()
    if destination.exists():
        raise CsvQualityError("HTML report already exists; choose a new path to avoid overwriting data.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    report_created = False
    try:
        handle = destination.open("x", encoding="utf-8", newline="\n")
        report_created = True
        with handle:
            handle.write(content)
            handle.write("\n")
    except Exception:
        if report_created:
            destination.unlink(missing_ok=True)
        raise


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


def _publish_staged_outputs(outputs: list[tuple[Path, Path]]) -> None:
    """Publish a complete set of staged files without overwriting or leaving partial sets."""
    published: list[Path] = []
    try:
        for staged_path, destination in outputs:
            # Stage files are created in sibling temporary directories on the same filesystem.
            # A hard link publishes each complete file atomically and refuses existing paths.
            os.link(staged_path, destination)
            published.append(destination)
    except OSError:
        for destination in reversed(published):
            try:
                destination.unlink(missing_ok=True)
            except OSError:
                pass
        raise


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="csv-quality",
        description="Audit CSV quality locally and optionally create a separate cleaned copy.",
    )
    parser.add_argument("input", type=Path, help="Input CSV (UTF-8 or UTF-8 with BOM; up to 25 MiB).")
    parser.add_argument("--delimiter", choices=(",", ";", "TAB", "|"), help="Override automatic delimiter detection.")
    parser.add_argument("--json-report", type=Path, help="Write a JSON report without source cell values; existing files are never overwritten.")
    parser.add_argument("--rules-file", type=Path, help="Apply a strict JSON validation-rules file (csv-quality-rules/v1).")
    parser.add_argument("--issues-json", type=Path, help="Write a separate row-numbered JSON validation report; requires --rules-file.")
    parser.add_argument("--html-report", type=Path, help="Write a standalone, offline HTML validation report; requires --rules-file.")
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
    staging_directories: list[tempfile.TemporaryDirectory] = []
    try:
        input_path = args.input.expanduser().resolve()
        if args.issues_json and not args.rules_file:
            raise CsvQualityError("--issues-json requires --rules-file.")
        if args.html_report and not args.rules_file:
            raise CsvQualityError("--html-report requires --rules-file.")
        requested_outputs = [
            path.expanduser().resolve()
            for path in (args.output, args.json_report, args.issues_json, args.html_report)
            if path
        ]
        if len(requested_outputs) != len(set(requested_outputs)):
            raise CsvQualityError("All output files must use different paths.")
        protected_inputs = [input_path]
        if args.rules_file:
            protected_inputs.append(args.rules_file.expanduser().resolve())
        if any(path in requested_outputs for path in protected_inputs):
            raise CsvQualityError("Output paths must differ from the input and rules files.")
        if any(path.exists() for path in requested_outputs):
            raise CsvQualityError("An output path already exists; choose new paths to avoid overwriting data.")

        # Prepare every requested artifact in a temporary directory beside its destination.
        # No final output is visible until all computations and writes have succeeded.
        staged_paths: dict[Path, Path] = {}
        for destination in requested_outputs:
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary_directory = tempfile.TemporaryDirectory(
                prefix=".csv-quality-stage-",
                dir=destination.parent,
            )
            staging_directories.append(temporary_directory)
            staged_paths[destination] = Path(temporary_directory.name) / destination.name

        report = audit_csv(args.input, delimiter=delimiter).to_dict()
        validation = None
        if args.rules_file:
            validation = validate_csv_rules(args.input, args.rules_file, delimiter=delimiter)
            report["validation"] = validation

        staged_outputs: list[tuple[Path, Path]] = []
        if args.output:
            destination = args.output.expanduser().resolve()
            staged_output = staged_paths[destination]
            cleaning_result = clean_csv(
                args.input,
                staged_output,
                delimiter=delimiter,
                trim_whitespace=args.trim_whitespace,
                drop_blank_rows=args.drop_blank_rows,
                drop_duplicates=args.drop_duplicates,
                escape_formulas=args.escape_formulas,
            )
            cleaning_result["output_file"] = destination.name
            report["cleaning"] = cleaning_result
            staged_outputs.append((staged_output, destination))

        if args.json_report:
            destination = args.json_report.expanduser().resolve()
            staged_report = staged_paths[destination]
            _write_json_exclusive(staged_report, report)
            staged_outputs.append((staged_report, destination))

        if args.issues_json and validation is not None:
            destination = args.issues_json.expanduser().resolve()
            staged_issues = staged_paths[destination]
            _write_json_exclusive(staged_issues, validation)
            staged_outputs.append((staged_issues, destination))

        if args.html_report and validation is not None:
            destination = args.html_report.expanduser().resolve()
            staged_html = staged_paths[destination]
            _write_text_exclusive(
                staged_html,
                render_validation_html(validation, file_name=input_path.name),
            )
            staged_outputs.append((staged_html, destination))

        _publish_staged_outputs(staged_outputs)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1 if validation is not None and validation["issue_count"] else 0
    except (CsvQualityError, OSError) as exc:
        print(f"csv-quality: {exc}", file=sys.stderr)
        return 2
    finally:
        for temporary_directory in reversed(staging_directories):
            temporary_directory.cleanup()

if __name__ == "__main__":
    raise SystemExit(main())
