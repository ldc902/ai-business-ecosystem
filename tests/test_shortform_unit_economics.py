from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = ROOT / "products" / "ai-shortform-ad-studio" / "unit_economics.py"
SPEC = importlib.util.spec_from_file_location("shortform_unit_economics", TOOL_PATH)
assert SPEC is not None and SPEC.loader is not None
economics = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(economics)


def test_minimum_quote_rounds_up_to_the_next_cent():
    result = economics.calculate_unit_economics(
        labor_hours="2",
        target_hourly_rate="12",
        direct_costs="1",
        fixed_costs="0.50",
        platform_fee_percent="10",
    )

    assert result["minimum_quote_exact"].startswith("28.333333333333333333333333333333333333")
    assert result["minimum_quote_price"] == "28.34"
    assert result["target_labor_compensation"] == "24.00"


def test_quote_evaluation_reports_below_target_earnings():
    result = economics.calculate_unit_economics(
        labor_hours=2,
        target_hourly_rate=12,
        direct_costs=1,
        fixed_costs=0.5,
        platform_fee_percent=10,
        quote_price=25,
    )
    evaluation = result["quote_evaluation"]

    assert evaluation["platform_fee_amount"] == "2.50"
    assert evaluation["proceeds_after_platform_fee"] == "22.50"
    assert evaluation["effective_hourly_earnings_before_tax"] == "10.50"
    assert evaluation["surplus_after_target_labor"] == "-3.00"
    assert evaluation["meets_target_hourly_rate"] is False


def test_quote_at_or_above_floor_meets_target():
    result = economics.calculate_unit_economics(
        labor_hours=2,
        target_hourly_rate=12,
        direct_costs=1,
        fixed_costs=0.5,
        platform_fee_percent=10,
        quote_price=30,
    )
    assert result["quote_evaluation"]["effective_hourly_earnings_before_tax"] == "12.75"
    assert result["quote_evaluation"]["meets_target_hourly_rate"] is True


def test_zero_platform_fee_uses_unadjusted_cost_floor():
    result = economics.calculate_unit_economics(
        labor_hours=1.5,
        target_hourly_rate=20,
        direct_costs=2,
        fixed_costs=3,
        platform_fee_percent=0,
    )
    assert result["minimum_quote_price"] == "35.00"


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"labor_hours": 0}, "greater than zero"),
        ({"labor_hours": -1}, "greater than zero"),
        ({"target_hourly_rate": 0}, "greater than zero"),
        ({"direct_costs": -0.01}, "cannot be negative"),
        ({"fixed_costs": -1}, "cannot be negative"),
        ({"platform_fee_percent": 100}, "below 100"),
        ({"platform_fee_percent": -1}, "below 100"),
        ({"quote_price": -1}, "cannot be negative"),
        ({"labor_hours": "NaN"}, "finite number"),
        ({"target_hourly_rate": "Infinity"}, "finite number"),
        ({"currency": "usd"}, "three-letter uppercase"),
    ],
)
def test_invalid_unit_economics_inputs_are_rejected(kwargs, message):
    base = {
        "labor_hours": 2,
        "target_hourly_rate": 12,
        "direct_costs": 1,
        "fixed_costs": 0.5,
        "platform_fee_percent": 10,
    }
    base.update(kwargs)
    with pytest.raises(economics.PricingError, match=message):
        economics.calculate_unit_economics(**base)


def test_cli_emits_machine_readable_json(capsys):
    result = economics.main([
        "--labor-hours", "2",
        "--target-hourly-rate", "12",
        "--platform-fee-percent", "10",
        "--quote-price", "30",
    ])
    captured = capsys.readouterr()
    parsed = json.loads(captured.out)

    assert result == 0
    assert parsed["currency"] == "USD"
    assert parsed["quote_evaluation"]["meets_target_hourly_rate"] is True


def test_cli_returns_two_for_invalid_input(capsys):
    result = economics.main([
        "--labor-hours", "0",
        "--target-hourly-rate", "12",
        "--platform-fee-percent", "10",
    ])
    captured = capsys.readouterr()

    assert result == 2
    assert "unit-economics:" in captured.err


def test_vnd_quote_rounds_to_whole_currency_units():
    result = economics.calculate_unit_economics(
        labor_hours=1,
        target_hourly_rate=100_000,
        direct_costs=10_000,
        fixed_costs=5_000,
        platform_fee_percent=10,
        quote_price=130_000,
        currency="VND",
        minor_units=0,
    )
    assert result["minimum_quote_price"] == "127778"
    assert result["quote_evaluation"]["quote_price"] == "130000"
    assert result["inputs"]["currency_minor_units"] == 0


def test_minor_units_must_be_bounded_integer():
    with pytest.raises(economics.PricingError, match="minor_units"):
        economics.calculate_unit_economics(
            labor_hours=1,
            target_hourly_rate=10,
            direct_costs=0,
            fixed_costs=0,
            platform_fee_percent=10,
            minor_units=5,
        )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("labor_hours", "1e-20", "excessive fractional precision"),
        ("target_hourly_rate", "1e30", "exceeds the supported magnitude"),
        ("direct_costs", "9" * 101, "too long"),
    ],
)
def test_numeric_input_magnitude_and_precision_are_bounded(field, value, message):
    base = {
        "labor_hours": 2,
        "target_hourly_rate": 12,
        "direct_costs": 1,
        "fixed_costs": 0.5,
        "platform_fee_percent": 10,
    }
    base[field] = value
    with pytest.raises(economics.PricingError, match=message):
        economics.calculate_unit_economics(**base)


def test_calculated_minimum_quote_is_bounded_even_when_fee_is_near_100_percent():
    with pytest.raises(economics.PricingError, match="Calculated quote exceeds"):
        economics.calculate_unit_economics(
            labor_hours=1,
            target_hourly_rate="1e18",
            direct_costs=0,
            fixed_costs=0,
            platform_fee_percent="99.999999999999999",
        )
