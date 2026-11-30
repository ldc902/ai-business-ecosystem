from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib

import pytest

from ai_company.llm.openai_console_exports import OpenAIConsoleCostExportDeclaration
from ai_company.llm.openai_console_cost_schema import (
    OpenAIConsoleCostCSVLineItem,
    OpenAIConsoleCostCSVSchemaProfile,
    OpenAIConsoleCostCSVStructuredReport,
    parse_openai_console_cost_export_rows,
)


EXPORTED_AT = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)
SAMPLE_CSV = (
    b"service_date,line_item,amount,currency,project,quantity,quantity_unit\n"
    b"2026-10-01,model-input,1.25000001,USD,proj-example-001,1000,tokens\n"
)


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


def profile(sample=SAMPLE_CSV, **overrides):
    values = {
        "profile_id": "openai-cost-csv-schema",
        "version": 1,
        "sample_csv_sha256": hashlib.sha256(sample).hexdigest(),
        "confirmed_by": "configured-owner",
        "confirmed_at": EXPORTED_AT,
        "expected_columns": (
            "service_date",
            "line_item",
            "amount",
            "currency",
            "project",
            "quantity",
            "quantity_unit",
        ),
        "service_date_column": "service_date",
        "line_item_column": "line_item",
        "amount_column": "amount",
        "currency_column": "currency",
        "project_column": "project",
        "quantity_column": "quantity",
        "quantity_unit_column": "quantity_unit",
        "operator_confirmed_against_sample": True,
    }
    values.update(overrides)
    return OpenAIConsoleCostCSVSchemaProfile(**values)


def test_schema_profile_requires_a_confirmed_sample_and_fingerprints_mapping():
    value = profile()

    assert value.sample_csv_sha256 == hashlib.sha256(SAMPLE_CSV).hexdigest()
    assert len(value.mapping_sha256) == 64
    assert value.confirmed_at.utcoffset().total_seconds() == 0


def test_schema_profile_rejects_unconfirmed_sample_mapping():
    with pytest.raises(ValueError, match="requires explicit operator confirmation"):
        profile(operator_confirmed_against_sample=False)


def test_schema_profile_rejects_invalid_sample_digest_and_operator():
    with pytest.raises(ValueError, match="sample_csv_sha256"):
        profile(sample_csv_sha256="not-a-digest")
    with pytest.raises(ValueError, match="confirmed_by"):
        profile(confirmed_by="no")


def test_schema_profile_requires_nonempty_unique_exact_headers():
    with pytest.raises(ValueError, match="unique"):
        profile(expected_columns=("day", "Day"))
    with pytest.raises(ValueError, match="non-empty"):
        profile(expected_columns=("day", ""))


def test_schema_profile_rejects_mapped_column_not_in_sample_headers():
    with pytest.raises(ValueError, match="exactly match"):
        profile(amount_column="cost_usd")


def test_schema_profile_rejects_duplicate_semantic_column_mappings():
    with pytest.raises(ValueError, match="distinct CSV column"):
        profile(line_item_column="service_date")


def test_schema_profile_requires_exactly_one_currency_source():
    with pytest.raises(ValueError, match="exactly one"):
        profile(currency_column=None, fixed_currency=None)
    with pytest.raises(ValueError, match="exactly one"):
        profile(fixed_currency="USD")


def test_schema_profile_supports_a_fixed_declared_currency():
    value = profile(currency_column=None, fixed_currency="USD")
    assert value.fixed_currency == "USD"


def test_schema_profile_rejects_invalid_fixed_currency_and_partial_quantity_mapping():
    with pytest.raises(ValueError, match="uppercase three-letter"):
        profile(currency_column=None, fixed_currency="usd")
    with pytest.raises(ValueError, match="configured together"):
        profile(quantity_unit_column=None)


def test_parser_preserves_exact_decimal_amounts_and_declared_fields():
    raw = (
        b"service_date,line_item,amount,currency,project,quantity,quantity_unit\n"
        b"2026-10-01,model-input,1.25000001,USD,proj-example-001,1000,tokens\n"
    )
    report = parse_openai_console_cost_export_rows(raw, declaration(), profile())

    assert report.row_count == 1
    row = report.line_items[0]
    assert row.row_number == 2
    assert row.service_date == date(2026, 10, 1)
    assert row.amount == Decimal("1.25000001")
    assert row.currency == "USD"
    assert row.project_reference == "proj-example-001"
    assert row.quantity == Decimal("1000")
    assert row.quantity_unit == "tokens"


