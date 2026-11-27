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
