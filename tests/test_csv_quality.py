from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from ai_company.csv_quality import CsvQualityError, audit_csv, clean_csv, main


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