def test_parser_preserves_negative_adjustment_without_relabeling_it():
    raw = (
        b"service_date,line_item,amount,currency,project,quantity,quantity_unit\n"
        b"2026-10-02,credit-adjustment,-0.125,USD,,0,tokens\n"
    )
    report = parse_openai_console_cost_export_rows(raw, declaration(), profile())

    assert report.line_items[0].amount == Decimal("-0.125")
    assert report.line_items[0].project_reference is None


def test_parser_preserves_multiple_currencies_without_conversion():
    raw = (
        b"service_date,line_item,amount,currency,project,quantity,quantity_unit\n"
        b"2026-10-01,model-input,1.25,USD,,100,tokens\n"
        b"2026-10-02,model-input,2.50,EUR,,100,tokens\n"
    )
    report = parse_openai_console_cost_export_rows(raw, declaration(), profile())

    assert tuple(item.currency for item in report.line_items) == ("USD", "EUR")
    assert tuple(item.amount for item in report.line_items) == (
        Decimal("1.25"),
        Decimal("2.50"),
    )


def test_parser_requires_exact_ordered_header_match():
    raw = (
        b"line_item,service_date,amount,currency,project,quantity,quantity_unit\n"
        b"model-input,2026-10-01,1.25,USD,,100,tokens\n"
    )
    with pytest.raises(ValueError, match="exactly match"):
        parse_openai_console_cost_export_rows(raw, declaration(), profile())


def test_parser_rejects_service_date_outside_invoice_period():
    raw = (
        b"service_date,line_item,amount,currency,project,quantity,quantity_unit\n"
        b"2026-11-01,model-input,1.25,USD,,100,tokens\n"
    )
    with pytest.raises(ValueError, match="outside the declared invoice period"):
        parse_openai_console_cost_export_rows(raw, declaration(), profile())


@pytest.mark.parametrize(
    "amount",
    ["1,234.56", "1e3", "NaN", "Infinity", "+1.25", "", "01.25"],
)
def test_parser_rejects_ambiguous_or_nonfinite_decimal_amounts(amount):
    amount_cell = f'"{amount}"' if "," in amount else amount
    raw = (
        "service_date,line_item,amount,currency,project,quantity,quantity_unit\n"
        f"2026-10-01,model-input,{amount_cell},USD,,100,tokens\n"
    ).encode()
    with pytest.raises(ValueError, match="plain decimal"):
        parse_openai_console_cost_export_rows(raw, declaration(), profile())


def test_parser_rejects_non_iso_date():
    raw = (
        b"service_date,line_item,amount,currency,project,quantity,quantity_unit\n"
        b"10/01/2026,model-input,1.25,USD,,100,tokens\n"
    )
    with pytest.raises(ValueError, match="non-ISO service date"):
        parse_openai_console_cost_export_rows(raw, declaration(), profile())


def test_parser_rejects_invalid_currency_codes():
    raw = (
        b"service_date,line_item,amount,currency,project,quantity,quantity_unit\n"
        b"2026-10-01,model-input,1.25,usd,,100,tokens\n"
    )
    with pytest.raises(ValueError, match="uppercase three-letter"):
        parse_openai_console_cost_export_rows(raw, declaration(), profile())


def test_parser_rejects_partial_or_negative_quantity():
    partial = (
        b"service_date,line_item,amount,currency,project,quantity,quantity_unit\n"
        b"2026-10-01,model-input,1.25,USD,,100,\n"
    )
    negative = (
        b"service_date,line_item,amount,currency,project,quantity,quantity_unit\n"
        b"2026-10-01,model-input,1.25,USD,,-1,tokens\n"
    )
    with pytest.raises(ValueError, match="both be present"):
        parse_openai_console_cost_export_rows(partial, declaration(), profile())
    with pytest.raises(ValueError, match="must not be negative"):
        parse_openai_console_cost_export_rows(negative, declaration(), profile())


def test_empty_cost_export_has_no_lines_and_no_zero_cost_inference():
    raw = (
        b"service_date,line_item,amount,currency,project,quantity,quantity_unit\n"
    )
    report = parse_openai_console_cost_export_rows(raw, declaration(), profile())

    assert report.empty_export is True
    assert report.line_items == ()
    assert report.as_dict()["automatic_totals_computed"] is False
    assert report.as_dict()["zero_cost_inferred"] is False
    assert report.as_dict()["invoice_reconciled"] is False


