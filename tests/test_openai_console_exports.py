from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import date, datetime, timedelta, timezone
import hashlib

import pytest

from ai_company.llm.openai_console_exports import (
    OpenAIConsoleCostExportDeclaration,
    OpenAIConsoleCostExportIntake,
    OpenAIConsoleExportIntakeBlocker,
    assess_openai_console_cost_export,
)


EXPORTED_AT = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)


def declaration(**overrides):
    values = {
        "organization_reference": "org-example-001",
        "service_period_start": date(2026, 10, 1),
        "service_period_end": date(2026, 10, 31),
        "exported_at": EXPORTED_AT,
        "invoice_reference": "invoice-example-001",
        "operator_attested_official_console_export": True,
    }
    values.update(overrides)
    return OpenAIConsoleCostExportDeclaration(**values)


def test_cost_export_intake_creates_content_bound_manifest_without_trusting_source():
    raw = b"start,end,amount\n2026-10-01,2026-10-02,1.25\n"
    result = assess_openai_console_cost_export(raw, declaration())

    assert result.organization_reference == "org-example-001"
    assert result.project_scope == "all_projects"
    assert result.data_row_count == 1
    assert result.columns == ("start", "end", "amount")
    assert result.raw_csv_sha256 == hashlib.sha256(raw).hexdigest()
    assert result.verification_status == "blocked"
    assert result.source_authenticated is False
    assert result.independently_verified is False
    assert result.invoice_reconciled is False
    assert result.settlement_eligible is False
    assert result.automatic_rollup_permitted is False
    assert OpenAIConsoleExportIntakeBlocker.PROVIDER_SIGNATURE_NOT_ATTACHED in result.blockers


def test_cost_export_intake_records_single_project_scope_when_declared():
    result = assess_openai_console_cost_export(
        b"day,line_item,amount\n2026-10-01,model-input,2.50\n",
        declaration(project_reference="proj-example-001"),
    )

    assert result.project_scope == "single_project"
    assert result.project_reference == "proj-example-001"
    assert result.as_dict()["project_scope"] == "single_project"


def test_cost_export_intake_accepts_utf8_bom_and_quoted_csv_fields():
    raw = (
        b'\xef\xbb\xbf"service date","line item","amount"\r\n'
        b'"2026-10-01","model, input","1.25"\r\n'
    )
    result = assess_openai_console_cost_export(raw, declaration())

    assert result.columns == ("service date", "line item", "amount")
    assert result.data_row_count == 1


def test_header_only_export_is_not_inferred_as_zero_cost():
    result = assess_openai_console_cost_export(
        b"start,end,amount\n",
        declaration(),
    )

    assert result.data_row_count == 0
    assert result.empty_export is True
    assert result.zero_cost_inferred is False
    assert result.as_dict()["zero_cost_inferred"] is False


def test_csv_manifest_does_not_retain_raw_cell_values():
    raw = b"day,line_item,amount\n2026-10-01,distinct-private-cell,98.76\n"
    result = assess_openai_console_cost_export(raw, declaration())
    view = result.as_dict()

    assert "distinct-private-cell" not in repr(view)
    assert "98.76" not in repr(view)
    assert "raw_csv_content" not in view
    assert "raw_csv_sha256" in view
    assert view["raw_csv_sha256"] == hashlib.sha256(raw).hexdigest()


def test_same_csv_and_declaration_produce_identical_manifest():
    raw = b"day,line_item,amount\n2026-10-01,model-input,1.25\n"
    left = assess_openai_console_cost_export(raw, declaration())
    right = assess_openai_console_cost_export(raw, declaration())

    assert left.raw_csv_sha256 == right.raw_csv_sha256
    assert left.header_sha256 == right.header_sha256
    assert left.manifest_sha256 == right.manifest_sha256


def test_manifest_changes_when_csv_content_changes():
    first = assess_openai_console_cost_export(
        b"day,line_item,amount\n2026-10-01,model-input,1.25\n",
        declaration(),
    )
    second = assess_openai_console_cost_export(
        b"day,line_item,amount\n2026-10-01,model-input,1.26\n",
        declaration(),
    )

    assert first.raw_csv_sha256 != second.raw_csv_sha256
    assert first.manifest_sha256 != second.manifest_sha256


