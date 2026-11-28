from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from ai_company.csv_quality import (
    CsvQualityError,
    audit_csv,
    clean_csv,
    main,
    render_validation_html,
    validate_csv_rules,
)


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



def test_html_report_escapes_untrusted_headers_and_omits_source_values(tmp_path: Path) -> None:
    dangerous_header = '<img src=x onerror="alert(1)">'
    secret_cell_value = "SOURCE-CELL-DO-NOT-RENDER"
    source = write(
        tmp_path / "input.csv",
        f'id,{dangerous_header}\n1,{secret_cell_value}\n2,\n',
    )
    rules = write_rules(
        tmp_path / "rules.json",
        {
            "format": "csv-quality-rules/v1",
            "required_values": [dangerous_header],
        },
    )

    validation = validate_csv_rules(source, rules)
    rendered = render_validation_html(
        validation,
        file_name='</title><script>alert("file")</script>.csv',
    )

    assert "CSV validation report" in rendered
    assert "required_value_missing" in rendered
    assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in rendered
    assert "&lt;script&gt;" in rendered
    assert "<img src=x" not in rendered
    assert "<script>" not in rendered
    assert secret_cell_value not in rendered
    assert "default-src 'none'" in rendered


def test_html_report_discloses_full_count_when_details_are_truncated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import ai_company.csv_quality as module

    source = write(tmp_path / "records.csv", "id,note\n,x1\n,x2\n,x3\n")
    rules = write_rules(
        tmp_path / "rules.json",
        {"format": "csv-quality-rules/v1", "required_values": ["id"]},
    )
    monkeypatch.setattr(module, "MAX_REPORTED_ISSUES", 1)

    validation = validate_csv_rules(source, rules)
    rendered = render_validation_html(validation)

    assert validation["issue_count"] == 3
    assert len(validation["issues"]) == 1
    assert "1 of 3 findings" in rendered
    assert "The detailed issue list is truncated" in rendered
    assert "Total findings</span><strong>3</strong>" in rendered


def test_cli_writes_standalone_html_report_and_returns_one_for_findings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = write(tmp_path / "records.csv", "id,status\n1,ok\n1,private-cell-value\n")
    rules = write_rules(
        tmp_path / "rules.json",
        {
            "format": "csv-quality-rules/v1",
            "duplicate_keys": [["id"]],
            "allowed_values": [{"column": "status", "values": ["ok"]}],
        },
    )
    html_path = tmp_path / "validation.html"

    result = main([
        str(source),
        "--rules-file", str(rules),
        "--html-report", str(html_path),
    ])

    captured = capsys.readouterr()
    rendered = html_path.read_text(encoding="utf-8")
    assert result == 1
    assert "issues_found" in captured.out
    assert "duplicate_key" in rendered
    assert "value_not_allowed" in rendered
    assert "private-cell-value" not in rendered
    assert "<script" not in rendered.lower()
    assert "http://" not in rendered.lower()
    assert "https://" not in rendered.lower()


def test_cli_requires_rules_file_for_html_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = write(tmp_path / "records.csv", "id\n1\n")
    html_path = tmp_path / "report.html"

    result = main([str(source), "--html-report", str(html_path)])
    captured = capsys.readouterr()

    assert result == 2
    assert "--html-report requires --rules-file" in captured.err
    assert not html_path.exists()


