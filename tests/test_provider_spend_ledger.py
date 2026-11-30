from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import multiprocessing as mp
import sqlite3
import threading
import pytest
from ai_company.llm.contracts import TokenUsage, openai_client_request_id
from ai_company.llm.spend_ledger import ProviderBudgetExceeded, ProviderSpendAdmin, ProviderSpendError, ProviderSpendExecutor, ProviderSpendLedger, RateCardUnavailable, SpendLimitMissing, SpendReservationConflict, SpendReservationStateError
NOW = datetime(2026, 11, 29, 1, 0, tzinfo=timezone.utc)

def setup_ledger(tmp_path, *, daily=10000000, monthly=100000000, per_call=1000000):
    ledger = ProviderSpendLedger(str(tmp_path / 'provider-spend.sqlite3'))
    admin = ProviderSpendAdmin(ledger)
    admin.add_rate_card(provider='openai', model='unit-test-model', version=1, input_micro_usd_per_million=1000000, cached_input_micro_usd_per_million=100000, cache_write_micro_usd_per_million=2500000, cache_write_30m_micro_usd_per_million=1250000, cache_write_12h_micro_usd_per_million=2500000, output_micro_usd_per_million=2000000, pricing_source_url='https://openai.com/api/pricing/', pricing_review_reference='pricing-review-2026-001', pricing_reviewed_by='configured-owner', valid_from=NOW - timedelta(minutes=1), expires_at=NOW + timedelta(days=7), created_by='owner-control-plane', now=NOW)
    for period, limit in (('per_call', per_call), ('daily', daily), ('monthly', monthly)):
        admin.set_limit(scope_type='global', scope_key='global', period=period, limit_micro_usd=limit, configured_by='owner-control-plane', now=NOW)
    for period, limit in (('daily', daily), ('monthly', monthly)):
        admin.set_limit(scope_type='provider', scope_key='openai', period=period, limit_micro_usd=limit, configured_by='owner-control-plane', now=NOW)
    model_limit(admin, "openai", "unit-test-model", daily=daily, monthly=monthly)
    return (ledger, admin)

def task_limit(admin, task_id, *, limit=10000000):
    admin.set_limit(scope_type='task', scope_key=task_id, period='per_task', limit_micro_usd=limit, configured_by='owner-control-plane', now=NOW)

def model_limit(admin, provider, model, *, daily=10000000, monthly=100000000):
    for period, limit in (("daily", daily), ("monthly", monthly)):
        admin.set_limit(
            scope_type="model",
            scope_key=f"{provider}|{model}",
            period=period,
            limit_micro_usd=limit,
            configured_by="owner-control-plane",
            now=NOW,
        )



def request(system='system', user='hello', output=100, project_id=None):
    class Request:
        system_prompt = system
        user_prompt = user
        max_output_tokens = output
    result = Request()
    result.project_id = project_id
    return result

def reserve(executor, task_id='task_alpha', key='request:1', req=None, project_id=None):
    return executor.reserve(
        'openai', 'unit-test-model', req or request(project_id=project_id),
        task_id, key, now=NOW,
    )


def ensure_dispatch_claim(ledger, reservation):
    """Make direct ledger tests model the guard's mandatory pre-I/O claim."""
    saved = ProviderSpendAdmin(ledger).get_reservation(reservation.reservation_id)
    if saved["dispatch_claimed_at"] is None:
        assert ProviderSpendExecutor(ledger).mark_dispatched(
            reservation, now=NOW
        ) is True


def test_model_daily_and_monthly_budgets_are_required_and_scoped_to_the_exact_provider_model(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    second_model = "unit-test-model-v2"
    admin.add_rate_card(
        provider="openai",
        model=second_model,
        version=1,
        input_micro_usd_per_million=1000000,
        cached_input_micro_usd_per_million=100000,
        cache_write_micro_usd_per_million=2500000,
        cache_write_30m_micro_usd_per_million=1250000,
        cache_write_12h_micro_usd_per_million=2500000,
        output_micro_usd_per_million=2000000,
        pricing_source_url="https://openai.com/api/pricing/",
        pricing_review_reference="pricing-review-model-v2",
        pricing_reviewed_by="configured-owner",
        valid_from=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(days=7),
        created_by="owner-control-plane",
        now=NOW,
    )
    model_limit(admin, "openai", second_model, daily=10000000, monthly=100000000)
    admin.set_limit(
        scope_type="model",
        scope_key="openai|unit-test-model",
        period="daily",
        limit_micro_usd=100,
        configured_by="owner-control-plane",
        now=NOW,
    )

    executor = ProviderSpendExecutor(ledger)
    with pytest.raises(ProviderBudgetExceeded, match="model:openai\\|unit-test-model daily"):
        reserve(executor, key="model-cap:first")
    other = executor.reserve(
        "openai", second_model, request(), "task_alpha", "model-cap:other", now=NOW
    )
    assert other.model == second_model


def test_missing_model_budget_blocks_reservation(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    with ledger._connect() as connection:
        connection.execute(
            "DELETE FROM provider_spend_limits WHERE scope_type='model' "
            "AND scope_key='openai|unit-test-model' AND period='monthly'"
        )

    with pytest.raises(SpendLimitMissing, match="model:openai\\|unit-test-model monthly"):
        reserve(ProviderSpendExecutor(ledger), key="model-cap:missing")


def test_model_budget_scope_rejects_ambiguous_provider_model_keys(tmp_path):
    _, admin = setup_ledger(tmp_path)
    with pytest.raises(ValueError, match="provider.*model"):
        admin.set_limit(
            scope_type="model",
            scope_key="openai|",
            period="daily",
            limit_micro_usd=1000000,
            configured_by="owner-control-plane",
            now=NOW,
        )


def test_model_budget_migration_preserves_existing_limit_rows(tmp_path):
    path = tmp_path / "legacy-model-budget.sqlite3"
    connection = sqlite3.connect(path)
    connection.execute(
        """
        CREATE TABLE provider_spend_limits (
            scope_type TEXT NOT NULL CHECK(scope_type IN ('global', 'provider', 'task')),
            scope_key TEXT NOT NULL,
            period TEXT NOT NULL CHECK(period IN ('per_call', 'per_task', 'daily', 'monthly')),
            limit_micro_usd INTEGER NOT NULL CHECK(limit_micro_usd > 0),
            updated_by TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY(scope_type, scope_key, period)
        )
        """
    )
    old_rows = [
        ("global", "global", "daily", 1000, "old-owner", NOW.isoformat()),
        ("provider", "openai", "monthly", 2000, "old-owner", NOW.isoformat()),
        ("task", "task_alpha", "per_task", 3000, "old-owner", NOW.isoformat()),
    ]
    connection.executemany(
        "INSERT INTO provider_spend_limits VALUES(?,?,?,?,?,?)", old_rows
    )
    connection.commit()
    connection.close()

    ledger = ProviderSpendLedger(str(path))
    with ledger._connect() as migrated:
        rows = migrated.execute(
            "SELECT scope_type, scope_key, period, limit_micro_usd, updated_by, updated_at "
            "FROM provider_spend_limits ORDER BY scope_type, scope_key, period"
        ).fetchall()
        schema = migrated.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='provider_spend_limits'"
        ).fetchone()["sql"]

    assert [tuple(row) for row in rows] == old_rows
    assert "'model'" in schema
    with ledger._connect() as migrated:
        legacy_table = migrated.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='provider_spend_limits_legacy'"
        ).fetchone()
    assert legacy_table is None

    # The migration is safe to run again on the next API/worker process startup.
    ProviderSpendLedger(str(path))
    with ledger._connect() as migrated:
        assert migrated.execute(
            "SELECT COUNT(*) FROM provider_spend_limits"
        ).fetchone()[0] == len(old_rows)


def test_rate_cards_are_exact_model_versioned_and_expire(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, 'task_alpha')
    executor = ProviderSpendExecutor(ledger)
    reservation = reserve(executor)
    assert reservation.provider == 'openai'
    assert reservation.model == 'unit-test-model'
    with pytest.raises(RateCardUnavailable):
        executor.reserve('openai', 'another-model', request(), 'task_alpha', 'request:2', now=NOW)

def test_missing_any_required_budget_blocks_reservation(tmp_path):
    ledger = ProviderSpendLedger(str(tmp_path / 'missing.sqlite3'))
    admin = ProviderSpendAdmin(ledger)
    admin.add_rate_card(provider='openai', model='unit-test-model', version=1, input_micro_usd_per_million=1000000, cached_input_micro_usd_per_million=0, cache_write_micro_usd_per_million=2500000, cache_write_30m_micro_usd_per_million=1250000, cache_write_12h_micro_usd_per_million=2500000, output_micro_usd_per_million=1000000, pricing_source_url='https://openai.com/api/pricing/', pricing_review_reference='pricing-review-2026-001', pricing_reviewed_by='configured-owner', valid_from=NOW - timedelta(minutes=1), expires_at=NOW + timedelta(days=1), created_by='owner', now=NOW)
    with pytest.raises(SpendLimitMissing):
        ProviderSpendExecutor(ledger).reserve('openai', 'unit-test-model', request(), 'task_alpha', 'missing:1', now=NOW)

def test_reservation_uses_conservative_input_byte_ceiling_and_full_output_limit(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, 'task_alpha')
    reservation = reserve(ProviderSpendExecutor(ledger), req=request('é', '你好', 100))
    expected = (264 * 2500000 + 100 * 2000000 + 999999) // 1000000
    assert reservation.max_cost_micro_usd == expected

def test_repeated_idempotency_key_never_creates_a_second_reservation(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, 'task_alpha')
    executor = ProviderSpendExecutor(ledger)
    first = reserve(executor)
    with pytest.raises(SpendReservationConflict):
        reserve(executor)
    assert admin.usage_summary()['unresolved_count'] == 1
    assert admin.get_reservation(first.reservation_id)['status'] == 'reserved'

def test_cached_input_is_settled_at_cached_rate_and_output_usage_is_recorded(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, 'task_alpha')
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor)
    usage = TokenUsage(input_tokens=10, output_tokens=20, total_tokens=30, cached_input_tokens=5, cache_write_input_tokens=5, cache_write_30m_tokens=2, cache_write_12h_tokens=3, reasoning_output_tokens=3)
    ensure_dispatch_claim(ledger, held)
    executor.settle(held, usage)
    saved = admin.get_reservation(held.reservation_id)
    assert saved['actual_cost_micro_usd'] == 51
    assert saved['status'] == 'committed'
    assert saved['usage']['reasoning_output_tokens'] == 3
    assert admin.usage_summary()['committed_micro_usd'] == 51
    assert admin.usage_summary()['outstanding_micro_usd'] == 0

def test_settlement_is_idempotent_for_identical_usage_but_not_mutable(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, 'task_alpha')
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor)
    usage = TokenUsage(input_tokens=10, output_tokens=10, total_tokens=20)
    ensure_dispatch_claim(ledger, held)
    executor.settle(held, usage)
    ensure_dispatch_claim(ledger, held)
    executor.settle(held, usage)
    with pytest.raises(SpendReservationConflict):
        ensure_dispatch_claim(ledger, held)
        executor.settle(held, TokenUsage(input_tokens=11, output_tokens=10, total_tokens=21))

def test_settled_usage_cannot_exceed_reserved_token_ceiling(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, 'task_alpha')
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, req=request('x', 'y', 16))
    with pytest.raises(ProviderBudgetExceeded):
        ensure_dispatch_claim(ledger, held)
        executor.settle(held, TokenUsage(input_tokens=10000, output_tokens=16, total_tokens=10016))
    saved = admin.get_reservation(held.reservation_id)
    assert saved['status'] == 'overage'
    assert saved['actual_cost_micro_usd'] > saved['reserved_cost_micro_usd']

def test_expired_rate_card_cannot_authorize_a_call(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, 'task_alpha')
    admin.add_rate_card(provider='openai', model='expired-model', version=1, input_micro_usd_per_million=1000000, cached_input_micro_usd_per_million=0, cache_write_micro_usd_per_million=2500000, cache_write_30m_micro_usd_per_million=1250000, cache_write_12h_micro_usd_per_million=2500000, output_micro_usd_per_million=1000000, pricing_source_url='https://openai.com/api/pricing/', pricing_review_reference='pricing-review-2026-001', pricing_reviewed_by='configured-owner', valid_from=NOW - timedelta(days=2), expires_at=NOW - timedelta(days=1), created_by='owner', now=NOW - timedelta(days=3))
    with pytest.raises(RateCardUnavailable):
        ProviderSpendExecutor(ledger).reserve('openai', 'expired-model', request(), 'task_alpha', 'expired:1', now=NOW)

def test_rate_card_validity_windows_cannot_overlap(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    with pytest.raises(ProviderSpendError, match='overlaps'):
        admin.add_rate_card(provider='openai', model='unit-test-model', version=2, input_micro_usd_per_million=1000000, cached_input_micro_usd_per_million=0, cache_write_micro_usd_per_million=2500000, cache_write_30m_micro_usd_per_million=1250000, cache_write_12h_micro_usd_per_million=2500000, output_micro_usd_per_million=1000000, pricing_source_url='https://openai.com/api/pricing/', pricing_review_reference='pricing-review-2026-001', pricing_reviewed_by='configured-owner', valid_from=NOW, expires_at=NOW + timedelta(days=8), created_by='owner', now=NOW)

def test_daily_budget_counts_outstanding_and_committed_reservations(tmp_path):
    ledger, admin = setup_ledger(tmp_path, daily=1000)
    task_limit(admin, 'task_alpha', limit=10000)
    task_limit(admin, 'task_beta', limit=10000)
    executor = ProviderSpendExecutor(ledger)
    first = reserve(executor, 'task_alpha', 'day:1')
    with pytest.raises(ProviderBudgetExceeded):
        reserve(executor, 'task_beta', 'day:2')
    ensure_dispatch_claim(ledger, first)
    executor.settle(first, TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4))
    assert admin.usage_summary()['outstanding_micro_usd'] == 0
    assert admin.usage_summary()['committed_micro_usd'] == 6

def test_per_call_and_task_caps_apply_independently(tmp_path):
    ledger, admin = setup_ledger(tmp_path, per_call=300)
    task_limit(admin, 'task_alpha', limit=1000)
    with pytest.raises(ProviderBudgetExceeded):
        reserve(ProviderSpendExecutor(ledger))

def test_task_lifetime_budget_aggregates_multiple_role_reservations(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    # Each test invocation reserves approximately 868 micro-USD. Two fit;
    # a third cannot exceed this one logical review's aggregate budget.
    task_limit(admin, 'task_alpha', limit=1800)
    executor = ProviderSpendExecutor(ledger)
    first = reserve(executor, key='task:research')
    second = reserve(executor, key='task:strategy')
    assert first.task_id == second.task_id == 'task_alpha'
    assert admin.usage_summary()['unresolved_count'] == 2

    with pytest.raises(ProviderBudgetExceeded, match="task:task_alpha per_task"):
        reserve(executor, key='task:critic')
    assert admin.usage_summary()['unresolved_count'] == 2

def test_release_requires_durable_evidence_and_only_admin_can_release(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, 'task_alpha')
    held = reserve(ProviderSpendExecutor(ledger))
    with pytest.raises(ValueError):
        admin.release_unresolved(held.reservation_id, released_by='owner', evidence_ref='bad')
    assert admin.release_unresolved(held.reservation_id, released_by='owner', evidence_ref='provider-console-case-123') is True
    assert admin.release_unresolved(held.reservation_id, released_by='owner', evidence_ref='provider-console-case-123') is False
    assert admin.get_reservation(held.reservation_id)['status'] == 'released'

def test_admin_cannot_release_committed_reservation(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, 'task_alpha')
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor)
    ensure_dispatch_claim(ledger, held)
    executor.settle(held, TokenUsage(input_tokens=1, output_tokens=1, total_tokens=2))
    with pytest.raises(SpendReservationStateError):
        admin.release_unresolved(held.reservation_id, released_by='owner', evidence_ref='provider-receipt-123')

