from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import sqlite3

import pytest

from ai_company.llm.deepseek_balance import (
    DeepSeekAccountBalanceJournal,
    DeepSeekBalanceConflict,
    DeepSeekBalanceCurrency,
    DeepSeekBalanceError,
    DeepSeekBalanceInfo,
    DeepSeekAccountBalanceObservation,
    parse_deepseek_balance_response,
)


NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
UNSET = object()
ACCOUNT = "deepseek-primary"
ACTOR = "configured-owner"


def response(*, available=True, balances=None):
    if balances is None:
        balances = [
            {
                "currency": "CNY",
                "total_balance": "110.00",
                "granted_balance": "10.00",
                "topped_up_balance": "100.00",
            }
        ]
    return {"is_available": available, "balance_infos": balances}


def observation(*, timestamp=NOW, payload=UNSET, account=ACCOUNT):
    return parse_deepseek_balance_response(
        response() if payload is UNSET else payload,
        account_reference=account,
        observed_at=timestamp,
    )


def test_parser_preserves_official_balance_schema_with_decimal_values():
    item = observation()

    assert item.provider == "deepseek"
    assert item.source_endpoint == "/user/balance"
    assert item.account_reference == ACCOUNT
    assert item.is_available is True
    assert len(item.balance_infos) == 1
    balance = item.balance_infos[0]
    assert balance.currency == DeepSeekBalanceCurrency.CNY
    assert balance.total_balance == Decimal("110.00")
    assert balance.granted_balance == Decimal("10.00")
    assert balance.topped_up_balance == Decimal("100.00")
    assert balance.components_match_total is True


def test_parser_keeps_cny_and_usd_separate_and_sorts_them():
    item = observation(
        payload=response(
            balances=[
                {
                    "currency": "USD",
                    "total_balance": "9.50",
                    "granted_balance": "1.50",
                    "topped_up_balance": "8.00",
                },
                {
                    "currency": "CNY",
                    "total_balance": "110.00",
                    "granted_balance": "10.00",
                    "topped_up_balance": "100.00",
                },
            ]
        )
    )

    assert [value.currency for value in item.balance_infos] == [
        DeepSeekBalanceCurrency.CNY,
        DeepSeekBalanceCurrency.USD,
    ]
    assert [value.total_balance for value in item.balance_infos] == [
        Decimal("110.00"),
        Decimal("9.50"),
    ]


def test_parser_accepts_false_availability_without_inventing_error_or_spend():
    item = observation(payload=response(available=False))

    assert item.is_available is False
    assert item.evidence_class == "account_balance"
    assert item.settlement_eligible is False
    assert item.usage_evidence is False


def test_decimal_strings_keep_precision_and_do_not_use_binary_float():
    item = observation(
        payload=response(
            balances=[
                {
                    "currency": "USD",
                    "total_balance": "0.123456789012345678",
                    "granted_balance": "0.000000000000000001",
                    "topped_up_balance": "0.123456789012345677",
                }
            ]
        )
    )

    assert item.balance_infos[0].total_balance == Decimal("0.123456789012345678")
    assert item.balance_infos[0].components_match_total is True


def test_component_mismatch_is_preserved_as_a_quality_flag_not_reinterpreted():
    item = observation(
        payload=response(
            balances=[
                {
                    "currency": "CNY",
                    "total_balance": "100.00",
                    "granted_balance": "10.00",
                    "topped_up_balance": "80.00",
                }
            ]
        )
    )

    assert item.balance_infos[0].components_match_total is False
    assert item.balance_infos[0].total_balance == Decimal("100.00")


@pytest.mark.parametrize(
    "payload,match",
    [
        (None, "JSON object"),
        ({}, "unexpected or missing fields"),
        ({"is_available": 1, "balance_infos": []}, "boolean"),
        ({"is_available": True, "balance_infos": []}, "non-empty array"),
        ({"is_available": True, "balance_infos": "not-an-array"}, "non-empty array"),
        ({"is_available": True, "balance_infos": [], "api_key": "secret"}, "unexpected or missing fields"),
        (
            {
                "is_available": True,
                "balance_infos": [
                    {
                        "currency": "EUR",
                        "total_balance": "1.00",
                        "granted_balance": "0.00",
                        "topped_up_balance": "1.00",
                    }
                ],
            },
            "CNY or USD",
        ),
        (
            {
                "is_available": True,
                "balance_infos": [
                    {
                        "currency": "USD",
                        "total_balance": "1.00",
                        "granted_balance": "0.00",
                        "topped_up_balance": "1.00",
                        "extra": "do not persist",
                    }
                ],
            },
            "unexpected or missing fields",
        ),
        (
            {
                "is_available": True,
                "balance_infos": [
                    {
                        "currency": "USD",
                        "total_balance": "1.00",
                        "granted_balance": "0.00",
                    }
                ],
            },
            "unexpected or missing fields",
        ),
    ],
)
def test_parser_rejects_invalid_top_level_and_entry_shapes(payload, match):
    with pytest.raises(DeepSeekBalanceError, match=match):
        observation(payload=payload)


