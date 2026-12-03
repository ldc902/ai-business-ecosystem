from __future__ import annotations

import sqlite3

import pytest

from ai_company.provider_pricing import (
    ProviderModelPricingLedger,
    ProviderPricingError,
)


OWNER = "provider-pricing-owner"
OPENAI_MODEL = "gpt-test-1"


def make_ledger(tmp_path):
    return ProviderModelPricingLedger(str(tmp_path / "provider-pricing.sqlite3"))


def create_openai_schedule(ledger, **overrides):
    values = {
        "provider_name": "openai",
        "model_name": OPENAI_MODEL,
        "input_usd_per_million": "1",
        "cached_input_usd_per_million": "0.5",
        "cache_write_30m_usd_per_million": "1.25",
        "cache_write_12h_usd_per_million": "2.5",
        "output_usd_per_million": "4",
        "usd_vnd_rate": "26000",
        "source_url": "https://developers.openai.com/api/docs/pricing",
        "fx_source_url": "https://www.examplebank.com/market-data/usd-vnd",
        "owner_confirmed": True,
        "actor": OWNER,
        "reason": "Owner reviewed exact model rates and the USD VND conversion snapshot.",
    }
    values.update(overrides)
    return ledger.create_schedule(**values)


def test_price_ledger_starts_empty_and_does_not_invent_model_rates(tmp_path):
    ledger = make_ledger(tmp_path)
    assert ledger.list_schedules() == []
    with pytest.raises(ProviderPricingError, match="No owner-confirmed price and FX schedule"):
        ledger.quote(
            "00000000-0000-4000-8000-000000000001",
            input_tokens=100,
            output_tokens=20,
        )


def test_owner_price_schedule_versions_are_append_only(tmp_path):
    ledger = make_ledger(tmp_path)
    first = create_openai_schedule(ledger)
    second = create_openai_schedule(ledger, input_usd_per_million="1.1")

    assert first["price_version"] == 1
    assert second["price_version"] == 2
    assert first["pricing_schedule_id"] != second["pricing_schedule_id"]
    assert len(ledger.list_schedules(provider_name="openai", model_name=OPENAI_MODEL)) == 2

    with sqlite3.connect(ledger.database_path) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "UPDATE provider_model_price_schedules SET input_usd_per_million='9' WHERE pricing_schedule_id=?",
                (first["pricing_schedule_id"],),
            )
        conn.rollback()
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "DELETE FROM provider_model_price_schedules WHERE pricing_schedule_id=?",
                (first["pricing_schedule_id"],),
            )


def test_cost_formula_prices_ordinary_cached_cache_write_and_output_tokens_exactly(tmp_path):
    ledger = make_ledger(tmp_path)
    schedule = create_openai_schedule(ledger)

    quote = ledger.quote(
        schedule["pricing_schedule_id"],
        input_tokens=1000,
        cached_input_tokens=100,
        cache_write_30m_tokens=100,
        cache_write_12h_tokens=100,
        output_tokens=200,
    )

    # (700*1 + 100*0.5 + 100*1.25 + 100*2.5 + 200*4) / 1,000,000
    # = USD 0.001925; at VND 26,000/USD = VND 50.05; rounded upward to VND 51.
    assert quote.usd_cost == "0.001925"
    assert quote.estimated_cost_vnd_minor == 51
    assert quote.rounding_policy == "ceil_to_whole_vnd"


def test_reservation_ceiling_prices_every_input_token_at_the_highest_input_rate(tmp_path):
    ledger = make_ledger(tmp_path)
    schedule = create_openai_schedule(ledger, usd_vnd_rate="200000")

    quote = ledger.quote_reservation_ceiling(
        schedule["pricing_schedule_id"],
        input_tokens=1000,
        output_tokens=500,
    )

    # Highest input/cache-write rate is USD 2.50/M; output is USD 4/M.
    # USD 0.0045 * 200,000 VND/USD = VND 900.
    assert quote.usd_cost == "0.0045"
    assert quote.estimated_cost_vnd_minor == 900


def test_quote_rejects_cache_details_exceeding_total_input_tokens(tmp_path):
    ledger = make_ledger(tmp_path)
    schedule = create_openai_schedule(ledger)

    with pytest.raises(ProviderPricingError, match="exceed total input"):
        ledger.quote(
            schedule["pricing_schedule_id"],
            input_tokens=100,
            cached_input_tokens=80,
            cache_write_30m_tokens=15,
            cache_write_12h_tokens=10,
            output_tokens=10,
        )


@pytest.mark.parametrize(
    "field,value,match",
    [
        ("input_usd_per_million", 0.5, "exact decimal string or integer"),
        ("cached_input_usd_per_million", True, "exact decimal string or integer"),
        ("usd_vnd_rate", "NaN", "supported range"),
        ("usd_vnd_rate", "0", "supported range"),
        ("output_usd_per_million", "-1", "supported range"),
    ],
)
def test_price_schedule_rejects_float_bool_nan_zero_fx_and_negative_rates(
    tmp_path, field, value, match
):
    ledger = make_ledger(tmp_path)
    with pytest.raises(ProviderPricingError, match=match):
        create_openai_schedule(ledger, **{field: value})


