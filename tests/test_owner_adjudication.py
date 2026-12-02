from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_company.agent_artifact_verifier import AgentArtifactVerificationError
from ai_company.owner_adjudication import (
    OwnerAdjudicationConflict,
    OwnerAdjudicationNotFound,
    OwnerAdjudicationError,
    OwnerAdjudicationLedger,
)


RUN_ID = "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
TASK_MESSAGE_ID = "8f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
REVIEW_MESSAGE_ID = "9f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
CORRELATION_ID = "7f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
CONTRACT_SHA = "a" * 64
OWNER_ID = "test-owner-operator"
CONTENT = (
    "# Implementation result\n\n"
    "The implementation reads the pinned source commit.\n"
    "The artifact is written to a fixed run directory.\n"
)


class FakeArtifactVerifier:
    def __init__(self, *, content=CONTENT, fail=False, on_verify=None):
        self.content = content
        self.fail = fail
        self.on_verify = on_verify
        self.calls = 0

    def verify(self, *, run, message):
        self.calls += 1
        assert run["run_id"] == RUN_ID
        assert message["message_id"] == TASK_MESSAGE_ID
        if self.fail:
            raise AgentArtifactVerificationError("artifact unavailable")
        if self.on_verify is not None:
            self.on_verify()
        return SimpleNamespace(
            run_id=RUN_ID,
            relative_path=f".agent-artifacts/{RUN_ID}/result.md",
            sha256=hashlib.sha256(self.content.encode("utf-8")).hexdigest(),
            size_bytes=len(self.content.encode("utf-8")),
            content=self.content,
        )


class FakeRuns:
    def __init__(self, *, summary="Implementation completed."):
        self.run = {
            "run_id": RUN_ID,
            "status": "awaiting_review",
            "agent_id": "implementer",
            "correlation_id": CORRELATION_ID,
            "source_branch": "feature/owner-review-test",
            "source_sha": "b" * 40,
            "task_contract_sha256": CONTRACT_SHA,
            "task_contract": {
                "acceptance_criteria": [
                    "Read only the exact pinned source.",
                    "Write only to the fixed artifact directory.",
                ],
            },
        }
        self.messages = [
            {
                "message_id": TASK_MESSAGE_ID,
                "message_type": "task_result",
                "sender_agent_id": "implementer",
                "recipient_agent_id": "reviewer",
                "correlation_id": CORRELATION_ID,
                "status": "acknowledged",
                "payload": {
                    "summary": summary,
                    "artifact_refs": [f"local-artifact:{RUN_ID}:" + "c" * 64],
                },
            },
            {
                "message_id": REVIEW_MESSAGE_ID,
                "message_type": "review_result",
                "sender_agent_id": "reviewer",
                "recipient_agent_id": "implementer",
                "correlation_id": CORRELATION_ID,
                "status": "recorded",
                "payload": {
                    "verdict": "blocked",
                    "findings": ["Criterion 1 [candidate_evidence]", "Criterion 2 [candidate_evidence]"],
                },
            },
        ]

    def get_run(self, run_id):
        return dict(self.run) if run_id == RUN_ID else None

    def list_messages(self, run_id, *, limit=100):
        assert run_id == RUN_ID
        return list(self.messages[:limit])


def _decisions():
    return [
        {
            "criterion_index": 1,
            "assessment": "supports",
            "evidence_quotes": ["The implementation reads the pinned source commit."],
            "rationale": "The exact artifact text supports the source-pinning requirement.",
        },
        {
            "criterion_index": 2,
            "assessment": "supports",
            "evidence_quotes": ["The artifact is written to a fixed run directory."],
            "rationale": "The artifact explicitly states the fixed output location.",
        },
    ]