def test_admin_and_executor_capabilities_are_separate(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    executor = ProviderSpendExecutor(ledger)
    assert not hasattr(executor, 'add_rate_card')
    assert not hasattr(executor, 'set_limit')
    assert not hasattr(executor, 'release_unresolved')
    assert not hasattr(executor, 'reconcile_usage_receipt')
    assert not hasattr(executor, 'list_pending_usage_receipts')
    assert hasattr(admin, 'add_rate_card')
    assert hasattr(admin, 'reconcile_usage_receipt')

def test_rate_card_prices_and_limits_reject_floats_bools_and_invalid_values(tmp_path):
    ledger = ProviderSpendLedger(str(tmp_path / 'invalid.sqlite3'))
    admin = ProviderSpendAdmin(ledger)
    base = dict(provider='openai', model='unit-test-model', version=1, input_micro_usd_per_million=1000000, cached_input_micro_usd_per_million=0, cache_write_micro_usd_per_million=2500000, cache_write_30m_micro_usd_per_million=1250000, cache_write_12h_micro_usd_per_million=2500000, output_micro_usd_per_million=1000000, pricing_source_url='https://openai.com/api/pricing/', pricing_review_reference='pricing-review-2026-001', pricing_reviewed_by='configured-owner', valid_from=NOW - timedelta(minutes=1), expires_at=NOW + timedelta(days=1), created_by='owner', now=NOW)
    with pytest.raises(ValueError):
        admin.add_rate_card(**{**base, 'input_micro_usd_per_million': True})
    with pytest.raises(ValueError):
        admin.add_rate_card(**{**base, 'output_micro_usd_per_million': 1.5})
    with pytest.raises(ValueError):
        admin.add_rate_card(**{**base, 'cached_input_micro_usd_per_million': 2000000})
    with pytest.raises(ValueError):
        admin.add_rate_card(**{**base, 'cache_write_30m_micro_usd_per_million': True})
    with pytest.raises(ValueError):
        admin.add_rate_card(**{**base, 'cache_write_12h_micro_usd_per_million': 1.5})

@pytest.mark.parametrize(
    "model",
    [
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
        "openai/gpt-oss-safeguard-20b",
    ],
)
def test_groq_cache_discount_is_allowed_for_each_officially_supported_model(tmp_path, model):
    ledger = ProviderSpendLedger(str(tmp_path / "groq-cache.sqlite3"))
    admin = ProviderSpendAdmin(ledger)

    card = admin.add_rate_card(
        provider="groq",
        model=model,
        version=1,
        input_micro_usd_per_million=1_000_000,
        cached_input_micro_usd_per_million=500_000,
        cache_write_micro_usd_per_million=0,
        cache_write_30m_micro_usd_per_million=0,
        cache_write_12h_micro_usd_per_million=0,
        output_micro_usd_per_million=2_000_000,
        pricing_source_url="https://console.groq.com/docs/models",
        pricing_review_reference="groq-cache-review-001",
        pricing_reviewed_by="configured-owner",
        valid_from=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(days=7),
        created_by="owner-control-plane",
        now=NOW,
    )

    assert card.model == model
    assert card.cached_input_micro_usd_per_million * 2 == card.input_micro_usd_per_million


def test_groq_cache_discount_is_rejected_for_model_not_in_official_cache_list(tmp_path):
    ledger = ProviderSpendLedger(str(tmp_path / "groq-cache-reject.sqlite3"))
    admin = ProviderSpendAdmin(ledger)

    with pytest.raises(ValueError, match="restricted"):
        admin.add_rate_card(
            provider="groq",
            model="llama-3.1-8b-instant",
            version=1,
            input_micro_usd_per_million=1_000_000,
            cached_input_micro_usd_per_million=500_000,
            cache_write_micro_usd_per_million=0,
            cache_write_30m_micro_usd_per_million=0,
            cache_write_12h_micro_usd_per_million=0,
            output_micro_usd_per_million=2_000_000,
            pricing_source_url="https://console.groq.com/docs/models",
            pricing_review_reference="groq-cache-review-002",
            pricing_reviewed_by="configured-owner",
            valid_from=NOW - timedelta(minutes=1),
            expires_at=NOW + timedelta(days=7),
            created_by="owner-control-plane",
            now=NOW,
        )


def test_groq_cache_discount_must_equal_the_documented_fifty_percent(tmp_path):
    ledger = ProviderSpendLedger(str(tmp_path / "groq-cache-ratio.sqlite3"))
    admin = ProviderSpendAdmin(ledger)

    with pytest.raises(ValueError, match="50% discount"):
        admin.add_rate_card(
            provider="groq",
            model="openai/gpt-oss-120b",
            version=1,
            input_micro_usd_per_million=1_000_000,
            cached_input_micro_usd_per_million=499_999,
            cache_write_micro_usd_per_million=0,
            cache_write_30m_micro_usd_per_million=0,
            cache_write_12h_micro_usd_per_million=0,
            output_micro_usd_per_million=2_000_000,
            pricing_source_url="https://console.groq.com/docs/models",
            pricing_review_reference="groq-cache-review-003",
            pricing_reviewed_by="configured-owner",
            valid_from=NOW - timedelta(minutes=1),
            expires_at=NOW + timedelta(days=7),
            created_by="owner-control-plane",
            now=NOW,
        )


def test_reservation_revalidates_legacy_groq_card_before_using_cache_discount(tmp_path):
    """A pre-guard DB row must not bypass current Groq cache eligibility."""
    ledger, admin = setup_ledger(tmp_path)
    model = "llama-3.1-8b-instant"
    admin.add_rate_card(
        provider="groq",
        model=model,
        version=1,
        input_micro_usd_per_million=1_000_000,
        cached_input_micro_usd_per_million=1_000_000,
        cache_write_micro_usd_per_million=0,
        cache_write_30m_micro_usd_per_million=0,
        cache_write_12h_micro_usd_per_million=0,
        output_micro_usd_per_million=2_000_000,
        pricing_source_url="https://console.groq.com/docs/models",
        pricing_review_reference="groq-legacy-cache-review-001",
        pricing_reviewed_by="configured-owner",
        valid_from=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(days=7),
        created_by="owner-control-plane",
        now=NOW,
    )
    for period in ("daily", "monthly"):
        admin.set_limit(
            scope_type="provider",
            scope_key="groq",
            period=period,
            limit_micro_usd=10_000_000,
            configured_by="owner-control-plane",
            now=NOW,
        )
    model_limit(admin, "groq", model)
    task_limit(admin, "task_alpha")

    # Simulate corruption/import below the application guard: a database owner
    # with DDL access can drop a trigger, as documented for the SQLite threat model.
    with ledger._connect() as connection:
        connection.execute("DROP TRIGGER provider_rate_cards_immutable")
        connection.execute(
            """
            UPDATE provider_rate_cards
            SET cached_input_micro_usd_per_million=500000
            WHERE provider='groq' AND model=?
            """,
            (model,),
        )

    with pytest.raises(RateCardUnavailable, match="restricted"):
        ProviderSpendExecutor(ledger).reserve(
            "groq", model, request(), "task_alpha", "groq:legacy-cache-discount", now=NOW
        )
    assert admin.usage_summary()["unresolved_count"] == 0


def test_openai_static_dispatch_claims_once_and_keeps_the_reservation_time_price_snapshot(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="static-rate-snapshot:active")
    before = admin.get_reservation(held.reservation_id)

    # Static price is frozen at reserve-time, but dispatch ownership is a separate,
    # atomic claim shared by OpenAI, Groq and DeepSeek.
    assert executor.mark_dispatched(held, now=NOW) is True
    assert executor.mark_dispatched(held, now=NOW + timedelta(seconds=1)) is False

    after = admin.get_reservation(held.reservation_id)
    assert after["pricing_period"] == "static"
    assert after["pricing_dispatched_at"] == NOW.isoformat(timespec="microseconds")
    assert after["dispatch_claimed_at"] == NOW.isoformat(timespec="microseconds")
    for field in (
        "pricing_input_micro_usd_per_million",
        "pricing_cached_input_micro_usd_per_million",
        "pricing_cache_write_micro_usd_per_million",
        "pricing_cache_write_30m_micro_usd_per_million",
        "pricing_cache_write_12h_micro_usd_per_million",
        "pricing_output_micro_usd_per_million",
    ):
        assert after[field] == before[field]
    with ledger._connect() as connection:
        claims = connection.execute(
            "SELECT COUNT(*) FROM provider_spend_events "
            "WHERE reservation_id=? AND event_type='reservation_dispatch_claimed'",
            (held.reservation_id,),
        ).fetchone()[0]
    assert claims == 1


def test_concurrent_workers_can_claim_a_provider_reservation_only_once(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="dispatch-concurrent:1")

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda _: executor.mark_dispatched(held, now=NOW),
                range(2),
            )
        )

    assert sorted(results) == [False, True]
    saved = admin.get_reservation(held.reservation_id)
    assert saved["dispatch_claimed_at"] == NOW.isoformat(timespec="microseconds")
    with ledger._connect() as connection:
        claims = connection.execute(
            "SELECT COUNT(*) FROM provider_spend_events "
            "WHERE reservation_id=? AND event_type='reservation_dispatch_claimed'",
            (held.reservation_id,),
        ).fetchone()[0]
    assert claims == 1


def test_dispatch_claimed_reservation_cannot_be_cancelled_as_unsent(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="dispatch-cancel-denied:1")

    assert executor.mark_dispatched(held, now=NOW) is True
    with pytest.raises(SpendReservationStateError, match="dispatch-claimed"):
        executor.cancel_unsent(held, "provider_not_called")

    saved = admin.get_reservation(held.reservation_id)
    assert saved["status"] == "reserved"
    assert saved["dispatch_claimed_at"] == NOW.isoformat(timespec="microseconds")


@pytest.mark.parametrize(
    ("provider", "model"),
    [
        ("openai", "unit-test-model"),
        ("groq", "openai/gpt-oss-20b"),
    ],
)
@pytest.mark.parametrize("block_kind", ["revoked", "expired"])
def test_static_provider_rate_card_must_still_be_valid_at_dispatch(
    tmp_path, provider, model, block_kind
):
    ledger, admin = setup_ledger(tmp_path)
    if provider == "groq":
        admin.add_rate_card(
            provider="groq",
            model=model,
            version=1,
            input_micro_usd_per_million=1_000_000,
            cached_input_micro_usd_per_million=500_000,
            cache_write_micro_usd_per_million=0,
            cache_write_30m_micro_usd_per_million=0,
            cache_write_12h_micro_usd_per_million=0,
            output_micro_usd_per_million=2_000_000,
            pricing_source_url="https://console.groq.com/docs/models",
            pricing_review_reference="groq-dispatch-review-001",
            pricing_reviewed_by="configured-owner",
            valid_from=NOW - timedelta(minutes=1),
            expires_at=NOW + timedelta(days=7),
            created_by="owner-control-plane",
            now=NOW,
        )
        for period in ("daily", "monthly"):
            admin.set_limit(
                scope_type="provider",
                scope_key="groq",
                period=period,
                limit_micro_usd=10_000_000,
                configured_by="owner-control-plane",
                now=NOW,
            )
        model_limit(admin, "groq", model)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    reservation = executor.reserve(
        provider,
        model,
        request(),
        "task_alpha",
        f"{provider}:dispatch-{block_kind}",
        now=NOW,
    )
    card = next(
        row for row in admin.list_rate_cards()
        if row["provider"] == provider and row["model"] == model
    )

    dispatch_at = NOW
    if block_kind == "revoked":
        assert admin.revoke_rate_card(
            card["rate_card_id"], revoked_by="owner-emergency-stop"
        ) is True
    else:
        dispatch_at = datetime.fromisoformat(card["expires_at"]) + timedelta(seconds=1)

    with pytest.raises(RateCardUnavailable, match="revoked or outside"):
        executor.mark_dispatched(reservation, now=dispatch_at)

    saved = admin.get_reservation(reservation.reservation_id)
    assert saved["status"] == "reserved"
    assert saved["pricing_dispatched_at"] == NOW.isoformat(timespec="microseconds")
    assert saved["dispatch_claimed_at"] is None


def test_static_dispatch_rejects_rate_card_price_mutation_after_reservation(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="static-rate-snapshot:1")
    original = admin.get_reservation(held.reservation_id)

    # Simulate an operator editing SQLite after bypassing the DDL guard. The
    # dispatch boundary must still compare the persisted reservation snapshot.
    with ledger._connect() as connection:
        connection.execute("DROP TRIGGER provider_rate_cards_immutable")
        connection.execute(
            """
            UPDATE provider_rate_cards
            SET input_micro_usd_per_million=input_micro_usd_per_million + 1
            WHERE rate_card_id=(
                SELECT rate_card_id FROM provider_spend_reservations
                WHERE reservation_id=?
            )
            """,
            (held.reservation_id,),
        )

    with pytest.raises(RateCardUnavailable, match="prices changed after reservation"):
        executor.mark_dispatched(held, now=NOW)

    saved = admin.get_reservation(held.reservation_id)
    assert saved["pricing_input_micro_usd_per_million"] == (
        original["pricing_input_micro_usd_per_million"]
    )
    assert saved["pricing_dispatched_at"] == NOW.isoformat(timespec="microseconds")
    assert saved["dispatch_claimed_at"] is None
    assert saved["status"] == "reserved"


def test_rate_card_prices_and_provenance_are_immutable_after_creation(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    card = admin.list_rate_cards()[0]
    card_id = card["rate_card_id"]

    mutation_statements = [
        (
            "UPDATE provider_rate_cards SET input_micro_usd_per_million=? WHERE rate_card_id=?",
            (2_000_000, card_id),
        ),
        (
            "UPDATE provider_rate_cards SET cached_input_micro_usd_per_million=? WHERE rate_card_id=?",
            (0, card_id),
        ),
        (
            "UPDATE provider_rate_cards SET pricing_source_url=? WHERE rate_card_id=?",
            ("https://evil.example/pricing", card_id),
        ),
        (
            "UPDATE provider_rate_cards SET pricing_review_reference=? WHERE rate_card_id=?",
            ("replacement-review-2026", card_id),
        ),
        (
            "UPDATE provider_rate_cards SET model=? WHERE rate_card_id=?",
            ("substituted-model", card_id),
        ),
        (
            "UPDATE provider_rate_cards SET expires_at=? WHERE rate_card_id=?",
            ((NOW + timedelta(days=30)).isoformat(), card_id),
        ),
    ]
    for statement, parameters in mutation_statements:
        with ledger._connect() as connection:
            with pytest.raises(sqlite3.IntegrityError, match="immutable"):
                connection.execute(statement, parameters)

    # Revocation is the sole permitted mutation, and it can happen only once.
    assert admin.revoke_rate_card(card_id, revoked_by="owner-review") is True
    saved = next(row for row in admin.list_rate_cards() if row["rate_card_id"] == card_id)
    assert saved["revoked_at"] is not None

    with ledger._connect() as connection:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute(
                "UPDATE provider_rate_cards SET revoked_at=NULL WHERE rate_card_id=?",
                (card_id,),
            )
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute(
                "UPDATE provider_rate_cards SET revoked_at=? WHERE rate_card_id=?",
                ((NOW + timedelta(seconds=1)).isoformat(), card_id),
            )
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute(
                "DELETE FROM provider_rate_cards WHERE rate_card_id=?",
                (card_id,),
            )

    assert admin.revoke_rate_card(card_id, revoked_by="owner-review") is False


def test_rate_card_immutability_trigger_refreshes_after_new_pricing_columns_are_added(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    card_id = admin.list_rate_cards()[0]["rate_card_id"]
    additive_columns = {
        "off_peak_input_micro_usd_per_million",
        "off_peak_cached_input_micro_usd_per_million",
        "off_peak_output_micro_usd_per_million",
    }

    # Simulate a database whose immutable trigger predates the additive DeepSeek
    # pricing columns. ALTER TABLE leaves an existing SQLite trigger unchanged.
    with ledger._connect() as connection:
        columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(provider_rate_cards)"
            ).fetchall()
        }
        legacy_immutable_columns = sorted(
            columns - {"revoked_at"} - additive_columns
        )
        unchanged = " AND ".join(
            f"NEW.{column} IS OLD.{column}"
            for column in legacy_immutable_columns
        )
        connection.execute("DROP TRIGGER provider_rate_cards_immutable")
        connection.execute(
            f"""
            CREATE TRIGGER provider_rate_cards_immutable
            BEFORE UPDATE ON provider_rate_cards
            WHEN NOT (({unchanged}) AND
                (NEW.revoked_at IS OLD.revoked_at OR
                 (OLD.revoked_at IS NULL AND NEW.revoked_at IS NOT NULL)))
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'provider rate cards are immutable except one-way revocation'
                );
            END
            """
        )

    # Startup must detect the stale trigger definition and atomically rebuild it.
    restarted = ProviderSpendLedger(ledger.database_path)
    for column in sorted(additive_columns):
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            with restarted._connect() as connection:
                connection.execute(
                    f"UPDATE provider_rate_cards SET {column}=123 WHERE rate_card_id=?",
                    (card_id,),
                )


def test_rate_card_revocation_stops_new_reservations_but_keeps_history(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, 'task_alpha')
    cards = admin.usage_summary()
    with ledger._connect() as connection:
        card_id = connection.execute('SELECT rate_card_id FROM provider_rate_cards').fetchone()[0]
    assert admin.revoke_rate_card(card_id, revoked_by='owner') is True
    assert admin.revoke_rate_card(card_id, revoked_by='owner') is False
    with pytest.raises(RateCardUnavailable):
        reserve(ProviderSpendExecutor(ledger))
    assert cards['unresolved_count'] == 0

def test_prompt_size_is_bounded_before_reservation(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, 'task_alpha')
    huge = request('x' * 60000, 'y' * 60000)
    with pytest.raises(ValueError, match='UTF-8 bytes'):
        reserve(ProviderSpendExecutor(ledger), req=huge)
    assert admin.usage_summary()['unresolved_count'] == 0

def test_concurrent_reservations_cannot_exceed_global_daily_budget(tmp_path):
    # One conservative reservation (including the cache-write worst-case rate) fits;
    # a second reservation must exceed the same shared daily budget.
    ledger, admin = setup_ledger(tmp_path, daily=1000)
    for task_id in ('task_alpha', 'task_beta', 'task_gamma'):
        task_limit(admin, task_id, limit=10000)
    executor = ProviderSpendExecutor(ledger)
    barrier = threading.Barrier(3)
    def attempt(i, task_id):
        barrier.wait()
        try:
            return reserve(executor, task_id, f'parallel:{i}')
        except ProviderBudgetExceeded:
            return None
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda pair: attempt(*pair), enumerate(('task_alpha', 'task_beta', 'task_gamma'))))
    assert sum((item is not None for item in results)) == 1
    assert admin.usage_summary()['unresolved_count'] == 1

