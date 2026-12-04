from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3

import pytest

from ai_company.agent_proposal_ledger import (
    AgentProposalConflict,
    AgentProposalError,
    AgentProposalIntegrityError,
    AgentProposalKeyUnavailable,
    AgentProposalLedger,
    AgentProposalNotFound,
    SystemKeyringProposalKeyProvider,
)
from test_agent_run_ledger import create_run, setup_ledgers


ACTOR = "test-human-owner"
PROPOSAL = {
    "objective": "Implement the bounded feature without changing control-plane modules.",
    "files": [
        {
            "path": "src/features/example.py",
            "operation": "create",
            "content": "def example() -> str:\n    return 'proposal only'\n",
        }
    ],
    "acceptance_criteria": ["The proposal is reviewed before any patch is applied."],
}


class MemoryKeyProvider:
    def __init__(self, key: bytes | None = None):
        self.key = key
        self.set_calls = 0

    def get_key(self) -> bytes | None:
        return self.key

    def set_key(self, key: bytes) -> None:
        if self.key is not None:
            raise AgentProposalKeyUnavailable("A test key already exists.")
        self.key = bytes(key)
        self.set_calls += 1


class BrokenKeyProvider:
    def get_key(self) -> bytes | None:
        raise AgentProposalKeyUnavailable("The simulated OS credential store is unavailable.")

    def set_key(self, key: bytes) -> None:
        raise AgentProposalKeyUnavailable("The simulated OS credential store is unavailable.")


def create_running_ledger(tmp_path, *, key_provider=None):
    context = setup_ledgers(tmp_path)
    run, _ = create_run(context)
    running = context["runs"].start_assigned_run(
        run["run_id"], agent_id="implementer"
    )
    ledger = AgentProposalLedger(context["runs"], key_provider=key_provider or MemoryKeyProvider())
    return context, running, ledger


def test_proposal_is_aes_gcm_encrypted_source_bound_and_audited_in_existing_run_ledger(tmp_path):
    context, run, ledger = create_running_ledger(tmp_path)
    metadata, created = ledger.store_proposal(
        run["run_id"],
        proposal_type="patch_manifest",
        proposal=PROPOSAL,
        idempotency_key="proposal-patch-001",
        actor=ACTOR,
    )

    assert created is True
    assert metadata["run_id"] == run["run_id"]
    assert metadata["agent_id"] == run["agent_id"]
    assert metadata["source_sha"] == run["source_sha"]
    assert metadata["task_contract_sha256"] == run["task_contract_sha256"]
    assert metadata["key_version"] == 1
    assert metadata["encrypted_size_bytes"] > 16
    assert "proposal" not in metadata

    with sqlite3.connect(context["database"]) as conn:
        stored = conn.execute(
            """
            SELECT nonce, ciphertext, source_sha, task_contract_sha256
            FROM agent_proposals WHERE proposal_id=?
            """,
            (metadata["proposal_id"],),
        ).fetchone()
        key_state = conn.execute(
            "SELECT key_version FROM agent_proposal_key_state"
        ).fetchall()

    assert len(stored[0]) == 12
    assert len(stored[1]) > 16
    assert stored[2] == run["source_sha"]
    assert stored[3] == run["task_contract_sha256"]
    assert key_state == [(1,)]
    assert b"proposal only" not in stored[1]
    assert b"Implement the bounded feature" not in stored[1]

    read_back = ledger.get_proposal(metadata["proposal_id"])
    assert read_back["proposal"] == PROPOSAL
    assert read_back["proposal_id"] == metadata["proposal_id"]
    listed = ledger.list_proposals(run["run_id"])
    assert listed == [metadata]
    assert "proposal" not in listed[0]

    events = context["runs"].list_events(run["run_id"])
    proposal_events = [event for event in events if event["event_type"] == "proposal_stored"]
    assert len(proposal_events) == 1
    assert proposal_events[0]["actor"] == ACTOR
    assert proposal_events[0]["details"]["proposal_id"] == metadata["proposal_id"]
    assert proposal_events[0]["details"]["content_stored_encrypted"] is True
    assert "proposal only" not in json.dumps(proposal_events[0]["details"])


