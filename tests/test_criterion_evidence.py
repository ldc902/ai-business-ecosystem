from __future__ import annotations

import hashlib

import pytest

from ai_company.criterion_evidence import (
    CriterionEvidenceError,
    assess_criterion_evidence,
    format_criterion_findings,
)


CONTRACT_SHA = "f" * 64


def artifact(reference: str, text: str) -> dict[str, object]:
    encoded = text.encode("utf-8")
    return {
        "artifact_ref": reference,
        "sha256": hashlib.sha256(encoded).hexdigest(),
        "byte_length": len(encoded),
        "text": text,
    }


def test_criterion_evidence_uses_exact_source_quote_and_keeps_assessment_unresolved():
    source = (
        "Implementation notes\n"
        "Do not contact a model provider.\n"
        "Bind the result to the exact registered source commit.\n"
    )
    criteria = [
        "Do not contact a model provider.",
        "Bind the result to the exact registered source commit.",
    ]

    results = assess_criterion_evidence(criteria, [artifact("docs/evidence.md", source)])

    assert len(results) == 2
    assert all(item["assessment"] == "unresolved" for item in results)
    assert results[0]["candidate_quote"]["excerpt"] == "not contact a model provider"
    assert results[1]["candidate_quote"]["excerpt"] == "Bind the result to the exact registered source"
    for item in results:
        quote = item["candidate_quote"]
        assert quote["excerpt"] in source
        assert quote["artifact_sha256"] == hashlib.sha256(source.encode("utf-8")).hexdigest()
        assert quote["excerpt_sha256"] == hashlib.sha256(
            quote["excerpt"].encode("utf-8")
        ).hexdigest()


def test_candidate_quote_selection_prefers_longest_then_first_artifact():
    first = artifact("docs/first.md", "Bind the result to the exact source commit.")
    second = artifact("docs/second.md", "Bind the result to the exact source commit.")

    result = assess_criterion_evidence(
        ["Bind the result to the exact source commit."],
        [first, second],
    )[0]

    assert result["candidate_quote"]["artifact_ref"] == "docs/first.md"


def test_no_literal_anchor_stays_unresolved_and_does_not_claim_failure():
    result = assess_criterion_evidence(
        ["The reviewer must reject untrusted input."],
        [artifact("docs/notes.md", "This file describes a local development workflow.")],
    )[0]

    assert result["assessment"] == "unresolved"
    assert result["reason_code"] == "no_literal_anchor_found"
    assert result["candidate_quote"] is None
    finding = format_criterion_findings([result], task_contract_sha256=CONTRACT_SHA)[0]
    assert "UNRESOLVED" in finding
    assert "absence of a lexical anchor is not evidence of failure" in finding


def test_lexical_anchor_is_never_formatted_as_semantic_support_or_approval():
    result = assess_criterion_evidence(
        ["Bind the result to the exact source commit."],
        [artifact("docs/notes.md", "Bind the result to the exact source commit.")],
    )[0]

    finding = format_criterion_findings([result], task_contract_sha256=CONTRACT_SHA)[0]

    assert "candidate lexical anchor only (not proof)" in finding
    assert "semantic review has not been performed" in finding
    assert "approved" not in finding.lower()
    assert "UNRESOLVED" in finding


def test_simulated_result_is_explicit_in_each_finding():
    result = assess_criterion_evidence(
        ["Do not contact a model provider."],
        [],
    )

    finding = format_criterion_findings(result, task_contract_sha256=CONTRACT_SHA, simulated_result=True)[0]

    assert finding.startswith("SIMULATED result;")
    assert "UNRESOLVED" in finding


@pytest.mark.parametrize(
    "criteria",
    [
        None,
        [],
        ["x" * 501],
        ["valid criterion", "bad\ncriterion"],
        ["only one criterion"] * 21,
    ],
)
def test_invalid_acceptance_criteria_are_rejected(criteria):
    with pytest.raises(CriterionEvidenceError):
        assess_criterion_evidence(criteria, [])


@pytest.mark.parametrize(
    "bad_artifact",
    [
        {"artifact_ref": "../secret.txt", "sha256": "0" * 64, "byte_length": 1, "text": "x"},
        {"artifact_ref": "docs/file.txt", "sha256": "0" * 64, "byte_length": 1, "text": "x"},
        {"artifact_ref": "docs/file.txt", "sha256": "0" * 64, "byte_length": 2, "text": "x"},
        {"artifact_ref": "docs/file.txt", "sha256": "0" * 64, "byte_length": True, "text": "x"},
        {"artifact_ref": "docs/file.txt", "sha256": "0" * 64, "byte_length": 1, "text": "x\ud800"},
    ],
)
def test_unverified_or_unsafe_artifact_evidence_is_rejected(bad_artifact):
    with pytest.raises(CriterionEvidenceError):
        assess_criterion_evidence(["Verify artifact provenance."], [bad_artifact])