@pytest.mark.parametrize("scope_type", ["task", "project"])
def test_concurrent_reservations_cannot_exceed_task_or_project_budget(
    tmp_path, scope_type
):
    ledger, admin = setup_ledger(tmp_path, daily=1000000, monthly=10000000)
    executor = ProviderSpendExecutor(ledger)
    project_id = "project_alpha" if scope_type == "project" else None

    if scope_type == "task":
        # Each request reserves about 868 micro-USD; only one fits in this task cap.
        task_limit(admin, "task_alpha", limit=1000)
        task_ids = ("task_alpha", "task_alpha")
    else:
        # Distinct tasks compete for one project's shared daily allowance.
        for task_id in ("task_alpha", "task_beta"):
            task_limit(admin, task_id, limit=10000)
        for period in ("per_call", "daily", "monthly"):
            admin.set_limit(
                scope_type="project",
                scope_key=project_id,
                period=period,
                limit_micro_usd=1000,
                configured_by="owner-control-plane",
                now=NOW,
            )
        task_ids = ("task_alpha", "task_beta")

    barrier = threading.Barrier(2)

    def attempt(index, task_id):
        barrier.wait()
        try:
            return executor.reserve(
                "openai",
                "unit-test-model",
                request(project_id=project_id),
                task_id,
                f"scoped-parallel:{scope_type}:{index}",
                now=NOW,
            )
        except ProviderBudgetExceeded:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda item: attempt(*item), enumerate(task_ids)))

    assert sum(item is not None for item in results) == 1
    assert admin.usage_summary()["unresolved_count"] == 1


def test_reservation_day_and_month_are_fixed_at_reserve_time(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, 'task_alpha')
    executor = ProviderSpendExecutor(ledger)
    reserve_at = datetime(2026, 11, 29, 23, 59, tzinfo=timezone.utc)
    held = executor.reserve('openai', 'unit-test-model', request(), 'task_alpha', 'clock:1', now=reserve_at)
    assert executor.mark_dispatched(held, now=reserve_at) is True
    after_midnight = datetime(2026, 11, 30, 0, 1, tzinfo=timezone.utc)
    ledger._settle(held, TokenUsage(input_tokens=1, output_tokens=1, total_tokens=2), now=after_midnight)
    saved = admin.get_reservation(held.reservation_id)
    assert saved['period_day'] == '2026-11-29'
    assert saved['period_month'] == '2026-11'

def test_limits_require_provider_specific_entries_not_just_global(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, 'task_alpha')
    admin.set_limit(scope_type='provider', scope_key='openai', period='daily', limit_micro_usd=10000000, configured_by='owner', now=NOW)
    with ledger._connect() as connection:
        connection.execute("DELETE FROM provider_spend_limits WHERE scope_type='provider' AND scope_key='openai' AND period='monthly'")
    with pytest.raises(SpendLimitMissing):
        reserve(ProviderSpendExecutor(ledger))

def test_idempotency_key_validation_happens_before_database_write(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, 'task_alpha')
    with pytest.raises(ValueError):
        ProviderSpendExecutor(ledger).reserve('openai', 'unit-test-model', request(), 'task_alpha', 'contains space')
    assert admin.usage_summary()['unresolved_count'] == 0


def test_rate_card_requires_provider_official_pricing_domain_and_review_reference(tmp_path):
    ledger = ProviderSpendLedger(str(tmp_path / "provenance.sqlite3"))
    admin = ProviderSpendAdmin(ledger)
    base = dict(
        provider="openai",
        model="unit-test-model",
        version=1,
        input_micro_usd_per_million=1000000,
        cached_input_micro_usd_per_million=0,
        cache_write_micro_usd_per_million=2500000,
        cache_write_30m_micro_usd_per_million=1250000,
        cache_write_12h_micro_usd_per_million=2500000,
        output_micro_usd_per_million=1000000,
        pricing_source_url="https://openai.com/api/pricing/",
        pricing_review_reference="pricing-review-2026-001",
        pricing_reviewed_by="configured-owner",
        valid_from=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(days=1),
        created_by="configured-owner",
        now=NOW,
    )
    for url in (
        "http://openai.com/api/pricing/",
        "https://openai.com.evil.example/pricing",
        "https://evil.example/openai.com/pricing",
        "https://user:pass@openai.com/api/pricing/",
        "https://openai.com:8443/api/pricing/",
        "https://openai.com/api/pricing/?token=secret",
        "https://openai.com/api/pricing/#section",
    ):
        with pytest.raises(ValueError):
            admin.add_rate_card(**{**base, "pricing_source_url": url})

    with pytest.raises(ValueError, match="review_reference"):
        admin.add_rate_card(**{**base, "pricing_review_reference": "bad"})
    assert admin.usage_summary()["unresolved_count"] == 0


def test_rate_card_persists_source_and_authenticated_owner_review_metadata(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    cards = admin.list_rate_cards()
    assert len(cards) == 1
    assert cards[0]["pricing_source_url"] == "https://openai.com/api/pricing/"
    assert cards[0]["pricing_review_reference"] == "pricing-review-2026-001"
    assert cards[0]["pricing_reviewed_by"] == "configured-owner"
    assert cards[0]["pricing_reviewed_at"] == NOW.isoformat(timespec="microseconds")


def test_pre_send_cancel_releases_only_an_uninvoked_reservation(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor)
    assert executor.cancel_unsent(held, "data_sharing_not_authorized") is True
    assert executor.cancel_unsent(held, "data_sharing_not_authorized") is False
    saved = admin.get_reservation(held.reservation_id)
    assert saved["status"] == "released"
    assert saved["release_evidence_ref"] == "pre_send:data_sharing_not_authorized"
    assert admin.usage_summary()["outstanding_micro_usd"] == 0
    with pytest.raises(SpendReservationConflict):
        executor.cancel_unsent(held, "different_reason")


def test_pre_send_cancel_rejects_wrong_reservation_identity(tmp_path):
    from dataclasses import replace

    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor)
    forged = replace(held, task_id="task_other")
    with pytest.raises(SpendReservationConflict):
        executor.cancel_unsent(forged, "data_sharing_not_authorized")
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"


@pytest.mark.parametrize(
    ("provider", "pricing_url"),
    [
        ("deepseek", "https://api-docs.deepseek.com/quick_start/pricing/"),
        ("groq", "https://console.groq.com/docs/models"),
    ],
)
def test_configured_council_providers_accept_exact_reviewed_text_rate_cards(
    tmp_path, provider, pricing_url
):
    ledger, admin = setup_ledger(tmp_path)
    model = "openai/gpt-oss-20b" if provider == "groq" else f"{provider}-unit-test-model"
    cached_input_rate = 500000 if provider == "groq" else 100000
    off_peak_rates = (
        {
            "off_peak_input_micro_usd_per_million": 500000,
            "off_peak_cached_input_micro_usd_per_million": 50000,
            "off_peak_output_micro_usd_per_million": 1000000,
        }
        if provider == "deepseek"
        else {}
    )
    admin.add_rate_card(
        provider=provider,
        model=model,
        version=1,
        input_micro_usd_per_million=1000000,
        cached_input_micro_usd_per_million=cached_input_rate,
        cache_write_micro_usd_per_million=2500000,
        cache_write_30m_micro_usd_per_million=1250000,
        cache_write_12h_micro_usd_per_million=2500000,
        output_micro_usd_per_million=2000000,
        **off_peak_rates,
        pricing_source_url=pricing_url,
        pricing_review_reference=f"{provider}-pricing-review-001",
        pricing_reviewed_by="configured-owner",
        valid_from=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(days=7),
        created_by="configured-owner",
        now=NOW,
    )
    for period in ("daily", "monthly"):
        admin.set_limit(
            scope_type="provider",
            scope_key=provider,
            period=period,
            limit_micro_usd=10000000,
            configured_by="owner-control-plane",
            now=NOW,
        )
    model_limit(admin, provider, model)
    task_limit(admin, "task_alpha")
    reservation = ProviderSpendExecutor(ledger).reserve(
        provider, model, request(), "task_alpha", f"{provider}:review:research", now=NOW
    )
    assert reservation.provider == provider
    assert reservation.model == model


def test_spend_ledger_rejects_provider_not_routed_by_business_council(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    with pytest.raises(ValueError, match="supports only configured text-chat providers"):
        admin.add_rate_card(
            provider="anthropic",
            model="test-model",
            version=1,
            input_micro_usd_per_million=1000000,
            cached_input_micro_usd_per_million=100000,
            cache_write_micro_usd_per_million=2500000,
            cache_write_30m_micro_usd_per_million=1250000,
            cache_write_12h_micro_usd_per_million=2500000,
            output_micro_usd_per_million=2000000,
            pricing_source_url="https://claude.com/pricing",
            pricing_review_reference="anthropic-pricing-review-001",
            pricing_reviewed_by="configured-owner",
            valid_from=NOW - timedelta(minutes=1),
            expires_at=NOW + timedelta(days=7),
            created_by="configured-owner",
            now=NOW,
        )


def test_uuid_task_ids_are_supported_for_business_review_budget_scopes(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_id = "123e4567-e89b-12d3-a456-426614174000"
    task_limit(admin, task_id)
    reservation = ProviderSpendExecutor(ledger).reserve(
        "openai", "unit-test-model", request(), task_id, "uuid-review:research", now=NOW
    )
    assert reservation.task_id == task_id


def test_usage_receipt_survives_worker_restart_and_owner_reconciles_without_provider_replay(
    tmp_path, monkeypatch
):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="receipt-recovery:1")
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)

    def simulated_crash_after_receipt(reservation, usage):
        raise RuntimeError("simulated process termination before settlement")

    monkeypatch.setattr(ledger, "_settle_recorded_usage", simulated_crash_after_receipt)
    with pytest.raises(RuntimeError, match="simulated process termination"):
        ensure_dispatch_claim(ledger, held)
        executor.settle(held, usage)

    receipt = admin.get_usage_receipt(held.reservation_id)
    assert receipt is not None
    assert receipt["integrity_status"] == "valid"
    assert receipt["usage"] == {
        "input_tokens": 2,
        "output_tokens": 2,
        "total_tokens": 4,
        "cached_input_tokens": 0,
        "cache_write_input_tokens": 0,
        "cache_write_30m_tokens": None,
        "cache_write_12h_tokens": None,
        "reasoning_output_tokens": 0,
    }
    assert receipt["pricing_snapshot"]["rate_card_id"]
    assert len(receipt["receipt_sha256"]) == 64
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"
    assert admin.list_pending_usage_receipts()[0]["reservation_id"] == held.reservation_id
    assert admin.list_pending_usage_receipts()[0]["integrity_status"] == "valid"

    # A fresh ledger instance represents a restarted API/worker process.
    restarted_ledger = ProviderSpendLedger(ledger.database_path)
    restarted_admin = ProviderSpendAdmin(restarted_ledger)
    recovered = restarted_admin.reconcile_usage_receipt(
        held.reservation_id,
        reconciled_by="owner-recovery-test",
        reconciliation_reference="incident-recovery-2026-001",
    )

    assert recovered["status"] == "committed"
    assert recovered["actual_cost_micro_usd"] == 6
    assert restarted_admin.usage_summary()["unresolved_count"] == 0
    assert restarted_admin.list_pending_usage_receipts() == []
    assert (
        restarted_admin.get_usage_receipt(held.reservation_id)["receipt_sha256"]
        == receipt["receipt_sha256"]
    )


def test_usage_receipt_and_settlement_require_a_dispatch_claim(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="receipt-without-claim:1")
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)

    with pytest.raises(
        SpendReservationStateError, match="requires a committed provider dispatch claim"
    ):
        ledger._record_usage_receipt(held, usage, now=NOW)
    with pytest.raises(
        SpendReservationStateError, match="requires a committed provider dispatch claim"
    ):
        executor.settle(held, usage)

    assert admin.get_usage_receipt(held.reservation_id) is None
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"
    assert admin.get_reservation(held.reservation_id)["dispatch_claimed_at"] is None


def test_owner_reconciliation_rechecks_dispatch_claim_before_settlement(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="receipt-claim-recheck:1")
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    ensure_dispatch_claim(ledger, held)
    ledger._record_usage_receipt(held, usage, now=NOW)

    # Simulate damaged reservation state below the ordinary application boundary.
    # The receipt itself remains valid, but a settlement must not proceed without
    # the durable claim that authorizes the provider handoff.
    with ledger._connect() as connection:
        connection.execute(
            "UPDATE provider_spend_reservations SET dispatch_claimed_at=NULL "
            "WHERE reservation_id=?",
            (held.reservation_id,),
        )

    with pytest.raises(
        SpendReservationStateError, match="requires a committed provider dispatch claim"
    ):
        admin.reconcile_usage_receipt(
            held.reservation_id,
            reconciled_by="owner-recovery-test",
            reconciliation_reference="incident-dispatch-claim-missing-001",
        )

    assert admin.get_usage_receipt(held.reservation_id)["integrity_status"] == "valid"
    saved = admin.get_reservation(held.reservation_id)
    assert saved["status"] == "reserved"
    assert saved["dispatch_claimed_at"] is None
    assert admin.usage_summary()["unresolved_count"] == 1


def test_usage_receipt_is_idempotent_for_identical_usage_and_rejects_conflicts(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="receipt-idempotency:1")
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    ensure_dispatch_claim(ledger, held)

    assert ledger._record_usage_receipt(held, usage, now=NOW) is True
    assert ledger._record_usage_receipt(held, usage, now=NOW) is False
    changed_usage = TokenUsage(input_tokens=3, output_tokens=2, total_tokens=5)
    with pytest.raises(SpendReservationConflict, match="different usage receipt"):
        ensure_dispatch_claim(ledger, held)
        ledger._record_usage_receipt(held, changed_usage, now=NOW)

    saved = admin.get_usage_receipt(held.reservation_id)
    assert saved["usage"]["input_tokens"] == 2
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"


def test_usage_receipt_rejects_forged_reservation_identity(tmp_path):
    from dataclasses import replace

    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="receipt-identity:1")
    ensure_dispatch_claim(ledger, held)
    forged = replace(held, model="different-model")

    with pytest.raises(SpendReservationConflict, match="identity"):
        ledger._record_usage_receipt(
            forged,
            TokenUsage(input_tokens=1, output_tokens=1, total_tokens=2),
            now=NOW,
        )
    assert admin.get_usage_receipt(held.reservation_id) is None
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"


@pytest.mark.parametrize(
    "column",
    [
        "pricing_input_micro_usd_per_million",
        "reserved_cost_micro_usd",
        "input_token_ceiling",
        "output_token_ceiling",
    ],
)
def test_usage_receipt_reconciliation_rejects_settlement_snapshot_tampering(
    tmp_path, column
):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key=f"receipt-snapshot:{column}")
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    ensure_dispatch_claim(ledger, held)
    ledger._record_usage_receipt(held, usage, now=NOW)

    with ledger._connect() as connection:
        connection.execute(
            f"UPDATE provider_spend_reservations SET {column}={column}+1 "
            "WHERE reservation_id=?",
            (held.reservation_id,),
        )

    with pytest.raises(SpendReservationConflict, match="integrity"):
        admin.reconcile_usage_receipt(
            held.reservation_id,
            reconciled_by="owner-recovery-test",
            reconciliation_reference="incident-snapshot-tamper-2026-001",
        )
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"
    assert admin.usage_summary()["unresolved_count"] == 1


@pytest.mark.parametrize(
    ("column", "replacement"),
    [
        ("task_id", "'task_changed'"),
        ("project_id", "'project_changed'"),
        ("period_day", "'2099-01-01'"),
        ("period_month", "'2099-01'"),
    ],
)
def test_usage_receipt_reconciliation_rejects_budget_attribution_tampering(
    tmp_path, column, replacement
):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key=f"receipt-budget:{column}")
    ensure_dispatch_claim(ledger, held)
    ledger._record_usage_receipt(
        held,
        TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4),
        now=NOW,
    )

    with ledger._connect() as connection:
        connection.execute(
            f"UPDATE provider_spend_reservations SET {column}={replacement} "
            "WHERE reservation_id=?",
            (held.reservation_id,),
        )

    with pytest.raises(SpendReservationConflict, match="integrity"):
        admin.reconcile_usage_receipt(
            held.reservation_id,
            reconciled_by="owner-recovery-test",
            reconciliation_reference="incident-budget-attribution-2026-001",
        )
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"


def test_reservation_with_durable_usage_receipt_cannot_be_released_or_cancelled(
    tmp_path
):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="receipt-not-releasable:1")
    ensure_dispatch_claim(ledger, held)
    ledger._record_usage_receipt(
        held,
        TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4),
        now=NOW,
    )

    with pytest.raises(SpendReservationStateError, match="must be reconciled"):
        admin.release_unresolved(
            held.reservation_id,
            released_by="owner",
            evidence_ref="provider-case-2026-001",
        )
    with pytest.raises(SpendReservationStateError, match="cannot be cancelled"):
        executor.cancel_unsent(held, "pre_send_reconciliation_attempt")

    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"
    assert admin.get_usage_receipt(held.reservation_id) is not None
    assert admin.usage_summary()["outstanding_micro_usd"] == held.max_cost_micro_usd