def test_proposal_idempotency_returns_same_encrypted_record_without_duplicate_audit(tmp_path):
    context, run, ledger = create_running_ledger(tmp_path)

    first, created = ledger.store_proposal(
        run["run_id"],
        proposal_type="implementation_plan",
        proposal=PROPOSAL,
        idempotency_key="proposal-replay-001",
        actor=ACTOR,
    )
    replay, replay_created = ledger.store_proposal(
        run["run_id"],
        proposal_type="implementation_plan",
        proposal=PROPOSAL,
        idempotency_key="proposal-replay-001",
        actor=ACTOR,
    )

    assert created is True
    assert replay_created is False
    assert replay["proposal_id"] == first["proposal_id"]
    assert replay["encrypted_size_bytes"] == first["encrypted_size_bytes"]
    assert len([
        event for event in context["runs"].list_events(run["run_id"])
        if event["event_type"] == "proposal_stored"
    ]) == 1


def test_concurrent_proposal_writes_preserve_idempotency_key_and_audit_sequence(tmp_path):
    context, run, ledger = create_running_ledger(tmp_path)
    provider = ledger.key_provider
    shared_proposal = {"summary": "Only one encrypted record may exist for this idempotency key."}

    def store_shared(_):
        return ledger.store_proposal(
            run["run_id"],
            proposal_type="test_report",
            proposal=shared_proposal,
            idempotency_key="proposal-concurrent-shared-001",
            actor=ACTOR,
        )

    with ThreadPoolExecutor(max_workers=8) as executor:
        shared_results = list(executor.map(store_shared, range(8)))

    shared_ids = {metadata["proposal_id"] for metadata, _ in shared_results}
    assert len(shared_ids) == 1
    assert sum(created for _, created in shared_results) == 1
    assert provider.set_calls == 1

    def store_unique(index):
        return ledger.store_proposal(
            run["run_id"],
            proposal_type="test_report",
            proposal={"worker": index, "summary": f"parallel proposal {index}"},
            idempotency_key=f"proposal-concurrent-unique-{index:03d}",
            actor=ACTOR,
        )

    with ThreadPoolExecutor(max_workers=8) as executor:
        unique_results = list(executor.map(store_unique, range(8)))

    assert all(created for _, created in unique_results)
    assert len({metadata["proposal_id"] for metadata, _ in unique_results}) == 8
    assert provider.set_calls == 1
    assert len(ledger.list_proposals(run["run_id"])) == 9

    events = [
        event
        for event in context["runs"].list_events(run["run_id"])
        if event["event_type"] == "proposal_stored"
    ]
    assert len(events) == 9
    sequences = [event["sequence"] for event in events]
    assert sequences == list(range(sequences[0], sequences[0] + len(sequences)))


def test_proposal_idempotency_rejects_different_type_or_content(tmp_path):
    _, run, ledger = create_running_ledger(tmp_path)
    ledger.store_proposal(
        run["run_id"],
        proposal_type="implementation_plan",
        proposal=PROPOSAL,
        idempotency_key="proposal-conflict-001",
        actor=ACTOR,
    )

    with pytest.raises(AgentProposalConflict, match="different proposal type"):
        ledger.store_proposal(
            run["run_id"],
            proposal_type="patch_manifest",
            proposal=PROPOSAL,
            idempotency_key="proposal-conflict-001",
            actor=ACTOR,
        )

    changed = {**PROPOSAL, "objective": "A different proposal objective."}
    with pytest.raises(AgentProposalConflict, match="different content"):
        ledger.store_proposal(
            run["run_id"],
            proposal_type="implementation_plan",
            proposal=changed,
            idempotency_key="proposal-conflict-001",
            actor=ACTOR,
        )


def test_proposal_key_is_created_once_and_missing_key_fails_closed_without_rotation(tmp_path):
    provider = MemoryKeyProvider()
    _, run, ledger = create_running_ledger(tmp_path, key_provider=provider)
    metadata, _ = ledger.store_proposal(
        run["run_id"],
        proposal_type="test_report",
        proposal={"summary": "All required tests passed."},
        idempotency_key="proposal-key-loss-001",
        actor=ACTOR,
    )
    original_key = provider.key
    assert original_key is not None
    assert provider.set_calls == 1

    provider.key = None
    with pytest.raises(AgentProposalKeyUnavailable, match="refusing to replace"):
        ledger.get_proposal(metadata["proposal_id"])
    with pytest.raises(AgentProposalKeyUnavailable, match="refusing to replace"):
        ledger.store_proposal(
            run["run_id"],
            proposal_type="test_report",
            proposal={"summary": "A second proposal."},
            idempotency_key="proposal-key-loss-002",
            actor=ACTOR,
        )

    assert provider.set_calls == 1
    assert provider.key is None
    assert ledger.list_proposals(run["run_id"]) == [metadata]


