import json

import pytest

from ai_company.structured_outputs import (
    MAX_ESTIMATED_TEST_BUDGET_VND,
    SCHEMA_VERSION,
    StructuredOutputError,
    output_contract_instructions,
    validate_agent_output,
)


def _valid_payload(role):
    samples = {
        "research": {
            "customer_pain_hypotheses": ["Primary view: sellers may spend time reconciling payouts."],
            "alternative_solutions": ["Manual spreadsheets"],
            "buying_trigger_hypotheses": ["A payout discrepancy may trigger a search."],
            "pricing_hypotheses": ["Test a small monthly price; willingness to pay is unknown."],
            "risks": ["The problem may be infrequent."],
            "evidence_gaps": ["No seller interviews or paid-pilot evidence."],
            "falsification_tests": ["Ask sellers to demonstrate their current workflow."],
        },
        "research_secondary": {
            "counterhypotheses": ["Independent view: existing tools may already solve the problem."],
            "missing_segments": ["High-volume and low-volume sellers may differ."],
            "distribution_risks": ["The target segment may be costly to reach."],
            "failure_modes": ["Marketplace format changes may break automation."],
            "evidence_gaps": ["No independent observed customer behavior."],
            "falsification_tests": ["Ask what tool a seller would replace."],
        },
        "strategy": {
            "target_customer_hypothesis": "Small online sellers.",
            "job_to_be_done": "Reconcile marketplace payouts.",
            "value_proposition": "Reduce time spent matching settlement lines.",
            "initial_offer": "A supervised review of one sanitized example.",
            "pricing_hypothesis": "Test willingness to pay after measuring time saved.",
            "acquisition_channel": "Seller communities.",
            "validation_experiment": "Interview sellers before offering a paid pilot.",
            "estimated_test_budget_vnd": 0,
            "success_metrics": ["Paid-pilot conversion"],
            "kill_criteria": ["Stop if customers will not pay."],
        },
        "critic": {
            "agreements": ["A narrow pilot is reversible."],
            "disagreements": ["Demand remains unproven."],
            "unsupported_assumptions": ["Sellers will share usable exports."],
            "risks": ["Privacy and support costs may be high."],
            "falsifiable_tests": ["Observe the existing workflow."],
            "kill_criteria": ["Stop if existing tools solve the problem."],
        },
        "executive": {
            "decision": "validate",
            "rationale": "Only a small validation experiment is justified.",
            "agreements": ["Start with a narrow segment."],
            "disagreements": ["Urgency and willingness to pay are unresolved."],
            "assumptions": ["Some sellers may have repeated reconciliation friction."],
            "evidence_gaps": ["No interviews or paid-pilot evidence."],
            "next_actions": ["Interview sellers", "Measure time spent"],
            "success_metrics": ["Paid-pilot conversion"],
            "kill_criteria": ["Stop if the problem is not costly or frequent."],
            "estimated_test_budget_vnd": 0,
        },
    }
    return samples[role]


@pytest.mark.parametrize(
    "role",
    ["research", "research_secondary", "strategy", "critic", "executive"],
)
def test_every_council_role_has_a_validated_structured_contract(role):
    payload = _valid_payload(role)
    result = validate_agent_output(
        role,
        json.dumps(payload, ensure_ascii=False, sort_keys=True),
    )

    assert result.role == role
    assert result.payload == payload
    assert result.quality_assessment["schema_version"] == SCHEMA_VERSION
    assert result.quality_assessment["status"] == "structurally_validated"
    assert result.quality_assessment["all_required_fields_present"] is True
    assert result.quality_assessment["all_required_arrays_non_empty"] is True
    assert result.quality_assessment["factual_accuracy_assessed"] is False
    assert result.quality_assessment["market_demand_verified"] is False
    assert "score" not in result.quality_assessment


@pytest.mark.parametrize(
    "role",
    ["research", "research_secondary", "strategy", "critic", "executive"],
)
def test_contract_instructions_require_json_without_markdown_or_extra_fields(role):
    instructions = output_contract_instructions(role)
    assert "Return exactly one valid JSON object" in instructions
    assert "Do not use Markdown fences" in instructions
    assert "additional_fields" in instructions
    assert "forbidden" in instructions
    if role in {"strategy", "executive"}:
        assert "estimated_test_budget_vnd" in instructions


