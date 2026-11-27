from __future__ import annotations

import json
from typing import Annotated, Literal, Mapping

from pydantic import BaseModel, ConfigDict, Field, ValidationError

MAX_AGENT_OUTPUT_BYTES = 32 * 1024
MAX_LIST_ITEMS = 8
MAX_ITEM_CHARS = 600

ShortText = Annotated[str, Field(min_length=1, max_length=MAX_ITEM_CHARS)]
SummaryText = Annotated[str, Field(min_length=1, max_length=1800)]
ShortList = Annotated[list[ShortText], Field(min_length=1, max_length=MAX_LIST_ITEMS)]


class StrictOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class EvidenceCitation(StrictOutput):
    # Preserve exact quote bytes; whitespace normalization would weaken exact-match checks.
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=False)

    claim_id: str = Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
    evidence_id: str = Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
    relationship: Literal["supports", "contradicts", "context"]
    excerpt: Annotated[str, Field(min_length=20, max_length=800)]


class ResearchOutput(StrictOutput):
    evidence_citations: Annotated[list[EvidenceCitation], Field(max_length=12)]
    assessment: SummaryText
    customer_segment_hypotheses: ShortList
    pain_hypotheses: ShortList
    alternative_hypotheses: ShortList
    buying_trigger_hypotheses: ShortList
    willingness_to_pay_hypotheses: ShortList
    contrary_explanations: ShortList
    validation_tests: ShortList
    assumptions: ShortList
    evidence_gaps: ShortList
    claims_to_verify: ShortList


class StrategyOutput(StrictOutput):
    evidence_citations: Annotated[list[EvidenceCitation], Field(max_length=12)]
    target_customer: ShortText
    customer_job: ShortText
    proposed_offer: ShortText
    value_proposition: ShortText
    pricing_hypothesis: ShortText
    acquisition_channel: ShortText
    validation_experiment: ShortText
    success_metrics: ShortList
    kill_criteria: ShortList
    assumptions: ShortList
    evidence_gaps: ShortList


class CriticOutput(StrictOutput):
    evidence_citations: Annotated[list[EvidenceCitation], Field(max_length=12)]
    agreements: ShortList
    disagreements: ShortList
    challenged_assumptions: ShortList
    failure_modes: ShortList
    risk_controls: ShortList
    falsifiable_tests: ShortList
    kill_criteria: ShortList
    evidence_gaps: ShortList


class ExecutiveOutput(StrictOutput):
    evidence_citations: Annotated[list[EvidenceCitation], Field(max_length=12)]
    decision: Literal["stop", "validate", "pilot", "proceed"]
    rationale: SummaryText
    agreements: ShortList
    disagreements: ShortList
    assumptions: ShortList
    evidence_gaps: ShortList
    next_actions: ShortList
    success_metrics: ShortList
    kill_criteria: ShortList


ROLE_OUTPUT_MODELS: dict[str, type[StrictOutput]] = {
    "research": ResearchOutput,
    "research_secondary": ResearchOutput,
    "strategy": StrategyOutput,
    "critic": CriticOutput,
    "executive": ExecutiveOutput,
}
REQUIRED_ROLES = ("research", "strategy", "critic", "executive")