def _create_ledger(tmp_path, *, runs=None, verifier=None):
    database = tmp_path / "owner-adjudication.sqlite3"
    fake_runs = runs or FakeRuns()
    with sqlite3.connect(database) as conn:
        conn.execute(
            """
            CREATE TABLE agent_runs (
                run_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                task_contract_sha256 TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE agent_messages (
                message_id TEXT PRIMARY KEY,
                message_type TEXT NOT NULL,
                sender_agent_id TEXT NOT NULL,
                recipient_agent_id TEXT NOT NULL,
                correlation_id TEXT NOT NULL,
                status TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE agent_run_messages (
                run_id TEXT NOT NULL,
                message_id TEXT NOT NULL,
                linked_by TEXT NOT NULL,
                linked_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "INSERT INTO agent_runs(run_id, status, task_contract_sha256) VALUES (?, ?, ?)",
            (RUN_ID, "awaiting_review", CONTRACT_SHA),
        )
        for message in fake_runs.messages:
            conn.execute(
                """
                INSERT INTO agent_messages (
                    message_id, message_type, sender_agent_id, recipient_agent_id,
                    correlation_id, status, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message["message_id"],
                    message["message_type"],
                    message["sender_agent_id"],
                    message["recipient_agent_id"],
                    message["correlation_id"],
                    message["status"],
                    json.dumps(message["payload"], ensure_ascii=False),
                ),
            )
            conn.execute(
                """
                INSERT INTO agent_run_messages (run_id, message_id, linked_by, linked_at)
                VALUES (?, ?, ?, ?)
                """,
                (RUN_ID, message["message_id"], "test-owner", "2026-12-02T00:00:00+00:00"),
            )
    fake_verifier = verifier or FakeArtifactVerifier()
    return (
        OwnerAdjudicationLedger(
            str(database),
            runs=fake_runs,
            artifact_verifier=fake_verifier,
        ),
        fake_runs,
        fake_verifier,
    )


def _record(ledger, *, key="owner-review-idempotency-v1", **overrides):
    values = {
        "task_contract_sha256": CONTRACT_SHA,
        "review_message_id": REVIEW_MESSAGE_ID,
        "owner_id": OWNER_ID,
        "verdict": "supports_all_criteria",
        "criterion_decisions": _decisions(),
        "rationale": "The owner inspected the source-bound artifact and each cited excerpt.",
        "idempotency_key": key,
    }
    values.update(overrides)
    return ledger.record_adjudication(RUN_ID, **values)


def test_owner_can_record_source_bound_adjudication_without_changing_run(tmp_path):
    ledger, runs, verifier = _create_ledger(tmp_path)

    record, created = _record(ledger)

    assert created is True
    assert record.run_id == RUN_ID
    assert record.review_message_id == REVIEW_MESSAGE_ID
    assert record.owner_id == OWNER_ID
    assert record.verdict == "supports_all_criteria"
    assert record.artifact_bytes_verified is True
    assert record.artifact_ref == f".agent-artifacts/{RUN_ID}/result.md"
    assert record.artifact_sha256 == hashlib.sha256(CONTENT.encode("utf-8")).hexdigest()
    assert record.criterion_decisions[0]["evidence_quotes"][0]["quote_sha256"] == hashlib.sha256(
        b"The implementation reads the pinned source commit."
    ).hexdigest()
    assert runs.run["status"] == "awaiting_review"
    assert verifier.calls == 1


def test_owner_adjudication_idempotent_replay_returns_original_record(tmp_path):
    ledger, _, verifier = _create_ledger(tmp_path)

    first, created = _record(ledger)
    replay, replay_created = _record(ledger)

    assert created is True
    assert replay_created is False
    assert replay.adjudication_id == first.adjudication_id
    assert verifier.calls == 2


def test_owner_adjudication_rejects_quote_not_in_verified_artifact(tmp_path):
    ledger, _, _ = _create_ledger(tmp_path)
    decisions = _decisions()
    decisions[0]["evidence_quotes"] = ["This text was never in the artifact."]

    with pytest.raises(OwnerAdjudicationError, match="not present in verified artifact"):
        _record(ledger, criterion_decisions=decisions)


def test_owner_adjudication_requires_every_criterion_exactly_once(tmp_path):
    ledger, _, _ = _create_ledger(tmp_path)

    with pytest.raises(OwnerAdjudicationError, match="exactly one"):
        _record(ledger, criterion_decisions=_decisions()[:1])


def test_owner_support_verdict_requires_all_criteria_to_support(tmp_path):
    ledger, _, _ = _create_ledger(tmp_path)
    decisions = _decisions()
    decisions[1] = {
        "criterion_index": 2,
        "assessment": "insufficient_evidence",
        "evidence_quotes": [],
        "rationale": "The output does not establish this condition.",
    }

    with pytest.raises(OwnerAdjudicationError, match="every criterion"):
        _record(ledger, criterion_decisions=decisions)