@pytest.mark.parametrize("amount", ["-1.00", "+1.00", "NaN", "Infinity", "1e3", "1,000.00", ".50", ""])
def test_parser_rejects_non_decimal_or_signed_amount_strings(amount):
    payload = response(
        balances=[
            {
                "currency": "USD",
                "total_balance": amount,
                "granted_balance": "0.00",
                "topped_up_balance": "0.00",
            }
        ]
    )

    with pytest.raises(DeepSeekBalanceError, match="decimal string"):
        observation(payload=payload)


def test_parser_rejects_more_than_two_currency_rows_and_duplicate_currency():
    two_currencies = [
        {"currency": code, "total_balance": "1", "granted_balance": "0", "topped_up_balance": "1"}
        for code in ("CNY", "USD")
    ]
    with pytest.raises(DeepSeekBalanceError, match="more than CNY and USD"):
        observation(payload=response(balances=two_currencies + [two_currencies[0]]))

    with pytest.raises(DeepSeekBalanceError, match="duplicate currencies"):
        observation(payload=response(balances=[two_currencies[0], two_currencies[0]]))


def test_observation_normalizes_utc_and_has_deterministic_content_identity():
    local_time = NOW.astimezone(timezone(timedelta(hours=7)))
    first = observation(timestamp=NOW)
    second = observation(timestamp=local_time)

    assert first.observed_at == NOW
    assert second.observed_at == NOW
    assert first.canonical_payload() == second.canonical_payload()
    assert first.content_sha256 == second.content_sha256
    assert first.observation_id == second.observation_id


def test_observation_is_immutable_and_has_no_reservation_or_request_linkage():
    item = observation()

    with pytest.raises(FrozenInstanceError):
        item.is_available = False

    payload = item.canonical_payload()
    assert "reservation_id" not in payload
    assert "provider_request_id" not in payload
    assert "api_key" not in payload
    assert item.settlement_eligible is False
    assert item.usage_evidence is False


@pytest.mark.parametrize("account", ["", "x", "contains spaces", "owner@example.com", "account/secret"])
def test_parser_rejects_unsafe_account_reference_labels(account):
    with pytest.raises(DeepSeekBalanceError, match="account_reference"):
        observation(account=account)


@pytest.mark.parametrize("timestamp", [datetime(2026, 11, 29, 12, 0), "2026-11-29T12:00:00Z"])
def test_parser_requires_timezone_aware_observation_timestamp(timestamp):
    with pytest.raises(DeepSeekBalanceError, match="timezone-aware"):
        observation(timestamp=timestamp)


def test_deepseek_balance_entry_rejects_non_decimal_python_values():
    with pytest.raises(DeepSeekBalanceError, match="Decimal value"):
        DeepSeekBalanceInfo(
            currency=DeepSeekBalanceCurrency.USD,
            total_balance=1.25,
            granted_balance=Decimal("0"),
            topped_up_balance=Decimal("1.25"),
        )


def test_journal_round_trips_multi_currency_snapshot_after_reopen(tmp_path):
    path = str(tmp_path / "deepseek-balances.sqlite3")
    item = observation(
        payload=response(
            balances=[
                {"currency": "USD", "total_balance": "9.50", "granted_balance": "1.50", "topped_up_balance": "8.00"},
                {"currency": "CNY", "total_balance": "110.00", "granted_balance": "10.00", "topped_up_balance": "100.00"},
            ]
        )
    )

    saved = DeepSeekAccountBalanceJournal(path).record(
        item, recorded_by=ACTOR, now=NOW + timedelta(seconds=2)
    )
    reopened = DeepSeekAccountBalanceJournal(path)
    loaded = reopened.get(item.observation_id)

    assert saved["created"] is True
    assert saved["integrity_status"] == "valid"
    assert loaded is not None
    assert loaded["integrity_status"] == "valid"
    assert loaded["settlement_eligible"] is False
    assert loaded["usage_evidence"] is False
    assert [row["currency"] for row in loaded["balance_infos"]] == ["CNY", "USD"]
    assert loaded["balance_infos"][1]["total_balance"] == "9.50"


def test_journal_is_idempotent_for_identical_observation_id(tmp_path):
    journal = DeepSeekAccountBalanceJournal(str(tmp_path / "idempotent.sqlite3"))
    item = observation()

    first = journal.record(item, recorded_by=ACTOR, now=NOW + timedelta(seconds=1))
    second = journal.record(item, recorded_by=ACTOR, now=NOW + timedelta(seconds=9))

    assert first["created"] is True
    assert second["created"] is False
    assert first["record_sha256"] == second["record_sha256"]
    assert len(journal.list()) == 1


def test_journal_blocks_ordinary_update_and_delete(tmp_path):
    journal = DeepSeekAccountBalanceJournal(str(tmp_path / "immutable.sqlite3"))
    item = observation()
    journal.record(item, recorded_by=ACTOR, now=NOW + timedelta(seconds=1))

    with journal._connect() as connection:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute(
                "UPDATE deepseek_account_balance_observations SET is_available=0 WHERE observation_id=?",
                (item.observation_id,),
            )
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute(
                "DELETE FROM deepseek_account_balance_observations WHERE observation_id=?",
                (item.observation_id,),
            )