def test_replaced_os_key_is_detected_by_non_secret_fingerprint(tmp_path):
    provider = MemoryKeyProvider()
    _, run, ledger = create_running_ledger(tmp_path, key_provider=provider)
    metadata, _ = ledger.store_proposal(
        run["run_id"],
        proposal_type="test_report",
        proposal={"summary": "The first proposal was encrypted with the original key."},
        idempotency_key="proposal-key-replacement-001",
        actor=ACTOR,
    )
    assert provider.key is not None
    original_key = provider.key

    provider.key = b"z" * 32
    assert provider.key != original_key
    with pytest.raises(AgentProposalKeyUnavailable, match="different proposal key"):
        ledger.get_proposal(metadata["proposal_id"])
    with pytest.raises(AgentProposalKeyUnavailable, match="different proposal key"):
        ledger.store_proposal(
            run["run_id"],
            proposal_type="test_report",
            proposal={"summary": "Do not encrypt under a replacement key."},
            idempotency_key="proposal-key-replacement-002",
            actor=ACTOR,
        )
    assert provider.set_calls == 1


def test_unavailable_keyring_prevents_first_write_and_leaves_no_proposal_or_key_state(tmp_path):
    context, run, ledger = create_running_ledger(tmp_path, key_provider=BrokenKeyProvider())

    with pytest.raises(AgentProposalKeyUnavailable):
        ledger.store_proposal(
            run["run_id"],
            proposal_type="implementation_plan",
            proposal=PROPOSAL,
            idempotency_key="proposal-no-key-001",
            actor=ACTOR,
        )

    with sqlite3.connect(context["database"]) as conn:
        assert conn.execute("SELECT COUNT(*) FROM agent_proposals").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM agent_proposal_key_state").fetchone()[0] == 0
    assert not [
        event for event in context["runs"].list_events(run["run_id"])
        if event["event_type"] == "proposal_stored"
    ]


def test_proposal_rejects_missing_run_unstarted_run_and_terminal_run(tmp_path):
    context = setup_ledgers(tmp_path)
    planned, _ = create_run(context)
    ledger = AgentProposalLedger(context["runs"], key_provider=MemoryKeyProvider())

    with pytest.raises(AgentProposalError, match="running or awaiting_review"):
        ledger.store_proposal(
            planned["run_id"],
            proposal_type="implementation_plan",
            proposal=PROPOSAL,
            idempotency_key="proposal-planned-001",
            actor=ACTOR,
        )

    with pytest.raises(AgentProposalNotFound):
        ledger.store_proposal(
            "00000000-0000-4000-8000-000000000999",
            proposal_type="implementation_plan",
            proposal=PROPOSAL,
            idempotency_key="proposal-missing-001",
            actor=ACTOR,
        )

    running = context["runs"].start_assigned_run(
        planned["run_id"], agent_id="implementer"
    )
    context["runs"].transition(
        running["run_id"],
        new_status="cancelled",
        actor=ACTOR,
        reason="Cancel the test run before storing another proposal.",
    )
    with pytest.raises(AgentProposalError, match="running or awaiting_review"):
        ledger.store_proposal(
            running["run_id"],
            proposal_type="implementation_plan",
            proposal=PROPOSAL,
            idempotency_key="proposal-cancelled-001",
            actor=ACTOR,
        )


