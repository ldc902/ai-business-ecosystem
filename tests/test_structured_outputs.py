import json

import pytest

from ai_company.structured_outputs import (
    CriticOutput,
    ExecutiveOutput,
    ResearchOutput,
    StructuredOutputError,
    StrategyOutput,
    evaluate_council_outputs,
    parse_agent_output,
)


def _research():
    return {
        "assessment": "The market need is unverified.",
        "customer_segment_hypotheses": ["Small online sellers"],
        "pain_hypotheses": ["Manual settlement work may be costly"],
        "alternative_hypotheses": ["Spreadsheets may be sufficient"],
        "buying_trigger_hypotheses": ["A repeated mismatch may prompt a search"],
        "willingness_to_pay_hypotheses": ["Willingness to pay is unknown"],
        "contrary_explanations": ["The workflow may be infrequent"],
        "validation_tests": ["Interview target sellers"],
        "assumptions": ["The task recurs monthly"],
        "evidence_gaps": ["No customer interviews were provided"],
        "claims_to_verify": ["Time spent on reconciliation"],
        "evidence_citations": [],
    }


def _strategy():
    return {
        "target_customer": "A narrow seller segment",
        "customer_job": "Reconcile settlement records",
        "proposed_offer": "An offline reconciliation pilot",
        "value_proposition": "Reduce manual checking",
        "pricing_hypothesis": "Test willingness to pay",
        "acquisition_channel": "Permission-based referrals",
        "validation_experiment": "Run structured interviews",
        "success_metrics": ["Qualified interviews"],
        "kill_criteria": ["No recurring pain"],
        "assumptions": ["The workflow is repeated"],
        "evidence_gaps": ["No paid commitments exist"],
        "evidence_citations": [],
    }


def _critic():
    return {
        "agreements": ["A small experiment is preferable"],
        "disagreements": ["Customer severity remains unknown"],
        "challenged_assumptions": ["Customers will pay for a new tool"],
        "failure_modes": ["Existing tools may be adequate"],
        "risk_controls": ["Keep early testing offline"],
        "falsifiable_tests": ["Compare current workflow time"],
        "kill_criteria": ["No demonstrated willingness to pay"],
        "evidence_gaps": ["No real customer evidence"],
        "evidence_citations": [],
    }


def _executive():
    return {
        "decision": "validate",
        "rationale": "Collect evidence before building",
        "agreements": ["Keep the next test reversible"],
        "disagreements": ["The initial segment is not proven"],
        "assumptions": ["A recurring workflow may exist"],
        "evidence_gaps": ["No interviews or paid commitments"],
        "next_actions": ["Interview target customers"],
        "success_metrics": ["Qualified interviews", "Paid-pilot intent"],
        "kill_criteria": ["No repeated pain"],
        "evidence_citations": [],
    }


@pytest.mark.parametrize(
    ("role", "payload", "expected"),
    [
        ("research", _research, ResearchOutput),
        ("research_secondary", _research, ResearchOutput),
        ("strategy", _strategy, StrategyOutput),
        ("critic", _critic, CriticOutput),
        ("executive", _executive, ExecutiveOutput),
    ],
)
def test_each_role_parses_its_strict_json_contract(role, payload, expected):
    parsed = parse_agent_output(role, json.dumps(payload(), ensure_ascii=False))
    assert isinstance(parsed, expected)


@pytest.mark.parametrize(
    ("role", "raw", "code"),
    [
        ("research", "not json", "invalid_json_object"),
        ("research", "[]", "top_level_object_required"),
        ("research", '{"assessment":"a","assessment":"b"}', "invalid_json_object"),
        ("research", chr(96) * 3 + "json" + chr(10) + "{}" + chr(10) + chr(96) * 3, "invalid_json_object"),
        ("executive", json.dumps({**_executive(), "decision": "spend"}), "schema_validation_failed"),
        ("strategy", json.dumps({**_strategy(), "unexpected": "field"}), "schema_validation_failed"),
        ("critic", json.dumps({**_critic(), "failure_modes": []}), "schema_validation_failed"),
    ],
)
def test_parser_rejects_malformed_or_schema_invalid_outputs(role, raw, code):
    with pytest.raises(StructuredOutputError) as exc:
        parse_agent_output(role, raw)
    assert exc.value.code == code
    assert raw not in str(exc.value)