def test_journal_detects_payload_tampering_after_trigger_bypass(tmp_path):
    journal = DeepSeekAccountBalanceJournal(str(tmp_path / "tamper.sqlite3"))
    item = observation()
    journal.record(item, recorded_by=ACTOR, now=NOW + timedelta(seconds=1))

    with journal._connect() as connection:
        connection.execute("DROP TRIGGER deepseek_balance_observations_no_update")
        connection.execute(
            "UPDATE deepseek_account_balance_observations SET is_available=0 WHERE observation_id=?",
            (item.observation_id,),
        )

    loaded = journal.get(item.observation_id)
    assert loaded is not None
    assert loaded["integrity_status"] == "invalid"
    assert loaded["settlement_eligible"] is False
    assert loaded["usage_evidence"] is False


def test_journal_rejects_invalid_actor_and_invalid_list_filters(tmp_path):
    journal = DeepSeekAccountBalanceJournal(str(tmp_path / "filters.sqlite3"))
    item = observation()

    with pytest.raises(DeepSeekBalanceError, match="recorded_by"):
        journal.record(item, recorded_by="bad actor", now=NOW + timedelta(seconds=1))
    with pytest.raises(DeepSeekBalanceError, match="limit"):
        journal.list(limit=0)
    with pytest.raises(DeepSeekBalanceError, match="account_reference"):
        journal.list(account_reference="has spaces")


def test_journal_lists_snapshots_by_account_without_cross_currency_sum(tmp_path):
    journal = DeepSeekAccountBalanceJournal(str(tmp_path / "account-list.sqlite3"))
    first = observation(timestamp=NOW)
    second = observation(timestamp=NOW + timedelta(hours=1))
    journal.record(first, recorded_by=ACTOR, now=NOW + timedelta(hours=1, seconds=1))
    journal.record(second, recorded_by=ACTOR, now=NOW + timedelta(hours=1, seconds=2))

    latest = journal.list(account_reference=ACCOUNT, limit=1)

    assert len(latest) == 1
    assert latest[0]["observation_id"] == second.observation_id
    assert len(latest[0]["balance_infos"]) == 1


def test_dataclass_rejects_decimal_precision_outside_parser_bounds():
    with pytest.raises(DeepSeekBalanceError, match="supported precision"):
        DeepSeekBalanceInfo(
            currency=DeepSeekBalanceCurrency.USD,
            total_balance=Decimal("0.0000000000000000001"),
            granted_balance=Decimal("0"),
            topped_up_balance=Decimal("0"),
        )


def test_journal_rejects_replay_when_existing_snapshot_integrity_is_invalid(tmp_path):
    journal = DeepSeekAccountBalanceJournal(str(tmp_path / "conflict.sqlite3"))
    item = observation()
    journal.record(item, recorded_by=ACTOR, now=NOW + timedelta(seconds=1))

    with journal._connect() as connection:
        connection.execute("DROP TRIGGER deepseek_balance_observations_no_update")
        connection.execute(
            "UPDATE deepseek_account_balance_observations SET is_available=0 WHERE observation_id=?",
            (item.observation_id,),
        )

    with pytest.raises(DeepSeekBalanceConflict, match="different or invalid immutable content"):
        journal.record(item, recorded_by=ACTOR, now=NOW + timedelta(seconds=2))


def test_journal_view_exposes_component_total_quality_flag(tmp_path):
    journal = DeepSeekAccountBalanceJournal(str(tmp_path / "component-flag.sqlite3"))
    item = observation(
        payload=response(
            balances=[
                {
                    "currency": "USD",
                    "total_balance": "100.00",
                    "granted_balance": "10.00",
                    "topped_up_balance": "80.00",
                }
            ]
        )
    )
    journal.record(item, recorded_by=ACTOR, now=NOW + timedelta(seconds=1))

    loaded = journal.get(item.observation_id)

    assert loaded is not None
    assert loaded["integrity_status"] == "valid"
    assert loaded["balance_infos"][0]["components_match_total"] is False
    assert loaded["balance_infos"][0]["total_balance"] == "100.00"

def test_journal_orders_subsecond_observation_times_exactly(tmp_path):
    journal = DeepSeekAccountBalanceJournal(str(tmp_path / "subsecond-order.sqlite3"))
    later = observation(timestamp=NOW + timedelta(microseconds=1))
    earlier = observation(timestamp=NOW)

    # Insert newest first so insertion order cannot hide a timestamp-sort defect.
    journal.record(later, recorded_by=ACTOR, now=NOW + timedelta(seconds=2))
    journal.record(earlier, recorded_by=ACTOR, now=NOW + timedelta(seconds=3))

    latest = journal.list(account_reference=ACCOUNT, limit=1)

    assert len(latest) == 1
    assert latest[0]["observation_id"] == later.observation_id
    assert latest[0]["observation"]["observed_at"].endswith(".000001Z")

