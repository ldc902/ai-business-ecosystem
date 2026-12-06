from __future__ import annotations

import json

import pytest

from ai_company.council_review_votes import (
    CouncilReviewVoteSubmissionError,
    _parse_review_output,
)


def _valid_output() -> str:
    return json.dumps(
        {
            "outcome": "changes_requested",
            "summary": "The change is broadly sound but needs one additional validation guard.",
            "findings": [
                {
                    "severity": "medium",
                    "path": "src/ai_company/example.py",
                    "line_start": 10,
                    "line_end": 11,
                    "evidence": "The request path accepts an unbounded value before validation.",
                    "recommendation": "Validate the input length before constructing the provider request.",
                }
            ],
            "limitations": ["No live provider or production environment was exercised."],
        },
        separators=(",", ":"),
    )


def test_review_output_parser_accepts_the_exact_reviewer_task_packet_contract():
    outcome, findings, artifacts = _parse_review_output(_valid_output())

    assert outcome == "changes_requested"
    assert len(findings) == 2
    assert findings[0].severity == "info"
    assert findings[0].title == "Reviewer summary"
    assert findings[1].severity == "medium"
    assert findings[1].path == "src/ai_company/example.py"
    assert findings[1].line_start == 10
    assert "Recommendation:" in findings[1].description
    assert artifacts == []


def test_review_output_parser_rejects_duplicate_keys():
    raw = (
        '{"outcome":"approve","outcome":"blocked","summary":"Review summary",'
        '"findings":[],"limitations":[]}'
    )

    with pytest.raises(CouncilReviewVoteSubmissionError, match="duplicate JSON"):
        _parse_review_output(raw)


def test_review_output_parser_rejects_unknown_top_level_and_finding_fields():
    extra_top = json.loads(_valid_output())
    extra_top["role"] = "architect"
    with pytest.raises(CouncilReviewVoteSubmissionError, match="exactly outcome"):
        _parse_review_output(json.dumps(extra_top))

    finding = json.loads(_valid_output())
    finding["findings"][0]["provider_id"] = "openai"
    with pytest.raises(CouncilReviewVoteSubmissionError, match="exactly severity"):
        _parse_review_output(json.dumps(finding))


def test_review_output_parser_rejects_unsupported_outcomes_and_nonfinite_numbers():
    document = json.loads(_valid_output())
    document["outcome"] = "maybe"
    with pytest.raises(CouncilReviewVoteSubmissionError, match="outcome is unsupported"):
        _parse_review_output(json.dumps(document))

    document = json.loads(_valid_output())
    document["findings"][0]["line_start"] = float("nan")
    raw = json.dumps(document, allow_nan=True)
    with pytest.raises(CouncilReviewVoteSubmissionError, match="non-finite"):
        _parse_review_output(raw)


def test_review_output_parser_rejects_invalid_findings_and_oversized_payloads():
    document = json.loads(_valid_output())
    document["findings"][0]["severity"] = "catastrophic"
    with pytest.raises(CouncilReviewVoteSubmissionError, match="unsupported severity"):
        _parse_review_output(json.dumps(document))

    with pytest.raises(CouncilReviewVoteSubmissionError, match="64 KiB"):
        _parse_review_output(" " * 65_537)


def test_review_output_parser_rejects_invalid_line_numbers_and_paths():
    document = json.loads(_valid_output())
    document["findings"][0]["line_start"] = True
    with pytest.raises(CouncilReviewVoteSubmissionError, match="positive integer"):
        _parse_review_output(json.dumps(document))

    document = json.loads(_valid_output())
    document["findings"][0]["path"] = "../private.txt"
    with pytest.raises(CouncilReviewVoteSubmissionError, match="failed schema validation"):
        _parse_review_output(json.dumps(document))


def test_review_output_parser_rejects_secret_or_personal_data_in_persisted_findings():
    document = json.loads(_valid_output())
    document["summary"] = "The exposed token is ghp_abcdefghijklmnopqrstuvwxyz1234567890"
    with pytest.raises(CouncilReviewVoteSubmissionError, match="not safe to persist"):
        _parse_review_output(json.dumps(document))
