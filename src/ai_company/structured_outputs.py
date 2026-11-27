from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any


SCHEMA_VERSION = "1.0"
MAX_OUTPUT_CHARS = 16_000
MAX_STRING_CHARS = 700
MAX_ARRAY_ITEMS = 8
MAX_ESTIMATED_TEST_BUDGET_VND = 10_000_000

_TEXT_FIELDS: dict[str, tuple[str, ...]] = {
    "research": (),
    "research_secondary": (),
    "strategy": (
        "target_customer_hypothesis",
        "job_to_be_done",
        "value_proposition",
        "initial_offer",
        "pricing_hypothesis",
        "acquisition_channel",
        "validation_experiment",
    ),
    "critic": (),
    "executive": ("rationale",),
}

_ARRAY_FIELDS: dict[str, tuple[str, ...]] = {
    "research": (
        "customer_pain_hypotheses",
        "alternative_solutions",
        "buying_trigger_hypotheses",
        "pricing_hypotheses",
        "risks",
        "evidence_gaps",
        "falsification_tests",
    ),
    "research_secondary": (
        "counterhypotheses",
        "missing_segments",
        "distribution_risks",
        "failure_modes",
        "evidence_gaps",
        "falsification_tests",
    ),
    "strategy": ("success_metrics", "kill_criteria"),
    "critic": (
        "agreements",
        "disagreements",
        "unsupported_assumptions",
        "risks",
        "falsifiable_tests",
        "kill_criteria",
    ),
    "executive": (
        "agreements",
        "disagreements",
        "assumptions",
        "evidence_gaps",
        "next_actions",
        "success_metrics",
        "kill_criteria",
    ),
}

_BUDGET_FIELDS = {
    "strategy": "estimated_test_budget_vnd",
    "executive": "estimated_test_budget_vnd",
}
_ENUM_FIELDS: dict[str, tuple[str, tuple[str, ...]]] = {
    "executive": ("decision", ("validate", "revise", "stop"))
}
_ROLE_NAMES = frozenset(_TEXT_FIELDS)


class StructuredOutputError(ValueError):
    """A provider response does not satisfy the required role output contract."""

    def __init__(self, role: str, code: str) -> None:
        self.role = role
        self.code = code
        # Keep provider text out of the exception, logs, and task failure metadata.
        super().__init__(f"structured_output_{code}")


@dataclass(frozen=True)
class ValidatedAgentOutput:
    role: str
    payload: dict[str, Any]
    quality_assessment: dict[str, Any]


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_key")
        result[key] = value
    return result


def _reject_non_finite(value: str) -> None:
    raise ValueError("non_finite_number")


def _expected_fields(role: str) -> set[str]:
    fields = set(_TEXT_FIELDS[role]) | set(_ARRAY_FIELDS[role])
    if role in _BUDGET_FIELDS:
        fields.add(_BUDGET_FIELDS[role])
    if role in _ENUM_FIELDS:
        fields.add(_ENUM_FIELDS[role][0])
    return fields


