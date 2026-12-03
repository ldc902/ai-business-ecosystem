from __future__ import annotations

import sqlite3

import pytest

from ai_company.provider_billing_reconciliation import (
    ProviderBillingReconciliationError,
    ProviderBillingReconciliationLedger,
)


ACTOR = "owner-billing-review"
EXPORT_HASH = "a" * 64
INVOICE_HASH = "b" * 64
START = "2026-11-01T00:00:00Z"
END = "2026-12-01T00:00:00Z"


def make_ledger(tmp_path):
    return ProviderBillingReconciliationLedger(
        str(tmp_path / "provider-billing-reconciliation.sqlite3")
    )


def record(ledger, **overrides):
    values = {
        "provider_name": "openai",
        "organization_alias": "primary-openai-org",
        "project_scope_alias": "all-projects",
        "period_start_utc": START,
        "period_end_utc_exclusive": END,
        "cost_export_total_usd": "12.3456",
        "invoice_usage_total_usd": "12.3456",
        "cost_export_sha256": EXPORT_HASH,
        "invoice_sha256": INVOICE_HASH,
        "owner_reviewed": True,
        "actor": ACTOR,
        "reason_code": "monthly_invoice_review",
    }
    values.update(overrides)
    return ledger.record_reconciliation(**values)


def test_exact_provider_cost_export_and_invoice_match_are_recorded(tmp_path):
    ledger = make_ledger(tmp_path)

    saved = record(ledger)

    assert saved["status"] == "exact_match"
    assert saved["variance_usd"] == "0"
    assert saved["currency"] == "USD"
    assert saved["owner_reviewed"] is True
    assert saved["cost_export_sha256"] == EXPORT_HASH
    assert saved["invoice_sha256"] == INVOICE_HASH
    events = ledger.list_events(saved["reconciliation_id"])
    assert len(events) == 1
    assert events[0]["event_type"] == "owner_reviewed_reconciliation"
    assert events[0]["details"]["status"] == "exact_match"


def test_values_equal_after_cent_rounding_are_not_claimed_as_exact(tmp_path):
    ledger = make_ledger(tmp_path)

    saved = record(
        ledger,
        cost_export_total_usd="1.234",
        invoice_usage_total_usd="1.233",
    )

    assert saved["status"] == "cent_rounding_match"
    assert saved["variance_usd"] == "-0.001"


def test_material_invoice_variance_is_flagged(tmp_path):
    ledger = make_ledger(tmp_path)

    saved = record(
        ledger,
        cost_export_total_usd="12.34",
        invoice_usage_total_usd="12.39",
    )

    assert saved["status"] == "discrepancy"
    assert saved["variance_usd"] == "0.05"


def test_repeated_identical_submission_is_idempotent(tmp_path):
    ledger = make_ledger(tmp_path)

    first = record(ledger)
    second = record(ledger)

    assert second == first
    assert len(ledger.list_events(first["reconciliation_id"])) == 1


def test_changed_evidence_for_same_period_is_rejected_not_overwritten(tmp_path):
    ledger = make_ledger(tmp_path)
    record(ledger)

    with pytest.raises(ProviderBillingReconciliationError, match="already exists"):
        record(ledger, invoice_usage_total_usd="99.00", invoice_sha256="c" * 64)

    assert len(ledger.list_reconciliations()) == 1


def test_different_project_scopes_are_separate_reconciliations(tmp_path):
    ledger = make_ledger(tmp_path)

    all_projects = record(ledger)
    one_project = record(ledger, project_scope_alias="project-alpha")

    assert all_projects["reconciliation_id"] != one_project["reconciliation_id"]
    assert len(ledger.list_reconciliations(provider_name="openai")) == 2


def test_timestamps_are_normalized_to_utc_before_scope_matching(tmp_path):
    ledger = make_ledger(tmp_path)

    saved = record(
        ledger,
        period_start_utc="2026-11-01T07:00:00+07:00",
        period_end_utc_exclusive="2026-12-01T07:00:00+07:00",
    )

    assert saved["period_start_utc"] == "2026-11-01T00:00:00.000000+00:00"
    assert saved["period_end_utc_exclusive"] == "2026-12-01T00:00:00.000000+00:00"


@pytest.mark.parametrize(
    "overrides",
    [
        {"cost_export_total_usd": 1.23},
        {"invoice_usage_total_usd": True},
        {"cost_export_total_usd": "-0.01"},
        {"invoice_usage_total_usd": "NaN"},
        {"cost_export_total_usd": "Infinity"},
        {"invoice_usage_total_usd": "1.0000000000001"},
    ],
)
def test_amounts_must_be_exact_finite_nonnegative_decimal_values(tmp_path, overrides):
    ledger = make_ledger(tmp_path)

    with pytest.raises(ProviderBillingReconciliationError):
        record(ledger, **overrides)


def test_period_requires_timezone_and_positive_duration(tmp_path):
    ledger = make_ledger(tmp_path)

    with pytest.raises(ProviderBillingReconciliationError, match="explicit timezone"):
        record(ledger, period_start_utc="2026-11-01T00:00:00")
    with pytest.raises(ProviderBillingReconciliationError, match="positive duration"):
        record(
            ledger,
            period_start_utc="2026-12-01T00:00:00Z",
            period_end_utc_exclusive="2026-11-01T00:00:00Z",
        )


def test_local_provider_is_not_reconciled_as_external_vendor_billing(tmp_path):
    ledger = make_ledger(tmp_path)

    with pytest.raises(ProviderBillingReconciliationError, match="externally billed"):
        record(ledger, provider_name="ollama_local")


def test_source_documents_must_be_represented_by_sha256_only(tmp_path):
    ledger = make_ledger(tmp_path)

    with pytest.raises(ProviderBillingReconciliationError, match="SHA-256"):
        record(ledger, invoice_sha256="invoice.pdf")


def test_owner_review_and_bounded_reason_code_are_required(tmp_path):
    ledger = make_ledger(tmp_path)

    with pytest.raises(ProviderBillingReconciliationError, match="owner review"):
        record(ledger, owner_reviewed=False)
    with pytest.raises(ProviderBillingReconciliationError, match="review reason"):
        record(ledger, reason_code="card-payment-receipt-description")


def test_reconciliation_and_event_rows_are_append_only(tmp_path):
    ledger = make_ledger(tmp_path)
    saved = record(ledger)

    with sqlite3.connect(ledger.database_path) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "UPDATE provider_billing_reconciliations SET status='exact_match' "
                "WHERE reconciliation_id=?",
                (saved["reconciliation_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "DELETE FROM provider_billing_reconciliation_events WHERE reconciliation_id=?",
                (saved["reconciliation_id"],),
            )


def test_list_filters_and_limit_validation(tmp_path):
    ledger = make_ledger(tmp_path)
    record(ledger)
    record(
        ledger,
        provider_name="deepseek",
        organization_alias="secondary-org",
        project_scope_alias="all-projects",
    )

    assert len(ledger.list_reconciliations(provider_name="openai")) == 1
    assert len(ledger.list_reconciliations(organization_alias="secondary-org")) == 1
    with pytest.raises(ProviderBillingReconciliationError, match="limit"):
        ledger.list_reconciliations(limit=0)
    with pytest.raises(ProviderBillingReconciliationError, match="provider_name"):
        ledger.list_reconciliations(provider_name=[])
    with pytest.raises(ProviderBillingReconciliationError, match="canonical lowercase UUID"):
        ledger.list_events("not-a-reconciliation-id")
