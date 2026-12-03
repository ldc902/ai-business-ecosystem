from __future__ import annotations

import sqlite3

import pytest

from ai_company.agent_catalog import AGENT_IDS
from ai_company.provider_dispatch import (
    PROVIDER_IDS,
    ProviderDispatchPolicyError,
    ProviderDispatchPolicyLedger,
)


ACTOR = "provider-policy-owner"


def configure(ledger, **overrides):
    values = {
        "enabled": True,
        "allowed_models": ["gpt-test-1"],
        "allowed_agent_ids": ["research", "critic"],
        "allowed_data_classes": ["public_business_information"],
        "max_input_tokens_per_call": 80_000,
        "max_output_tokens_per_call": 4_000,
        "billing_limits_confirmed": True,
        "data_sharing_review_confirmed": True,
        "actor": ACTOR,
        "reason": "Owner reviewed the provider's data and billing policy.",
    }
    values.update(overrides)
    return ledger.configure_policy("openai", **values)


def test_every_supported_provider_starts_disabled_with_no_model_allowlist(tmp_path):
    ledger = ProviderDispatchPolicyLedger(str(tmp_path / "provider-policy.sqlite3"))

    policies = ledger.list_policies()
    assert {policy["provider_name"] for policy in policies} == PROVIDER_IDS
    assert len(policies) == len(PROVIDER_IDS)
    assert all(policy["enabled"] is False for policy in policies)
    assert all(policy["allowed_models"] == [] for policy in policies)
    assert all(policy["allowed_data_classes"] == [] for policy in policies)
    assert ledger.list_policies(enabled=True) == []


def test_owner_can_configure_allowlist_but_policy_is_not_dispatch_authority(tmp_path):
    ledger = ProviderDispatchPolicyLedger(str(tmp_path / "provider-policy.sqlite3"))
    configured = configure(ledger)

    assert configured["enabled"] is True
    assert configured["version"] == 2
    assert configured["allowed_models"] == ["gpt-test-1"]
    assert configured["allowed_agent_ids"] == ["critic", "research"]
    assert configured["allowed_data_classes"] == ["public_business_information"]

    result = ledger.evaluate(
        provider_name="openai",
        model_name="gpt-test-1",
        agent_id="research",
        data_classification="public_business_information",
        requested_input_tokens=10_000,
        requested_output_tokens=1000,
    )
    assert result["decision"] == "policy_eligible_pending_one_shot_approval_and_budget_reservation"
    assert result["one_shot_owner_approval_required"] is True
    assert result["vnd_budget_reservation_required"] is True
    assert result["provider_dispatch_enabled"] is False
    assert result["execution_enabled"] is False


def test_enabled_policy_requires_owner_billing_and_data_sharing_attestations(tmp_path):
    ledger = ProviderDispatchPolicyLedger(str(tmp_path / "provider-policy.sqlite3"))
    with pytest.raises(ProviderDispatchPolicyError, match="billing limits and data-sharing"):
        configure(ledger, billing_limits_confirmed=False)
    with pytest.raises(ProviderDispatchPolicyError, match="billing limits and data-sharing"):
        configure(ledger, data_sharing_review_confirmed=False)


def test_policy_rejects_sensitive_or_unclassified_data_even_when_owner_tries_to_allow_it(
    tmp_path,
):
    ledger = ProviderDispatchPolicyLedger(str(tmp_path / "provider-policy.sqlite3"))
    with pytest.raises(ProviderDispatchPolicyError, match="unsupported value"):
        configure(ledger, allowed_data_classes=["personal_or_sensitive"])
    with pytest.raises(ProviderDispatchPolicyError, match="unsupported value"):
        configure(ledger, allowed_data_classes=["confidential"])
    with pytest.raises(ProviderDispatchPolicyError, match="unsupported value"):
        configure(ledger, allowed_data_classes=["unclassified"])


def test_evaluate_rejects_unapproved_provider_model_agent_and_data(tmp_path):
    ledger = ProviderDispatchPolicyLedger(str(tmp_path / "provider-policy.sqlite3"))
    configure(ledger)

    with pytest.raises(ProviderDispatchPolicyError, match="disabled"):
        ledger.evaluate(
            provider_name="deepseek",
            model_name="deepseek-test",
            agent_id="research",
            data_classification="public_business_information",
            requested_input_tokens=100,
            requested_output_tokens=100,
        )
    with pytest.raises(ProviderDispatchPolicyError, match="not allowlisted"):
        ledger.evaluate(
            provider_name="openai",
            model_name="gpt-other",
            agent_id="research",
            data_classification="public_business_information",
            requested_input_tokens=100,
            requested_output_tokens=100,
        )
    with pytest.raises(ProviderDispatchPolicyError, match="not allowlisted"):
        ledger.evaluate(
            provider_name="openai",
            model_name="gpt-test-1",
            agent_id="implementer",
            data_classification="public_business_information",
            requested_input_tokens=100,
            requested_output_tokens=100,
        )
    with pytest.raises(ProviderDispatchPolicyError, match="Only public_business_information"):
        ledger.evaluate(
            provider_name="openai",
            model_name="gpt-test-1",
            agent_id="research",
            data_classification="unclassified",
            requested_input_tokens=100,
            requested_output_tokens=100,
        )