def test_duplicate_artifact_references_are_rejected():
    source = artifact("docs/evidence.md", "source evidence")
    with pytest.raises(CriterionEvidenceError):
        assess_criterion_evidence(["Verify artifact provenance."], [source, source])


def test_artifact_and_finding_limits_are_enforced():
    too_many = [
        artifact(f"docs/file-{index}.txt", f"evidence {index}")
        for index in range(11)
    ]
    with pytest.raises(CriterionEvidenceError):
        assess_criterion_evidence(["Verify artifact provenance."], too_many)

    long_reference = "docs/" + ("x" * 220) + ".txt"
    evidence = artifact(long_reference, "Verify artifact provenance.")
    result = assess_criterion_evidence(
        ["Verify artifact provenance."],
        [evidence],
    )
    # A long exact path and all provenance digests still fit the existing message schema.
    finding = format_criterion_findings(
        result, task_contract_sha256=CONTRACT_SHA
    )[0]
    assert f"artifact={long_reference}" in finding
    assert f"contract_sha256={CONTRACT_SHA}" in finding
    assert len(finding) <= 1000


def test_source_quote_does_not_cross_lines_or_include_control_characters():
    source = "The phrase exact source\ncommit is split across lines."
    result = assess_criterion_evidence(
        ["Verify the exact source commit."],
        [artifact("docs/evidence.md", source)],
    )[0]

    assert result["candidate_quote"] is None



def test_invalid_contract_digest_is_rejected_when_formatting_findings():
    result = assess_criterion_evidence(
        ["Verify artifact provenance."],
        [artifact("docs/evidence.md", "Verify artifact provenance.")],
    )
    with pytest.raises(CriterionEvidenceError):
        format_criterion_findings(result, task_contract_sha256="not-a-digest")


def test_combined_artifact_byte_limit_is_enforced():
    artifacts = [
        artifact(f"docs/file-{index}.txt", "x" * 16_000)
        for index in range(5)
    ]
    with pytest.raises(CriterionEvidenceError, match="Combined artifact evidence"):
        assess_criterion_evidence(["Verify artifact provenance."], artifacts)


def test_per_artifact_byte_limit_is_enforced():
    evidence = artifact("docs/large.txt", "x" * 16_385)
    with pytest.raises(CriterionEvidenceError):
        assess_criterion_evidence(["Verify artifact provenance."], [evidence])


def test_combined_criterion_findings_fit_agent_message_payload_limit():
    long_reference = "docs/" + ("x" * 220) + ".txt"
    evidence = artifact(long_reference, "Verify artifact provenance.")
    results = assess_criterion_evidence(
        ["Verify artifact provenance."] * 20,
        [evidence],
    )

    with pytest.raises(CriterionEvidenceError, match="12000-byte review-message limit"):
        format_criterion_findings(results, task_contract_sha256=CONTRACT_SHA)

def test_run_scoped_hidden_agent_artifact_reference_is_valid_and_traceable():
    reference = ".agent-artifacts/5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82/result.md"
    source = "Do not approve simulated results."
    result = assess_criterion_evidence(
        ["Do not approve simulated results."],
        [artifact(reference, source)],
    )[0]

    assert result["assessment"] == "unresolved"
    assert result["candidate_quote"]["artifact_ref"] == reference
    assert result["candidate_quote"]["excerpt"] in source


def test_formatter_rejects_a_forged_quote_digest():
    source = artifact("docs/evidence.md", "Bind the result to the exact source commit.")
    result = assess_criterion_evidence(
        ["Bind the result to the exact source commit."],
        [source],
    )
    result[0]["candidate_quote"]["excerpt"] = "This excerpt was not hashed."

    with pytest.raises(CriterionEvidenceError, match="digest does not match"):
        format_criterion_findings(result, task_contract_sha256=CONTRACT_SHA)


def test_formatter_rejects_duplicate_or_missing_criterion_indexes():
    source = artifact("docs/evidence.md", "Bind the result to the exact source commit.")
    results = assess_criterion_evidence(
        ["Bind the result to the exact source commit.", "Verify artifact provenance."],
        [source],
    )
    results[1]["criterion_index"] = 1

    with pytest.raises(CriterionEvidenceError, match="uniquely cover"):
        format_criterion_findings(results, task_contract_sha256=CONTRACT_SHA)