def test_unverified_artifact_allows_only_unresolved_owner_decisions(tmp_path):
    ledger, _, verifier = _create_ledger(tmp_path, verifier=FakeArtifactVerifier(fail=True))
    decisions = [
        {
            "criterion_index": index,
            "assessment": "insufficient_evidence",
            "evidence_quotes": [],
            "rationale": "No independently verified artifact excerpt is available.",
        }
        for index in (1, 2)
    ]

    record, created = _record(
        ledger,
        verdict="insufficient_evidence",
        criterion_decisions=decisions,
    )

    assert created is True
    assert record.artifact_bytes_verified is False
    assert record.artifact_ref is None
    assert record.artifact_sha256 is None
    assert verifier.calls == 1


def test_unverified_artifact_cannot_support_or_contradict_criteria(tmp_path):
    ledger, _, _ = _create_ledger(tmp_path, verifier=FakeArtifactVerifier(fail=True))

    with pytest.raises(OwnerAdjudicationError, match="not present in verified artifact"):
        _record(ledger)


def test_simulated_result_cannot_be_owner_accepted_or_rejected(tmp_path):
    runs = FakeRuns(summary="SIMULATED: no actual task execution.")
    ledger, _, _ = _create_ledger(tmp_path, runs=runs)
    decisions = [
        {
            "criterion_index": index,
            "assessment": "insufficient_evidence",
            "evidence_quotes": [],
            "rationale": "The simulated output cannot establish task completion.",
        }
        for index in (1, 2)
    ]

    with pytest.raises(OwnerAdjudicationError, match="simulated result"):
        _record(ledger, verdict="supports_all_criteria", criterion_decisions=decisions)


def test_simulated_result_can_only_be_recorded_as_insufficient_or_expert_referral(tmp_path):
    runs = FakeRuns(summary="SIMULATED: no actual task execution.")
    ledger, _, verifier = _create_ledger(tmp_path, runs=runs)
    decisions = [
        {
            "criterion_index": index,
            "assessment": "insufficient_evidence",
            "evidence_quotes": [],
            "rationale": "The simulated output cannot establish task completion.",
        }
        for index in (1, 2)
    ]

    record, created = _record(
        ledger,
        verdict="insufficient_evidence",
        criterion_decisions=decisions,
    )

    assert created is True
    assert record.verdict == "insufficient_evidence"
    assert record.artifact_bytes_verified is False
    assert verifier.calls == 0


def test_owner_adjudication_rejects_unlinked_or_nonblocked_reviewer_message(tmp_path):
    ledger, runs, _ = _create_ledger(tmp_path)
    runs.messages[1]["payload"]["verdict"] = "approved"

    with pytest.raises(OwnerAdjudicationError, match="not linked"):
        _record(ledger)




def test_owner_adjudication_rechecks_reviewer_message_inside_write_transaction(tmp_path):
    database = tmp_path / "owner-adjudication.sqlite3"

    def reject_reviewer_message():
        with sqlite3.connect(database) as conn:
            conn.execute(
                "UPDATE agent_messages SET status='rejected' WHERE message_id=?",
                (REVIEW_MESSAGE_ID,),
            )

    verifier = FakeArtifactVerifier(on_verify=reject_reviewer_message)
    ledger, _, _ = _create_ledger(tmp_path, verifier=verifier)

    with pytest.raises(OwnerAdjudicationNotFound, match="changed during owner adjudication"):
        _record(ledger)

    assert ledger.list_adjudications(RUN_ID) == []

def test_owner_adjudication_rejects_run_not_awaiting_review(tmp_path):
    ledger, runs, _ = _create_ledger(tmp_path)
    runs.run["status"] = "blocked"

    with pytest.raises(OwnerAdjudicationError, match="awaits review"):
        _record(ledger)


def test_owner_adjudication_rejects_contract_digest_mismatch(tmp_path):
    ledger, _, _ = _create_ledger(tmp_path)

    with pytest.raises(OwnerAdjudicationError, match="digest does not match"):
        _record(ledger, task_contract_sha256="d" * 64)


