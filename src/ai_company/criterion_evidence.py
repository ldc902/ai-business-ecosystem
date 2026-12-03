from __future__ import annotations

import hashlib
import json
import re
from pathlib import PurePosixPath
from typing import Any


_TOKEN_RE = re.compile(r"[^\W_]+(?:[_./:-][^\W_]+)*", re.UNICODE)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_REFERENCE_RE = re.compile(r"^(?:[A-Za-z0-9][A-Za-z0-9._:/#-]{0,255}|\\.agent-artifacts/[A-Za-z0-9][A-Za-z0-9._:/#-]{0,222})$")
_STOP_WORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "been", "being", "by",
        "can", "could", "did", "do", "does", "for", "from", "had", "has",
        "have", "how", "if", "in", "into", "is", "it", "its", "may",
        "must", "of", "on", "or", "our", "shall", "should", "that", "the",
        "their", "then", "there", "these", "this", "those", "to", "was",
        "were", "will", "with", "without", "would", "you", "your",
    }
)
_MAX_CRITERIA = 20
_MAX_ARTIFACTS = 10
_MAX_ARTIFACT_BYTES = 16_384
_MAX_TOTAL_BYTES = 65_536
_MAX_QUOTE_CHARS = 100
_MAX_REVIEW_PAYLOAD_BYTES = 12_000


class CriterionEvidenceError(ValueError):
    """A criterion-evidence packet is malformed or exceeds its local bounds."""


def _validated_criteria(value: Any) -> list[str]:
    if not isinstance(value, list) or not 1 <= len(value) <= _MAX_CRITERIA:
        raise CriterionEvidenceError("acceptance_criteria must contain 1-20 entries.")
    criteria: list[str] = []
    for item in value:
        if (
            not isinstance(item, str)
            or not 3 <= len(item.strip()) <= 500
            or any(ord(char) < 32 or ord(char) == 127 for char in item)
        ):
            raise CriterionEvidenceError("Each acceptance criterion must be safe bounded text.")
        criteria.append(item.strip())
    return criteria


def _validated_artifacts(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) > _MAX_ARTIFACTS:
        raise CriterionEvidenceError("artifacts must contain no more than 10 records.")
    clean: list[dict[str, Any]] = []
    references: set[str] = set()
    total_bytes = 0
    for item in value:
        if not isinstance(item, dict):
            raise CriterionEvidenceError("Artifact evidence must be represented by an object.")
        reference = item.get("artifact_ref")
        digest = item.get("sha256")
        text_value = item.get("text")
        byte_length = item.get("byte_length")
        if (
            not isinstance(reference, str)
            or len(reference) > 240
            or not _REFERENCE_RE.fullmatch(reference)
            or "\\" in reference
            or reference.startswith("/")
            or any(part in {"", ".", ".."} for part in PurePosixPath(reference).parts)
            or PurePosixPath(reference).as_posix() != reference
        ):
            raise CriterionEvidenceError("Artifact reference is not a canonical relative path.")
        if reference in references:
            raise CriterionEvidenceError("Artifact references must be unique.")
        if (
            not isinstance(digest, str)
            or not _SHA256_RE.fullmatch(digest)
            or not isinstance(text_value, str)
            or isinstance(byte_length, bool)
            or not isinstance(byte_length, int)
        ):
            raise CriterionEvidenceError("Artifact evidence metadata failed validation.")
        try:
            encoded = text_value.encode("utf-8")
        except UnicodeEncodeError:
            raise CriterionEvidenceError("Artifact evidence must be valid UTF-8 text.") from None
        actual_digest = hashlib.sha256(encoded).hexdigest()
        if (
            len(encoded) != byte_length
            or actual_digest != digest
            or byte_length > _MAX_ARTIFACT_BYTES
        ):
            raise CriterionEvidenceError("Artifact byte length or SHA-256 verification failed.")
        total_bytes += byte_length
        if total_bytes > _MAX_TOTAL_BYTES:
            raise CriterionEvidenceError("Combined artifact evidence exceeds 65536 bytes.")
        references.add(reference)
        clean.append(
            {
                "artifact_ref": reference,
                "sha256": digest,
                "text": text_value,
            }
        )
    return clean


def _significant_tokens(value: str) -> list[tuple[str, int, int]]:
    return [
        (match.group(0).casefold(), match.start(), match.end())
        for match in _TOKEN_RE.finditer(value)
        if match.group(0).casefold() not in _STOP_WORDS
    ]


