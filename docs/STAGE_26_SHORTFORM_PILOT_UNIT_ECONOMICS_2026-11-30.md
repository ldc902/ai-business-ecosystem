# Stage 26 — short-form pilot unit-economics calculator (2026-11-30)

## Purpose

Replace an arbitrary first-pilot price guess with a repeatable quote floor derived from measured production time, target earnings, direct costs and marketplace/payment fees.

## Implementation

Added:
- `products/ai-shortform-ad-studio/unit_economics.py` — standard-library-only CLI and calculation function.
- `tests/test_shortform_unit_economics.py` — formula, fee, rounding, input validation and CLI tests.
- Usage instructions in the AI Short-Form Ad Studio README.

## Formula

Let:
- `H` = total labor hours (briefing, edit, QC, revisions and delivery);
- `R` = target earnings per labor hour;
- `C` = direct per-order costs (generation, licensed assets, storage and transfer);
- `F` = fixed per-order costs/allocated overhead;
- `f` = marketplace/payment fee rate as a decimal;
- `P` = proposed price.

Minimum quote:

[
P_{\min} = \frac{H \times R + C + F}{1-f}
]

Effective hourly earnings before tax at a proposed price:

[
E = \frac{P(1-f)-C-F}{H}
]

The calculator rounds the minimum quote upward to the selected currency minor unit. The default is two decimal places; set `minor_units=0` for whole-unit quoting such as VND. For a sample input of two labor hours, a target of 12, direct costs of 1, fixed costs of 0.50 and a 10% fee, the minimum quote is 28.34. A 25.00 quote yields 10.50 per labor hour before tax and does not meet the target. These are illustrative inputs, not a market price recommendation.

## Safety and scope

- No marketplace fee lookup, network request, proposal submission, buyer communication, payment or account interaction occurs.
- The fee must be entered by the operator from the actual contract/platform terms. Numeric inputs are bounded to a maximum absolute value of 10^18, 100 input characters and no more than 18 places below the leading significant digit; calculations use 50-digit Decimal precision and reject a computed minimum quote above the magnitude cap.
- The result excludes taxes, foreign-exchange spread, chargebacks, refunds and unallocated overhead unless those costs are entered.
- The calculator's earnings output is not personal take-home income.
- Do not accept work solely because a quote clears this calculation; also qualify buyer scope, delivery deadline, usage rights, revisions, file access and payment protection.

## Tests and release status

Tests cover the formula, upward minor-unit rounding (including zero-decimal VND), quote-floor comparisons, zero platform fee, negative/non-finite values, fee bounds, currency code validation and CLI exit behavior. The GitHub Actions runner allocation issue in #102 continues to block actual hosted test execution. Do not claim these tests passed until they run.

## Commercial status

No price has been sent to a buyer. No proposal, funded contract or revenue is claimed. The example values are not a binding price list. Measure actual hours and costs from the first authorized paid pilot, then update the target rate and cost assumptions.