def test_price_schedule_requires_owner_confirmation_and_official_provider_source(tmp_path):
    ledger = make_ledger(tmp_path)

    with pytest.raises(ProviderPricingError, match="explicit owner price"):
        create_openai_schedule(ledger, owner_confirmed=False)
    with pytest.raises(ProviderPricingError, match="official HTTPS"):
        create_openai_schedule(ledger, source_url="https://example.com/copied-prices")
    with pytest.raises(ProviderPricingError, match="HTTPS"):
        create_openai_schedule(ledger, fx_source_url="http://example.com/fx")


def test_openai_price_schedule_requires_both_cache_write_rate_classes(tmp_path):
    ledger = make_ledger(tmp_path)
    with pytest.raises(ProviderPricingError, match="both 30-minute and 12-hour"):
        create_openai_schedule(ledger, cache_write_12h_usd_per_million=None)


def test_price_ledger_refuses_local_ollama_provider_without_external_price_catalog(tmp_path):
    ledger = make_ledger(tmp_path)
    with pytest.raises(ProviderPricingError, match="no verified external pricing source"):
        ledger.create_schedule(
            provider_name="ollama_local",
            model_name="local-model",
            input_usd_per_million="0",
            cached_input_usd_per_million="0",
            output_usd_per_million="0",
            usd_vnd_rate="1",
            source_url="https://example.com/local",
            fx_source_url="https://example.com/fx",
            owner_confirmed=True,
            actor=OWNER,
            reason="No external provider price should be assigned to local inference.",
        )


def test_price_schedule_event_is_append_only_and_keeps_source_and_fx_snapshot(tmp_path):
    ledger = make_ledger(tmp_path)
    schedule = create_openai_schedule(ledger)

    events = ledger.list_events(schedule["pricing_schedule_id"])
    assert len(events) == 1
    details = events[0]["details"]
    assert details["source_url"] == schedule["source_url"]
    assert details["fx_source_url"] == schedule["fx_source_url"]
    assert details["usd_vnd_rate"] == "26000"
    assert details["owner_confirmed"] is True

    with sqlite3.connect(ledger.database_path) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "UPDATE provider_model_price_events SET actor='tampered' WHERE event_id=?",
                (events[0]["event_id"],),
            )



def test_early_stage65_schedule_without_fx_source_is_migrated_but_never_trusted(tmp_path):
    database = str(tmp_path / "early-stage65-no-fx.sqlite3")
    schedule_id = "0e982a7a-9caa-4e9d-82a3-0b42337f7e60"
    with sqlite3.connect(database) as conn:
        conn.execute(
            """
            CREATE TABLE provider_model_price_schedules (
                pricing_schedule_id TEXT PRIMARY KEY,
                provider_name TEXT NOT NULL,
                model_name TEXT NOT NULL,
                price_version INTEGER NOT NULL,
                input_usd_per_million TEXT NOT NULL,
                cached_input_usd_per_million TEXT NOT NULL,
                cache_write_30m_usd_per_million TEXT,
                cache_write_12h_usd_per_million TEXT,
                output_usd_per_million TEXT NOT NULL,
                usd_vnd_rate TEXT NOT NULL,
                source_url TEXT NOT NULL,
                owner_confirmed INTEGER NOT NULL,
                actor TEXT NOT NULL,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO provider_model_price_schedules(
                pricing_schedule_id, provider_name, model_name, price_version,
                input_usd_per_million, cached_input_usd_per_million,
                cache_write_30m_usd_per_million, cache_write_12h_usd_per_million,
                output_usd_per_million, usd_vnd_rate, source_url, owner_confirmed,
                actor, reason, created_at
            ) VALUES (?, 'openai', 'gpt-test-1', 1, '1', '1', '1', '1', '1',
                      '200000', 'https://developers.openai.com/api/docs/pricing',
                      1, 'legacy-owner', 'Earlier price without FX provenance', '2026-12-02T10:00:00+00:00')
            """,
            (schedule_id,),
        )

    ledger = ProviderModelPricingLedger(database)
    schedule = ledger.get_schedule(schedule_id)
    assert schedule is not None
    assert schedule["fx_source_url"] == ""
    assert schedule["owner_confirmed"] is False
    with pytest.raises(ProviderPricingError, match="owner-confirmed price and FX"):
        ledger.quote(schedule_id, input_tokens=1000, output_tokens=500)

    with sqlite3.connect(database) as conn:
        columns = {
            row[1] for row in conn.execute("PRAGMA table_info(provider_model_price_schedules)")
        }
        assert "fx_source_url" in columns
        row = conn.execute(
            "SELECT owner_confirmed FROM provider_model_price_schedules WHERE pricing_schedule_id=?",
            (schedule_id,),
        ).fetchone()
        # Existing append-only data is preserved; missing provenance is represented at read time.
        assert row[0] == 1