def test_parser_rejects_output_above_byte_limit():
    raw = json.dumps({**_research(), "assessment": "x" * 40_000})
    with pytest.raises(StructuredOutputError) as exc:
        parse_agent_output("research", raw)
    assert exc.value.code == "output_too_large"


def test_parser_rejects_unknown_role_and_non_finite_numbers():
    with pytest.raises(StructuredOutputError, match="unknown_role"):
        parse_agent_output("planner", "{}")
    with pytest.raises(StructuredOutputError) as exc:
        parse_agent_output("research", '{"assessment":NaN}')
    assert exc.value.code == "invalid_json_object"


def test_evaluator_reports_structural_coverage_without_claiming_truth():
    outputs = {
        "research": _research(),
        "strategy": _strategy(),
        "critic": _critic(),
        "executive": _executive(),
        "research_secondary": _research(),
    }
    result = evaluate_council_outputs(outputs)
    assert result["status"] == "structurally_complete"
    assert result["structural_readiness_score"] == 100
    assert result["optional_secondary_present"] is True
    assert result["evidence_verified_by_evaluator"] is False
    assert result["external_actions_authorized"] is False
    assert "not_factual_accuracy" in result["scope"]


def test_evaluator_flags_missing_required_role_and_bad_schema():
    result = evaluate_council_outputs(
        {
            "research": _research(),
            "strategy": _strategy(),
            "critic": {"unexpected": "invalid"},
        }
    )
    assert result["status"] == "needs_review"
    assert result["checks"]["required_roles_present"] is False
    assert result["checks"]["required_schemas_valid"] is False
    assert result["invalid_roles"] == ["critic"]
    assert result["evidence_verified_by_evaluator"] is False

@pytest.mark.parametrize(
    ("citation", "code"),
    [
        ({
            "claim_id": "not-a-uuid",
            "evidence_id": "00000000-0000-4000-8000-000000000001",
            "relationship": "supports",
            "excerpt": "The source contains a sufficiently long exact quotation."
        }, "schema_validation_failed"),
        ({
            "claim_id": "00000000-0000-4000-8000-000000000001",
            "evidence_id": "00000000-0000-4000-8000-000000000002",
            "relationship": "agrees",
            "excerpt": "The source contains a sufficiently long exact quotation."
        }, "schema_validation_failed"),
        ({
            "claim_id": "00000000-0000-4000-8000-000000000001",
            "evidence_id": "00000000-0000-4000-8000-000000000002",
            "relationship": "supports",
            "excerpt": "too short"
        }, "schema_validation_failed"),
    ],
)
def test_parser_rejects_malformed_evidence_citations(citation, code):
    payload = _research()
    payload["evidence_citations"] = [citation]
    with pytest.raises(StructuredOutputError) as exc:
        parse_agent_output("research", json.dumps(payload))
    assert exc.value.code == code


def test_parser_bounds_number_of_evidence_citations():
    payload = _research()
    citation = {
        "claim_id": "00000000-0000-4000-8000-000000000001",
        "evidence_id": "00000000-0000-4000-8000-000000000002",
        "relationship": "supports",
        "excerpt": "The source contains a sufficiently long exact quotation."
    }
    payload["evidence_citations"] = [citation] * 13
    with pytest.raises(StructuredOutputError) as exc:
        parse_agent_output("research", json.dumps(payload))
    assert exc.value.code == "schema_validation_failed"


def test_structured_prompt_requires_empty_or_exact_evidence_citations():
    from ai_company.structured_outputs import structured_output_instruction

    prompt = structured_output_instruction("research")
    assert "evidence_citations" in prompt
    assert "verbatim excerpt" in prompt
    assert "do not prove semantic" in prompt.lower()

