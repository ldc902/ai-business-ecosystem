from __future__ import annotations

import sqlite3
from uuid import uuid4

import pytest

from ai_company.local_inference_ledger import LocalInferenceAuditError, LocalInferenceAuditLedger


def _record(ledger, **overrides):
    values = {
        "event_id": str(uuid4()),
        "model": "qwen3:1.7b",
        "data_scope": "synthetic",
        "prompt_sha256": "a" * 64,
        "input_tokens": 40,
        "output_tokens": 5,
        "duration_ms": 1224,
        "outcome": "succeeded",
        "error_code": None,
    }
    values.update(overrides)
    return ledger.record(**values)


def test_ledger_persists_only_prompt_fingerprint_and_usage_metadata(tmp_path):
    database = tmp_path / "local-inference.sqlite3"
    ledger = LocalInferenceAuditLedger(str(database))
    event = _record(ledger)
    assert ledger.list_recent() == [event]
    assert event["provider"] == "ollama_local"
    assert event["total_tokens"] == 45
    assert "prompt" not in event and "response" not in event

    with sqlite3.connect(database) as connection:
        columns = {row[1] for row in connection.execute(
            "PRAGMA table_info(local_inference_events)"
        )}
    assert "prompt" not in columns and "response" not in columns
    assert "prompt_sha256" in columns


def test_ledger_is_append_only_at_database_level(tmp_path):
    database = tmp_path / "local-inference.sqlite3"
    ledger = LocalInferenceAuditLedger(str(database))
    event = _record(ledger)
    with sqlite3.connect(database) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "UPDATE local_inference_events SET outcome='failed' WHERE event_id=?",
                (event["event_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "DELETE FROM local_inference_events WHERE event_id=?",
                (event["event_id"],),
            )
    assert len(ledger.list_recent()) == 1


def test_ledger_records_sanitized_failed_attempt(tmp_path):
    ledger = LocalInferenceAuditLedger(str(tmp_path / "local-inference.sqlite3"))
    event = _record(
        ledger, outcome="failed", error_code="local_request_failed",
        input_tokens=0, output_tokens=0,
    )
    assert event["outcome"] == "failed"
    assert event["error_code"] == "local_request_failed"


@pytest.mark.parametrize(
    "overrides",
    [
        {"model": "other-model"},
        {"data_scope": "confidential"},
        {"prompt_sha256": "not-a-hash"},
        {"input_tokens": -1},
        {"output_tokens": True},
        {"duration_ms": -1},
        {"outcome": "updated"},
        {"outcome": "failed"},
        {"error_code": "private prompt"},
    ],
)
def test_ledger_rejects_invalid_or_unsafe_metadata(tmp_path, overrides):
    ledger = LocalInferenceAuditLedger(str(tmp_path / "local-inference.sqlite3"))
    with pytest.raises(LocalInferenceAuditError):
        _record(ledger, **overrides)


def test_ledger_rejects_duplicate_event_ids(tmp_path):
    ledger = LocalInferenceAuditLedger(str(tmp_path / "local-inference.sqlite3"))
    event = _record(ledger)
    with pytest.raises(sqlite3.IntegrityError):
        _record(ledger, event_id=event["event_id"], prompt_sha256="b" * 64)
    assert len(ledger.list_recent()) == 1