def test_owner_reconciliation_returns_committed_overage_instead_of_false_failure(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="receipt-overage:1")
    usage = TokenUsage(input_tokens=10000, output_tokens=1, total_tokens=10001)
    ensure_dispatch_claim(ledger, held)
    ledger._record_usage_receipt(held, usage, now=NOW)

    recovered = admin.reconcile_usage_receipt(
        held.reservation_id,
        reconciled_by="owner-recovery-test",
        reconciliation_reference="incident-overage-2026-001",
    )

    assert recovered["status"] == "overage"
    assert recovered["actual_cost_micro_usd"] > held.max_cost_micro_usd
    assert admin.usage_summary()["unresolved_count"] == 0
    assert admin.usage_summary()["overage_micro_usd"] == recovered["actual_cost_micro_usd"]


def test_owner_receipt_inspection_reports_malformed_json_without_exposing_payload(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="receipt-inspection-invalid:1")
    ensure_dispatch_claim(ledger, held)
    ledger._record_usage_receipt(
        held,
        TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4),
        now=NOW,
    )

    # Simulate damage below the normal SQL-trigger boundary. The production API must
    # report the integrity failure safely rather than throwing while decoding the row.
    with ledger._connect() as connection:
        connection.execute("DROP TRIGGER provider_spend_usage_receipts_no_update")
        connection.execute(
            "UPDATE provider_spend_usage_receipts SET usage_json=? WHERE reservation_id=?",
            ("not-json-secret-payload", held.reservation_id),
        )

    inspected = admin.get_usage_receipt(held.reservation_id)
    assert inspected["integrity_status"] == "invalid"
    assert inspected["integrity_error"] == "malformed_usage_json"
    assert inspected["usage"] is None
    assert inspected["pricing_snapshot"] is None
    assert "not-json-secret-payload" not in repr(inspected)

    pending = admin.list_pending_usage_receipts()
    assert pending[0]["reservation_id"] == held.reservation_id
    assert pending[0]["integrity_status"] == "invalid"
    assert pending[0]["integrity_error"] == "malformed_usage_json"
    assert pending[0]["usage"] is None
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"

    with pytest.raises(SpendReservationConflict, match="integrity validation"):
        admin.reconcile_usage_receipt(
            held.reservation_id,
            reconciled_by="owner-recovery-test",
            reconciliation_reference="incident-invalid-receipt-2026-001",
        )
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"


def test_usage_receipt_rows_cannot_be_updated_or_deleted_directly(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="receipt-immutable:1")
    ensure_dispatch_claim(ledger, held)
    ledger._record_usage_receipt(
        held,
        TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4),
        now=NOW,
    )
    before = admin.get_usage_receipt(held.reservation_id)

    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        with ledger._connect() as connection:
            connection.execute(
                "UPDATE provider_spend_usage_receipts "
                "SET model='changed-model' WHERE reservation_id=?",
                (held.reservation_id,),
            )
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        with ledger._connect() as connection:
            connection.execute(
                "DELETE FROM provider_spend_usage_receipts WHERE reservation_id=?",
                (held.reservation_id,),
            )

    after = admin.get_usage_receipt(held.reservation_id)
    assert after == before
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"


def test_provider_spend_audit_events_cannot_be_updated_or_deleted(tmp_path):
    ledger, _admin = setup_ledger(tmp_path)
    with ledger._connect() as connection:
        before = connection.execute(
            "SELECT event_id, event_type, actor, details_json, created_at "
            "FROM provider_spend_events ORDER BY event_id LIMIT 1"
        ).fetchone()
    assert before is not None

    with pytest.raises(sqlite3.IntegrityError, match="audit events are immutable"):
        with ledger._connect() as connection:
            connection.execute(
                "UPDATE provider_spend_events SET details_json='{}' WHERE event_id=?",
                (before["event_id"],),
            )
    with pytest.raises(sqlite3.IntegrityError, match="audit events are immutable"):
        with ledger._connect() as connection:
            connection.execute(
                "DELETE FROM provider_spend_events WHERE event_id=?",
                (before["event_id"],),
            )

    with ledger._connect() as connection:
        after = connection.execute(
            "SELECT event_id, event_type, actor, details_json, created_at "
            "FROM provider_spend_events WHERE event_id=?",
            (before["event_id"],),
        ).fetchone()
    assert dict(after) == dict(before)


def test_usage_receipt_reconciliation_fails_closed_when_receipt_is_absent(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="receipt-missing:1")

    with pytest.raises(SpendReservationStateError, match="No durable usage receipt"):
        admin.reconcile_usage_receipt(
            held.reservation_id,
            reconciled_by="owner-recovery-test",
            reconciliation_reference="incident-missing-receipt-2026-001",
        )
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"
    assert admin.usage_summary()["outstanding_micro_usd"] == held.max_cost_micro_usd


def test_reconciliation_is_idempotent_after_settlement_commit_acknowledgement_loss(
    tmp_path, monkeypatch
):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="receipt-ack-loss:1")
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    commit = ledger._settle_recorded_usage

    def commit_then_lose_ack(reservation, usage, **kwargs):
        commit(reservation, usage, **kwargs)
        raise RuntimeError("simulated lost settlement acknowledgement")

    monkeypatch.setattr(ledger, "_settle_recorded_usage", commit_then_lose_ack)
    with pytest.raises(RuntimeError, match="lost settlement acknowledgement"):
        ensure_dispatch_claim(ledger, held)
        executor.settle(held, usage)

    monkeypatch.setattr(ledger, "_settle_recorded_usage", commit)
    recovered = admin.reconcile_usage_receipt(
        held.reservation_id,
        reconciled_by="owner-recovery-test",
        reconciliation_reference="incident-ack-loss-2026-001",
    )
    assert recovered["status"] == "committed"
    assert recovered["actual_cost_micro_usd"] == 6
    with ledger._connect() as connection:
        settled_events = connection.execute(
            "SELECT COUNT(*) FROM provider_spend_events "
            "WHERE reservation_id=? AND event_type='reservation_settled'",
            (held.reservation_id,),
        ).fetchone()[0]
    assert settled_events == 1


def test_settled_review_can_reserve_its_next_distinct_role_call(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="committed-task:research")
    ensure_dispatch_claim(ledger, held)
    executor.settle(
        held,
        TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4),
    )

    next_role = reserve(executor, key="committed-task:strategy")
    assert next_role.task_id == held.task_id
    assert next_role.idempotency_key != held.idempotency_key
    assert admin.usage_summary()["committed_micro_usd"] == 6
    assert admin.usage_summary()["unresolved_count"] == 1


def test_confirmed_pre_send_cancel_allows_a_new_task_attempt_with_new_key(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    first = reserve(executor, key="pre-send:1")
    assert executor.cancel_unsent(first, "data_sharing_not_authorized") is True
    second = reserve(executor, key="pre-send:2")
    assert second.idempotency_key == "pre-send:2"
    assert admin.usage_summary()["unresolved_count"] == 1


def test_aggregate_cache_write_usage_uses_generic_write_rate_when_ttl_breakdown_absent(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, req=request("system", "fallback-cache-write", 128))
    usage = TokenUsage(
        input_tokens=10,
        output_tokens=20,
        total_tokens=30,
        cached_input_tokens=2,
        cache_write_input_tokens=3,
    )
    ensure_dispatch_claim(ledger, held)
    executor.settle(held, usage)
    saved = admin.get_reservation(held.reservation_id)
    assert saved["actual_cost_micro_usd"] == 53
    assert saved["usage"]["cache_write_30m_tokens"] is None
    assert saved["usage"]["cache_write_12h_tokens"] is None


def test_generic_cache_write_usage_is_charged_at_the_generic_write_rate(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor)
    usage = TokenUsage(
        input_tokens=10,
        output_tokens=20,
        total_tokens=30,
        cached_input_tokens=5,
        cache_write_input_tokens=2,
    )
    ensure_dispatch_claim(ledger, held)
    executor.settle(held, usage)
    saved = admin.get_reservation(held.reservation_id)
    # 3 standard + 5 cached + 2 generic-write + 20 output tokens.
    # Generic cache writes use the conservative 2.5x fallback rate.
    assert saved["actual_cost_micro_usd"] == 49
    assert saved["usage"]["cache_write_30m_tokens"] is None
    assert saved["usage"]["cache_write_12h_tokens"] is None


def test_cache_write_ttl_breakdown_must_match_total_write_tokens():
    with pytest.raises(ValueError, match="must sum"):
        TokenUsage(
            input_tokens=10,
            output_tokens=1,
            total_tokens=11,
            cache_write_input_tokens=5,
            cache_write_30m_tokens=2,
            cache_write_12h_tokens=2,
        )


def test_reservation_uses_highest_cache_write_rate_for_every_input_token(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), req=request("short", "payload", 128))
    prompt_bytes = len("short".encode()) + len("payload".encode())
    input_ceiling = prompt_bytes + 256
    expected = (input_ceiling * 2500000 + 128 * 2000000 + 999999) // 1000000
    assert held.max_cost_micro_usd == expected


def test_cache_write_schema_migration_preserves_receipts_and_rebuilds_foreign_keys(tmp_path):
    """A cache-write table rebuild must not orphan durable receipts from reservations."""
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="receipt-schema-migration:1")
    assert executor.mark_dispatched(held, now=NOW) is True
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    ensure_dispatch_claim(ledger, held)
    ledger._record_usage_receipt(held, usage, now=NOW)
    evidence_before = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_usage_export",
        disposition="usage_confirmed",
        evidence_reference="provider-export-migration-001",
        provider_request_id="chatcmpl-migration-001",
        usage=usage,
        checked_at=NOW,
        recorded_by="migration-owner",
        now=NOW,
    )
    receipt_before = admin.get_usage_receipt(held.reservation_id)
    reservation_before = admin.get_reservation(held.reservation_id)

    # Recreate the legacy CHECK expression without rebuilding table data. This models
    # a database from the older positive-only cache-write schema while retaining a real
    # usage receipt, immutable triggers, indexes, and non-empty reservation snapshots.
    legacy_constraints = (
        "cache_write_micro_usd_per_million",
        "cache_write_30m_micro_usd_per_million",
        "cache_write_12h_micro_usd_per_million",
    )
    with sqlite3.connect(ledger.database_path) as connection:
        schema_row = connection.execute(
            "SELECT sql FROM sqlite_master "
            "WHERE type='table' AND name='provider_rate_cards'"
        ).fetchone()
        legacy_sql = schema_row[0]
        for column in legacy_constraints:
            current_check = f"CHECK({column} >= 0)"
            legacy_check = f"CHECK({column} > 0)"
            assert current_check in legacy_sql
            legacy_sql = legacy_sql.replace(current_check, legacy_check)
        schema_version = connection.execute("PRAGMA schema_version").fetchone()[0]
        connection.execute("PRAGMA writable_schema=ON")
        connection.execute(
            "UPDATE sqlite_master SET sql=? WHERE type='table' AND name='provider_rate_cards'",
            (legacy_sql,),
        )
        connection.execute(f"PRAGMA schema_version={schema_version + 1}")

    restarted = ProviderSpendLedger(ledger.database_path)
    restarted_admin = ProviderSpendAdmin(restarted)

    receipt_after = restarted_admin.get_usage_receipt(held.reservation_id)
    reservation_after = restarted_admin.get_reservation(held.reservation_id)
    assert receipt_after == receipt_before
    evidence_after = restarted_admin.list_provider_usage_evidence(held.reservation_id)
    assert len(evidence_after) == 1
    assert evidence_after[0] == evidence_before
    assert evidence_after[0]["integrity_status"] == "valid"
    assert reservation_after["rate_card_id"] == reservation_before["rate_card_id"]
    assert reservation_after["pricing_input_micro_usd_per_million"] == (
        reservation_before["pricing_input_micro_usd_per_million"]
    )
    assert reservation_after["pricing_cached_input_micro_usd_per_million"] == (
        reservation_before["pricing_cached_input_micro_usd_per_million"]
    )
    assert reservation_after["dispatch_claimed_at"] == (
        reservation_before["dispatch_claimed_at"]
    )
    assert restarted_admin.list_pending_usage_receipts()[0]["integrity_status"] == "valid"

    with restarted._connect() as connection:
        foreign_keys = connection.execute(
            "PRAGMA foreign_key_list(provider_spend_usage_receipts)"
        ).fetchall()
        evidence_foreign_keys = connection.execute(
            "PRAGMA foreign_key_list(provider_spend_external_evidence)"
        ).fetchall()
        assert len(foreign_keys) == 1
        assert foreign_keys[0]["table"] == "provider_spend_reservations"
        assert len(evidence_foreign_keys) == 1
        assert evidence_foreign_keys[0]["table"] == "provider_spend_reservations"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        receipt_triggers = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger'"
            ).fetchall()
        }
        assert "provider_spend_usage_receipts_no_update" in receipt_triggers
        assert "provider_spend_usage_receipts_no_delete" in receipt_triggers
        assert "provider_spend_external_evidence_no_update" in receipt_triggers
        assert "provider_spend_external_evidence_no_delete" in receipt_triggers
        assert "provider_rate_cards_immutable" in receipt_triggers
        assert "provider_rate_cards_no_delete" in receipt_triggers

    recovered = restarted_admin.reconcile_usage_receipt(
        held.reservation_id,
        reconciled_by="migration-recovery-test",
        reconciliation_reference="receipt-migration-preserved-001",
    )
    assert recovered["status"] == "committed"
    assert recovered["actual_cost_micro_usd"] == 6
    assert restarted_admin.usage_summary()["unresolved_count"] == 0


