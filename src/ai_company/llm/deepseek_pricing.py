"""Conservative DeepSeek peak/off-peak period classification.

This module classifies the UTC pricing period documented by DeepSeek. It does
not fetch holiday calendars or prices and is not, by itself, a billing ledger.
An incomplete holiday list can only make a known holiday look like peak time,
which overestimates rather than understates the price tier.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from enum import Enum
from typing import Iterable


class DeepSeekPricingPeriod(str, Enum):
    """The pricing period applicable to a DeepSeek text request."""

    PEAK = "peak"
    OFF_PEAK = "off_peak"


def classify_deepseek_pricing_period(
    requested_at: datetime,
    *,
    chinese_public_holidays: Iterable[date] = (),
) -> DeepSeekPricingPeriod:
    """Return the documented DeepSeek pricing period for an aware timestamp.

    Peak is 01:00-04:00 and 06:00-10:00 UTC, Monday through Friday,
    excluding Chinese public holidays. Weekends, holidays, and all other
    times are off-peak. Holiday dates are explicit input because this module
    deliberately does not guess or download a holiday calendar.

    If a holiday is missing from the supplied set, a weekday peak-window
    timestamp is conservatively classified as peak. This can overestimate
    spend but cannot grant the off-peak discount accidentally.
    """
    if not isinstance(requested_at, datetime):
        raise TypeError("requested_at must be a datetime.")
    if requested_at.tzinfo is None or requested_at.utcoffset() is None:
        raise ValueError("requested_at must be timezone-aware.")

    holidays = frozenset(chinese_public_holidays)
    if any(
        not isinstance(day, date) or isinstance(day, datetime)
        for day in holidays
    ):
        raise TypeError("chinese_public_holidays must contain date values, not datetimes.")

    instant = requested_at.astimezone(timezone.utc)
    day = instant.date()
    if day.weekday() >= 5 or day in holidays:
        return DeepSeekPricingPeriod.OFF_PEAK

    hour = instant.hour
    if 1 <= hour < 4 or 6 <= hour < 10:
        return DeepSeekPricingPeriod.PEAK
    return DeepSeekPricingPeriod.OFF_PEAK
