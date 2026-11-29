from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai_company.csv_schema_guard import SchemaGuardError, build_manifest, compare_manifests, main


def write(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8", newline="")
    return path


def test_manifest_contains_schema_not_cell_values(tmp_path: Path) -> None:
    source = write(tmp_path / "baseline.csv", "customer_id,amount,active\n00123,12.5,true\n00456,10,false\n")
    manifest = build_manifest(source)
    assert manifest["format"] == "csv-schema-guard/v1"
    assert [c["inferred_type"] for c in manifest["columns"]] == ["text", "number", "boolean"]
    assert "00123" not in json.dumps(manifest)
    assert manifest["data_rows"] == 2


def test_detects_added_and_removed_columns(tmp_path: Path) -> None:
    base = build_manifest(write(tmp_path / "base.csv", "id,amount\n1,2\n"))
    current = build_manifest(write(tmp_path / "new.csv", "id,status\n1,paid\n"))
    report = compare_manifests(base, current)
    assert report["drift"]["added_columns"] == ["status"]
    assert report["drift"]["removed_columns"] == ["amount"]
    assert report["has_drift"] is True


def test_detects_column_reordering(tmp_path: Path) -> None:
    base = build_manifest(write(tmp_path / "base.csv", "id,name,amount\n1,Ada,2\n"))
    current = build_manifest(write(tmp_path / "new.csv", "name,id,amount\nAda,1,2\n"))
    assert compare_manifests(base, current)["drift"]["columns_reordered"] is True


def test_detects_type_change_and_null_rate_increase(tmp_path: Path) -> None:
    base = build_manifest(write(tmp_path / "base.csv", "id,amount\n1,10\n2,20\n3,30\n4,40\n"))
    current = build_manifest(write(tmp_path / "new.csv", "id,amount\n1,unknown\n2,\n3,\n4,\n"))
    report = compare_manifests(base, current, null_increase_tolerance=0.2)
    assert report["drift"]["type_changes"] == [{"column": "amount", "before": "number", "after": "text"}]
    assert report["drift"]["null_rate_increases"][0]["column"] == "amount"


def test_row_count_threshold_is_configurable(tmp_path: Path) -> None:
    base = build_manifest(write(tmp_path / "base.csv", "id\n1\n2\n3\n4\n"))
    current = build_manifest(write(tmp_path / "new.csv", "id\n1\n2\n"))
    assert compare_manifests(base, current, row_count_change_tolerance=0.25)["drift"]["row_count_changed"]
    assert not compare_manifests(base, current, row_count_change_tolerance=0.75)["drift"]["row_count_changed"]


def test_delimiter_change_is_reported(tmp_path: Path) -> None:
    base = build_manifest(write(tmp_path / "base.csv", "id,name\n1,Ada\n"))
    current = build_manifest(write(tmp_path / "new.csv", "id;name\n1;Ada\n"))
    assert compare_manifests(base, current)["drift"]["delimiter_changed"] is True


def test_no_material_drift_when_schema_and_quality_match(tmp_path: Path) -> None:
    base = build_manifest(write(tmp_path / "base.csv", "id,value\n1,10\n2,20\n"))
    current = build_manifest(write(tmp_path / "new.csv", "id,value\n3,30\n4,40\n"))
    report = compare_manifests(base, current)
    assert report["status"] == "no_material_drift"
    assert report["has_drift"] is False


def test_manifest_validation_rejects_duplicate_names_and_bad_positions(tmp_path: Path) -> None:
    base = build_manifest(write(tmp_path / "base.csv", "id,name\n1,Ada\n"))
    duplicate = json.loads(json.dumps(base))
    duplicate["columns"][1]["name"] = "id"
    with pytest.raises(SchemaGuardError, match="unique"):
        compare_manifests(duplicate, base)
    bad_position = json.loads(json.dumps(base))
    bad_position["columns"][0]["position"] = True
    with pytest.raises(SchemaGuardError, match="positions"):
        compare_manifests(bad_position, base)


def test_threshold_validation_rejects_non_finite_and_out_of_range(tmp_path: Path) -> None:
    base = build_manifest(write(tmp_path / "base.csv", "id\n1\n"))
    with pytest.raises(SchemaGuardError, match="between 0 and 1"):
        compare_manifests(base, base, null_increase_tolerance=float("nan"))
    with pytest.raises(SchemaGuardError, match="between 0 and 1"):
        compare_manifests(base, base, row_count_change_tolerance=2)


def test_cli_baseline_and_compare_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    baseline_input = write(tmp_path / "baseline.csv", "id,value\n1,10\n2,20\n")
    baseline_path = tmp_path / "schema.json"
    assert main(["baseline", str(baseline_input), "--out", str(baseline_path)]) == 0
    capsys.readouterr()
    current = write(tmp_path / "current.csv", "id,value,status\n1,10,ok\n2,20,ok\n")
    report_path = tmp_path / "drift.json"
    assert main(["compare", str(current), "--baseline", str(baseline_path), "--report", str(report_path)]) == 1
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["status"] == "drift_detected"
    assert json.loads(report_path.read_text(encoding="utf-8"))["has_drift"] is True


def test_baseline_and_report_are_never_overwritten(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = write(tmp_path / "input.csv", "id\n1\n")
    baseline = write(tmp_path / "schema.json", '{"owner":"keep"}\n')
    assert main(["baseline", str(source), "--out", str(baseline)]) == 2
    assert baseline.read_text(encoding="utf-8") == '{"owner":"keep"}\n'
    valid_manifest = tmp_path / "valid.json"
    valid_manifest.write_text(json.dumps(build_manifest(source)), encoding="utf-8")
    report = write(tmp_path / "report.json", "keep report\n")
    assert main(["compare", str(source), "--baseline", str(valid_manifest), "--report", str(report)]) == 2
    assert report.read_text(encoding="utf-8") == "keep report\n"
    assert "already exists" in capsys.readouterr().err


def test_malformed_rows_are_reported(tmp_path: Path) -> None:
    base = build_manifest(write(tmp_path / "base.csv", "id,name\n1,Ada\n"))
    current = build_manifest(write(tmp_path / "bad.csv", "id,name\n1,Ada\n2\n"))
    report = compare_manifests(base, current)
    assert report["drift"]["malformed_rows"] == 1
    assert report["has_drift"] is True


def test_rejects_duplicate_headers(tmp_path: Path) -> None:
    source = write(tmp_path / "bad.csv", "id,id\n1,2\n")
    with pytest.raises(SchemaGuardError, match="unique"):
        build_manifest(source)

def test_standalone_product_copy_matches_tested_module() -> None:
    repository_root = Path(__file__).resolve().parents[1]
    main_module = repository_root / "src" / "ai_company" / "csv_schema_guard.py"
    product_module = repository_root / "products" / "csv-schema-guard" / "csv_schema_guard.py"
    assert product_module.read_bytes() == main_module.read_bytes()

def test_manifest_rejects_missing_or_invalid_counters(tmp_path: Path) -> None:
    base = build_manifest(write(tmp_path / "base.csv", "id\n1\n"))
    broken = json.loads(json.dumps(base))
    broken["columns"][0]["observed_non_empty"] = True
    with pytest.raises(SchemaGuardError, match="observed_non_empty"):
        compare_manifests(broken, base)
    broken = json.loads(json.dumps(base))
    broken["malformed_rows"] = -1
    with pytest.raises(SchemaGuardError, match="malformed_rows"):
        compare_manifests(broken, base)

def test_checked_in_sample_report_matches_actual_sample_drift() -> None:
    repository_root = Path(__file__).resolve().parents[1]
    product = repository_root / "products" / "csv-schema-guard"
    baseline = build_manifest(product / "sample_baseline.csv")
    current = build_manifest(product / "sample_changed.csv")
    actual = compare_manifests(baseline, current)
    expected = json.loads((product / "sample_drift_report.json").read_text(encoding="utf-8"))
    assert actual == expected



def test_manifest_aggregates_column_types_without_retaining_rows(tmp_path: Path) -> None:
    source = write(
        tmp_path / "streamed.csv",
        "id,active,optional,mixed\\n"
        "001,true,,1\\n"
        "002,false,x,word\\n"
        "003,true,,2\\n"
        "004,false,y,word2\\n"
        "005,true,,3\\n"
        "006,false,z\\n",
    )

    manifest = build_manifest(source)
    columns = {column["name"]: column for column in manifest["columns"]}

    assert manifest["data_rows"] == 6
    assert manifest["malformed_rows"] == 1
    assert columns["id"]["inferred_type"] == "text"
    assert columns["active"]["inferred_type"] == "boolean"
    assert columns["optional"]["observed_non_empty"] == 3
    assert columns["optional"]["null_ratio"] == 0.5
    assert columns["mixed"]["inferred_type"] == "mixed"
    assert columns["mixed"]["observed_non_empty"] == 5
    assert columns["mixed"]["null_ratio"] == pytest.approx(1 / 6, abs=0.000001)