def test_legacy_rate_card_schema_upgrade_rolls_back_all_changes_when_audit_write_fails(
    tmp_path, monkeypatch
):
    database_path = tmp_path / "atomic-legacy-upgrade.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE provider_rate_cards (
                rate_card_id TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                version INTEGER NOT NULL,
                input_micro_usd_per_million INTEGER NOT NULL,
                cached_input_micro_usd_per_million INTEGER NOT NULL,
                output_micro_usd_per_million INTEGER NOT NULL,
                currency TEXT NOT NULL,
                valid_from TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                revoked_at TEXT,
                UNIQUE(provider, model, version)
            );
            INSERT INTO provider_rate_cards VALUES (
                'legacy-atomic-card-001', 'openai', 'legacy-model', 1,
                1000000, 100000, 2000000, 'USD',
                '2026-11-28T00:00:00+00:00',
                '2026-12-28T00:00:00+00:00',
                'legacy-owner', '2026-11-28T00:00:00+00:00', NULL
            );
            CREATE TABLE provider_spend_reservations (
                reservation_id TEXT PRIMARY KEY,
                idempotency_key TEXT NOT NULL UNIQUE,
                task_id TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                rate_card_id TEXT NOT NULL REFERENCES provider_rate_cards(rate_card_id),
                input_token_ceiling INTEGER NOT NULL,
                output_token_ceiling INTEGER NOT NULL,
                reserved_cost_micro_usd INTEGER NOT NULL,
                actual_cost_micro_usd INTEGER,
                status TEXT NOT NULL,
                usage_json TEXT,
                reserved_at TEXT NOT NULL,
                period_day TEXT NOT NULL,
                period_month TEXT NOT NULL,
                settled_at TEXT,
                released_at TEXT,
                release_evidence_ref TEXT
            );
            """
        )

    original_event = ProviderSpendLedger._event

    def fail_audit_append(*_args, **_kwargs):
        raise RuntimeError("simulated audit append failure")

    # Fail after the ALTER TABLE statements and rate-card revocation have been
    # attempted, but before the schema migration can commit.
    with monkeypatch.context() as patch:
        patch.setattr(
            ProviderSpendLedger,
            "_event",
            staticmethod(fail_audit_append),
        )
        with pytest.raises(RuntimeError, match="simulated audit append failure"):
            ProviderSpendLedger(str(database_path))

    # The DDL, revocation and event append are one transaction: all roll back.
    with sqlite3.connect(database_path) as connection:
        rate_columns = {
            row[1] for row in connection.execute(
                "PRAGMA table_info(provider_rate_cards)"
            )
        }
        reservation_columns = {
            row[1] for row in connection.execute(
                "PRAGMA table_info(provider_spend_reservations)"
            )
        }
        card = connection.execute(
            "SELECT revoked_at FROM provider_rate_cards "
            "WHERE rate_card_id='legacy-atomic-card-001'"
        ).fetchone()
        assert "cache_write_30m_micro_usd_per_million" not in rate_columns
        assert "pricing_source_url" not in rate_columns
        assert "project_id" not in reservation_columns
        assert card[0] is None
        assert connection.execute(
            "SELECT COUNT(*) FROM provider_spend_events"
        ).fetchone()[0] == 0

    # A later startup can safely retry because it still sees the old schema.
    assert ProviderSpendLedger._event is original_event
    _ledger = ProviderSpendLedger(str(database_path))
    with sqlite3.connect(database_path) as connection:
        rate_columns = {
            row[1] for row in connection.execute(
                "PRAGMA table_info(provider_rate_cards)"
            )
        }
        reservation_columns = {
            row[1] for row in connection.execute(
                "PRAGMA table_info(provider_spend_reservations)"
            )
        }
        card = connection.execute(
            "SELECT revoked_at FROM provider_rate_cards "
            "WHERE rate_card_id='legacy-atomic-card-001'"
        ).fetchone()
        assert "cache_write_30m_micro_usd_per_million" in rate_columns
        assert "pricing_source_url" in rate_columns
        assert "project_id" in reservation_columns
        assert card[0] is not None
        event = connection.execute(
            "SELECT event_type, details_json FROM provider_spend_events"
        ).fetchone()
        assert event[0] == "rate_card_revoked_schema_upgrade"
        assert "legacy-atomic-card-001" in event[1]


def test_legacy_unresolved_reservation_is_claimed_conservatively_on_schema_upgrade(
    tmp_path,
):
    database_path = tmp_path / "legacy-dispatch-state.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE provider_rate_cards (
                rate_card_id TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                version INTEGER NOT NULL,
                input_micro_usd_per_million INTEGER NOT NULL,
                cached_input_micro_usd_per_million INTEGER NOT NULL,
                output_micro_usd_per_million INTEGER NOT NULL,
                currency TEXT NOT NULL,
                valid_from TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                revoked_at TEXT,
                UNIQUE(provider, model, version)
            );
            INSERT INTO provider_rate_cards VALUES (
                'legacy-dispatch-card-001', 'openai', 'legacy-model', 1,
                1000000, 100000, 2000000, 'USD',
                '2026-11-28T00:00:00+00:00',
                '2026-12-28T00:00:00+00:00',
                'legacy-owner', '2026-11-28T00:00:00+00:00', NULL
            );
            CREATE TABLE provider_spend_reservations (
                reservation_id TEXT PRIMARY KEY,
                idempotency_key TEXT NOT NULL UNIQUE,
                task_id TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                rate_card_id TEXT NOT NULL REFERENCES provider_rate_cards(rate_card_id),
                input_token_ceiling INTEGER NOT NULL,
                output_token_ceiling INTEGER NOT NULL,
                reserved_cost_micro_usd INTEGER NOT NULL,
                actual_cost_micro_usd INTEGER,
                status TEXT NOT NULL,
                usage_json TEXT,
                reserved_at TEXT NOT NULL,
                period_day TEXT NOT NULL,
                period_month TEXT NOT NULL,
                settled_at TEXT,
                released_at TEXT,
                release_evidence_ref TEXT
            );
            INSERT INTO provider_spend_reservations(
                reservation_id, idempotency_key, task_id, provider, model, rate_card_id,
                input_token_ceiling, output_token_ceiling, reserved_cost_micro_usd,
                status, reserved_at, period_day, period_month
            ) VALUES (
                'legacy-dispatch-reservation-001', 'legacy-dispatch:1', 'task_alpha',
                'openai', 'legacy-model', 'legacy-dispatch-card-001',
                100, 100, 1000, 'reserved',
                '2026-11-29T00:30:00+00:00', '2026-11-29', '2026-11'
            );
            """
        )

    ledger = ProviderSpendLedger(str(database_path))
    admin = ProviderSpendAdmin(ledger)
    saved = admin.get_reservation("legacy-dispatch-reservation-001")
    assert saved["dispatch_claimed_at"] == "2026-11-29T00:30:00+00:00"
    with ledger._connect() as connection:
        event = connection.execute(
            "SELECT event_type, details_json FROM provider_spend_events "
            "WHERE reservation_id='legacy-dispatch-reservation-001' "
            "AND event_type='reservation_dispatch_claim_backfilled'"
        ).fetchone()
    assert event is not None
    assert "legacy_dispatch_state_unknown" in event["details_json"]

    # Insert a new pending reservation after the migration. A later ordinary
    # restart must not classify it as legacy merely because its claim is still NULL.
    with ledger._connect() as connection:
        connection.execute(
            """
            INSERT INTO provider_spend_reservations(
                reservation_id, idempotency_key, task_id, provider, model, rate_card_id,
                input_token_ceiling, output_token_ceiling, reserved_cost_micro_usd,
                status, reserved_at, period_day, period_month
            ) VALUES (
                'new-pending-reservation-001', 'new-pending:1', 'task_alpha',
                'openai', 'legacy-model', 'legacy-dispatch-card-001',
                100, 100, 1000, 'reserved',
                '2026-11-29T01:00:00+00:00', '2026-11-29', '2026-11'
            )
            """
        )

    restarted = ProviderSpendLedger(str(database_path))
    restarted_admin = ProviderSpendAdmin(restarted)
    assert restarted_admin.get_reservation(
        "legacy-dispatch-reservation-001"
    )["dispatch_claimed_at"] == "2026-11-29T00:30:00+00:00"
    assert restarted_admin.get_reservation(
        "new-pending-reservation-001"
    )["dispatch_claimed_at"] is None


def test_legacy_rate_cards_are_migrated_and_revoked_until_owner_rereview(tmp_path):
    database_path = tmp_path / "legacy-provider-spend.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE provider_rate_cards (
                rate_card_id TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                version INTEGER NOT NULL,
                input_micro_usd_per_million INTEGER NOT NULL,
                cached_input_micro_usd_per_million INTEGER NOT NULL,
                output_micro_usd_per_million INTEGER NOT NULL,
                currency TEXT NOT NULL,
                valid_from TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                revoked_at TEXT,
                UNIQUE(provider, model, version)
            );
            INSERT INTO provider_rate_cards VALUES (
                'legacy-card-001',
                'openai',
                'old-model',
                1,
                1000000,
                100000,
                2000000,
                'USD',
                '2026-11-28T00:00:00+00:00',
                '2026-12-28T00:00:00+00:00',
                'legacy-owner',
                '2026-11-28T00:00:00+00:00',
                NULL
            );
            """
        )

    ledger = ProviderSpendLedger(str(database_path))
    admin = ProviderSpendAdmin(ledger)
    cards = admin.list_rate_cards()
    assert len(cards) == 1
    migrated = cards[0]
    assert migrated["pricing_source_url"] == ""
    assert migrated["pricing_review_reference"] == ""
    assert migrated["cache_write_micro_usd_per_million"] == 1
    assert migrated["cache_write_30m_micro_usd_per_million"] == 1
    assert migrated["cache_write_12h_micro_usd_per_million"] == 1
    assert migrated["revoked_at"] is not None

    with ledger._connect() as connection:
        event = connection.execute(
            "SELECT event_type, details_json FROM provider_spend_events ORDER BY event_id DESC LIMIT 1"
        ).fetchone()
    assert event["event_type"] == "rate_card_revoked_schema_upgrade"
    assert "cache_write_ttl_pricing_schema_changed" in event["details_json"]


def test_generic_cache_write_rate_cannot_be_lower_than_ttl_specific_rates(tmp_path):
    ledger = ProviderSpendLedger(str(tmp_path / "generic-underpriced.sqlite3"))
    admin = ProviderSpendAdmin(ledger)
    with pytest.raises(ValueError, match="Generic cache-write rate"):
        admin.add_rate_card(
            provider="openai",
            model="unit-test-model",
            version=1,
            input_micro_usd_per_million=1000000,
            cached_input_micro_usd_per_million=100000,
            cache_write_micro_usd_per_million=1000000,
            cache_write_30m_micro_usd_per_million=1250000,
            cache_write_12h_micro_usd_per_million=2500000,
            output_micro_usd_per_million=2000000,
            pricing_source_url="https://openai.com/api/pricing/",
            pricing_review_reference="pricing-review-2026-001",
            pricing_reviewed_by="configured-owner",
            valid_from=NOW - timedelta(minutes=1),
            expires_at=NOW + timedelta(days=7),
            created_by="configured-owner",
            now=NOW,
        )


def test_legacy_rate_cards_are_revoked_when_cache_write_ttl_schema_is_added(tmp_path):
    import sqlite3

    database_path = tmp_path / "legacy-provider-spend.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE provider_rate_cards (
                rate_card_id TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                version INTEGER NOT NULL,
                input_micro_usd_per_million INTEGER NOT NULL,
                cached_input_micro_usd_per_million INTEGER NOT NULL,
                output_micro_usd_per_million INTEGER NOT NULL,
                pricing_source_url TEXT NOT NULL,
                pricing_review_reference TEXT NOT NULL,
                pricing_reviewed_by TEXT NOT NULL,
                pricing_reviewed_at TEXT NOT NULL,
                currency TEXT NOT NULL,
                valid_from TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                revoked_at TEXT
            )
            """
        )
        connection.execute(
            """
            INSERT INTO provider_rate_cards VALUES(
                'legacy-card-001', 'openai', 'unit-test-model', 1,
                1000000, 100000, 2000000,
                'https://openai.com/api/pricing/',
                'legacy-review-001', 'configured-owner', '2026-11-29T00:00:00+00:00',
                'USD', '2026-11-28T00:00:00+00:00',
                '2026-12-01T00:00:00+00:00',
                'configured-owner', '2026-11-28T00:00:00+00:00', NULL
            )
            """
        )

    ledger = ProviderSpendLedger(str(database_path))
    admin = ProviderSpendAdmin(ledger)
    cards = admin.list_rate_cards()
    assert len(cards) == 1
    assert cards[0]["rate_card_id"] == "legacy-card-001"
    assert cards[0]["revoked_at"] is not None
    assert cards[0]["cache_write_30m_micro_usd_per_million"] == 1
    assert cards[0]["cache_write_12h_micro_usd_per_million"] == 1

    with ledger._connect() as connection:
        event = connection.execute(
            """
            SELECT event_type, details_json
            FROM provider_spend_events
            WHERE event_type='rate_card_revoked_schema_upgrade'
            """
        ).fetchone()
    assert event is not None
    assert "legacy-card-001" in event["details_json"]



@pytest.mark.parametrize(
    ("provider", "pricing_url"),
    [
        ("deepseek", "https://api-docs.deepseek.com/quick_start/pricing/"),
        ("groq", "https://groq.com/pricing/"),
    ],
)
def test_provider_without_cache_write_dimension_can_use_zero_write_rates(
    tmp_path, provider, pricing_url
):
    ledger = ProviderSpendLedger(str(tmp_path / f"{provider}-zero-write.sqlite3"))
    admin = ProviderSpendAdmin(ledger)
    model = f"{provider}-model"
    cached_input_rate = 500000 if provider == "deepseek" else 1000000
    admin.add_rate_card(
        provider=provider,
        model=model,
        version=1,
        input_micro_usd_per_million=1000000,
        cached_input_micro_usd_per_million=cached_input_rate,
        cache_write_micro_usd_per_million=0,
        cache_write_30m_micro_usd_per_million=0,
        cache_write_12h_micro_usd_per_million=0,
        output_micro_usd_per_million=2000000,
        pricing_source_url=pricing_url,
        pricing_review_reference=f"{provider}-zero-write-review-001",
        pricing_reviewed_by="configured-owner",
        valid_from=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(days=7),
        created_by="owner-control-plane",
        **(
            {
                "off_peak_input_micro_usd_per_million": 500000,
                "off_peak_cached_input_micro_usd_per_million": 250000,
                "off_peak_output_micro_usd_per_million": 1000000,
            }
            if provider == "deepseek"
            else {}
        ),
        now=NOW,
    )
    for period, limit in (("per_call", 1000000), ("daily", 10000000), ("monthly", 100000000)):
        admin.set_limit(
            scope_type="global", scope_key="global", period=period,
            limit_micro_usd=limit, configured_by="owner-control-plane", now=NOW,
        )
    for period in ("daily", "monthly"):
        admin.set_limit(
            scope_type="provider", scope_key=provider, period=period,
            limit_micro_usd=10000000, configured_by="owner-control-plane", now=NOW,
        )
    model_limit(admin, provider, f"{provider}-model")
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    reservation = executor.reserve(
        provider, model, request(), "task_alpha",
        f"{provider}:zero-write", now=NOW,
    )
    if provider == "deepseek":
        assert executor.mark_dispatched(reservation, now=NOW) is True
    assert reservation.provider == provider


def test_positive_cache_write_usage_without_approved_price_fails_closed(tmp_path):
    ledger = ProviderSpendLedger(str(tmp_path / "missing-write-price.sqlite3"))
    admin = ProviderSpendAdmin(ledger)
    admin.add_rate_card(
        provider="deepseek",
        model="deepseek-model",
        version=1,
        input_micro_usd_per_million=1000000,
        cached_input_micro_usd_per_million=500000,
        cache_write_micro_usd_per_million=0,
        cache_write_30m_micro_usd_per_million=0,
        cache_write_12h_micro_usd_per_million=0,
        output_micro_usd_per_million=2000000,
        pricing_source_url="https://api-docs.deepseek.com/quick_start/pricing/",
        pricing_review_reference="deepseek-zero-write-review-001",
        pricing_reviewed_by="configured-owner",
        valid_from=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(days=7),
        created_by="owner-control-plane",
        off_peak_input_micro_usd_per_million=500000,
        off_peak_cached_input_micro_usd_per_million=250000,
        off_peak_output_micro_usd_per_million=1000000,
        now=NOW,
    )
    for period, limit in (("per_call", 1000000), ("daily", 10000000), ("monthly", 100000000)):
        admin.set_limit(
            scope_type="global", scope_key="global", period=period,
            limit_micro_usd=limit, configured_by="owner-control-plane", now=NOW,
        )
    for period in ("daily", "monthly"):
        admin.set_limit(
            scope_type="provider", scope_key="deepseek", period=period,
            limit_micro_usd=10000000, configured_by="owner-control-plane", now=NOW,
        )
    model_limit(admin, "deepseek", "deepseek-model")
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    reservation = executor.reserve(
        "deepseek", "deepseek-model", request(), "task_alpha", "deepseek:write-mismatch", now=NOW
    )

    assert executor.mark_dispatched(reservation, now=NOW) is True
    with pytest.raises(RateCardUnavailable, match="generic cache-write usage count"):
        ensure_dispatch_claim(ledger, reservation)
        executor.settle(
            reservation,
            TokenUsage(
                input_tokens=10,
                output_tokens=10,
                total_tokens=20,
                cache_write_input_tokens=1,
            ),
        )

    assert admin.get_reservation(reservation.reservation_id)["status"] == "reserved"
    assert admin.usage_summary()["unresolved_count"] == 1


def test_old_positive_cache_write_schema_migrates_without_losing_rate_cards_or_reservations(
    tmp_path,
):
    path = tmp_path / "legacy-cache-write-schema.sqlite3"
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys=ON")
    connection.executescript(
        """
        CREATE TABLE provider_rate_cards (
            rate_card_id TEXT PRIMARY KEY,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            version INTEGER NOT NULL CHECK(version >= 1),
            input_micro_usd_per_million INTEGER NOT NULL CHECK(input_micro_usd_per_million > 0),
            cached_input_micro_usd_per_million INTEGER NOT NULL CHECK(cached_input_micro_usd_per_million >= 0),
            cache_write_micro_usd_per_million INTEGER NOT NULL CHECK(cache_write_micro_usd_per_million > 0),
            cache_write_30m_micro_usd_per_million INTEGER NOT NULL CHECK(cache_write_30m_micro_usd_per_million > 0),
            cache_write_12h_micro_usd_per_million INTEGER NOT NULL CHECK(cache_write_12h_micro_usd_per_million > 0),
            output_micro_usd_per_million INTEGER NOT NULL CHECK(output_micro_usd_per_million > 0),
            pricing_source_url TEXT NOT NULL DEFAULT '',
            pricing_review_reference TEXT NOT NULL DEFAULT '',
            pricing_reviewed_by TEXT NOT NULL DEFAULT '',
            pricing_reviewed_at TEXT NOT NULL DEFAULT '',
            currency TEXT NOT NULL CHECK(currency='USD'),
            valid_from TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            created_by TEXT NOT NULL,
            created_at TEXT NOT NULL,
            revoked_at TEXT,
            UNIQUE(provider,model,version),
            CHECK(cached_input_micro_usd_per_million <= input_micro_usd_per_million),
            CHECK(valid_from < expires_at)
        );
        CREATE TABLE provider_spend_reservations (
            reservation_id TEXT PRIMARY KEY,
            idempotency_key TEXT NOT NULL UNIQUE,
            task_id TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            rate_card_id TEXT NOT NULL REFERENCES provider_rate_cards(rate_card_id),
            input_token_ceiling INTEGER NOT NULL CHECK(input_token_ceiling > 0),
            output_token_ceiling INTEGER NOT NULL CHECK(output_token_ceiling > 0),
            reserved_cost_micro_usd INTEGER NOT NULL CHECK(reserved_cost_micro_usd > 0),
            actual_cost_micro_usd INTEGER CHECK(actual_cost_micro_usd IS NULL OR actual_cost_micro_usd >= 0),
            status TEXT NOT NULL CHECK(status IN ('reserved','committed','overage','released')),
            usage_json TEXT,
            reserved_at TEXT NOT NULL,
            period_day TEXT NOT NULL,
            period_month TEXT NOT NULL,
            settled_at TEXT,
            released_at TEXT,
            release_evidence_ref TEXT
        );
        INSERT INTO provider_rate_cards VALUES(
            'legacy-card','openai','legacy-model',1,1000000,100000,2500000,1250000,2500000,
            2000000,'https://openai.com/api/pricing/','legacy-review-0001',
            'legacy-owner','2026-11-29T01:00:00+00:00','USD',
            '2026-11-28T00:00:00+00:00','2026-12-01T00:00:00+00:00',
            'legacy-owner','2026-11-29T01:00:00+00:00',NULL
        );
        INSERT INTO provider_spend_reservations VALUES(
            'legacy-reservation','legacy-idempotency','task_alpha','openai','legacy-model',
            'legacy-card',100,50,100, NULL,'reserved',NULL,
            '2026-11-29T01:00:00+00:00','2026-11-29','2026-11',NULL,NULL,NULL
        );
        """
    )
    connection.commit()
    connection.close()

    migrated = ProviderSpendLedger(str(path))
    with migrated._connect() as connection:
        card = connection.execute(
            "SELECT * FROM provider_rate_cards WHERE rate_card_id='legacy-card'"
        ).fetchone()
        reservation = connection.execute(
            "SELECT * FROM provider_spend_reservations WHERE reservation_id='legacy-reservation'"
        ).fetchone()
        violations = connection.execute("PRAGMA foreign_key_check").fetchall()
        schema = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='provider_rate_cards'"
        ).fetchone()["sql"]

    assert card["model"] == "legacy-model"
    assert reservation["rate_card_id"] == "legacy-card"
    assert reservation["status"] == "reserved"
    assert reservation["pricing_period"] == "static"
    assert reservation["pricing_dispatched_at"] == reservation["reserved_at"]
    assert reservation["pricing_input_micro_usd_per_million"] == 1000000
    assert reservation["pricing_cached_input_micro_usd_per_million"] == 100000
    assert reservation["pricing_output_micro_usd_per_million"] == 2000000
    assert not violations
    assert "cache_write_micro_usd_per_million >= 0" in schema
    assert "cache_write_micro_usd_per_million > 0" not in schema


