from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from ai_company.csv_quality import CsvQualityError, audit_csv, clean_csv, main, validate_csv_rules


def write(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8", newline="")
    return path


def test_audit_profiles_missing_duplicates_and_formula_cells(tmp_path: Path) -> None:
    source = write(
        tmp_path / "input.csv",
        "name,amount,note\nAlice,10,ok\nAlice,10,ok\nBob,,=1+1\n",
    )
    report = audit_csv(source)
    assert report.data_rows == 3
    assert report.duplicate_rows == 1
    assert report.malformed_rows == 0
    assert report.formula_like_cells == 1
    assert report.columns[1].missing_count == 1
    assert report.columns[1].numeric_count == 2
    assert report.to_dict()["columns"][0]["distinct_count"] == 2
    assert "Alice" not in json.dumps(report.to_dict())


def test_detects_semicolon_delimiter_and_utf8_bom(tmp_path: Path) -> None:
    source = tmp_path / "semi.csv"
    source.write_text("\ufeffname;city\nZoë;Đà Nẵng\n", encoding="utf-8")
    report = audit_csv(source)
    assert report.delimiter == ";"
    assert report.header == ("name", "city")
    assert report.data_rows == 1


def test_counts_blank_and_malformed_rows(tmp_path: Path) -> None:
    source = write(tmp_path / "rows.csv", "a,b\n1,2\n\n3\n4,5,6\n")
    report = audit_csv(source)
    assert report.data_rows == 3
    assert report.blank_rows == 1
    assert report.malformed_rows == 2


def test_rejects_empty_and_duplicate_headers(tmp_path: Path) -> None:
    empty_name = write(tmp_path / "empty-name.csv", "a, ,c\n1,2,3\n")
    duplicate = write(tmp_path / "duplicate.csv", "a, a\n1,2\n")
    with pytest.raises(CsvQualityError, match="cannot be empty"):
        audit_csv(empty_name)
    with pytest.raises(CsvQualityError, match="unique"):
        audit_csv(duplicate)


def test_cleaning_is_opt_in_and_never_changes_source(tmp_path: Path) -> None:
    source = write(tmp_path / "raw.csv", "name,value\n Alice , 1 \n\nAlice,1\nBob,2\n")
    original = source.read_bytes()
    output = tmp_path / "clean.csv"
    result = clean_csv(
        source,
        output,
        trim_whitespace=True,
        drop_blank_rows=True,
        drop_duplicates=True,
    )
    assert source.read_bytes() == original
    assert result["rows_written"] == 2
    assert result["blank_rows_removed"] == 1
    assert result["duplicate_rows_removed"] == 1
    with output.open("r", encoding="utf-8-sig", newline="") as handle:
        assert list(csv.reader(handle)) == [["name", "value"], ["Alice", "1"], ["Bob", "2"]]


def test_output_must_be_distinct_and_must_not_exist(tmp_path: Path) -> None:
    source = write(tmp_path / "same.csv", "a\n1\n")
    with pytest.raises(CsvQualityError, match="differ"):
        clean_csv(source, source)
    existing = write(tmp_path / "exists.csv", "keep\n")
    with pytest.raises(CsvQualityError, match="already exists"):
        clean_csv(source, existing)
    assert existing.read_text(encoding="utf-8") == "keep\n"


def test_formula_escaping_only_changes_output_copy(tmp_path: Path) -> None:
    source = write(tmp_path / "formula.csv", "label,value\nTotal,=SUM(A1:A2)\nLoss,-12.5\n")
    output = tmp_path / "escaped.csv"
    result = clean_csv(source, output, escape_formulas=True)
    assert result["formula_cells_escaped"] == 1
    assert output.read_text(encoding="utf-8-sig").splitlines() == [
        "label,value",
        "Total,'=SUM(A1:A2)",
        "Loss,-12.5",
    ]


def test_cli_writes_report_and_cleaned_copy(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = write(tmp_path / "input.csv", "name,value\n A ,1\n")
    output = tmp_path / "clean.csv"
    report_path = tmp_path / "report.json"
    result = main([str(source), "--output", str(output), "--trim-whitespace", "--json-report", str(report_path)])
    captured = capsys.readouterr()
    assert result == 0
    assert json.loads(captured.out)["cleaning"]["rows_written"] == 1
    assert json.loads(report_path.read_text(encoding="utf-8"))["data_rows"] == 1
    assert output.read_text(encoding="utf-8-sig").splitlines() == ["name,value", "A,1"]


def test_cli_reports_invalid_file_with_nonzero_exit(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = write(tmp_path / "invalid.csv", "a,a\n1,2\n")
    result = main([str(source)])
    captured = capsys.readouterr()
    assert result == 2
    assert "unique" in captured.err


def test_row_limit_is_enforced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import ai_company.csv_quality as module

    source = write(tmp_path / "many.csv", "a\n1\n2\n")
    monkeypatch.setattr(module, "MAX_DATA_ROWS", 1)
    with pytest.raises(CsvQualityError, match="row limit"):
        audit_csv(source)


def test_cleaner_does_not_delete_a_file_created_after_initial_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = write(tmp_path / "source.csv", "a\n1\n")
    output = (tmp_path / "raced.csv").resolve()
    original_open = Path.open

    def racing_open(path: Path, mode: str = "r", *args: object, **kwargs: object):
        if path.resolve() == output and mode == "x":
            with original_open(path, "w", encoding="utf-8") as handle:
                handle.write("another process owns this file\n")
            raise FileExistsError(str(path))
        return original_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", racing_open)
    with pytest.raises(FileExistsError):
        clean_csv(source, output)
    assert output.read_text(encoding="utf-8") == "another process owns this file\n"


def test_cli_rejects_colliding_output_paths_before_writing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = write(tmp_path / "input.csv", "a\n1\n")
    same = tmp_path / "same.json"
    result = main([str(source), "--output", str(same), "--json-report", str(same)])
    captured = capsys.readouterr()
    assert result == 2
    assert "different paths" in captured.err
    assert not same.exists()
def test_cli_prechecks_all_outputs_before_creating_any(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = write(tmp_path / "input.csv", "a\n1\n")
    existing_report = write(tmp_path / "report.json", "keep this report\n")
    output = tmp_path / "clean.csv"
    result = main([str(source), "--output", str(output), "--json-report", str(existing_report)])
    captured = capsys.readouterr()
    assert result == 2
    assert "already exists" in captured.err
    assert existing_report.read_text(encoding="utf-8") == "keep this report\n"
    assert not output.exists()



def write_rules(path: Path, rules: dict) -> Path:
    path.write_text(json.dumps(rules), encoding="utf-8")
    return path


def test_configurable_validation_reports_row_numbers_without_source_values(tmp_path: Path) -> None:
    source = write(
        tmp_path / "records.csv",
        "id,tenant,amount,status,required\n"
        "1,A,10,active,present\n"
        "1,A,-5,BAD,\n"
        ",A,abc,pending,present\n"
        "2,A,120,active,present\n",
    )
    rules = write_rules(
        tmp_path / "rules.json",
        {
            "format": "csv-quality-rules/v1",
            "required_columns": ["id", "tenant", "amount", "status", "required"],
            "required_values": ["id", "required"],
            "duplicate_keys": [["id"], ["tenant", "id"]],
            "numeric_ranges": [{"column": "amount", "min": "0", "max": "100"}],
            "allowed_values": [
                {"column": "status", "values": ["active", "pending"], "case_sensitive": False}
            ],
        },
    )

    report = validate_csv_rules(source, rules)

    assert report["status"] == "issues_found"
    assert report["rows_checked"] == 4
    assert report["issue_count"] == 8
    assert report["issue_counts"] == {
        "required_value_missing": 2,
        "duplicate_key": 2,
        "numeric_below_min": 1,
        "value_not_allowed": 1,
        "invalid_numeric": 1,
        "numeric_above_max": 1,
    }
    duplicate = [item for item in report["issues"] if item["code"] == "duplicate_key"]
    assert duplicate == [
        {
            "row_number": 3,
            "code": "duplicate_key",
            "columns": ["id"],
            "message": "Duplicate key; see the first occurrence row number.",
            "related_rows": [2],
        },
        {
            "row_number": 3,
            "code": "duplicate_key",
            "columns": ["tenant", "id"],
            "message": "Duplicate key; see the first occurrence row number.",
            "related_rows": [2],
        },
    ]
    serialized = json.dumps(report)
    for source_value in ("BAD", "abc", "120", "present", "active", "pending"):
        assert source_value not in serialized


def test_duplicate_composite_key_skips_incomplete_key_values(tmp_path: Path) -> None:
    source = write(
        tmp_path / "composite.csv",
        "tenant,order_id\nA,1\nA,1\nA,\nA,\n",
    )
    rules = write_rules(
        tmp_path / "rules.json",
        {
            "format": "csv-quality-rules/v1",
            "duplicate_keys": [["tenant", "order_id"]],
        },
    )

    report = validate_csv_rules(source, rules)

    duplicates = [item for item in report["issues"] if item["code"] == "duplicate_key"]
    assert len(duplicates) == 1
    assert duplicates[0]["row_number"] == 3
    assert duplicates[0]["related_rows"] == [2]


def test_validation_requires_all_declared_headers(tmp_path: Path) -> None:
    source = write(tmp_path / "records.csv", "id,amount\n1,10\n")
    rules = write_rules(
        tmp_path / "rules.json",
        {
            "format": "csv-quality-rules/v1",
            "required_columns": ["id", "missing_column"],
        },
    )

    with pytest.raises(CsvQualityError, match="missing from the CSV header"):
        validate_csv_rules(source, rules)


@pytest.mark.parametrize(
    "rules",
    [
        {"format": "csv-quality-rules/v1", "unexpected": True},
        {"format": "csv-quality-rules/v1", "required_values": ["id", "id"]},
        {
            "format": "csv-quality-rules/v1",
            "numeric_ranges": [{"column": "amount", "min": "10", "max": "1"}],
        },
        {
            "format": "csv-quality-rules/v1",
            "allowed_values": [{"column": "state", "values": ["A", "a"], "case_sensitive": False}],
        },
        {
            "format": "csv-quality-rules/v1",
            "duplicate_keys": [["id", "id"]],
        },
    ],
)
def test_validation_rejects_invalid_rule_documents(tmp_path: Path, rules: dict) -> None:
    source = write(tmp_path / "records.csv", "id,amount,state\n1,10,A\n")
    rules_path = write_rules(tmp_path / "rules.json", rules)

    with pytest.raises(CsvQualityError):
        validate_csv_rules(source, rules_path)


def test_validation_caps_issue_details_but_keeps_total_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import ai_company.csv_quality as module

    source = write(tmp_path / "records.csv", "id,note\n,x1\n,x2\n,x3\n")
    rules = write_rules(
        tmp_path / "rules.json",
        {"format": "csv-quality-rules/v1", "required_values": ["id"]},
    )
    monkeypatch.setattr(module, "MAX_REPORTED_ISSUES", 2)

    report = validate_csv_rules(source, rules)

    assert report["issue_count"] == 3
    assert len(report["issues"]) == 2
    assert report["issues_truncated"] is True


def test_validation_truncation_flag_when_details_exceed_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import ai_company.csv_quality as module

    source = write(tmp_path / "records.csv", "id,note\n,x1\n,x2\n,x3\n")
    rules = write_rules(
        tmp_path / "rules.json",
        {"format": "csv-quality-rules/v1", "required_values": ["id"]},
    )
    monkeypatch.setattr(module, "MAX_REPORTED_ISSUES", 1)

    report = validate_csv_rules(source, rules)

    assert report["issue_count"] == 3
    assert len(report["issues"]) == 1
    assert report["issues_truncated"] is True


def test_cli_writes_row_numbered_issue_report_and_returns_one_for_findings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = write(tmp_path / "records.csv", "id,status\n1,ok\n1,bad\n")
    rules = write_rules(
        tmp_path / "rules.json",
        {
            "format": "csv-quality-rules/v1",
            "duplicate_keys": [["id"]],
            "allowed_values": [{"column": "status", "values": ["ok"]}],
        },
    )
    issues_path = tmp_path / "issues.json"
    summary_path = tmp_path / "summary.json"

    result = main([
        str(source),
        "--rules-file", str(rules),
        "--issues-json", str(issues_path),
        "--json-report", str(summary_path),
    ])

    captured = capsys.readouterr()
    assert result == 1
    assert json.loads(issues_path.read_text(encoding="utf-8"))["issue_count"] == 2
    assert json.loads(summary_path.read_text(encoding="utf-8"))["validation"]["status"] == "issues_found"
    assert "issues_found" in captured.out


def test_cli_rules_file_cannot_be_used_as_an_output_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = write(tmp_path / "records.csv", "id\n1\n")
    rules = write_rules(
        tmp_path / "rules.json",
        {"format": "csv-quality-rules/v1", "required_values": ["id"]},
    )

    result = main([
        str(source),
        "--rules-file", str(rules),
        "--issues-json", str(rules),
    ])

    captured = capsys.readouterr()
    assert result == 2
    assert "differ from the input and rules files" in captured.err
    assert json.loads(rules.read_text(encoding="utf-8"))["format"] == "csv-quality-rules/v1"


def test_cli_requires_rules_file_for_issue_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = write(tmp_path / "records.csv", "id\n1\n")
    result = main([str(source), "--issues-json", str(tmp_path / "issues.json")])
    captured = capsys.readouterr()
    assert result == 2
    assert "--issues-json requires --rules-file" in captured.err
    assert not (tmp_path / "issues.json").exists()



def test_validation_reports_malformed_row_width_with_record_number(tmp_path: Path) -> None:
    source = write(tmp_path / "records.csv", "id,note\n1\n")
    rules = write_rules(
        tmp_path / "rules.json",
        {"format": "csv-quality-rules/v1", "required_columns": ["id", "note"]},
    )

    report = validate_csv_rules(source, rules)

    assert report["issue_count"] == 1
    assert report["issues"] == [
        {
            "row_number": 2,
            "code": "row_width_mismatch",
            "columns": [],
            "message": "Row field count differs from the header field count.",
        }
    ]


def test_cli_returns_zero_when_configured_validation_has_no_findings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = write(tmp_path / "records.csv", "id,status\n1,ok\n2,closed\n")
    rules = write_rules(
        tmp_path / "rules.json",
        {
            "format": "csv-quality-rules/v1",
            "required_columns": ["id", "status"],
            "required_values": ["id", "status"],
            "duplicate_keys": [["id"]],
            "allowed_values": [{"column": "status", "values": ["ok", "closed"]}],
        },
    )

    result = main([str(source), "--rules-file", str(rules)])
    captured = capsys.readouterr()

    assert result == 0
    assert json.loads(captured.out)["validation"]["status"] == "passed"


def test_numeric_rule_must_have_at_least_one_finite_bound(tmp_path: Path) -> None:
    source = write(tmp_path / "records.csv", "amount\n1\n")
    rules = write_rules(
        tmp_path / "rules.json",
        {
            "format": "csv-quality-rules/v1",
            "numeric_ranges": [{"column": "amount", "min": None, "max": None}],
        },
    )

    with pytest.raises(CsvQualityError, match="finite minimum or maximum"):
        validate_csv_rules(source, rules)
