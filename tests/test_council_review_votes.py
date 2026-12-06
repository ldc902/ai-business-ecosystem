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
            "schema_version": 1,
            "outcome": "changes_requested",
            "findings": [
                {
                    "finding_id": "finding-1",
                    "severity": "medium",
                    "title": "A bounded review finding",
                    "description": "The source change needs one additional guard.",
                    "path": "src/ai_company/example.py",
                    "line_start": 10,
                    "line_end": 11,
                }
            ],
            "artifact_sha256s": ["a" * 64],
        },
        separators=(",", ":"),
    )


def test_review_output_parser_accepts_only_the_canonical_vote_shape():
    outcome, findings, artifacts = _parse_review_output(_valid_output())

    assert outcome == "changes_requested"
    assert len(findings) == 1
    assert findings[0].severity == "medium"
    assert findings[0].path == "src/ai_company/example.py"
    assert artifacts == ["a" * 64]


def test_review_output_parser_rejects_duplicate_keys():
    raw = (
        '{"schema_version":1,"schema_version":1,"outcome":"approve",'
        '"findings":[],"artifact_sha256s":[]}'
    )

    with pytest.raises(CouncilReviewVoteSubmissionError, match="duplicate JSON"):
        _parse_review_output(raw)


def test_review_output_parser_rejects_unknown_top_level_and_finding_fields():
    extra_top = _valid_output()[:-1] + ',"role":"architect"}'
    with pytest.raises(CouncilReviewVoteSubmissionError, match="unsupported schema"):
        _parse_review_output(extra_top)

    finding = json.loads(_valid_output())
    finding["findings"][0]["provider_id"] = "openai"
    with pytest.raises(CouncilReviewVoteSubmissionError, match="unsupported field"):
        _parse_review_output(json.dumps(finding))


def test_review_output_parser_rejects_nonstandard_schema_version_and_nonfinite_numbers():
    document = json.loads(_valid_output())
    document["schema_version"] = True
    with pytest.raises(CouncilReviewVoteSubmissionError, match="schema_version"):
        _parse_review_output(json.dumps(document))

    document["schema_version"] = 1
    document["unexpected"] = float("nan")
    raw = json.dumps(document, allow_nan=True)
    with pytest.raises(CouncilReviewVoteSubmissionError, match="non-finite"):
        _parse_review_output(raw)


def test_review_output_parser_rejects_invalid_findings_and_oversized_payloads():
    document = json.loads(_valid_output())
    document["findings"][0]["severity"] = "catastrophic"
    with pytest.raises(CouncilReviewVoteSubmissionError, match="failed schema validation"):
        _parse_review_output(json.dumps(document))

    with pytest.raises(CouncilReviewVoteSubmissionError, match="64 KiB"):
        _parse_review_output(" " * 65_537)


def test_review_output_parser_rejects_malformed_artifact_digests():
    document = json.loads(_valid_output())
    document["artifact_sha256s"] = ["not-a-sha"]
    with pytest.raises(CouncilReviewVoteSubmissionError, match="artifact SHA-256"):
        _parse_review_output(json.dumps(document))