def test_proposal_rejects_invalid_types_size_actor_and_idempotency_key(tmp_path):
    _, run, ledger = create_running_ledger(tmp_path)

    invalid_calls = (
        {"proposal_type": "unknown", "proposal": PROPOSAL, "idempotency_key": "bad-type"},
        {"proposal_type": "test_report", "proposal": [], "idempotency_key": "bad-object"},
        {
            "proposal_type": "test_report",
            "proposal": {"nested": {1: "numeric object key"}},
            "idempotency_key": "bad-nested-key",
        },
        {
            "proposal_type": "test_report",
            "proposal": {"values": ("tuple is not a JSON array",)},
            "idempotency_key": "bad-tuple",
        },
        {"proposal_type": "test_report", "proposal": {"value": float("nan")}, "idempotency_key": "bad-nan"},
        {"proposal_type": "test_report", "proposal": {"value": "x" * 1_000_001}, "idempotency_key": "too-large"},
        {"proposal_type": "test_report", "proposal": PROPOSAL, "idempotency_key": "invalid key"},
    )
    for values in invalid_calls:
        with pytest.raises(AgentProposalError):
            ledger.store_proposal(
                run["run_id"], actor=ACTOR, **values
            )

    with pytest.raises(AgentProposalError, match="actor"):
        ledger.store_proposal(
            run["run_id"],
            proposal_type="test_report",
            proposal=PROPOSAL,
            idempotency_key="bad-actor",
            actor="owner\ninjected",
        )
    with pytest.raises(AgentProposalError, match="proposal_id"):
        ledger.get_proposal("../escape")
    with pytest.raises(AgentProposalError, match="limit"):
        ledger.list_proposals(run["run_id"], limit=0)


def test_proposal_ciphertext_tampering_fails_authentication(tmp_path):
    context, run, ledger = create_running_ledger(tmp_path)
    metadata, _ = ledger.store_proposal(
        run["run_id"],
        proposal_type="patch_manifest",
        proposal=PROPOSAL,
        idempotency_key="proposal-tamper-001",
        actor=ACTOR,
    )

    with sqlite3.connect(context["database"]) as conn:
        conn.execute("DROP TRIGGER agent_proposals_no_update")
        ciphertext = conn.execute(
            "SELECT ciphertext FROM agent_proposals WHERE proposal_id=?",
            (metadata["proposal_id"],),
        ).fetchone()[0]
        modified = bytes([ciphertext[0] ^ 1]) + ciphertext[1:]
        conn.execute(
            "UPDATE agent_proposals SET ciphertext=? WHERE proposal_id=?",
            (modified, metadata["proposal_id"]),
        )

    with pytest.raises(AgentProposalIntegrityError, match="authentication failed"):
        ledger.get_proposal(metadata["proposal_id"])


def test_proposal_source_metadata_tampering_is_detected_against_immutable_run(tmp_path):
    context, run, ledger = create_running_ledger(tmp_path)
    metadata, _ = ledger.store_proposal(
        run["run_id"],
        proposal_type="implementation_plan",
        proposal=PROPOSAL,
        idempotency_key="proposal-source-tamper-001",
        actor=ACTOR,
    )

    with sqlite3.connect(context["database"]) as conn:
        conn.execute("DROP TRIGGER agent_proposals_no_update")
        conn.execute(
            "UPDATE agent_proposals SET source_sha=? WHERE proposal_id=?",
            ("b" * 40, metadata["proposal_id"]),
        )

    with pytest.raises(AgentProposalIntegrityError, match="provenance"):
        ledger.get_proposal(metadata["proposal_id"])


