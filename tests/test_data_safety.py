import pytest

from ai_company.data_safety import (
    LiveModelDataSharingDisabled,
    SensitiveDataDetected,
    assert_safe_provider_egress,
    prepare_task_input,
)


def test_demo_mode_redacts_personal_credentials_and_financial_identifiers():
    objective = (
        "Review seller settlement for seller@example.com, phone +84912345678, "
        "CCCD 012345678901, STK: 123456789012, card 4111111111111111, "
        "GROQ_API_KEY=abcdef1234567890, Bearer abcdefghijklmnop, "
        "and sk-abcdefghijklmnopqrstuvwxyz123456."
    )

    safe = prepare_task_input(
        objective,
        ["Contact seller@example.com only after consent."],
        demo_mode=True,
        allow_live_model_data_sharing=False,
    )

    combined = safe.objective + " " + " ".join(safe.constraints)
    assert "seller@example.com" not in combined
    assert "+84912345678" not in combined
    assert "012345678901" not in combined
    assert "123456789012" not in combined
    assert "4111111111111111" not in combined
    assert "abcdef1234567890" not in combined
    assert "abcdefghijklmnop" not in combined
    assert "sk-abcdefghijklmnopqrstuvwxyz123456" not in combined
    assert "[REDACTED_EMAIL]" in combined
    assert "[REDACTED_PHONE]" in combined
    assert "[REDACTED_IDENTITY_NUMBER]" in combined
    assert "[REDACTED_BANK_ACCOUNT]" in combined
    assert "[REDACTED_CARD_NUMBER]" in combined
    assert "[REDACTED_CREDENTIAL]" in combined
    assert set(safe.data_categories) == {
        "personal_data",
        "credentials",
        "financial_identifiers",
    }
    assert safe.redacted_counts["personal_data"] >= 3
    assert safe.redacted_counts["credentials"] >= 3
    assert safe.redacted_counts["financial_identifiers"] >= 2
    assert safe.demo_mode is True


def test_live_sharing_requires_explicit_global_opt_in():
    with pytest.raises(LiveModelDataSharingDisabled):
        prepare_task_input(
            "Validate an ordinary software service for small online sellers.",
            [],
            demo_mode=False,
            allow_live_model_data_sharing=False,
        )


def test_live_mode_blocks_detected_personal_data_even_after_opt_in():
    private_email = "private-seller@example.com"
    with pytest.raises(SensitiveDataDetected) as caught:
        prepare_task_input(
            f"Research a seller workflow for {private_email}.",
            [],
            demo_mode=False,
            allow_live_model_data_sharing=True,
        )

    assert "personal_data" in caught.value.categories
    assert private_email not in str(caught.value)


def test_live_mode_blocks_detected_credentials_and_financial_identifiers():
    cases = [
        ("Provider key: OPENAI_API_KEY=sk-abcdefghijklmnopqrstuvwx", "credentials"),
        ("Payment provider: STRIPE_SECRET_KEY=secret-abcdefghijklmnop", "credentials"),
        ("Transfer to bank account: 123456789012", "financial_identifiers"),
        ("Card number 4111111111111111", "financial_identifiers"),
    ]
    for objective, category in cases:
        with pytest.raises(SensitiveDataDetected) as caught:
            prepare_task_input(
                objective,
                [],
                demo_mode=False,
                allow_live_model_data_sharing=True,
            )
        assert category in caught.value.categories
        assert objective not in str(caught.value)


def test_safe_business_context_can_pass_live_gate_after_explicit_opt_in():
    result = prepare_task_input(
        "Test whether online merchants will pay for a settlement reconciliation service.",
        ["Do not access private seller accounts", "Use public source evidence only"],
        demo_mode=False,
        allow_live_model_data_sharing=True,
    )

    assert result.objective.startswith("Test whether")
    assert result.constraints[0] == "Do not access private seller accounts"
    assert result.data_categories == ("general_business_context",)
    assert result.redacted_counts == {}
    assert result.demo_mode is False


def test_provider_handoff_blocks_sensitive_output_without_echoing_its_value():
    response = "The seller contact is owner@example.com and the access token is abcdefghijklmnop."
    with pytest.raises(SensitiveDataDetected) as caught:
        assert_safe_provider_egress(response)

    assert "personal_data" in caught.value.categories
    assert "credentials" in caught.value.categories
    assert "owner@example.com" not in str(caught.value)
    assert "abcdefghijklmnop" not in str(caught.value)


def test_safe_provider_handoff_is_accepted():
    assert_safe_provider_egress(
        "The second analyst disagrees about acquisition cost; test with a paid pilot."
    )


@pytest.mark.parametrize(
    ("objective", "constraints"),
    [
        ("", []),
        ("x" * 5001, []),
        ("A valid objective for a small service.", "not a list"),
        ("A valid objective for a small service.", ["x"] * 21),
        ("A valid objective for a small service.", ["x" * 501]),
    ],
)
def test_task_data_bounds_are_enforced(objective, constraints):
    with pytest.raises(ValueError):
        prepare_task_input(
            objective,
            constraints,
            demo_mode=True,
            allow_live_model_data_sharing=False,
        )


def test_data_policy_mode_flags_must_be_booleans():
    with pytest.raises(ValueError, match="booleans"):
        prepare_task_input(
            "Validate a software workflow",
            [],
            demo_mode="true",
            allow_live_model_data_sharing=False,
        )