def test_cli_rejects_colliding_html_and_json_output_paths(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = write(tmp_path / "records.csv", "id\n1\n")
    rules = write_rules(
        tmp_path / "rules.json",
        {"format": "csv-quality-rules/v1", "required_values": ["id"]},
    )
    same = tmp_path / "same-output.txt"

    result = main([
        str(source),
        "--rules-file", str(rules),
        "--issues-json", str(same),
        "--html-report", str(same),
    ])
    captured = capsys.readouterr()

    assert result == 2
    assert "different paths" in captured.err
    assert not same.exists()


def test_html_report_renderer_rejects_invalid_summary_shape() -> None:
    with pytest.raises(CsvQualityError, match="unsupported status"):
        render_validation_html({"status": "unknown"})


def test_clean_csv_does_not_retain_row_fingerprints_when_deduplication_is_disabled(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import ai_company.csv_quality as module

    source = write(tmp_path / "records.csv", "id,note\\n1,first\\n2,second\\n")
    output = tmp_path / "cleaned.csv"

    def unexpected_fingerprint(row: list[str]) -> bytes:
        raise AssertionError("row fingerprints are unnecessary when duplicate removal is disabled")

    monkeypatch.setattr(module, "_row_fingerprint", unexpected_fingerprint)
    result = module.clean_csv(source, output)

    assert result["rows_written"] == 2
    assert output.read_text(encoding="utf-8-sig") == "id,note\\n1,first\\n2,second\\n"


def test_audit_counts_formula_like_cells_in_overflow_fields(tmp_path: Path) -> None:
    source = write(
        tmp_path / "overflow-formula.csv",
        "id,note\n1,ordinary,=SUM(A1:A2)\n",
    )
    report = audit_csv(source)
    assert report.malformed_rows == 1
    assert report.formula_like_cells == 1


def test_audit_stops_before_profile_distinct_value_memory_limit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import ai_company.csv_quality as module

    source = write(tmp_path / "many-unique.csv", "left,right\nx,y\nz,y\n")
    monkeypatch.setattr(module, "MAX_PROFILE_DISTINCT_ENTRIES", 2)
    with pytest.raises(CsvQualityError, match="500,000 distinct-value profile limit"):
        audit_csv(source)


def test_validation_bounds_aggregate_duplicate_key_memory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import ai_company.csv_quality as module

    source = write(tmp_path / "many-keys.csv", "id\nA\nB\n")
    rules = write_rules(
        tmp_path / "many-keys.json",
        {"format": "csv-quality-rules/v1", "duplicate_keys": [["id"]]},
    )
    monkeypatch.setattr(module, "MAX_DUPLICATE_KEY_ENTRIES", 1)
    with pytest.raises(CsvQualityError, match="100,000 unique duplicate-key entry limit"):
        validate_csv_rules(source, rules)


def test_cli_publishes_all_outputs_or_rolls_back_the_complete_set(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import ai_company.csv_quality as module

    source = write(tmp_path / "input.csv", "id,status\n1,ok\n1,bad\n")
    rules = write_rules(
        tmp_path / "rules.json",
        {
            "format": "csv-quality-rules/v1",
            "duplicate_keys": [["id"]],
            "allowed_values": [{"column": "status", "values": ["ok"]}],
        },
    )
    summary = tmp_path / "summary.json"
    issues = tmp_path / "issues.json"
    original_link = module.os.link
    link_calls = 0

    def fail_second_publish(source_path, destination_path, *args, **kwargs):
        nonlocal link_calls
        link_calls += 1
        if link_calls == 2:
            raise OSError("simulated second-output publication failure")
        return original_link(source_path, destination_path, *args, **kwargs)

    monkeypatch.setattr(module.os, "link", fail_second_publish)
    result = main([
        str(source),
        "--rules-file", str(rules),
        "--json-report", str(summary),
        "--issues-json", str(issues),
    ])
    captured = capsys.readouterr()

    assert result == 2
    assert "simulated second-output publication failure" in captured.err
    assert not summary.exists()
    assert not issues.exists()
    assert list(tmp_path.glob(".csv-quality-stage-*")) == []
    assert source.read_text(encoding="utf-8") == "id,status\n1,ok\n1,bad\n"
    assert json.loads(rules.read_text(encoding="utf-8"))["format"] == "csv-quality-rules/v1"


def test_cli_does_not_overwrite_output_created_after_preflight(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import ai_company.csv_quality as module

    source = write(tmp_path / "input.csv", "id\n1\n")
    summary = tmp_path / "summary.json"
    foreign_content = "created by another process\n"
    original_link = module.os.link

    def create_racing_file(staged_path, destination_path, *args, **kwargs):
        destination_path = Path(destination_path)
        destination_path.write_text(foreign_content, encoding="utf-8")
        return original_link(staged_path, destination_path, *args, **kwargs)

    monkeypatch.setattr(module.os, "link", create_racing_file)
    result = main([str(source), "--json-report", str(summary)])
    assert result == 2
    assert summary.read_text(encoding="utf-8") == foreign_content
    assert list(tmp_path.glob(".csv-quality-stage-*")) == []