def test_proposal_and_key_metadata_are_immutable_and_append_only(tmp_path):
    context, run, ledger = create_running_ledger(tmp_path)
    metadata, _ = ledger.store_proposal(
        run["run_id"],
        proposal_type="review_findings",
        proposal={"findings": ["Review the exact pinned source revision."]},
        idempotency_key="proposal-immutable-001",
        actor=ACTOR,
    )

    with sqlite3.connect(context["database"]) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            conn.execute(
                "UPDATE agent_proposals SET proposal_type='test_report' WHERE proposal_id=?",
                (metadata["proposal_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="cannot be deleted"):
            conn.execute(
                "DELETE FROM agent_proposals WHERE proposal_id=?",
                (metadata["proposal_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            conn.execute(
                "UPDATE agent_proposal_key_state SET key_version=2"
            )
        with pytest.raises(sqlite3.IntegrityError, match="cannot be deleted"):
            conn.execute("DELETE FROM agent_proposal_key_state")
    assert ledger.get_proposal(metadata["proposal_id"])["proposal"] == {
        "findings": ["Review the exact pinned source revision."]
    }


def test_keyring_provider_accepts_native_vault_and_rejects_alternate_backends(tmp_path):
    class WinVaultKeyring:
        __module__ = "keyring.backends.Windows"
        priority = 1

        def __init__(self):
            self.values = {}

        def get_password(self, service, username):
            return self.values.get((service, username))

        def set_password(self, service, username, password):
            self.values[(service, username)] = password

    class PlaintextKeyring:
        __module__ = "keyrings.alt.file"
        priority = 1

        def get_password(self, service, username):
            return None

        def set_password(self, service, username, password):
            pass

    backend = WinVaultKeyring()
    provider = SystemKeyringProposalKeyProvider(
        str(tmp_path / "keyring-provider.sqlite3"), backend=backend
    )
    key = b"k" * 32
    provider.set_key(key)
    assert provider.get_key() == key

    with pytest.raises(AgentProposalKeyUnavailable, match="refusing to replace"):
        provider.set_key(b"z" * 32)
    assert provider.get_key() == key

    class DBusKeyring:
        __module__ = "keyring.backends.kwallet"
        priority = 1

        def __init__(self):
            self.values = {}

        def get_password(self, service, username):
            return self.values.get((service, username))

        def set_password(self, service, username, password):
            self.values[(service, username)] = password

    kwallet_backend = DBusKeyring()
    kwallet_provider = SystemKeyringProposalKeyProvider(
        str(tmp_path / "kwallet-provider.sqlite3"), backend=kwallet_backend
    )
    kwallet_provider.set_key(key)
    assert kwallet_provider.get_key() == key

    class MisplacedDBusKeyring:
        __module__ = "keyring.backends.SecretService"
        priority = 1

        def get_password(self, service, username):
            return None

        def set_password(self, service, username, password):
            pass

    with pytest.raises(AgentProposalKeyUnavailable, match="not an approved"):
        SystemKeyringProposalKeyProvider(
            str(tmp_path / "unsafe-keyring.sqlite3"), backend=PlaintextKeyring()
        )
    with pytest.raises(AgentProposalKeyUnavailable, match="not an approved"):
        SystemKeyringProposalKeyProvider(
            str(tmp_path / "misplaced-backend.sqlite3"), backend=MisplacedDBusKeyring()
        )


def test_proposal_keyring_database_identity_is_stable_but_database_specific(tmp_path):
    first = SystemKeyringProposalKeyProvider(str(tmp_path / "first.sqlite3"), backend=Keyring())
    same = SystemKeyringProposalKeyProvider(str(tmp_path / "." / "first.sqlite3"), backend=Keyring())
    other = SystemKeyringProposalKeyProvider(str(tmp_path / "other.sqlite3"), backend=Keyring())

    assert first.username == same.username
    assert first.username != other.username


class Keyring:
    __module__ = "keyring.backends.SecretService"
    priority = 1

    def get_password(self, service, username):
        return None

    def set_password(self, service, username, password):
        pass

def test_run_has_bounded_immutable_proposal_count_and_replay_does_not_consume_capacity(tmp_path):
    _context, run, ledger = create_running_ledger(tmp_path)
    first_key = "bounded-proposal-1"

    for index in range(4):
        metadata, created = ledger.store_proposal(
            run["run_id"],
            proposal_type="implementation_plan",
            proposal=PROPOSAL,
            idempotency_key=f"bounded-proposal-{index + 1}",
            actor=ACTOR,
            max_proposals_per_run=4,
        )
        assert created is True
        assert metadata["run_id"] == run["run_id"]

    replay, created = ledger.store_proposal(
        run["run_id"],
        proposal_type="implementation_plan",
        proposal=PROPOSAL,
        idempotency_key=first_key,
        actor=ACTOR,
        max_proposals_per_run=4,
    )

    assert created is False
    assert replay["run_id"] == run["run_id"]
    assert len(ledger.list_proposals(run["run_id"])) == 4

    with pytest.raises(AgentProposalError, match="no more than 4 immutable proposals"):
        ledger.store_proposal(
            run["run_id"],
            proposal_type="implementation_plan",
            proposal=PROPOSAL,
            idempotency_key="bounded-proposal-5",
            actor=ACTOR,
            max_proposals_per_run=4,
        )

    assert len(ledger.list_proposals(run["run_id"])) == 4