def output_contract_instructions(role: str) -> str:
    """Return a provider-neutral prompt contract; no provider JSON-mode feature is assumed."""
    if not isinstance(role, str) or role not in _ROLE_NAMES:
        raise ValueError("Unknown agent role.")

    schema = {
        "schema_version": SCHEMA_VERSION,
        "role": role,
        "required_text_fields": list(_TEXT_FIELDS[role]),
        "required_non_empty_string_array_fields": list(_ARRAY_FIELDS[role]),
        "required_integer_fields": (
            {_BUDGET_FIELDS[role]: {"minimum": 0, "maximum": MAX_ESTIMATED_TEST_BUDGET_VND}}
            if role in _BUDGET_FIELDS
            else {}
        ),
        "allowed_enum": (
            {_ENUM_FIELDS[role][0]: list(_ENUM_FIELDS[role][1])}
            if role in _ENUM_FIELDS
            else {}
        ),
        "limits": {
            "max_string_characters": MAX_STRING_CHARS,
            "max_items_per_array": MAX_ARRAY_ITEMS,
            "additional_fields": "forbidden",
        },
    }
    return (
        "OUTPUT CONTRACT — REQUIRED. Return exactly one valid JSON object and nothing else. "
        "Do not use Markdown fences, comments, or text before/after the JSON. "
        "Use every required key exactly once; do not add keys. Every string must be specific "
        "and non-empty. Every required array must contain 1–8 non-empty strings. State uncertainty "
        "explicitly; do not invent customer interviews, market statistics, citations, source access, "
        "or verified facts. Keep model-generated conclusions as hypotheses unless supplied evidence "
        "directly supports them. Any estimated VND test budget is a planning estimate only and does "
        "not authorize spending. Required schema:\n"
        + json.dumps(schema, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    )


def validate_agent_output(role: str, raw_text: str) -> ValidatedAgentOutput:
    """Parse and strictly validate one role result, then report structural quality only."""
    if not isinstance(role, str) or role not in _ROLE_NAMES:
        raise StructuredOutputError("unknown", "unknown_role")
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise StructuredOutputError(role, "empty_output")
    if len(raw_text) > MAX_OUTPUT_CHARS:
        raise StructuredOutputError(role, "output_too_large")

    try:
        payload = json.loads(
            raw_text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_non_finite,
        )
    except (json.JSONDecodeError, ValueError, TypeError, RecursionError):
        raise StructuredOutputError(role, "invalid_json") from None

    if not isinstance(payload, dict):
        raise StructuredOutputError(role, "top_level_must_be_object")

    expected = _expected_fields(role)
    if set(payload) != expected:
        raise StructuredOutputError(role, "schema_fields_mismatch")

    validated_fields: list[str] = []

    for field in _TEXT_FIELDS[role]:
        value = payload[field]
        if not isinstance(value, str):
            raise StructuredOutputError(role, f"invalid_text_field_{field}")
        if not value.strip() or len(value) > MAX_STRING_CHARS:
            raise StructuredOutputError(role, f"invalid_text_field_{field}")
        if any(ord(char) < 32 and char not in "\n\t" for char in value):
            raise StructuredOutputError(role, f"invalid_text_field_{field}")
        validated_fields.append(field)

    for field in _ARRAY_FIELDS[role]:
        values = payload[field]
        if not isinstance(values, list) or not 1 <= len(values) <= MAX_ARRAY_ITEMS:
            raise StructuredOutputError(role, f"invalid_array_field_{field}")
        seen: set[str] = set()
        for item in values:
            if not isinstance(item, str) or not item.strip() or len(item) > MAX_STRING_CHARS:
                raise StructuredOutputError(role, f"invalid_array_item_{field}")
            if any(ord(char) < 32 and char not in "\n\t" for char in item):
                raise StructuredOutputError(role, f"invalid_array_item_{field}")
            normalized = re.sub(r"\s+", " ", item).strip().casefold()
            if normalized in seen:
                raise StructuredOutputError(role, f"duplicate_array_item_{field}")
            seen.add(normalized)
        validated_fields.append(field)

    budget_field = _BUDGET_FIELDS.get(role)
    if budget_field:
        budget = payload[budget_field]
        if (
            type(budget) is not int
            or not 0 <= budget <= MAX_ESTIMATED_TEST_BUDGET_VND
        ):
            raise StructuredOutputError(role, f"invalid_budget_field_{budget_field}")
        validated_fields.append(budget_field)

    enum_field = _ENUM_FIELDS.get(role)
    if enum_field:
        field, allowed_values = enum_field
        value = payload[field]
        if not isinstance(value, str) or value not in allowed_values:
            raise StructuredOutputError(role, f"invalid_enum_field_{field}")
        validated_fields.append(field)

    normalized_payload = dict(payload)
    quality = {
        "schema_version": SCHEMA_VERSION,
        "status": "structurally_validated",
        "role": role,
        "required_field_count": len(expected),
        "validated_field_count": len(validated_fields),
        "all_required_fields_present": True,
        "all_required_arrays_non_empty": True,
        "additional_fields": "none",
        "factual_accuracy_assessed": False,
        "market_demand_verified": False,
        "notes": [
            "This assessment measures schema and content completeness only.",
            "It does not score truth, factual accuracy, source quality, or customer demand.",
            "Model agreement is not external evidence.",
        ],
    }
    return ValidatedAgentOutput(
        role=role,
        payload=normalized_payload,
        quality_assessment=quality,
    )