def setup_deepseek_pricing_ledger(tmp_path, model="deepseek-flash"):
    """Create a test-only DeepSeek rate card using the current official model rows."""
    prices = {
        "deepseek-flash": {
            "peak_input": 300000,
            "peak_cached": 6000,
            "peak_output": 1200000,
            "off_peak_input": 150000,
            "off_peak_cached": 3000,
            "off_peak_output": 600000,
        },
        "deepseek-v4-pro": {
            "peak_input": 1320000,
            "peak_cached": 44000,
            "peak_output": 3960000,
            "off_peak_input": 660000,
            "off_peak_cached": 22000,
            "off_peak_output": 1980000,
        },
    }
    rate = prices[model]
    ledger = ProviderSpendLedger(str(tmp_path / f"{model}-time-tier.sqlite3"))
    admin = ProviderSpendAdmin(ledger)
    admin.add_rate_card(
        provider="deepseek",
        model=model,
        version=1,
        input_micro_usd_per_million=rate["peak_input"],
        cached_input_micro_usd_per_million=rate["peak_cached"],
        cache_write_micro_usd_per_million=0,
        cache_write_30m_micro_usd_per_million=0,
        cache_write_12h_micro_usd_per_million=0,
        output_micro_usd_per_million=rate["peak_output"],
        off_peak_input_micro_usd_per_million=rate["off_peak_input"],
        off_peak_cached_input_micro_usd_per_million=rate["off_peak_cached"],
        off_peak_output_micro_usd_per_million=rate["off_peak_output"],
        pricing_source_url="https://api-docs.deepseek.com/quick_start/pricing/",
        pricing_review_reference="deepseek-official-pricing-2026-11-29",
        pricing_reviewed_by="configured-owner",
        valid_from=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(days=7),
        created_by="owner-control-plane",
        now=NOW,
    )
    for period, limit in (
        ("per_call", 1000000),
        ("daily", 10000000),
        ("monthly", 100000000),
    ):
        admin.set_limit(
            scope_type="global",
            scope_key="global",
            period=period,
            limit_micro_usd=limit,
            configured_by="owner-control-plane",
            now=NOW,
        )
    for period in ("daily", "monthly"):
        admin.set_limit(
            scope_type="provider",
            scope_key="deepseek",
            period=period,
            limit_micro_usd=10000000,
            configured_by="owner-control-plane",
            now=NOW,
        )
    model_limit(admin, "deepseek", model)
    task_limit(admin, "task_alpha")
    return ledger, admin, ProviderSpendExecutor(ledger), rate


@pytest.mark.parametrize(
    ("model", "expected_peak", "expected_off_peak"),
    [
        ("deepseek-flash", 37, 19),
        ("deepseek-v4-pro", 147, 74),
    ],
)
def test_deepseek_settlement_uses_model_specific_dispatch_tier(
    tmp_path, model, expected_peak, expected_off_peak
):
    ledger, admin, executor, _ = setup_deepseek_pricing_ledger(tmp_path, model)
    reservation = executor.reserve(
        "deepseek", model, request(), "task_alpha", f"{model}:dispatch", now=NOW
    )
    # NOW is Sunday, so dispatch is off-peak regardless of the UTC hour.
    assert executor.mark_dispatched(reservation, now=NOW) is True
    saved_before_settlement = admin.get_reservation(reservation.reservation_id)
    assert saved_before_settlement["pricing_period"] == "off_peak"
    assert saved_before_settlement["pricing_dispatched_at"] == NOW.isoformat(timespec="microseconds")
    assert saved_before_settlement["pricing_input_micro_usd_per_million"] == (
        150000 if model == "deepseek-flash" else 660000
    )
    assert executor.mark_dispatched(
        reservation, now=datetime(2026, 11, 30, 2, 0, tzinfo=timezone.utc)
    ) is False

    ensure_dispatch_claim(ledger, reservation)
    executor.settle(
        reservation,
        TokenUsage(
            input_tokens=100,
            output_tokens=10,
            total_tokens=110,
            cached_input_tokens=20,
        ),
    )
    saved = admin.get_reservation(reservation.reservation_id)
    assert saved["actual_cost_micro_usd"] == expected_off_peak
    assert saved["pricing_period"] == "off_peak"
    assert saved["status"] == "committed"
    receipt = admin.get_usage_receipt(reservation.reservation_id)
    assert receipt["pricing_snapshot"]["pricing_period"] == "off_peak"
    assert receipt["pricing_snapshot"]["pricing_dispatched_at"] == (
        NOW.isoformat(timespec="microseconds")
    )
    assert receipt["pricing_snapshot"]["pricing_input_micro_usd_per_million"] == (
        150000 if model == "deepseek-flash" else 660000
    )


@pytest.mark.parametrize(
    ("model", "expected_peak"),
    [
        ("deepseek-flash", 37),
        ("deepseek-v4-pro", 147),
    ],
)
def test_deepseek_peak_settlement_uses_model_specific_rates(
    tmp_path, model, expected_peak
):
    ledger, admin, executor, _ = setup_deepseek_pricing_ledger(tmp_path, model)
    peak_at = datetime(2026, 11, 30, 2, 0, tzinfo=timezone.utc)
    reservation = executor.reserve(
        "deepseek",
        model,
        request(),
        "task_alpha",
        f"{model}:peak-settlement",
        now=peak_at,
    )
    assert admin.get_reservation(reservation.reservation_id)["pricing_period"] == "pending"
    assert executor.mark_dispatched(reservation, now=peak_at) is True
    ensure_dispatch_claim(ledger, reservation)
    executor.settle(
        reservation,
        TokenUsage(
            input_tokens=100,
            output_tokens=10,
            total_tokens=110,
            cached_input_tokens=20,
        ),
    )
    saved = admin.get_reservation(reservation.reservation_id)
    assert saved["pricing_period"] == "peak"
    assert saved["actual_cost_micro_usd"] == expected_peak
    assert saved["status"] == "committed"


def test_deepseek_dispatch_time_crossing_into_peak_uses_peak_rates(tmp_path):
    ledger, admin, executor, _ = setup_deepseek_pricing_ledger(tmp_path)
    reserve_at = datetime(2026, 11, 30, 0, 59, tzinfo=timezone.utc)
    dispatch_at = datetime(2026, 11, 30, 1, 1, tzinfo=timezone.utc)
    reservation = executor.reserve(
        "deepseek",
        "deepseek-flash",
        request(),
        "task_alpha",
        "deepseek:cross-peak-boundary",
        now=reserve_at,
    )
    reserved_peak_hold = reservation.max_cost_micro_usd
    assert executor.mark_dispatched(reservation, now=dispatch_at) is True

    ensure_dispatch_claim(ledger, reservation)
    executor.settle(
        reservation,
        TokenUsage(
            input_tokens=100,
            output_tokens=10,
            total_tokens=110,
            cached_input_tokens=20,
        ),
    )
    saved = admin.get_reservation(reservation.reservation_id)
    assert saved["pricing_period"] == "peak"
    assert saved["pricing_dispatched_at"] == dispatch_at.isoformat(timespec="microseconds")
    assert saved["pricing_input_micro_usd_per_million"] == 300000
    assert saved["actual_cost_micro_usd"] == 37
    assert reserved_peak_hold >= saved["actual_cost_micro_usd"]


def test_deepseek_pricing_migration_preserves_pending_snapshot_on_second_start(tmp_path):
    ledger, admin, executor, _ = setup_deepseek_pricing_ledger(tmp_path)
    reservation = executor.reserve(
        "deepseek",
        "deepseek-flash",
        request(),
        "task_alpha",
        "deepseek:migration-pending",
        now=NOW,
    )
    before = admin.get_reservation(reservation.reservation_id)
    assert before["pricing_period"] == "pending"
    assert before["pricing_dispatched_at"] is None

    # A second API/worker process startup runs the additive migration again.
    restarted_ledger = ProviderSpendLedger(ledger.database_path)
    restarted_admin = ProviderSpendAdmin(restarted_ledger)
    after = restarted_admin.get_reservation(reservation.reservation_id)
    assert after["pricing_period"] == "pending"
    assert after["pricing_dispatched_at"] is None
    assert after["pricing_input_micro_usd_per_million"] == 300000
    assert after["pricing_cached_input_micro_usd_per_million"] == 6000
    assert after["pricing_output_micro_usd_per_million"] == 1200000


def test_revoked_deepseek_rate_card_cannot_dispatch_existing_reservation(tmp_path):
    _, admin, executor, _ = setup_deepseek_pricing_ledger(tmp_path)
    reservation = executor.reserve(
        "deepseek",
        "deepseek-flash",
        request(),
        "task_alpha",
        "deepseek:revoke-before-dispatch",
        now=NOW,
    )
    card = next(
        row for row in admin.list_rate_cards()
        if row["provider"] == "deepseek" and row["model"] == "deepseek-flash"
    )
    assert admin.revoke_rate_card(card["rate_card_id"], revoked_by="test-owner") is True

    with pytest.raises(RateCardUnavailable, match="revoked or outside"):
        executor.mark_dispatched(reservation, now=NOW)
    saved = admin.get_reservation(reservation.reservation_id)
    assert saved["status"] == "reserved"
    assert saved["pricing_dispatched_at"] is None
    assert saved["dispatch_claimed_at"] is None


def test_expired_deepseek_rate_card_cannot_dispatch_existing_reservation(tmp_path):
    _, admin, executor, _ = setup_deepseek_pricing_ledger(tmp_path)
    reservation = executor.reserve(
        "deepseek",
        "deepseek-flash",
        request(),
        "task_alpha",
        "deepseek:expired-before-dispatch",
        now=NOW,
    )
    expiry = NOW + timedelta(days=7)
    dispatch_after_expiry = expiry + timedelta(seconds=1)

    with pytest.raises(RateCardUnavailable, match="revoked or outside"):
        executor.mark_dispatched(reservation, now=dispatch_after_expiry)

    saved = admin.get_reservation(reservation.reservation_id)
    assert saved["status"] == "reserved"
    assert saved["pricing_dispatched_at"] is None
    assert saved["dispatch_claimed_at"] is None


def test_deepseek_settlement_without_dispatch_snapshot_fails_closed(tmp_path):
    _, admin, executor, _ = setup_deepseek_pricing_ledger(tmp_path)
    reservation = executor.reserve(
        "deepseek", "deepseek-flash", request(), "task_alpha",
        "deepseek:missing-dispatch", now=NOW,
    )
    with pytest.raises(SpendReservationStateError, match="dispatch claim"):
        executor.settle(
            reservation,
            TokenUsage(input_tokens=1, output_tokens=1, total_tokens=2),
        )
    saved = admin.get_reservation(reservation.reservation_id)
    assert saved["status"] == "reserved"
    assert saved["pricing_dispatched_at"] is None
    assert saved["dispatch_claimed_at"] is None


def test_deepseek_incomplete_legacy_rate_card_cannot_authorize_new_reservation(tmp_path):
    ledger, admin, executor, _ = setup_deepseek_pricing_ledger(tmp_path)
    # Simulate a legacy/corrupt row introduced below ordinary application SQL.
    with ledger._connect() as connection:
        connection.execute("DROP TRIGGER provider_rate_cards_immutable")
        connection.execute(
            """
            UPDATE provider_rate_cards
            SET off_peak_input_micro_usd_per_million=NULL,
                off_peak_cached_input_micro_usd_per_million=NULL,
                off_peak_output_micro_usd_per_million=NULL
            WHERE provider='deepseek' AND model='deepseek-flash'
            """
        )
    with pytest.raises(RateCardUnavailable, match="peak and off-peak"):
        executor.reserve(
            "deepseek", "deepseek-flash", request(), "task_alpha",
            "deepseek:missing-offpeak-rates", now=NOW,
        )
    assert admin.usage_summary()["unresolved_count"] == 0


def test_deepseek_rate_card_requires_all_off_peak_prices(tmp_path):
    ledger = ProviderSpendLedger(str(tmp_path / "incomplete-deepseek-ratecard.sqlite3"))
    admin = ProviderSpendAdmin(ledger)
    with pytest.raises(ValueError, match="all three reviewed off-peak rates"):
        admin.add_rate_card(
            provider="deepseek",
            model="deepseek-flash",
            version=1,
            input_micro_usd_per_million=300000,
            cached_input_micro_usd_per_million=6000,
            cache_write_micro_usd_per_million=0,
            cache_write_30m_micro_usd_per_million=0,
            cache_write_12h_micro_usd_per_million=0,
            output_micro_usd_per_million=1200000,
            pricing_source_url="https://api-docs.deepseek.com/quick_start/pricing/",
            pricing_review_reference="deepseek-review-2026-001",
            pricing_reviewed_by="configured-owner",
            valid_from=NOW - timedelta(minutes=1),
            expires_at=NOW + timedelta(days=7),
            created_by="owner-control-plane",
            now=NOW,
        )


def test_deepseek_off_peak_rates_cannot_exceed_peak_rates(tmp_path):
    ledger = ProviderSpendLedger(str(tmp_path / "invalid-deepseek-ratecard.sqlite3"))
    admin = ProviderSpendAdmin(ledger)
    with pytest.raises(ValueError, match="cannot exceed"):
        admin.add_rate_card(
            provider="deepseek",
            model="deepseek-flash",
            version=1,
            input_micro_usd_per_million=300000,
            cached_input_micro_usd_per_million=6000,
            cache_write_micro_usd_per_million=0,
            cache_write_30m_micro_usd_per_million=0,
            cache_write_12h_micro_usd_per_million=0,
            output_micro_usd_per_million=1200000,
            off_peak_input_micro_usd_per_million=150000,
            off_peak_cached_input_micro_usd_per_million=7000,
            off_peak_output_micro_usd_per_million=600000,
            pricing_source_url="https://api-docs.deepseek.com/quick_start/pricing/",
            pricing_review_reference="deepseek-review-2026-001",
            pricing_reviewed_by="configured-owner",
            valid_from=NOW - timedelta(minutes=1),
            expires_at=NOW + timedelta(days=7),
            created_by="owner-control-plane",
            now=NOW,
        )


def project_limit(admin, project_id, *, per_call=1000000, daily=10000000, monthly=100000000):
    for period, limit in (
        ("per_call", per_call),
        ("daily", daily),
        ("monthly", monthly),
    ):
        admin.set_limit(
            scope_type="project",
            scope_key=project_id,
            period=period,
            limit_micro_usd=limit,
            configured_by="owner-control-plane",
            now=NOW,
        )


def test_project_budgets_are_required_and_isolated_between_projects(tmp_path):
    ledger, admin = setup_ledger(tmp_path, daily=10000000, monthly=100000000)
    task_limit(admin, "task_alpha")
    task_limit(admin, "task_beta")
    project_limit(admin, "project_alpha", per_call=1000, daily=1000, monthly=1000)
    project_limit(admin, "project_beta")

    executor = ProviderSpendExecutor(ledger)
    first = reserve(executor, task_id="task_alpha", key="project-alpha:1", project_id="project_alpha")
    assert first.task_id == "task_alpha"

    with pytest.raises(ProviderBudgetExceeded, match="project:project_alpha daily"):
        reserve(executor, task_id="task_alpha", key="project-alpha:2", project_id="project_alpha")

    other = reserve(executor, task_id="task_beta", key="project-beta:1", project_id="project_beta")
    assert other.task_id == "task_beta"

    with ledger._connect() as connection:
        rows = connection.execute(
            "SELECT project_id FROM provider_spend_reservations ORDER BY reserved_at, reservation_id"
        ).fetchall()
    assert {row["project_id"] for row in rows} == {"project_alpha", "project_beta"}