def test_invalid_json_and_markdown_wrappers_are_rejected():
    with pytest.raises(StructuredOutputError) as invalid:
        validate_agent_output("research", "{not json}")
    assert invalid.value.code == "invalid_json"

    fence = chr(96) * 3
    with pytest.raises(StructuredOutputError) as markdown:
        validate_agent_output("research", fence + "json\n{}\n" + fence)
    assert markdown.value.code == "invalid_json"


def test_duplicate_json_keys_are_rejected():
    with pytest.raises(StructuredOutputError) as caught:
        validate_agent_output("research", '{"a":1,"a":2}')
    assert caught.value.code == "invalid_json"


def test_non_object_top_level_output_is_rejected():
    with pytest.raises(StructuredOutputError) as caught:
        validate_agent_output("research", "[]")
    assert caught.value.code == "top_level_must_be_object"


def test_missing_and_additional_fields_are_rejected():
    payload = _valid_payload("research")
    payload.pop("evidence_gaps")
    with pytest.raises(StructuredOutputError) as missing:
        validate_agent_output("research", json.dumps(payload))
    assert missing.value.code == "schema_fields_mismatch"

    payload = _valid_payload("research")
    payload["fabricated_citations"] = ["made up"]
    with pytest.raises(StructuredOutputError) as extra:
        validate_agent_output("research", json.dumps(payload))
    assert extra.value.code == "schema_fields_mismatch"


def test_empty_required_array_and_duplicate_items_are_rejected():
    payload = _valid_payload("research")
    payload["evidence_gaps"] = []
    with pytest.raises(StructuredOutputError) as empty:
        validate_agent_output("research", json.dumps(payload))
    assert empty.value.code == "invalid_array_field_evidence_gaps"

    payload = _valid_payload("research")
    payload["risks"] = ["Same risk", " same   risk "]
    with pytest.raises(StructuredOutputError) as duplicate:
        validate_agent_output("research", json.dumps(payload))
    assert duplicate.value.code == "duplicate_array_item_risks"


def test_array_size_item_length_and_control_character_limits_are_enforced():
    payload = _valid_payload("critic")
    payload["risks"] = ["risk"] * 9
    with pytest.raises(StructuredOutputError):
        validate_agent_output("critic", json.dumps(payload))

    payload = _valid_payload("critic")
    payload["risks"] = ["x" * 701]
    with pytest.raises(StructuredOutputError):
        validate_agent_output("critic", json.dumps(payload))

    payload = _valid_payload("critic")
    payload["risks"] = ["risk\u0001detail"]
    with pytest.raises(StructuredOutputError):
        validate_agent_output("critic", json.dumps(payload))


@pytest.mark.parametrize(
    "budget",
    [True, False, -1, MAX_ESTIMATED_TEST_BUDGET_VND + 1, 100.5, "1000"],
)
def test_budget_estimates_require_bounded_strict_integers(budget):
    payload = _valid_payload("strategy")
    payload["estimated_test_budget_vnd"] = budget
    with pytest.raises(StructuredOutputError) as caught:
        validate_agent_output("strategy", json.dumps(payload))
    assert caught.value.code == "invalid_budget_field_estimated_test_budget_vnd"


def test_executive_decision_must_be_one_of_three_bounded_actions():
    payload = _valid_payload("executive")
    payload["decision"] = "spend_money"
    with pytest.raises(StructuredOutputError) as caught:
        validate_agent_output("executive", json.dumps(payload))
    assert caught.value.code == "invalid_enum_field_decision"


def test_untrusted_non_finite_numbers_are_rejected():
    payload = _valid_payload("strategy")
    payload["estimated_test_budget_vnd"] = float("nan")
    with pytest.raises(StructuredOutputError) as caught:
        validate_agent_output("strategy", json.dumps(payload))
    assert caught.value.code == "invalid_json"


def test_role_and_output_size_bounds_are_rejected():
    with pytest.raises(StructuredOutputError) as unknown:
        validate_agent_output("publisher", "{}")
    assert unknown.value.code == "unknown_role"

    with pytest.raises(StructuredOutputError) as too_large:
        validate_agent_output("research", " " * 16_001)
    assert too_large.value.code == "output_too_large"


def test_estimated_budget_is_not_described_as_authorized_spend():
    instructions = output_contract_instructions("executive")
    assert "does not authorize spending" in instructions