def test_owner_adjudication_is_unique_per_review_message(tmp_path):
    ledger, _, _ = _create_ledger(tmp_path)
    _record(ledger, key="first-owner-adjudication")

    with pytest.raises(OwnerAdjudicationConflict, match="already has"):
        _record(ledger, key="second-owner-adjudication")


def test_owner_adjudication_rejects_idempotency_key_reuse_for_different_content(tmp_path):
    ledger, _, _ = _create_ledger(tmp_path)
    _record(ledger)

    with pytest.raises(OwnerAdjudicationConflict, match="different owner adjudication"):
        _record(
            ledger,
            rationale="A different owner rationale for the exact same blocked reviewer message.",
        )


def test_owner_adjudication_history_is_read_only_and_append_only(tmp_path):
    ledger, _, _ = _create_ledger(tmp_path)
    record, _ = _record(ledger)

    history = ledger.list_adjudications(RUN_ID)

    assert len(history) == 1
    assert history[0].adjudication_id == record.adjudication_id
    with sqlite3.connect(ledger.database_path) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "UPDATE owner_run_adjudications SET verdict='rejected' WHERE adjudication_id=?",
                (record.adjudication_id,),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "DELETE FROM owner_run_adjudications WHERE adjudication_id=?",
                (record.adjudication_id,),
            )


@pytest.mark.parametrize(
    "owner_id",
    ["", " owner", "owner\nadmin", "x" * 129],
)
def test_owner_adjudication_rejects_invalid_owner_audit_identity(tmp_path, owner_id):
    ledger, _, _ = _create_ledger(tmp_path)

    with pytest.raises(OwnerAdjudicationError, match="owner audit identity"):
        _record(ledger, owner_id=owner_id)


def test_owner_adjudication_requires_canonical_run_uuid(tmp_path):
    ledger, _, _ = _create_ledger(tmp_path)

    with pytest.raises(OwnerAdjudicationError, match="canonical lowercase UUID"):
        ledger.record_adjudication(
            "../outside",
            task_contract_sha256=CONTRACT_SHA,
            review_message_id=REVIEW_MESSAGE_ID,
            owner_id=OWNER_ID,
            verdict="insufficient_evidence",
            criterion_decisions=[],
            rationale="The selected run identifier is invalid.",
            idempotency_key="invalid-uuid-test",
        )


@pytest.mark.parametrize(
    "field_value",
    ["invalid-\ud800-rationale", "invalid-\udfff-quote"],
)
def test_owner_adjudication_rejects_unpaired_surrogates_without_leaking_encoding_errors(
    tmp_path, field_value
):
    ledger, _, _ = _create_ledger(tmp_path)
    decisions = _decisions()
    rationale = "The owner inspected the exact source-bound artifact and each cited excerpt."
    if "quote" in field_value:
        decisions[0]["evidence_quotes"] = [field_value]
    else:
        rationale = field_value

    with pytest.raises(OwnerAdjudicationError):
        _record(ledger, criterion_decisions=decisions, rationale=rationale)


@pytest.mark.parametrize(
    "sensitive_excerpt",
    [
        "The source records owner@example.com.",
        "OPENAI_API_KEY=sk-1234567890abcdef",
        "Authorization: Bearer abcdefghijklmnop1234567890",
    ],
)
def test_owner_adjudication_rejects_sensitive_evidence_quotes_before_persistence(
    tmp_path, sensitive_excerpt
):
    content = (
        "# Implementation result\\n\\n"
        f"{sensitive_excerpt}\\n"
        "The artifact is written to a fixed run directory.\\n"
    )
    runs = FakeRuns(summary=content)
    verifier = FakeArtifactVerifier(content=content)
    ledger, _, _ = _create_ledger(tmp_path, runs=runs, verifier=verifier)
    decisions = _decisions()
    decisions[0]["evidence_quotes"] = [sensitive_excerpt]

    with pytest.raises(OwnerAdjudicationError, match="privacy policy"):
        _record(ledger, criterion_decisions=decisions)

    assert ledger.list_adjudications(RUN_ID) == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("owner_id", "owner@example.com"),
        ("key", "0912345678"),
    ],
)
def test_owner_adjudication_screens_persisted_owner_and_idempotency_identifiers(
    tmp_path, field, value
):
    ledger, _, _ = _create_ledger(tmp_path)

    with pytest.raises(OwnerAdjudicationError, match="privacy policy"):
        _record(ledger, **{field: value})

    assert ledger.list_adjudications(RUN_ID) == []