def test_evaluate_enforces_per_call_input_and_output_caps(tmp_path):
    ledger = ProviderDispatchPolicyLedger(str(tmp_path / "provider-policy.sqlite3"))
    configure(ledger)

    with pytest.raises(ProviderDispatchPolicyError, match="input tokens"):
        ledger.evaluate(
            provider_name="openai",
            model_name="gpt-test-1",
            agent_id="research",
            data_classification="public_business_information",
            requested_input_tokens=80_001,
            requested_output_tokens=100,
        )
    with pytest.raises(ProviderDispatchPolicyError, match="output tokens"):
        ledger.evaluate(
            provider_name="openai",
            model_name="gpt-test-1",
            agent_id="research",
            data_classification="public_business_information",
            requested_input_tokens=10,
            requested_output_tokens=4_001,
        )


def test_policy_audit_is_append_only_and_versioned(tmp_path):
    path = str(tmp_path / "provider-policy.sqlite3")
    ledger = ProviderDispatchPolicyLedger(path)
    configure(ledger)
    configure(
        ledger,
        allowed_models=["gpt-test-1", "gpt-test-2"],
        reason="Owner adds one more exact model after reviewing its limits.",
    )

    policy = ledger.get_policy("openai")
    events = ledger.list_events("openai")
    assert policy["version"] == 3
    assert [event["sequence"] for event in events] == [2, 1]
    assert all(event["event_type"] == "policy_configured" for event in events)

    conn = sqlite3.connect(path)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("UPDATE provider_dispatch_policy_events SET actor='tampered'")
    conn.rollback()
    conn.close()


def test_policy_requires_known_provider_and_registered_agent_ids(tmp_path):
    ledger = ProviderDispatchPolicyLedger(str(tmp_path / "provider-policy.sqlite3"))
    with pytest.raises(ProviderDispatchPolicyError, match="supported provider catalog"):
        ledger.configure_policy(
            "unknown_vendor",
            enabled=False,
            allowed_models=[],
            allowed_agent_ids=[],
            allowed_data_classes=[],
            max_input_tokens_per_call=0,
            max_output_tokens_per_call=0,
            billing_limits_confirmed=False,
            data_sharing_review_confirmed=False,
            actor=ACTOR,
            reason="Reject an unsupported provider before it enters the registry.",
        )
    with pytest.raises(ProviderDispatchPolicyError, match="unsupported value"):
        configure(ledger, allowed_agent_ids=["unknown_agent"])


def test_invalid_limits_and_boolean_as_integer_are_rejected(tmp_path):
    ledger = ProviderDispatchPolicyLedger(str(tmp_path / "provider-policy.sqlite3"))
    with pytest.raises(ProviderDispatchPolicyError, match="max_input_tokens_per_call"):
        configure(ledger, max_input_tokens_per_call=True)
    with pytest.raises(ProviderDispatchPolicyError, match="max_output_tokens_per_call"):
        configure(ledger, max_output_tokens_per_call=20_000)


def test_disabling_policy_revokes_eligibility_without_deleting_audit(tmp_path):
    ledger = ProviderDispatchPolicyLedger(str(tmp_path / "provider-policy.sqlite3"))
    configure(ledger)
    disabled = configure(
        ledger,
        enabled=False,
        allowed_models=[],
        allowed_agent_ids=[],
        allowed_data_classes=[],
        max_input_tokens_per_call=0,
        max_output_tokens_per_call=0,
        billing_limits_confirmed=False,
        data_sharing_review_confirmed=False,
        reason="Owner disables provider dispatch pending a policy re-review.",
    )

    assert disabled["enabled"] is False
    assert disabled["version"] == 3
    assert len(ledger.list_events("openai")) == 2
    with pytest.raises(ProviderDispatchPolicyError, match="disabled"):
        ledger.evaluate(
            provider_name="openai",
            model_name="gpt-test-1",
            agent_id="research",
            data_classification="public_business_information",
            requested_input_tokens=100,
            requested_output_tokens=100,
        )



def test_list_reservations_validates_and_accepts_exact_source_run_filter(tmp_path):
    ledger = ProviderDispatchPolicyLedger(str(tmp_path / "provider-dispatch-run-filter.sqlite3"))
    assert ledger.list_reservations(
        provider_name="openai",
        run_id="2a3f8f79-3d17-4c4b-9d9c-7b1d4d9e5a21",
        limit=5,
    ) == []

    with pytest.raises(ProviderDispatchPolicyError, match="run_id"):
        ledger.list_reservations(run_id="not-a-uuid")
