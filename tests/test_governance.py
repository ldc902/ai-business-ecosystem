import pytest

from ai_company.governance import (
    ActionClass,
    ApprovalRequired,
    authorize_action,
    classify_action,
)


def test_internal_analysis_is_allowed():
    authorize_action(ActionClass.INTERNAL_ANALYSIS)


def test_financial_action_requires_explicit_approval():
    with pytest.raises(ApprovalRequired):
        authorize_action(ActionClass.FINANCIAL)


def test_boolean_is_not_accepted_as_approval_evidence():
    with pytest.raises(TypeError):
        authorize_action(ActionClass.FINANCIAL, explicitly_approved=True)


def test_unknown_action_defaults_to_security_sensitive():
    assert classify_action("some_unrecognized_action") == ActionClass.SECURITY_SENSITIVE



def test_paid_service_is_classified_as_financial():
    assert classify_action("purchase_service") == ActionClass.FINANCIAL


def test_outbound_message_is_classified_as_external_write():
    assert classify_action("send_dm") == ActionClass.EXTERNAL_WRITE



def test_public_source_fetch_is_classified_as_external_read():
    assert classify_action("fetch_public_source") == ActionClass.EXTERNAL_READ