def test_missing_operator_attestation_adds_blocker_without_promoting_verification():
    result = assess_openai_console_cost_export(
        b"day,amount\n2026-10-01,1.00\n",
        declaration(operator_attested_official_console_export=False),
    )

    assert (
        OpenAIConsoleExportIntakeBlocker.OPERATOR_SOURCE_ATTESTATION_MISSING
        in result.blockers
    )
    assert result.verification_status == "blocked"
    assert result.independently_verified is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("group_by", "project_id"),
        ("file_format", "xlsx"),
        ("time_interval", "1h"),
    ],
)
def test_declaration_rejects_unsupported_export_settings(field, value):
    message = {
        "group_by": "group_by='line_item'",
        "file_format": "file_format='csv'",
        "time_interval": "time_interval='1d'",
    }[field]
    with pytest.raises(ValueError, match=message):
        declaration(**{field: value})


def test_declaration_requires_valid_org_reference_and_period():
    with pytest.raises(ValueError, match="organization_reference"):
        declaration(organization_reference="no")
    with pytest.raises(ValueError, match="must not precede"):
        declaration(
            service_period_start=date(2026, 11, 1),
            service_period_end=date(2026, 10, 31),
        )


def test_declaration_requires_aware_export_timestamp_and_boolean_attestation():
    with pytest.raises(ValueError, match="timezone-aware"):
        declaration(exported_at=datetime(2026, 11, 30, 10, 0))
    with pytest.raises(ValueError, match="must be a boolean"):
        declaration(operator_attested_official_console_export=1)


def test_declaration_normalizes_export_timestamp_to_utc():
    local = datetime(2026, 11, 30, 17, 0, tzinfo=timezone(timedelta(hours=7)))
    value = declaration(exported_at=local)

    assert value.exported_at == EXPORTED_AT
    assert value.exported_at.utcoffset() == timedelta(0)


def test_parser_rejects_non_bytes_empty_and_oversized_content(monkeypatch):
    import ai_company.llm.openai_console_exports as module

    value = declaration()
    with pytest.raises(ValueError, match="raw bytes"):
        assess_openai_console_cost_export("a,b\n1,2\n", value)
    with pytest.raises(ValueError, match="byte size"):
        assess_openai_console_cost_export(b"", value)

    monkeypatch.setattr(module, "MAX_OPENAI_COST_EXPORT_BYTES", 4)
    with pytest.raises(ValueError, match="byte size"):
        assess_openai_console_cost_export(b"a,b\n1,2\n", value)


def test_parser_rejects_invalid_utf8_and_nul_bytes():
    value = declaration()
    with pytest.raises(ValueError, match="valid UTF-8"):
        assess_openai_console_cost_export(b"column\n\xff", value)
    with pytest.raises(ValueError, match="NUL"):
        assess_openai_console_cost_export(b"a,b\n1,\x00\n", value)


def test_parser_rejects_missing_empty_and_duplicate_headers():
    value = declaration()
    for raw in (b"", b",amount\n1,2\n", b"Amount, amount\n1,2\n"):
        with pytest.raises(ValueError):
            assess_openai_console_cost_export(raw, value)


def test_parser_rejects_ragged_and_blank_records():
    value = declaration()
    with pytest.raises(ValueError, match="column count"):
        assess_openai_console_cost_export(b"a,b\n1\n", value)
    with pytest.raises(ValueError, match="blank records"):
        assess_openai_console_cost_export(b"a,b\n\n", value)


def test_parser_enforces_bounded_row_count(monkeypatch):
    import ai_company.llm.openai_console_exports as module

    monkeypatch.setattr(module, "MAX_OPENAI_COST_EXPORT_ROWS", 1)
    with pytest.raises(ValueError, match="row limit"):
        assess_openai_console_cost_export(
            b"a,b\n1,2\n3,4\n",
            declaration(),
        )


def test_manifest_constructor_rejects_forged_hash_and_mutability():
    raw = b"a,b\n1,2\n"
    result = assess_openai_console_cost_export(raw, declaration())

    with pytest.raises(FrozenInstanceError):
        result.data_row_count = 99

    forged = dict(result.__dict__)
    forged["manifest_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="manifest_sha256"):
        OpenAIConsoleCostExportIntake(**forged)


def test_manifest_constructor_rejects_missing_blockers():
    result = assess_openai_console_cost_export(
        b"a,b\n1,2\n",
        declaration(),
    )
    forged = dict(result.__dict__)
    forged["blockers"] = ()
    with pytest.raises(ValueError, match="fail-closed intake policy"):
        OpenAIConsoleCostExportIntake(**forged)