def test_project_budget_is_fail_closed_when_missing_or_identifier_is_invalid(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)

    with pytest.raises(SpendLimitMissing, match="project:project_alpha per_call"):
        reserve(executor, key="project-missing:1", project_id="project_alpha")

    with pytest.raises(ValueError, match="project_id"):
        reserve(executor, key="project-invalid:1", project_id="../outside")


def test_project_scope_migration_preserves_existing_budget_rows(tmp_path):
    path = tmp_path / "legacy-project-budget.sqlite3"
    connection = sqlite3.connect(path)
    connection.execute(
        """
        CREATE TABLE provider_spend_limits (
            scope_type TEXT NOT NULL CHECK(scope_type IN ('global', 'provider', 'model', 'task')),
            scope_key TEXT NOT NULL,
            period TEXT NOT NULL CHECK(period IN ('per_call', 'per_task', 'daily', 'monthly')),
            limit_micro_usd INTEGER NOT NULL CHECK(limit_micro_usd > 0),
            updated_by TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY(scope_type, scope_key, period)
        )
        """
    )
    old_rows = [
        ("global", "global", "daily", 1000, "old-owner", NOW.isoformat()),
        ("provider", "openai", "monthly", 2000, "old-owner", NOW.isoformat()),
        ("model", "openai|unit-test-model", "daily", 3000, "old-owner", NOW.isoformat()),
        ("task", "task_alpha", "per_task", 4000, "old-owner", NOW.isoformat()),
    ]
    connection.executemany("INSERT INTO provider_spend_limits VALUES(?,?,?,?,?,?)", old_rows)
    connection.commit()
    connection.close()

    ledger = ProviderSpendLedger(str(path))
    admin = ProviderSpendAdmin(ledger)
    with ledger._connect() as migrated:
        schema = migrated.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='provider_spend_limits'"
        ).fetchone()["sql"]
        rows = migrated.execute(
            "SELECT scope_type, scope_key, period, limit_micro_usd, updated_by, updated_at "
            "FROM provider_spend_limits ORDER BY scope_type, scope_key, period"
        ).fetchall()
    assert "'project'" in schema
    assert [tuple(row) for row in rows] == sorted(old_rows)

    project_limit(admin, "project_alpha")
    assert any(
        item["scope_type"] == "project" and item["scope_key"] == "project_alpha"
        for item in admin.list_limits()
    )


def test_legacy_reservation_schema_gets_nullable_project_id_without_guessing(tmp_path):
    path = tmp_path / "legacy-reservations-project-id.sqlite3"
    connection = sqlite3.connect(path)
    connection.execute(
        """
        CREATE TABLE provider_spend_reservations (
            reservation_id TEXT PRIMARY KEY,
            idempotency_key TEXT NOT NULL UNIQUE,
            task_id TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            rate_card_id TEXT NOT NULL,
            input_token_ceiling INTEGER NOT NULL,
            output_token_ceiling INTEGER NOT NULL,
            reserved_cost_micro_usd INTEGER NOT NULL,
            actual_cost_micro_usd INTEGER,
            status TEXT NOT NULL,
            usage_json TEXT,
            reserved_at TEXT NOT NULL,
            period_day TEXT NOT NULL,
            period_month TEXT NOT NULL,
            settled_at TEXT,
            released_at TEXT,
            release_evidence_ref TEXT
        )
        """
    )
    connection.commit()
    connection.close()

    ledger = ProviderSpendLedger(str(path))
    with ledger._connect() as migrated:
        columns = {
            row["name"]
            for row in migrated.execute("PRAGMA table_info(provider_spend_reservations)").fetchall()
        }
    assert "project_id" in columns


def _reserve_from_independent_process(
    database_path, task_id, project_id, idempotency_key, barrier, result_queue
):
    """Model an API/worker process with its own ledger and SQLite connection."""
    try:
        ledger = ProviderSpendLedger(database_path)
        executor = ProviderSpendExecutor(ledger)
        barrier.wait(timeout=20)
        reservation = executor.reserve(
            "openai",
            "unit-test-model",
            request(project_id=project_id),
            task_id,
            idempotency_key,
            now=NOW,
        )
        result_queue.put(("reserved", reservation.reservation_id))
    except ProviderBudgetExceeded:
        result_queue.put(("blocked", None))
    except BaseException as exc:
        result_queue.put(("error", f"{type(exc).__name__}: {exc}"))


@pytest.mark.parametrize(
    ("scope_type", "period"),
    [
        ("global", "daily"),
        ("global", "monthly"),
        ("provider", "daily"),
        ("provider", "monthly"),
        ("model", "daily"),
        ("model", "monthly"),
        ("project", "daily"),
        ("project", "monthly"),
        ("task", "per_task"),
    ],
)
def test_independent_process_reservations_cannot_exceed_any_shared_budget(
    tmp_path, scope_type, period
):
    """Separate API/worker-like processes must serialize on the same SQLite ledger."""
    ledger, admin = setup_ledger(
        tmp_path,
        daily=100_000_000,
        monthly=1_000_000_000,
        per_call=10_000_000,
    )
    database_path = str(tmp_path / "provider-spend.sqlite3")
    project_id = "project_shared" if scope_type == "project" else None
    task_ids = (
        ("task_alpha", "task_alpha")
        if scope_type == "task"
        else ("task_alpha", "task_beta")
    )
    for task_id in set(task_ids):
        task_limit(admin, task_id, limit=10_000)

    # Each reservation is approximately 868 micro-USD. A 1,000 micro-USD
    # shared cap admits either contender, but never both.
    admin.set_limit(
        scope_type=scope_type,
        scope_key={
            "global": "global",
            "provider": "openai",
            "model": "openai|unit-test-model",
            "project": project_id or "",
            "task": "task_alpha",
        }[scope_type],
        period=period,
        limit_micro_usd=1_000,
        configured_by="owner-control-plane",
        now=NOW,
    )
    if scope_type == "project":
        # Keep the per-call guard independent of the daily/monthly contention.
        admin.set_limit(
            scope_type="project",
            scope_key=project_id,
            period="per_call",
            limit_micro_usd=10_000,
            configured_by="owner-control-plane",
            now=NOW,
        )
        other_period = "monthly" if period == "daily" else "daily"
        admin.set_limit(
            scope_type="project",
            scope_key=project_id,
            period=other_period,
            limit_micro_usd=10_000,
            configured_by="owner-control-plane",
            now=NOW,
        )

    # Force two independent interpreters/connections to contend at the same point.
    context = mp.get_context("spawn")
    barrier = context.Barrier(2)
    result_queue = context.Queue()
    processes = [
        context.Process(
            target=_reserve_from_independent_process,
            args=(
                database_path,
                task_id,
                project_id,
                f"multiprocess:{scope_type}:{period}:{index}",
                barrier,
                result_queue,
            ),
        )
        for index, task_id in enumerate(task_ids)
    ]
    try:
        for process in processes:
            process.start()
        results = [result_queue.get(timeout=45) for _ in processes]
    finally:
        for process in processes:
            process.join(timeout=10)
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
        result_queue.close()
        result_queue.join_thread()

    assert all(process.exitcode == 0 for process in processes)
    assert sorted(status for status, _ in results) == ["blocked", "reserved"]
    assert admin.usage_summary()["unresolved_count"] == 1
    saved_limits = {
        (row["scope_type"], row["scope_key"], row["period"]): row["limit_micro_usd"]
        for row in admin.list_limits()
    }
    key = (
        scope_type,
        {
            "global": "global",
            "provider": "openai",
            "model": "openai|unit-test-model",
            "project": project_id or "",
            "task": "task_alpha",
        }[scope_type],
        period,
    )
    assert saved_limits[key] == 1_000

def test_provider_request_id_is_persisted_and_bound_to_the_immutable_receipt_digest(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="provider-request-id:1")
    ensure_dispatch_claim(ledger, held)
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)

    executor.settle(
        held,
        usage,
        provider_request_id="chatcmpl-reconcile-2026-001",
    )

    receipt = admin.get_usage_receipt(held.reservation_id)
    assert receipt["provider_request_id"] == "chatcmpl-reconcile-2026-001"
    assert receipt["integrity_status"] == "valid"
    assert admin.get_reservation(held.reservation_id)["status"] == "committed"

    # The ordinary immutability trigger protects the new metadata field too.
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        with ledger._connect() as connection:
            connection.execute(
                "UPDATE provider_spend_usage_receipts SET provider_request_id=? "
                "WHERE reservation_id=?",
                ("chatcmpl-altered", held.reservation_id),
            )

    # Simulate lower-level file/DDL tampering to prove the receipt digest also binds this ID.
    with ledger._connect() as connection:
        connection.execute("DROP TRIGGER provider_spend_usage_receipts_no_update")
        connection.execute(
            "UPDATE provider_spend_usage_receipts SET provider_request_id=? "
            "WHERE reservation_id=?",
            ("chatcmpl-altered", held.reservation_id),
        )
    damaged = admin.get_usage_receipt(held.reservation_id)
    assert damaged["integrity_status"] == "invalid"
    assert damaged["integrity_error"] == "receipt_digest_mismatch"


def test_untrusted_provider_request_id_is_not_persisted(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="provider-request-id-invalid:1")
    ensure_dispatch_claim(ledger, held)

    executor.settle(
        held,
        TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4),
        provider_request_id="request id with whitespace",
    )

    receipt = admin.get_usage_receipt(held.reservation_id)
    assert receipt["provider_request_id"] is None
    assert receipt["integrity_status"] == "valid"

def test_owner_provider_evidence_imports_missing_receipt_and_settles_without_provider_replay(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="owner-evidence-import:1")
    ensure_dispatch_claim(ledger, held)
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)

    before = admin.reconciliation_cases()
    assert len(before) == 1
    assert before[0]["receipt_state"] == "missing"
    assert before[0]["reconciliation_state"] == "dispatch_claimed_without_receipt"
    assert before[0]["external_match_status"] == "not_checked"

    evidence = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_usage_export",
        disposition="usage_confirmed",
        evidence_reference="provider-usage-export-2026-001",
        provider_request_id="chatcmpl-provider-usage-001",
        usage=usage,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )
    assert evidence["integrity_status"] == "valid"
    assert evidence["authenticity"] == "owner_attested_not_provider_signed"

    after_evidence = admin.reconciliation_cases()
    assert after_evidence[0]["external_match_status"] == (
        "provider_usage_confirmed_receipt_missing"
    )
    assert after_evidence[0]["provider_request_id"] == "chatcmpl-provider-usage-001"

    settled = admin.reconcile_provider_usage_evidence(
        held.reservation_id,
        evidence_id=evidence["evidence_id"],
        reconciled_by="configured-owner",
    )
    receipt = admin.get_usage_receipt(held.reservation_id)
    assert settled["status"] == "committed"
    assert settled["actual_cost_micro_usd"] == 6
    assert receipt["integrity_status"] == "valid"
    assert receipt["provider_request_id"] == "chatcmpl-provider-usage-001"
    assert receipt["usage"] == admin.get_reservation(held.reservation_id)["usage"]
    assert admin.usage_summary()["unresolved_count"] == 0

    replayed = admin.reconcile_provider_usage_evidence(
        held.reservation_id,
        evidence_id=evidence["evidence_id"],
        reconciled_by="configured-owner",
    )
    assert replayed["status"] == "committed"

    with ledger._connect() as connection:
        imported = connection.execute(
            "SELECT actor,details_json FROM provider_spend_events "
            "WHERE reservation_id=? AND event_type='usage_receipt_recorded'",
            (held.reservation_id,),
        ).fetchone()
        settlement = connection.execute(
            "SELECT actor,details_json FROM provider_spend_events "
            "WHERE reservation_id=? AND event_type='reservation_settled'",
            (held.reservation_id,),
        ).fetchone()
        replay = connection.execute(
            "SELECT actor,details_json FROM provider_spend_events "
            "WHERE reservation_id=? AND event_type='usage_receipt_reconciliation_replayed'",
            (held.reservation_id,),
        ).fetchone()
    assert imported["actor"] == "configured-owner"
    assert "owner_provider_evidence" in imported["details_json"]
    assert evidence["evidence_id"] in imported["details_json"]
    assert settlement["actor"] == "configured-owner"
    assert evidence["evidence_id"] in settlement["details_json"]
    assert replay["actor"] == "configured-owner"
    assert evidence["evidence_id"] in replay["details_json"]


def test_external_provider_usage_mismatch_blocks_reconciliation(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="owner-evidence-mismatch:1")
    ensure_dispatch_claim(ledger, held)
    local_usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    ledger._record_usage_receipt(held, local_usage, provider_request_id="local-req-001", now=NOW)
    external_usage = TokenUsage(input_tokens=3, output_tokens=2, total_tokens=5)
    evidence = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_console",
        disposition="usage_confirmed",
        evidence_reference="provider-console-mismatch-001",
        provider_request_id="provider-req-001",
        usage=external_usage,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )

    case = admin.reconciliation_cases()[0]
    assert case["external_match_status"] == "mismatch"
    with pytest.raises(SpendReservationConflict, match="does not match"):
        admin.reconcile_provider_usage_evidence(
            held.reservation_id,
            evidence_id=evidence["evidence_id"],
            reconciled_by="configured-owner",
        )
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"


def test_dispatch_claimed_reservation_requires_not_billed_provider_evidence_to_release(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="owner-evidence-release:1")
    ensure_dispatch_claim(ledger, held)

    with pytest.raises(SpendReservationStateError, match="requires not_billed_confirmed"):
        admin.release_unresolved(
            held.reservation_id,
            released_by="configured-owner",
            evidence_ref="provider-not-billed-reference-001",
        )

    inconclusive = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_console",
        disposition="inconclusive",
        evidence_reference="provider-inconclusive-001",
        provider_request_id=None,
        usage=None,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )
    with pytest.raises(SpendReservationStateError, match="not_billed_confirmed"):
        admin.release_unresolved(
            held.reservation_id,
            released_by="configured-owner",
            evidence_ref="provider-inconclusive-001",
            provider_evidence_id=inconclusive["evidence_id"],
        )

    not_billed = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_support_case",
        disposition="not_billed_confirmed",
        evidence_reference="provider-not-billed-reference-001",
        provider_request_id="chatcmpl-not-billed-001",
        usage=None,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )
    assert admin.release_unresolved(
        held.reservation_id,
        released_by="configured-owner",
        evidence_ref="provider-not-billed-reference-001",
        provider_evidence_id=not_billed["evidence_id"],
    ) is True
    assert admin.get_reservation(held.reservation_id)["status"] == "released"
    with ledger._connect() as connection:
        event = connection.execute(
            "SELECT details_json FROM provider_spend_events "
            "WHERE reservation_id=? AND event_type='reservation_released'",
            (held.reservation_id,),
        ).fetchone()
    assert not_billed["evidence_id"] in event["details_json"]


def test_provider_external_evidence_is_immutable_and_owner_view_detects_digest_tampering(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="owner-evidence-integrity:1")
    ensure_dispatch_claim(ledger, held)
    evidence = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_usage_export",
        disposition="usage_confirmed",
        evidence_reference="provider-usage-integrity-001",
        provider_request_id="provider-usage-id-001",
        usage=TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4),
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )

    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        with ledger._connect() as connection:
            connection.execute(
                "UPDATE provider_spend_external_evidence SET disposition=? "
                "WHERE evidence_id=?",
                ("inconclusive", evidence["evidence_id"]),
            )

    with ledger._connect() as connection:
        connection.execute("DROP TRIGGER provider_spend_external_evidence_no_update")
        connection.execute(
            "UPDATE provider_spend_external_evidence SET evidence_reference=? "
            "WHERE evidence_id=?",
            ("provider-usage-altered-001", evidence["evidence_id"]),
        )
    damaged = admin.get_provider_usage_evidence(evidence["evidence_id"])
    assert damaged["integrity_status"] == "invalid"
    assert damaged["integrity_error"] == "evidence_digest_mismatch"
    assert damaged["provider_request_id"] is None
    case = admin.reconciliation_cases()[0]
    assert case["external_match_status"] == "provider_evidence_integrity_hold"
    assert case["provider_request_id"] is None

def test_reconciliation_case_reports_matching_local_receipt_and_provider_evidence(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="owner-evidence-match:1")
    ensure_dispatch_claim(ledger, held)
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    ledger._record_usage_receipt(
        held, usage, provider_request_id="chatcmpl-match-001", now=NOW
    )
    evidence = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_usage_export",
        disposition="usage_confirmed",
        evidence_reference="provider-export-match-001",
        provider_request_id="chatcmpl-match-001",
        usage=usage,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )

    case = admin.reconciliation_cases()[0]
    assert case["receipt_state"] == "valid"
    assert case["reconciliation_state"] == "receipt_pending_settlement"
    assert case["external_match_status"] == "matched"
    assert case["latest_valid_external_evidence_id"] == evidence["evidence_id"]
    assert case["provider_request_id"] == "chatcmpl-match-001"


def test_provider_evidence_checked_before_reservation_is_rejected(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="owner-evidence-old-time:1")
    ensure_dispatch_claim(ledger, held)

    with pytest.raises(ValueError, match="cannot predate"):
        admin.record_provider_usage_evidence(
            held.reservation_id,
            evidence_source="provider_console",
            disposition="inconclusive",
            evidence_reference="provider-old-evidence-001",
            provider_request_id=None,
            usage=None,
            checked_at=NOW - timedelta(seconds=1),
            recorded_by="configured-owner",
            now=NOW,
        )

