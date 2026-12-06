import hashlib
from datetime import timezone, datetime

import pytest

from ai_company.privacy import (
    ProviderDataPolicyError,
    inspect_provider_texts,
    require_provider_safe_texts,
    validate_review_data_policy,
)


@pytest.mark.parametrize(
    ("value", "category"),
    [
        ("Contact me at seller@example.com", "email_address"),
        ("Phone: +84901234567", "vietnamese_phone_number"),
        ("API_KEY=sk-examplecredential123456789", "credential_assignment"),
        ("Authorization: abcdefghijklmnopqrstuvwxyz123456", "credential_assignment"),
        ("Bearer abcdefghijklmnopqrstuvwxyz123456", "bearer_credential"),
        ("CCCD 079123456789", "identity_document_number"),
        ("bank account number 123456789012", "bank_account_number"),
        ("ghp_123456789012345678901234567890", "known_secret_prefix"),
    ],
)
def test_common_sensitive_patterns_are_detected_without_returning_values(value, category):
    inspection = inspect_provider_texts([value])
    assert inspection.allowed is False
    assert inspection.finding_counts[category] >= 1
    with pytest.raises(ProviderDataPolicyError) as exc:
        require_provider_safe_texts([value])
    assert category in exc.value.categories
    assert value not in str(exc.value)


def test_safe_general_business_text_passes_common_pattern_screen():
    inspection = require_provider_safe_texts(
        [
            "Evaluate public seller settlement documentation and public SaaS pricing.",
            "Do not use real seller files or personal data.",
        ]
    )
    assert inspection.allowed is True
    assert inspection.categories == ()


@pytest.mark.parametrize(
    ("scope", "consent", "expected_category"),
    [
        ("unclassified", False, "public_data_attestation_required"),
        ("confidential", True, "public_data_attestation_required"),
        ("personal_or_sensitive", True, "public_data_attestation_required"),
        ("public_business_information", False, "provider_sharing_consent_required"),
    ],
)
def test_live_review_requires_public_attestation_and_explicit_provider_consent(
    scope,
    consent,
    expected_category,
):
    with pytest.raises(ProviderDataPolicyError) as exc:
        validate_review_data_policy(
            "Research public pricing for a software product.",
            [],
            demo_mode=False,
            data_scope=scope,
            provider_sharing_consent=consent,
        )
    assert expected_category in exc.value.categories


def test_live_review_accepts_only_screened_public_data_with_explicit_consent():
    inspection = validate_review_data_policy(
        "Compare public pricing pages for seller accounting software.",
        ["Use no private data or seller exports."],
        demo_mode=False,
        data_scope="public_business_information",
        provider_sharing_consent=True,
    )
    assert inspection.allowed is True


def test_demo_mode_still_blocks_common_pii_before_local_persistence():
    with pytest.raises(ProviderDataPolicyError, match="email_address"):
        validate_review_data_policy(
            "Research an idea for seller@example.com",
            [],
            demo_mode=True,
            data_scope="unclassified",
            provider_sharing_consent=False,
        )


def test_demo_mode_does_not_require_provider_consent_for_safe_text():
    inspection = validate_review_data_policy(
        "Explore a small public-information software idea.",
        [],
        demo_mode=True,
        data_scope="unclassified",
        provider_sharing_consent=False,
    )
    assert inspection.allowed is True


def test_inspection_input_bounds_and_types_are_enforced():
    with pytest.raises(TypeError):
        inspect_provider_texts("a single string, not a sequence")
    with pytest.raises(TypeError):
        inspect_provider_texts([object()])
    with pytest.raises(ValueError, match="20,000"):
        inspect_provider_texts(["x" * 20_001])


def test_unclassified_policy_does_not_imply_automatic_pii_detection():
    # This limitation is intentionally documented: absence of known patterns is not proof.
    assert inspect_provider_texts(["A person's name and street address"]).allowed is True



@pytest.mark.parametrize(
    ("value", "category"),
    [
        ("OPENAI_API_KEY=sk-abcdefghijklmnopqrstuvwx", "credential_assignment"),
        ("GROQ_API_KEY=gsk_abcdefghijklmnopqrstuvwx", "credential_assignment"),
        ("STRIPE_SECRET_KEY=secret_abcdefghijklmnop", "credential_assignment"),
        ("AWS_SECRET_ACCESS_KEY=abcdefghijklmnop123456", "credential_assignment"),
        ("GITHUB_TOKEN=ghp_123456789012345678901234567890", "credential_assignment"),
    ],
)
def test_provider_prefixed_environment_secrets_are_detected(value, category):
    inspection = inspect_provider_texts([value])
    assert inspection.allowed is False
    assert inspection.finding_counts[category] >= 1
    with pytest.raises(ProviderDataPolicyError) as exc:
        require_provider_safe_texts([value])
    assert category in exc.value.categories
    assert value not in str(exc.value)


