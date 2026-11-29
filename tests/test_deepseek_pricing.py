from datetime import date, datetime, timedelta, timezone

import pytest

from ai_company.llm.deepseek_pricing import (
    DeepSeekPricingPeriod,
    classify_deepseek_pricing_period,
)


UTC = timezone.utc


@pytest.mark.parametrize(
    ("timestamp", "expected"),
    [
        (datetime(2026, 11, 30, 1, 0, tzinfo=UTC), DeepSeekPricingPeriod.PEAK),
        (datetime(2026, 11, 30, 3, 59, 59, tzinfo=UTC), DeepSeekPricingPeriod.PEAK),
        (datetime(2026, 11, 30, 4, 0, tzinfo=UTC), DeepSeekPricingPeriod.OFF_PEAK),
        (datetime(2026, 11, 30, 5, 59, 59, tzinfo=UTC), DeepSeekPricingPeriod.OFF_PEAK),
        (datetime(2026, 11, 30, 6, 0, tzinfo=UTC), DeepSeekPricingPeriod.PEAK),
        (datetime(2026, 11, 30, 9, 59, 59, tzinfo=UTC), DeepSeekPricingPeriod.PEAK),
        (datetime(2026, 11, 30, 10, 0, tzinfo=UTC), DeepSeekPricingPeriod.OFF_PEAK),
    ],
)
def test_weekday_peak_window_boundaries(timestamp, expected):
    assert classify_deepseek_pricing_period(timestamp) is expected


@pytest.mark.parametrize(
    "timestamp",
    [
        datetime(2026, 11, 28, 1, 30, tzinfo=UTC),  # Saturday
        datetime(2026, 11, 29, 7, 30, tzinfo=UTC),  # Sunday
    ],
)
def test_weekends_are_off_peak_even_inside_weekday_peak_hours(timestamp):
    assert classify_deepseek_pricing_period(timestamp) is DeepSeekPricingPeriod.OFF_PEAK


def test_listed_chinese_public_holiday_is_off_peak_all_day():
    holiday = date(2026, 12, 1)
    timestamp = datetime(2026, 12, 1, 2, 30, tzinfo=UTC)
    assert classify_deepseek_pricing_period(
        timestamp,
        chinese_public_holidays={holiday},
    ) is DeepSeekPricingPeriod.OFF_PEAK


def test_missing_holiday_entry_falls_back_to_peak_not_discounted_rate():
    timestamp = datetime(2026, 11, 30, 2, 30, tzinfo=UTC)
    # No external or inferred holiday lookup is performed. Unknown weekdays
    # during a peak window retain the peak tier, a conservative cost ceiling.
    assert classify_deepseek_pricing_period(timestamp) is DeepSeekPricingPeriod.PEAK


def test_timezone_aware_timestamp_is_normalized_to_utc_before_classification():
    vietnam_time = timezone(timedelta(hours=7))
    timestamp = datetime(2026, 11, 30, 8, 30, tzinfo=vietnam_time)
    assert classify_deepseek_pricing_period(timestamp) is DeepSeekPricingPeriod.PEAK


def test_naive_timestamp_is_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        classify_deepseek_pricing_period(datetime(2026, 11, 30, 2, 0))


def test_non_date_holiday_entry_is_rejected():
    with pytest.raises(TypeError, match="date values"):
        classify_deepseek_pricing_period(
            datetime(2026, 11, 30, 2, 0, tzinfo=UTC),
            chinese_public_holidays={datetime(2026, 11, 30, 0, 0, tzinfo=UTC)},
        )
