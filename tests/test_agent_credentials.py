import sqlite3

import pytest

from ai_company.agent_credentials import (
    AgentCredentialError,
    AgentCredentialLedger,
    AgentCredentialNotFound,
)


def test_issue_persists_only_digest_and_returns_token_once(tmp_path):
    database = str(tmp_path / "agent-credentials.sqlite3")
    ledger = AgentCredentialLedger(database)

    issued = ledger.issue_credential(agent_id="research", actor="local-human-owner")
    token = issued["credential"]
    metadata = issued["metadata"]

    assert token.startswith(f"aic_{metadata['credential_id']}_")
    assert metadata["agent_id"] == "research"
    assert metadata["revoked"] is False
    assert "token_digest" not in metadata
    assert "credential" not in metadata
    assert ledger.authenticate(token) == metadata

    with sqlite3.connect(database) as connection:
        stored = connection.execute(
            "SELECT token_digest FROM agent_credentials WHERE credential_id=?",
            (metadata["credential_id"],),
        ).fetchone()[0]
        event_details = connection.execute(
            "SELECT details_json FROM agent_credential_events WHERE credential_id=?",
            (metadata["credential_id"],),
        ).fetchone()[0]

    assert stored != token
    assert len(stored) == 64
    assert token not in event_details
    assert stored not in repr(metadata)
    assert AgentCredentialLedger(database).authenticate(token) == metadata


def test_invalid_unknown_and_tampered_tokens_do_not_authenticate(tmp_path):
    ledger = AgentCredentialLedger(str(tmp_path / "agent-credentials.sqlite3"))
    issued = ledger.issue_credential(agent_id="research", actor="local-human-owner")
    token = issued["credential"]

    assert ledger.authenticate("") is None
    assert ledger.authenticate("not-a-token") is None
    assert ledger.authenticate(token[:-1] + ("A" if token[-1] != "A" else "B")) is None
    assert ledger.authenticate("aic_00000000-0000-4000-8000-000000000000_" + "A" * 43) is None
    assert ledger.authenticate(None) is None


def test_revocation_is_audited_once_and_immediately_invalidates_token(tmp_path):
    ledger = AgentCredentialLedger(str(tmp_path / "agent-credentials.sqlite3"))
    issued = ledger.issue_credential(agent_id="critic", actor="local-human-owner")
    credential_id = issued["metadata"]["credential_id"]

    revoked, changed = ledger.revoke_credential(
        credential_id,
        actor="local-human-owner",
        reason="Owner rotated the local agent credential.",
    )
    replay, replay_changed = ledger.revoke_credential(
        credential_id,
        actor="local-human-owner",
        reason="Owner repeated the same revocation request.",
    )

    assert changed is True
    assert replay_changed is False
    assert revoked["revoked"] is True
    assert replay == revoked
    assert ledger.authenticate(issued["credential"]) is None
    events = ledger.list_events(credential_id)
    assert [event["event_type"] for event in events] == [
        "credential_issued",
        "credential_revoked",
    ]
    assert events[-1]["actor"] == "local-human-owner"
    with sqlite3.connect(ledger.database_path) as connection:
        stored_digest = connection.execute(
            "SELECT token_digest FROM agent_credentials WHERE credential_id=?",
            (credential_id,),
        ).fetchone()[0]
    serialized_events = repr(events)
    assert issued["credential"] not in serialized_events
    assert stored_digest not in serialized_events


def test_credentials_are_scoped_to_registered_agent_ids(tmp_path):
    ledger = AgentCredentialLedger(str(tmp_path / "agent-credentials.sqlite3"))

    with pytest.raises(AgentCredentialError, match="registered agent"):
        ledger.issue_credential(agent_id="owner", actor="local-human-owner")
    with pytest.raises(AgentCredentialError, match="actor"):
        ledger.issue_credential(agent_id="research", actor="owner id with spaces")

    issued = ledger.issue_credential(agent_id="research", actor="local-human-owner")
    assert [item["agent_id"] for item in ledger.list_credentials(agent_id="research")] == [
        "research"
    ]
    assert ledger.list_credentials(agent_id="critic") == []
    assert issued["metadata"]["agent_id"] == "research"


def test_revocation_rejects_unknown_credentials_and_invalid_reasons(tmp_path):
    ledger = AgentCredentialLedger(str(tmp_path / "agent-credentials.sqlite3"))

    with pytest.raises(AgentCredentialNotFound):
        ledger.revoke_credential(
            "00000000-0000-4000-8000-000000000000",
            actor="local-human-owner",
            reason="Revoke unknown credential.",
        )

    issued = ledger.issue_credential(agent_id="research", actor="local-human-owner")
    with pytest.raises(AgentCredentialError, match="reason"):
        ledger.revoke_credential(
            issued["metadata"]["credential_id"],
            actor="local-human-owner",
            reason="bad",
        )


def test_credential_identity_and_audit_history_are_immutable(tmp_path):
    database = str(tmp_path / "agent-credentials.sqlite3")
    ledger = AgentCredentialLedger(database)
    issued = ledger.issue_credential(agent_id="reviewer", actor="local-human-owner")
    credential_id = issued["metadata"]["credential_id"]
    event = ledger.list_events(credential_id)[0]

    with sqlite3.connect(database) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="identity is immutable"):
            connection.execute(
                "UPDATE agent_credentials SET agent_id=? WHERE credential_id=?",
                ("executive", credential_id),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "UPDATE agent_credential_events SET event_type=? WHERE event_id=?",
                ("rewritten", event["event_id"]),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "DELETE FROM agent_credential_events WHERE event_id=?",
                (event["event_id"],),
            )

    ledger.revoke_credential(
        credential_id,
        actor="local-human-owner",
        reason="Disable the credential after testing.",
    )
    with sqlite3.connect(database) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="revocation is final"):
            connection.execute(
                "UPDATE agent_credentials SET revoked_at=NULL WHERE credential_id=?",
                (credential_id,),
            )


def test_list_credentials_can_exclude_revoked_credentials(tmp_path):
    ledger = AgentCredentialLedger(str(tmp_path / "agent-credentials.sqlite3"))
    first = ledger.issue_credential(agent_id="implementer", actor="local-human-owner")
    ledger.revoke_credential(
        first["metadata"]["credential_id"],
        actor="local-human-owner",
        reason="Replace the implementer credential.",
    )
    active = ledger.issue_credential(agent_id="implementer", actor="local-human-owner")

    assert len(ledger.list_credentials(agent_id="implementer")) == 2
    assert ledger.list_credentials(agent_id="implementer", include_revoked=False) == [
        active["metadata"]
    ]
    assert ledger.list_credentials(include_revoked=False) == [active["metadata"]]