def test_report_stays_blocked_and_never_computes_totals():
    report = parse_openai_console_cost_export_rows(
        SAMPLE_CSV,
        declaration(),
        profile(),
    )
    view = report.as_dict()

    assert view["verification_status"] == "blocked"
    assert view["source_authenticated"] is False
    assert view["independently_verified"] is False
    assert view["invoice_reconciled"] is False
    assert view["settlement_eligible"] is False
    assert view["automatic_rollup_permitted"] is False
    assert view["automatic_totals_computed"] is False
    assert "total" not in view


def test_schema_profile_fingerprint_changes_when_version_or_mapping_changes():
    original = profile()
    newer = profile(version=2)
    alternate = profile(amount_column="quantity", quantity_column=None, quantity_unit_column=None)

    assert original.mapping_sha256 != newer.mapping_sha256
    assert original.mapping_sha256 != alternate.mapping_sha256


def test_parsed_report_and_line_items_are_immutable_and_constructor_checks_order():
    report = parse_openai_console_cost_export_rows(
        SAMPLE_CSV,
        declaration(),
        profile(),
    )
    with pytest.raises(FrozenInstanceError):
        report.line_items = ()

    item = OpenAIConsoleCostCSVLineItem(
        row_number=2,
        service_date=date(2026, 10, 1),
        line_item="model-input",
        amount=Decimal("1.25"),
        currency="USD",
    )
    with pytest.raises(ValueError, match="row numbers"):
        OpenAIConsoleCostCSVStructuredReport(
            intake=report.intake,
            schema_profile=profile(),
            line_items=(OpenAIConsoleCostCSVLineItem(
                row_number=3,
                service_date=date(2026, 10, 1),
                line_item="model-input",
                amount=Decimal("1.25"),
                currency="USD",
            ),),
        )
    assert item.amount == Decimal("1.25")


def test_profile_requires_an_explicit_confirmation_flag():
    assert OpenAIConsoleCostCSVSchemaProfile.__dataclass_fields__[
        "operator_confirmed_against_sample"
    ].default is False


def test_parser_uses_fixed_currency_without_inventing_a_currency_column():
    raw = (
        b"service_date,line_item,amount,project,quantity,quantity_unit\n"
        b"2026-10-01,model-input,1.25,,100,tokens\n"
    )
    mapped = profile(
        sample=raw,
        expected_columns=(
            "service_date",
            "line_item",
            "amount",
            "project",
            "quantity",
            "quantity_unit",
        ),
        currency_column=None,
        fixed_currency="USD",
    )
    report = parse_openai_console_cost_export_rows(raw, declaration(), mapped)

    assert report.line_items[0].currency == "USD"


def test_parser_rejects_schema_drift_even_when_added_column_is_well_formed():
    raw = (
        b"service_date,line_item,amount,currency,project,quantity,quantity_unit,extra\n"
        b"2026-10-01,model-input,1.25,USD,,100,tokens,x\n"
    )
    with pytest.raises(ValueError, match="exactly match"):
        parse_openai_console_cost_export_rows(raw, declaration(), profile())


def test_parser_preserves_repeated_line_item_records_without_deduplicating():
    raw = (
        b"service_date,line_item,amount,currency,project,quantity,quantity_unit\n"
        b"2026-10-01,model-input,1.25,USD,,100,tokens\n"
        b"2026-10-01,model-input,2.50,USD,,200,tokens\n"
    )
    report = parse_openai_console_cost_export_rows(raw, declaration(), profile())

    assert report.row_count == 2
    assert tuple(row.row_number for row in report.line_items) == (2, 3)
    assert tuple(row.amount for row in report.line_items) == (
        Decimal("1.25"),
        Decimal("2.50"),
    )


def test_structured_report_discloses_blockers_and_currency_codes_but_no_totals():
    raw = (
        b"service_date,line_item,amount,currency,project,quantity,quantity_unit\n"
        b"2026-10-01,model-input,1.25,USD,,100,tokens\n"
        b"2026-10-02,model-input,2.50,EUR,,200,tokens\n"
    )
    report = parse_openai_console_cost_export_rows(raw, declaration(), profile())
    view = report.as_dict()

    assert view["schema_mapping_operator_confirmed"] is True
    assert view["blocking_reasons"]
    assert view["currencies_present"] == ["EUR", "USD"]
    assert view["automatic_totals_computed"] is False
    assert "total_amount" not in view