def _token_sequence_index(
    value: str,
) -> dict[tuple[int, tuple[str, ...]], tuple[int, int]]:
    """Index earliest bounded same-line excerpts once for every artifact."""
    tokens = _significant_tokens(value)
    index: dict[tuple[int, tuple[str, ...]], tuple[int, int]] = {}
    for phrase_size in range(3, 6):
        for token_start in range(len(tokens) - phrase_size + 1):
            selected = tokens[token_start : token_start + phrase_size]
            quote_start = selected[0][1]
            quote_end = selected[-1][2]
            excerpt = value[quote_start:quote_end]
            if (
                len(excerpt) > _MAX_QUOTE_CHARS
                or any(ord(char) < 32 or ord(char) == 127 for char in excerpt)
            ):
                continue
            key = (phrase_size, tuple(token[0] for token in selected))
            index.setdefault(key, (quote_start, quote_end))
    return index


def _candidate_quote(
    criterion_tokens: list[str],
    artifact: dict[str, Any],
    artifact_index: int,
    token_index: dict[tuple[int, tuple[str, ...]], tuple[int, int]],
) -> tuple[int, int, int, dict[str, str]] | None:
    if len(criterion_tokens) < 3:
        return None

    best: tuple[int, int, int, dict[str, str]] | None = None
    for phrase_size in range(min(5, len(criterion_tokens)), 2, -1):
        for criterion_start in range(len(criterion_tokens) - phrase_size + 1):
            phrase = tuple(criterion_tokens[criterion_start : criterion_start + phrase_size])
            match = token_index.get((phrase_size, phrase))
            if match is None:
                continue
            quote_start, quote_end = match
            excerpt = artifact["text"][quote_start:quote_end]
            candidate = {
                "artifact_ref": artifact["artifact_ref"],
                "artifact_sha256": artifact["sha256"],
                "excerpt": excerpt,
                "excerpt_sha256": hashlib.sha256(excerpt.encode("utf-8")).hexdigest(),
            }
            if (
                best is None
                or phrase_size > best[0]
                or (phrase_size == best[0] and quote_start < best[2])
            ):
                best = (phrase_size, artifact_index, quote_start, candidate)
        if best is not None:
            # Longer anchors win; ties within this artifact prefer the earlier source offset.
            break
    return best


def assess_criterion_evidence(
    acceptance_criteria: Any,
    artifacts: Any,
) -> list[dict[str, Any]]:
    """Build candidate quote anchors without deciding whether any criterion is satisfied.

    Matching is deliberately lexical and deterministic. Every criterion remains unresolved:
    token overlap is a retrieval hint, not semantic support, proof of execution, or approval.
    """
    criteria = _validated_criteria(acceptance_criteria)
    verified_artifacts = _validated_artifacts(artifacts)
    indexed_artifacts = [
        (artifact, _token_sequence_index(artifact["text"]))
        for artifact in verified_artifacts
    ]
    results: list[dict[str, Any]] = []

    for index, criterion in enumerate(criteria, start=1):
        criterion_tokens = [
            token[0] for token in _significant_tokens(criterion)
        ]
        candidates = [
            candidate
            for artifact_index, (artifact, token_index) in enumerate(indexed_artifacts)
            if (candidate := _candidate_quote(
                criterion_tokens, artifact, artifact_index, token_index
            )) is not None
        ]
        selected = None
        if candidates:
            # Longest exact token sequence wins, with stable artifact/path ordering on ties.
            selected = sorted(
                candidates,
                key=lambda item: (-item[0], item[1], item[2]),
            )[0][3]

        results.append(
            {
                "criterion_index": index,
                "criterion": criterion,
                "assessment": "unresolved",
                "reason_code": (
                    "candidate_lexical_anchor_only"
                    if selected is not None
                    else "no_literal_anchor_found"
                ),
                "candidate_quote": selected,
            }
        )
    return results