@pytest.mark.parametrize(
    "value",
    [
        "STK: 0123456789012345",
        "Số tài khoản: 123456789012",
        "So tai khoan: 123456789012",
        "Bank account number 123456789012",
    ],
)
def test_vietnamese_and_english_bank_account_labels_are_detected(value):
    inspection = inspect_provider_texts([value])
    assert inspection.allowed is False
    assert inspection.finding_counts["bank_account_number"] >= 1


def test_luhn_valid_payment_card_is_detected_but_invalid_candidate_is_not():
    valid = inspect_provider_texts(["Payment card 4111 1111 1111 1111"])
    invalid = inspect_provider_texts(["Reference number 4111 1111 1111 1112"])

    assert valid.allowed is False
    assert valid.finding_counts["payment_card_number"] == 1
    assert invalid.allowed is True
    assert invalid.finding_counts == {}


def test_uuid_identifiers_do_not_trigger_luhn_card_detection():
    # This UUID contains a digit/hyphen subsequence that passes Luhn by coincidence.
    inspection = inspect_provider_texts(
        ['{"claim_id":"18740620-8090-4783-8971-ff36125c540a"}']
    )

    assert inspection.allowed is True
    assert inspection.finding_counts == {}


def test_uuid_identifiers_do_not_trigger_vietnamese_phone_detection():
    # Hex-only UUID groups can contain a decimal run that resembles a local phone number.
    identifier = "00000000-0000-4000-8000-0912345678ab"
    inspection = inspect_provider_texts([f"Source evidence ID: {identifier}"])

    assert inspection.allowed is True
    assert inspection.finding_counts == {}

    # A real phone number adjacent to the same UUID must still be detected.
    mixed = inspect_provider_texts(
        [f"Source evidence ID: {identifier}; contact phone: 0912345678"]
    )
    assert mixed.allowed is False
    assert mixed.finding_counts["vietnamese_phone_number"] == 1


def test_combined_sensitive_categories_are_reported_without_matched_values():
    value = (
        "OPENAI_API_KEY=sk-abcdefghijklmnopqrstuvwx; "
        "STK: 12345678901234; card 4111111111111111; contact seller@example.com."
    )
    with pytest.raises(ProviderDataPolicyError) as exc:
        require_provider_safe_texts([value])

    assert set(exc.value.categories) == {
        "credential_assignment",
        "known_secret_prefix",
        "bank_account_number",
        "payment_card_number",
        "email_address",
    }
    assert value not in str(exc.value)


def test_canonical_sha_digests_do_not_trigger_phone_or_card_detection():
    sha1_with_phone_like_digits = hashlib.sha1(b"stage98-sha1-test-145").hexdigest()
    sha256_with_phone_like_digits = hashlib.sha256(b"stage98-test-digest-296").hexdigest()
    sha256_with_card_like_digits = hashlib.sha256(b"stage98-test-digest-40").hexdigest()

    assert len(sha1_with_phone_like_digits) == 40
    assert len(sha256_with_phone_like_digits) == 64
    assert len(sha256_with_card_like_digits) == 64

    for digest in (
        sha1_with_phone_like_digits,
        sha256_with_phone_like_digits,
        sha256_with_card_like_digits,
    ):
        inspection = inspect_provider_texts([f"Source evidence digest: {digest}"])
        assert inspection.allowed is True
        assert inspection.finding_counts == {}


def test_real_phone_and_card_adjacent_to_sha_digests_are_still_detected():
    digest = hashlib.sha256(b"stage98-test-digest-296").hexdigest()
    phone = inspect_provider_texts([f"Source digest: {digest}; contact phone: 0912345678"])
    card = inspect_provider_texts([f"Source digest: {digest}; payment card: 4111 1111 1111 1111"])

    assert phone.allowed is False
    assert phone.finding_counts["vietnamese_phone_number"] == 1
    assert card.allowed is False
    assert card.finding_counts["payment_card_number"] == 1


def test_hex_digest_exclusion_does_not_suppress_plain_numeric_values():
    numeric = "0912345678901234567890123456789012345678"
    inspection = inspect_provider_texts([numeric])

    assert inspection.allowed is False
    assert inspection.finding_counts["vietnamese_phone_number"] >= 1