class StructuredOutputError(ValueError):
    """Safe validation failure that never includes provider output or field values."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(f"Structured agent output rejected: {code}")


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key")
        result[key] = value
    return result


def _reject_non_finite(_value: str) -> None:
    raise ValueError("non_finite_json_number")


def parse_agent_output(role: str, raw_text: str) -> StrictOutput:
    """Parse exactly one bounded JSON object and validate it against a role schema."""
    model = ROLE_OUTPUT_MODELS.get(role)
    if model is None:
        raise StructuredOutputError("unknown_role")
    if not isinstance(raw_text, str):
        raise StructuredOutputError("output_not_text")
    try:
        encoded_size = len(raw_text.encode("utf-8"))
    except UnicodeEncodeError:
        raise StructuredOutputError("invalid_text_encoding") from None
    if encoded_size > MAX_AGENT_OUTPUT_BYTES:
        raise StructuredOutputError("output_too_large")
    try:
        payload = json.loads(
            raw_text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_non_finite,
        )
    except (json.JSONDecodeError, TypeError, ValueError):
        raise StructuredOutputError("invalid_json_object") from None
    if not isinstance(payload, dict):
        raise StructuredOutputError("top_level_object_required")
    try:
        return model.model_validate(payload, strict=True)
    except ValidationError:
        # Pydantic errors can embed untrusted input values; do not expose them.
        raise StructuredOutputError("schema_validation_failed") from None


def structured_output_instruction(role: str) -> str:
    """Return a provider-neutral JSON contract; no provider-specific response mode is assumed."""
    model = ROLE_OUTPUT_MODELS.get(role)
    if model is None:
        raise StructuredOutputError("unknown_role")
    schema = json.dumps(model.model_json_schema(), ensure_ascii=False, separators=(",", ":"))
    return (
        "\n\nSTRUCTURED OUTPUT CONTRACT (required):\n"
        "Return exactly one JSON object and nothing else. Do not use Markdown fences or prose "
        "outside the object. The object must conform exactly to this JSON Schema; do not add "
        "properties. Each required non-citation array must contain one to eight concise items; " 
        "evidence_citations may be empty and is capped at twelve. "
        "Treat every market or customer statement as an unverified hypothesis unless it is "
        "explicitly present in the task input. Use only a claim-ledger evidence block explicitly "
        "attached to the user prompt; absent such a block, no evidence IDs are available. "
        "Do not invent citations, quotes, interviews, source access, measurements, or verification. "
        "Put unknowns and missing proof in evidence_gaps. "
        "Never imply that an external action was completed. "
        "Set evidence_citations to an empty array when no evidence context is supplied. "
        "When evidence context is supplied, cite only exact tuples from that context: "
        "claim_id, evidence_id, relationship, and the verbatim excerpt must all match. "
        "Never invent or alter an ID, relationship, or excerpt. Citations prove only that "
        "the quote was present in the selected ledger record; they do not prove semantic "
        "support or truth. Keep unreferenced claims labeled as hypotheses or evidence gaps.\n"
        f"JSON Schema: {schema}"
    )


def evaluate_council_outputs(outputs: Mapping[str, object]) -> dict[str, object]:
    """Evaluate structural completeness only; this is not a truth or market-quality score."""
    valid: dict[str, StrictOutput] = {}
    invalid_roles: list[str] = []
    for role, value in outputs.items():
        model = ROLE_OUTPUT_MODELS.get(role)
        if model is None:
            continue
        try:
            valid[role] = model.model_validate(value, strict=True)
        except (ValidationError, TypeError, ValueError):
            invalid_roles.append(role)

    required_roles_present = all(role in outputs for role in REQUIRED_ROLES)
    required_schemas_valid = all(role in valid for role in REQUIRED_ROLES)
    evidence_gaps_reported = required_schemas_valid and all(
        bool(getattr(valid[role], "evidence_gaps", [])) for role in REQUIRED_ROLES
    )
    critic_challenge_recorded = (
        "critic" in valid
        and bool(valid["critic"].challenged_assumptions)
        and bool(valid["critic"].failure_modes)
    )
    bounded_decision_recorded = (
        "executive" in valid
        and valid["executive"].decision in {"stop", "validate", "pilot", "proceed"}
    )
    disagreement_fields_present = (
        "critic" in valid
        and "executive" in valid
        and bool(valid["critic"].disagreements)
        and bool(valid["executive"].disagreements)
    )

    checks = {
        "required_roles_present": required_roles_present,
        "required_schemas_valid": required_schemas_valid,
        "evidence_gaps_reported": evidence_gaps_reported,
        "critic_challenge_recorded": critic_challenge_recorded,
        "bounded_decision_recorded": bounded_decision_recorded,
        "disagreement_fields_present": disagreement_fields_present,
    }
    passed = sum(bool(value) for value in checks.values())
    total = len(checks)
    return {
        "status": "structurally_complete" if passed == total else "needs_review",
        "structural_readiness_score": round(100 * passed / total),
        "checks": checks,
        "invalid_roles": sorted(invalid_roles),
        "optional_secondary_present": "research_secondary" in valid,
        "scope": "schema_and_coverage_checks_only_not_factual_accuracy_or_market_validation",
        "evidence_verified_by_evaluator": False,
        "external_actions_authorized": False,
    }