def format_criterion_findings(
    assessments: list[dict[str, Any]],
    *,
    task_contract_sha256: str,
    simulated_result: bool = False,
) -> list[str]:
    """Render bounded, unresolved-only findings tied to the immutable contract and source digests."""
    if not isinstance(assessments, list) or not 1 <= len(assessments) <= _MAX_CRITERIA:
        raise CriterionEvidenceError("Criterion assessments must contain 1-20 entries.")
    if not isinstance(task_contract_sha256, str) or not _SHA256_RE.fullmatch(task_contract_sha256):
        raise CriterionEvidenceError("task_contract_sha256 must be a lowercase SHA-256 digest.")
    if not isinstance(simulated_result, bool):
        raise CriterionEvidenceError("simulated_result must be a boolean.")

    findings: list[str] = []
    seen_indexes: set[int] = set()
    for item in assessments:
        if not isinstance(item, dict) or set(item) != {
            "criterion_index",
            "criterion",
            "assessment",
            "reason_code",
            "candidate_quote",
        }:
            raise CriterionEvidenceError("Criterion assessment has unexpected or missing fields.")
        index = item["criterion_index"]
        criterion = item["criterion"]
        if (
            isinstance(index, bool)
            or not isinstance(index, int)
            or not 1 <= index <= len(assessments)
            or index in seen_indexes
        ):
            raise CriterionEvidenceError("Criterion indexes must uniquely cover the review packet.")
        if (
            item["assessment"] != "unresolved"
            or not isinstance(criterion, str)
            or not 3 <= len(criterion.strip()) <= 500
            or any(ord(char) < 32 or ord(char) == 127 for char in criterion)
        ):
            raise CriterionEvidenceError("Criterion assessment failed the unresolved-only contract.")
        seen_indexes.add(index)

        reason_code = item["reason_code"]
        quote = item["candidate_quote"]
        if quote is None:
            if reason_code != "no_literal_anchor_found":
                raise CriterionEvidenceError("A missing candidate quote requires the no-anchor reason code.")
        else:
            if reason_code != "candidate_lexical_anchor_only":
                raise CriterionEvidenceError("A candidate quote must remain a lexical anchor only.")
            if not isinstance(quote, dict) or set(quote) != {
                "artifact_ref",
                "artifact_sha256",
                "excerpt",
                "excerpt_sha256",
            }:
                raise CriterionEvidenceError("Candidate quote is malformed.")
            reference = quote["artifact_ref"]
            artifact_digest = quote["artifact_sha256"]
            excerpt = quote["excerpt"]
            excerpt_digest = quote["excerpt_sha256"]
            if (
                not isinstance(reference, str)
                or len(reference) > 240
                or not _REFERENCE_RE.fullmatch(reference)
                or "\\" in reference
                or reference.startswith("/")
                or any(part in {"", ".", ".."} for part in PurePosixPath(reference).parts)
                or PurePosixPath(reference).as_posix() != reference
            ):
                raise CriterionEvidenceError("Candidate quote artifact reference is not canonical.")
            if not isinstance(artifact_digest, str) or not _SHA256_RE.fullmatch(artifact_digest):
                raise CriterionEvidenceError("Candidate quote artifact SHA-256 is invalid.")
            if (
                not isinstance(excerpt, str)
                or not 1 <= len(excerpt) <= _MAX_QUOTE_CHARS
                or any(ord(char) < 32 or ord(char) == 127 for char in excerpt)
            ):
                raise CriterionEvidenceError("Candidate quote excerpt is outside its safe text bounds.")
            if not isinstance(excerpt_digest, str) or not _SHA256_RE.fullmatch(excerpt_digest):
                raise CriterionEvidenceError("Candidate quote SHA-256 is invalid.")
            if hashlib.sha256(excerpt.encode("utf-8")).hexdigest() != excerpt_digest:
                raise CriterionEvidenceError("Candidate quote digest does not match the quoted excerpt.")

        short_criterion = criterion if len(criterion) <= 140 else criterion[:137] + "..."
        prefix = "SIMULATED result; " if simulated_result else ""
        finding = (
            f"{prefix}contract_sha256={task_contract_sha256}; "
            f"criterion_{index} [UNRESOLVED]: {short_criterion}. "
            "semantic review has not been performed."
        )
        if quote is None:
            finding += (
                " No exact ordered 3+ token anchor was found in verified artifacts; "
                "absence of a lexical anchor is not evidence of failure."
            )
        else:
            finding += (
                " candidate lexical anchor only (not proof): "
                f"artifact={reference}; "
                f"sha256={artifact_digest}; "
                f"quote_sha256={excerpt_digest}; "
                f"quote={excerpt!r}."
            )
        if len(finding) > 1000:
            raise CriterionEvidenceError("Formatted criterion finding exceeds the 1000-character limit.")
        findings.append(finding)

    if seen_indexes != set(range(1, len(assessments) + 1)):
        raise CriterionEvidenceError("Criterion assessments must include every index exactly once.")

    payload = json.dumps(
        {"verdict": "blocked", "findings": findings},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    if len(payload.encode("utf-8")) > _MAX_REVIEW_PAYLOAD_BYTES:
        raise CriterionEvidenceError(
            "Combined criterion findings exceed the 12000-byte review-message limit."
        )
    return findings

