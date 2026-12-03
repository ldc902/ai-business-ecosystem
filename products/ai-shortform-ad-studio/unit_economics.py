#!/usr/bin/env python3
"""Calculate a minimum viable quote for a short-form ad pilot."""

from __future__ import annotations

import argparse
import json
import re
import sys
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_HALF_UP, localcontext
from typing import Any


CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
MAX_ABS_INPUT = Decimal("1e18")
MIN_ADJUSTED_EXPONENT = -18


class PricingError(ValueError):
    """Pricing inputs are invalid or inconsistent."""


def _number(value: Any, field: str) -> Decimal:
    if isinstance(value, bool):
        raise PricingError(f"{field} must be a finite number.")
    raw = str(value)
    if len(raw) > 100:
        raise PricingError(f"{field} is too long to be a supported numeric input.")
    try:
        number = Decimal(raw)
    except (InvalidOperation, ValueError):
        raise PricingError(f"{field} must be a finite number.") from None
    if not number.is_finite():
        raise PricingError(f"{field} must be a finite number.")
    if abs(number) > MAX_ABS_INPUT:
        raise PricingError(f"{field} exceeds the supported magnitude.")
    if number and number.adjusted() < MIN_ADJUSTED_EXPONENT:
        raise PricingError(f"{field} has excessive fractional precision.")
    return number


def _money(value: Decimal, quantum: Decimal) -> str:
    try:
        with localcontext() as context:
            context.prec = 50
            return str(value.quantize(quantum, rounding=ROUND_HALF_UP))
    except InvalidOperation:
        raise PricingError("A monetary result exceeds supported precision.") from None


def _minimum_quote(value: Decimal, quantum: Decimal) -> str:
    # Round upward to the smallest minor currency unit so the quote never undercuts P_min.
    with localcontext() as context:
        context.prec = 50
        rounded = (value / quantum).to_integral_value(rounding=ROUND_CEILING) * quantum
    return _money(rounded, quantum)


def calculate_unit_economics(
    *,
    labor_hours: Any,
    target_hourly_rate: Any,
    direct_costs: Any,
    fixed_costs: Any,
    platform_fee_percent: Any,
    quote_price: Any | None = None,
    currency: str = "USD",
    minor_units: int = 2,
) -> dict[str, Any]:
    """Return quote floor and, when supplied, expected unit economics.

    P_min = (H * R + C + F) / (1 - f)
    E = (P * (1 - f) - C - F) / H

    Taxes, FX costs, chargebacks, refunds and owner overhead must be added to
    fixed/direct costs when relevant; they are not inferred by this calculator.
    """
    hours = _number(labor_hours, "labor_hours")
    rate = _number(target_hourly_rate, "target_hourly_rate")
    direct = _number(direct_costs, "direct_costs")
    fixed = _number(fixed_costs, "fixed_costs")
    fee_percent = _number(platform_fee_percent, "platform_fee_percent")
    if hours <= 0:
        raise PricingError("labor_hours must be greater than zero.")
    if rate <= 0:
        raise PricingError("target_hourly_rate must be greater than zero.")
    if direct < 0 or fixed < 0:
        raise PricingError("direct_costs and fixed_costs cannot be negative.")
    if fee_percent < 0 or fee_percent >= 100:
        raise PricingError("platform_fee_percent must be at least 0 and below 100.")
    if not isinstance(currency, str) or not CURRENCY_RE.fullmatch(currency):
        raise PricingError("currency must be a three-letter uppercase currency code.")
    if isinstance(minor_units, bool) or not isinstance(minor_units, int) or not 0 <= minor_units <= 4:
        raise PricingError("minor_units must be an integer between 0 and 4.")
    quantum = Decimal("1").scaleb(-minor_units)

    with localcontext() as context:
        context.prec = 50
        fee_rate = fee_percent / Decimal("100")
        labor_target = hours * rate
        total_nonfee_cost = labor_target + direct + fixed
        minimum_exact = total_nonfee_cost / (Decimal("1") - fee_rate)
    if (
        abs(labor_target) > MAX_ABS_INPUT
        or abs(total_nonfee_cost) > MAX_ABS_INPUT
        or abs(minimum_exact) > MAX_ABS_INPUT
    ):
        raise PricingError("Calculated quote exceeds the supported magnitude.")
    result: dict[str, Any] = {
        "currency": currency,
        "inputs": {
            "labor_hours": str(hours),
            "target_hourly_rate": _money(rate, quantum),
            "direct_costs": _money(direct, quantum),
            "fixed_costs": _money(fixed, quantum),
            "platform_fee_percent": str(fee_percent),
            "currency_minor_units": minor_units,
        },
        "formula": "P_min = (H * R + C + F) / (1 - f)",
        "minimum_quote_exact": str(minimum_exact),
        "minimum_quote_price": _minimum_quote(minimum_exact, quantum),
        "target_labor_compensation": _money(labor_target, quantum),
        "total_cost_before_platform_fee": _money(total_nonfee_cost, quantum),
        "exclusions": [
            "taxes and statutory obligations",
            "foreign-exchange spread and receiving-bank charges unless included in costs",
            "refunds, chargebacks and unpaid-dispute risk unless included in costs",
            "general business overhead not allocated to fixed_costs",
        ],
    }

    if quote_price is not None:
        quote = _number(quote_price, "quote_price")
        if quote < 0:
            raise PricingError("quote_price cannot be negative.")
        with localcontext() as context:
            context.prec = 50
            fee_amount = quote * fee_rate
            proceeds_after_fee = quote - fee_amount
            contribution_after_direct_costs = proceeds_after_fee - direct - fixed
            earnings = contribution_after_direct_costs / hours
            surplus = contribution_after_direct_costs - labor_target
        result["quote_evaluation"] = {
            "quote_price": _money(quote, quantum),
            "platform_fee_amount": _money(fee_amount, quantum),
            "proceeds_after_platform_fee": _money(proceeds_after_fee, quantum),
            "contribution_after_direct_and_fixed_costs": _money(contribution_after_direct_costs, quantum),
            "effective_hourly_earnings_before_tax": _money(earnings, quantum),
            "surplus_after_target_labor": _money(surplus, quantum),
            "meets_target_hourly_rate": earnings >= rate,
        }
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Calculate the minimum viable quote for a short-form ad pilot."
    )
    parser.add_argument("--labor-hours", required=True, help="Estimated total labor hours.")
    parser.add_argument("--target-hourly-rate", required=True, help="Target earnings per labor hour.")
    parser.add_argument("--direct-costs", default="0", help="Generation, assets, storage, etc.")
    parser.add_argument("--fixed-costs", default="0", help="Allocated overhead and per-order fees.")
    parser.add_argument("--platform-fee-percent", required=True, help="Marketplace/payment fee as a percent.")
    parser.add_argument("--quote-price", help="Optional proposed quote to evaluate.")
    parser.add_argument("--currency", default="USD", help="Three-letter currency code (default USD).")
    parser.add_argument("--minor-units", type=int, default=2, help="Currency minor units, e.g. 2 for USD or 0 for VND.")
    args = parser.parse_args(argv)
    try:
        result = calculate_unit_economics(
            labor_hours=args.labor_hours,
            target_hourly_rate=args.target_hourly_rate,
            direct_costs=args.direct_costs,
            fixed_costs=args.fixed_costs,
            platform_fee_percent=args.platform_fee_percent,
            quote_price=args.quote_price,
            currency=args.currency,
            minor_units=args.minor_units,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except PricingError as exc:
        print(f"unit-economics: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