def test_repeated_provider_evidence_must_match_even_after_reservation_is_settled(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="owner-evidence-after-settled:1")
    ensure_dispatch_claim(ledger, held)
    local_usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    executor = ProviderSpendExecutor(ledger)
    executor.settle(
        held,
        local_usage,
        provider_request_id="chatcmpl-settled-local-001",
    )
    mismatched = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_usage_export",
        disposition="usage_confirmed",
        evidence_reference="provider-settled-mismatch-001",
        provider_request_id="chatcmpl-settled-external-001",
        usage=TokenUsage(input_tokens=3, output_tokens=2, total_tokens=5),
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )

    with pytest.raises(SpendReservationConflict, match="does not match"):
        admin.reconcile_provider_usage_evidence(
            held.reservation_id,
            evidence_id=mismatched["evidence_id"],
            reconciled_by="configured-owner",
        )
    assert admin.get_reservation(held.reservation_id)["status"] == "committed"

def test_openai_client_request_id_is_stable_across_owner_views_and_provider_specific(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    openai_held = reserve(
        ProviderSpendExecutor(ledger),
        key="openai-client-request-id:1",
    )
    ensure_dispatch_claim(ledger, openai_held)
    saved = admin.get_reservation(openai_held.reservation_id)
    expected = openai_client_request_id(openai_held.reservation_id)

    assert saved["provider_client_request_id"] == expected
    assert admin.list_unresolved()[0]["provider_client_request_id"] == expected
    case = next(
        item for item in admin.reconciliation_cases()
        if item["reservation"]["reservation_id"] == openai_held.reservation_id
    )
    assert case["provider_client_request_id"] == expected
    assert case["reservation"]["provider_client_request_id"] == expected

def test_provider_evidence_checked_after_reservation_but_before_dispatch_is_rejected(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="owner-evidence-before-dispatch:1")
    dispatch_time = NOW + timedelta(seconds=10)
    assert executor.mark_dispatched(held, now=dispatch_time) is True

    with pytest.raises(ValueError, match="cannot predate the provider dispatch claim"):
        admin.record_provider_usage_evidence(
            held.reservation_id,
            evidence_source="provider_console",
            disposition="inconclusive",
            evidence_reference="provider-evidence-pre-dispatch-001",
            provider_request_id=None,
            usage=None,
            checked_at=NOW + timedelta(seconds=5),
            recorded_by="configured-owner",
            now=dispatch_time,
        )


def test_aggregate_invoice_cannot_be_used_as_not_billed_request_evidence(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="owner-evidence-invoice-no-bill:1")
    ensure_dispatch_claim(ledger, held)

    with pytest.raises(ValueError, match="aggregate provider invoice"):
        admin.record_provider_usage_evidence(
            held.reservation_id,
            evidence_source="provider_invoice",
            disposition="not_billed_confirmed",
            evidence_reference="provider-invoice-no-bill-001",
            provider_request_id=None,
            usage=None,
            checked_at=NOW,
            recorded_by="configured-owner",
            now=NOW,
        )

def test_provider_evidence_cannot_claim_a_future_check_time(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="owner-evidence-future-time:1")
    ensure_dispatch_claim(ledger, held)

    with pytest.raises(ValueError, match="cannot be later than"):
        admin.record_provider_usage_evidence(
            held.reservation_id,
            evidence_source="provider_console",
            disposition="inconclusive",
            evidence_reference="provider-evidence-future-time-001",
            provider_request_id=None,
            usage=None,
            checked_at=NOW + timedelta(seconds=1),
            recorded_by="configured-owner",
            now=NOW,
        )


def test_case_shows_external_provider_request_id_when_valid_receipt_has_no_id(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="owner-evidence-external-id-only:1")
    ensure_dispatch_claim(ledger, held)
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    ledger._record_usage_receipt(held, usage, now=NOW)
    admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_usage_export",
        disposition="usage_confirmed",
        evidence_reference="provider-evidence-external-id-only-001",
        provider_request_id="provider-request-id-from-export-001",
        usage=usage,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )

    case = admin.reconciliation_cases()[0]
    assert case["receipt_state"] == "valid"
    assert case["external_match_status"] == "matched"
    assert case["provider_request_id"] == "provider-request-id-from-export-001"

def test_tampered_not_billed_evidence_cannot_release_a_dispatch_claimed_reservation(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="owner-evidence-tampered-release:1")
    ensure_dispatch_claim(ledger, held)
    evidence = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_support_case",
        disposition="not_billed_confirmed",
        evidence_reference="provider-not-billed-tamper-001",
        provider_request_id="provider-not-billed-id-001",
        usage=None,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )
    with ledger._connect() as connection:
        connection.execute("DROP TRIGGER provider_spend_external_evidence_no_update")
        connection.execute(
            "UPDATE provider_spend_external_evidence SET provider_request_id=? "
            "WHERE evidence_id=?",
            ("provider-request-id-tampered-001", evidence["evidence_id"]),
        )

    damaged = admin.get_provider_usage_evidence(evidence["evidence_id"])
    assert damaged["integrity_status"] == "invalid"
    with pytest.raises(SpendReservationStateError, match="integrity-valid"):
        admin.release_unresolved(
            held.reservation_id,
            released_by="configured-owner",
            evidence_ref="provider-not-billed-tamper-001",
            provider_evidence_id=evidence["evidence_id"],
        )
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"



def test_conflicting_usage_and_not_billed_evidence_cannot_be_overridden_by_newer_entry(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="owner-evidence-conflict-disposition:1")
    ensure_dispatch_claim(ledger, held)
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    usage_evidence = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_usage_export",
        disposition="usage_confirmed",
        evidence_reference="provider-usage-conflict-001",
        provider_request_id="provider-request-conflict-001",
        usage=usage,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )
    not_billed_evidence = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_support_case",
        disposition="not_billed_confirmed",
        evidence_reference="provider-not-billed-conflict-001",
        provider_request_id="provider-request-conflict-001",
        usage=None,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW + timedelta(seconds=1),
    )

    case = admin.reconciliation_cases()[0]
    assert case["external_evidence_consistency_status"] == "conflict"
    assert case["external_evidence_conflict_reasons"] == [
        "usage_and_not_billed_disagree"
    ]
    assert set(case["external_evidence_conflict_evidence_ids"]) == {
        usage_evidence["evidence_id"], not_billed_evidence["evidence_id"]
    }
    assert case["external_match_status"] == "provider_evidence_conflict"
    assert case["latest_valid_external_evidence_id"] is None

    with pytest.raises(SpendReservationStateError, match="conflicting provider evidence"):
        admin.release_unresolved(
            held.reservation_id,
            released_by="configured-owner",
            evidence_ref="provider-not-billed-conflict-001",
            provider_evidence_id=not_billed_evidence["evidence_id"],
        )
    with pytest.raises(SpendReservationConflict, match="Conflicting provider evidence"):
        admin.reconcile_provider_usage_evidence(
            held.reservation_id,
            evidence_id=usage_evidence["evidence_id"],
            reconciled_by="configured-owner",
        )
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"
    assert admin.get_usage_receipt(held.reservation_id) is None


def test_conflicting_provider_usage_counters_and_request_ids_block_receipt_import(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="owner-evidence-conflict-usage:1")
    ensure_dispatch_claim(ledger, held)
    base_usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    different_usage = TokenUsage(input_tokens=3, output_tokens=2, total_tokens=5)
    first = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_usage_export",
        disposition="usage_confirmed",
        evidence_reference="provider-usage-conflict-count-001",
        provider_request_id="provider-request-conflict-a",
        usage=base_usage,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )
    admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_console",
        disposition="usage_confirmed",
        evidence_reference="provider-usage-conflict-count-002",
        provider_request_id="provider-request-conflict-a",
        usage=different_usage,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW + timedelta(seconds=1),
    )
    latest = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_support_case",
        disposition="usage_confirmed",
        evidence_reference="provider-usage-conflict-count-003",
        provider_request_id="provider-request-conflict-b",
        usage=base_usage,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW + timedelta(seconds=2),
    )

    case = admin.reconciliation_cases()[0]
    assert case["external_match_status"] == "provider_evidence_conflict"
    assert set(case["external_evidence_conflict_reasons"]) == {
        "provider_request_id_mismatch",
        "provider_usage_mismatch",
    }
    with pytest.raises(SpendReservationConflict, match="Conflicting provider evidence"):
        admin.reconcile_provider_usage_evidence(
            held.reservation_id,
            evidence_id=latest["evidence_id"],
            reconciled_by="configured-owner",
        )
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"
    assert admin.get_usage_receipt(held.reservation_id) is None
    assert first["integrity_status"] == "valid"


def test_newer_inconclusive_evidence_does_not_hide_consistent_usage_confirmation(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="owner-evidence-inconclusive-newer:1")
    ensure_dispatch_claim(ledger, held)
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    confirmed = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_usage_export",
        disposition="usage_confirmed",
        evidence_reference="provider-usage-before-inconclusive-001",
        provider_request_id="provider-request-before-inconclusive-001",
        usage=usage,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )
    admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_console",
        disposition="inconclusive",
        evidence_reference="provider-inconclusive-after-usage-001",
        provider_request_id=None,
        usage=None,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW + timedelta(seconds=1),
    )

    case = admin.reconciliation_cases()[0]
    assert case["external_evidence"][0]["disposition"] == "inconclusive"
    assert case["external_evidence_consistency_status"] == "consistent"
    assert case["external_match_status"] == "provider_usage_confirmed_receipt_missing"
    assert case["latest_valid_external_evidence_id"] == confirmed["evidence_id"]
    assert case["provider_request_id"] == "provider-request-before-inconclusive-001"

    settled = admin.reconcile_provider_usage_evidence(
        held.reservation_id,
        evidence_id=confirmed["evidence_id"],
        reconciled_by="configured-owner",
    )
    assert settled["status"] == "committed"
    assert admin.get_usage_receipt(held.reservation_id)["integrity_status"] == "valid"


def test_older_invalid_evidence_cannot_be_hidden_by_newer_valid_not_billed_entry(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="owner-evidence-hidden-invalid:1")
    ensure_dispatch_claim(ledger, held)
    damaged = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_support_case",
        disposition="not_billed_confirmed",
        evidence_reference="provider-not-billed-older-invalid-001",
        provider_request_id="provider-request-older-invalid-001",
        usage=None,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )
    with ledger._connect() as connection:
        connection.execute("DROP TRIGGER provider_spend_external_evidence_no_update")
        connection.execute(
            "UPDATE provider_spend_external_evidence SET evidence_sha256=? "
            "WHERE evidence_id=?",
            ("0" * 64, damaged["evidence_id"]),
        )

    newer = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_support_case",
        disposition="not_billed_confirmed",
        evidence_reference="provider-not-billed-newer-valid-001",
        provider_request_id="provider-request-older-invalid-001",
        usage=None,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW + timedelta(seconds=1),
    )
    case = admin.reconciliation_cases()[0]
    assert case["external_match_status"] == "provider_evidence_integrity_hold"
    assert case["external_evidence_consistency_status"] == "integrity_hold"
    assert damaged["evidence_id"] in case["external_evidence_invalid_ids"]
    with pytest.raises(SpendReservationStateError, match="integrity-valid"):
        admin.release_unresolved(
            held.reservation_id,
            released_by="configured-owner",
            evidence_ref="provider-not-billed-newer-valid-001",
            provider_evidence_id=newer["evidence_id"],
        )
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"



def test_matching_provider_evidence_can_be_verified_after_reservation_is_settled(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(
        ProviderSpendExecutor(ledger),
        key="owner-evidence-after-settlement-match:1",
    )
    ensure_dispatch_claim(ledger, held)
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    provider_request_id = "provider-request-after-settlement-001"
    ProviderSpendExecutor(ledger).settle(
        held,
        usage,
        provider_request_id=provider_request_id,
    )
    assert admin.get_reservation(held.reservation_id)["status"] == "committed"

    evidence = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_usage_export",
        disposition="usage_confirmed",
        evidence_reference="provider-usage-after-settlement-001",
        provider_request_id=provider_request_id,
        usage=usage,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW + timedelta(seconds=1),
    )
    assert evidence["integrity_status"] == "valid"

    replayed = admin.reconcile_provider_usage_evidence(
        held.reservation_id,
        evidence_id=evidence["evidence_id"],
        reconciled_by="configured-owner",
    )
    assert replayed["status"] == "committed"
    receipt = admin.get_usage_receipt(held.reservation_id)
    assert receipt["integrity_status"] == "valid"
    assert receipt["usage"]["input_tokens"] == 2
    assert receipt["usage"]["output_tokens"] == 2
    assert receipt["usage"]["total_tokens"] == 4
    assert receipt["provider_request_id"] == provider_request_id



def test_receipt_import_rechecks_provider_evidence_inside_write_transaction(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="provider-evidence-transaction-import:1")
    ensure_dispatch_claim(ledger, held)
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    confirmed = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_usage_export",
        disposition="usage_confirmed",
        evidence_reference="provider-evidence-transaction-usage-001",
        provider_request_id="provider-evidence-transaction-id-001",
        usage=usage,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )
    admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_support_case",
        disposition="not_billed_confirmed",
        evidence_reference="provider-evidence-transaction-not-billed-001",
        provider_request_id="provider-evidence-transaction-id-001",
        usage=None,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW + timedelta(seconds=1),
    )

    with pytest.raises(SpendReservationConflict, match="Conflicting provider evidence"):
        ledger._record_usage_receipt(
            held,
            usage,
            provider_request_id="provider-evidence-transaction-id-001",
            recorded_by="configured-owner",
            provider_evidence_id=confirmed["evidence_id"],
            now=NOW + timedelta(seconds=2),
        )
    assert admin.get_usage_receipt(held.reservation_id) is None
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"


def test_settlement_boundary_rechecks_complete_provider_evidence_history(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    held = reserve(ProviderSpendExecutor(ledger), key="provider-evidence-transaction-settle:1")
    ensure_dispatch_claim(ledger, held)
    local_usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    local_request_id = "provider-evidence-local-settlement-id-001"
    ledger._record_usage_receipt(
        held,
        local_usage,
        provider_request_id=local_request_id,
        now=NOW,
    )
    matching = admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_usage_export",
        disposition="usage_confirmed",
        evidence_reference="provider-evidence-before-settlement-001",
        provider_request_id=local_request_id,
        usage=local_usage,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW + timedelta(seconds=1),
    )
    admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_console",
        disposition="usage_confirmed",
        evidence_reference="provider-evidence-race-conflict-001",
        provider_request_id="provider-evidence-conflicting-id-001",
        usage=TokenUsage(input_tokens=3, output_tokens=2, total_tokens=5),
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW + timedelta(seconds=2),
    )

    with pytest.raises(SpendReservationConflict, match="Conflicting provider evidence"):
        ledger._settle_recorded_usage(
            held,
            local_usage,
            settled_by="configured-owner",
            reconciliation_reference="provider-evidence-before-settlement-001",
            reconciliation_evidence_id=matching["evidence_id"],
            now=NOW + timedelta(seconds=3),
        )
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"
    assert admin.get_usage_receipt(held.reservation_id)["integrity_status"] == "valid"



def test_provider_response_receipt_is_held_when_not_billed_evidence_exists(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="provider-response-vs-not-billed-evidence:1")
    ensure_dispatch_claim(ledger, held)
    admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_support_case",
        disposition="not_billed_confirmed",
        evidence_reference="provider-not-billed-before-response-001",
        provider_request_id="provider-not-billed-before-response-id-001",
        usage=None,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )

    with pytest.raises(SpendReservationConflict, match="not-billed evidence conflicts"):
        executor.settle(
            held,
            TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4),
            provider_request_id="provider-response-received-id-001",
        )
    receipt = admin.get_usage_receipt(held.reservation_id)
    assert receipt["integrity_status"] == "valid"
    assert receipt["usage"]["total_tokens"] == 4
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"


def test_provider_response_settlement_is_held_when_external_usage_or_id_mismatches(tmp_path):
    ledger, admin = setup_ledger(tmp_path)
    task_limit(admin, "task_alpha")
    executor = ProviderSpendExecutor(ledger)
    held = reserve(executor, key="provider-response-vs-external-usage:1")
    ensure_dispatch_claim(ledger, held)
    usage = TokenUsage(input_tokens=2, output_tokens=2, total_tokens=4)
    admin.record_provider_usage_evidence(
        held.reservation_id,
        evidence_source="provider_usage_export",
        disposition="usage_confirmed",
        evidence_reference="provider-usage-response-mismatch-001",
        provider_request_id="external-provider-request-id-001",
        usage=usage,
        checked_at=NOW,
        recorded_by="configured-owner",
        now=NOW,
    )

    with pytest.raises(SpendReservationConflict, match="request ID evidence changed"):
        executor.settle(
            held,
            usage,
            provider_request_id="local-provider-response-request-id-001",
        )
    receipt = admin.get_usage_receipt(held.reservation_id)
    assert receipt["integrity_status"] == "valid"
    assert receipt["provider_request_id"] == "local-provider-response-request-id-001"
    assert admin.get_reservation(held.reservation_id)["status"] == "reserved"