def test_owner_adjudication_screens_criterion_text_copied_from_task_contract(tmp_path):
    runs = FakeRuns()
    runs.run["task_contract"]["acceptance_criteria"][0] = (
        "Inspect source associated with owner@example.com."
    )
    ledger, _, _ = _create_ledger(tmp_path, runs=runs)

    with pytest.raises(OwnerAdjudicationError, match="privacy policy"):
        _record(ledger)

    assert ledger.list_adjudications(RUN_ID) == []


def test_owner_adjudication_rejects_unpaired_surrogate_owner_identity(tmp_path):
    ledger, _, _ = _create_ledger(tmp_path)

    with pytest.raises(OwnerAdjudicationError, match="valid UTF-8"):
        _record(ledger, owner_id="owner-\ud800")


def test_owner_adjudication_rejects_verifier_result_with_incorrect_byte_count(tmp_path):
    artifact_bytes = CONTENT.encode("utf-8")
    invalid = SimpleNamespace(
        run_id=RUN_ID,
        relative_path=f".agent-artifacts/{RUN_ID}/result.md",
        sha256=hashlib.sha256(artifact_bytes).hexdigest(),
        size_bytes=len(artifact_bytes) + 1,
        content=CONTENT,
    )

    class IncorrectSizeVerifier:
        def verify(self, *, run, message):
            return invalid

    ledger, _, _ = _create_ledger(tmp_path, verifier=IncorrectSizeVerifier())

    with pytest.raises(OwnerAdjudicationError, match="inconsistent artifact bytes, size, or digest"):
        _record(ledger)


def test_owner_adjudication_rejects_verifier_result_for_different_artifact_identity(tmp_path):
    invalid = SimpleNamespace(
        run_id="00000000-0000-4000-8000-000000000001",
        relative_path=".agent-artifacts/00000000-0000-4000-8000-000000000001/result.md",
        sha256=hashlib.sha256(CONTENT.encode("utf-8")).hexdigest(),
        size_bytes=len(CONTENT.encode("utf-8")),
        content=CONTENT,
    )

    class MismatchedVerifier:
        def verify(self, *, run, message):
            return invalid

    ledger, _, _ = _create_ledger(tmp_path, verifier=MismatchedVerifier())

    with pytest.raises(OwnerAdjudicationError, match="source-bound evidence record"):
        _record(ledger)


def test_owner_adjudication_rejects_task_result_payload_changed_after_artifact_verification(tmp_path):
    database = tmp_path / "owner-adjudication.sqlite3"

    def mutate_task_result_payload():
        with sqlite3.connect(database) as conn:
            conn.execute(
                """
                UPDATE agent_messages
                SET payload_json=?
                WHERE message_id=?
                """,
                (
                    '{"artifact_refs":["local-artifact:5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82:'
                    + "d" * 64
                    + '"],"summary":"A different result was substituted."}',
                    TASK_MESSAGE_ID,
                ),
            )

    verifier = FakeArtifactVerifier(on_verify=mutate_task_result_payload)
    ledger, _, _ = _create_ledger(tmp_path, verifier=verifier)

    with pytest.raises(OwnerAdjudicationNotFound, match="changed during owner adjudication"):
        _record(ledger)

    assert ledger.list_adjudications(RUN_ID) == []


def test_owner_adjudication_rejects_reviewer_payload_changed_after_initial_review(
    tmp_path,
):
    database = tmp_path / "owner-adjudication.sqlite3"

    def mutate_reviewer_payload():
        with sqlite3.connect(database) as conn:
            conn.execute(
                "UPDATE agent_messages SET payload_json=? WHERE message_id=?",
                (
                    '{"findings":["replacement reviewer content"],"verdict":"blocked"}',
                    REVIEW_MESSAGE_ID,
                ),
            )

    verifier = FakeArtifactVerifier(on_verify=mutate_reviewer_payload)
    ledger, _, _ = _create_ledger(tmp_path, verifier=verifier)

    with pytest.raises(OwnerAdjudicationNotFound, match="no longer eligible"):
        _record(ledger)

    assert ledger.list_adjudications(RUN_ID) == []
