from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .agent_run_ledger import AgentRunLedger


_PROPOSAL_TYPES = frozenset({
    "implementation_plan",
    "patch_manifest",
    "test_report",
    "review_findings",
})
_ALLOWED_RUN_STATES = frozenset({"running", "awaiting_review"})
_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_ACTOR_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_KEY_BYTES = 32
_NONCE_BYTES = 12
_TAG_BYTES = 16
_MAX_PROPOSAL_BYTES = 1_000_000
_MAX_PATCH_BUNDLE_BYTES = 1_000_000
_KEY_VERSION = 1
_KEYRING_SERVICE = "ai-business-ecosystem.agent-proposals.v1"
_OS_BACKEND_CLASSES = {
    "keyring.backends.Windows": frozenset({"WinVaultKeyring"}),
    "keyring.backends.macOS": frozenset({"Keyring"}),
    "keyring.backends.SecretService": frozenset({"Keyring"}),
    "keyring.backends.kwallet": frozenset({"DBusKeyring"}),
}


class AgentProposalError(ValueError):
    """A proposal payload or persistence operation failed validation."""


class AgentProposalNotFound(AgentProposalError):
    """A requested proposal does not exist."""


class AgentProposalConflict(AgentProposalError):
    """An idempotency key or immutable proposal identity conflicts."""


class AgentProposalKeyUnavailable(AgentProposalError):
    """The required OS-backed encryption key is unavailable or invalid."""


class AgentProposalIntegrityError(AgentProposalError):
    """Stored proposal metadata or authenticated ciphertext failed verification."""


class ProposalKeyProvider(Protocol):
    """Minimal key-provider contract; implementations must never persist keys in SQLite."""

    def get_key(self) -> bytes | None:
        """Return the existing 256-bit key, or None when no key has been provisioned."""

    def set_key(self, key: bytes) -> None:
        """Provision a key in the external secure store and verify it can be read back."""


class SystemKeyringProposalKeyProvider:
    """Store the AES key in a supported native OS credential vault via python-keyring.

    Insecure, null, file-backed and third-party keyring backends are deliberately rejected.
    The default backend must be a core Windows Credential Locker, macOS Keychain,
    Freedesktop Secret Service or KDE KWallet implementation with positive priority.
    """

    def __init__(self, database_path: str, *, backend: Any | None = None) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise AgentProposalKeyUnavailable("A file-backed database identity is required.")
        if database_path == ":memory:" or database_path.startswith("file:"):
            raise AgentProposalKeyUnavailable("Proposal encryption requires a stable file-backed database.")
        try:
            canonical_path = str(Path(database_path).expanduser().resolve(strict=False))
            identity = hashlib.sha256(canonical_path.encode("utf-8")).hexdigest()
            self.username = f"database-{identity}"
            if backend is None:
                import keyring

                backend = keyring.get_keyring()
            self._backend = backend
            self._validate_backend(backend)
        except AgentProposalKeyUnavailable:
            raise
        except Exception:
            raise AgentProposalKeyUnavailable(
                "The operating-system credential store could not be initialized."
            ) from None

    @staticmethod
    def _validate_backend(backend: Any) -> None:
        backend_type = type(backend)
        module = backend_type.__module__
        approved_class_names = _OS_BACKEND_CLASSES.get(module, frozenset())
        try:
            priority = float(getattr(backend, "priority", 0))
        except (TypeError, ValueError, OverflowError):
            priority = 0
        if backend_type.__name__ not in approved_class_names or priority <= 0:
            raise AgentProposalKeyUnavailable(
                "The selected keyring backend is not an approved OS credential vault."
            )

    @staticmethod
    def _encode_key(key: bytes) -> str:
        if not isinstance(key, bytes) or len(key) != _KEY_BYTES:
            raise AgentProposalKeyUnavailable("Only a 256-bit proposal encryption key is accepted.")
        return base64.urlsafe_b64encode(key).decode("ascii")

    @staticmethod
    def _decode_key(value: str) -> bytes:
        if not isinstance(value, str):
            raise AgentProposalKeyUnavailable("The OS credential store returned an invalid key value.")
        try:
            decoded = base64.b64decode(value.encode("ascii"), altchars=b"-_", validate=True)
        except (UnicodeEncodeError, binascii.Error, ValueError):
            raise AgentProposalKeyUnavailable("The OS credential store returned an invalid key value.") from None
        if len(decoded) != _KEY_BYTES:
            raise AgentProposalKeyUnavailable("The OS credential store returned a key with the wrong length.")
        return decoded

    def get_key(self) -> bytes | None:
        try:
            stored = self._backend.get_password(_KEYRING_SERVICE, self.username)
        except Exception:
            raise AgentProposalKeyUnavailable(
                "The OS credential store could not retrieve the proposal key."
            ) from None
        if stored is None:
            return None
        return self._decode_key(stored)

    def set_key(self, key: bytes) -> None:
        encoded = self._encode_key(key)
        try:
            existing = self._backend.get_password(_KEYRING_SERVICE, self.username)
            if existing is not None:
                raise AgentProposalKeyUnavailable(
                    "A proposal key already exists; refusing to replace it."
                )
            self._backend.set_password(_KEYRING_SERVICE, self.username, encoded)
            verified = self._backend.get_password(_KEYRING_SERVICE, self.username)
        except AgentProposalKeyUnavailable:
            raise
        except Exception:
            raise AgentProposalKeyUnavailable(
                "The OS credential store could not provision the proposal key."
            ) from None
        if not isinstance(verified, str) or not hmac.compare_digest(verified, encoded):
            raise AgentProposalKeyUnavailable(
                "The OS credential store did not return the exact key that was provisioned."
            )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _uuid(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _UUID_RE.fullmatch(value):
        raise AgentProposalError(f"{field} must be a canonical lowercase UUID.")
    try:
        if str(uuid.UUID(value)) != value:
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise AgentProposalError(f"{field} must be a canonical lowercase UUID.") from None
    return value


def _actor(value: Any) -> str:
    if not isinstance(value, str) or not _ACTOR_RE.fullmatch(value):
        raise AgentProposalError("actor must be a validated audit identifier.")
    return value


def _is_json_value(value: Any) -> bool:
    """Return whether a value is composed only of strict JSON-native types."""
    if value is None or type(value) in (str, bool, int, float):
        return True
    if type(value) is list:
        return all(_is_json_value(item) for item in value)
    if type(value) is dict:
        return all(
            type(key) is str and _is_json_value(item)
            for key, item in value.items()
        )
    return False


def _canonical_proposal(value: Any) -> bytes:
    if not isinstance(value, dict):
        raise AgentProposalError("proposal must be a JSON object with string keys.")
    try:
        if not _is_json_value(value):
            raise AgentProposalError("proposal must contain only valid JSON values.")
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8", "strict")
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError):
        raise AgentProposalError("proposal must contain only valid JSON values.") from None
    if not encoded or len(encoded) > _MAX_PROPOSAL_BYTES:
        raise AgentProposalError("proposal must contain 1-1,000,000 UTF-8 bytes.")
    return encoded


def _row_metadata(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "proposal_id": row["proposal_id"],
        "run_id": row["run_id"],
        "proposal_type": row["proposal_type"],
        "schema_version": row["schema_version"],
        "key_version": row["key_version"],
        "agent_id": row["agent_id"],
        "source_branch": row["source_branch"],
        "source_sha": row["source_sha"],
        "task_contract_sha256": row["task_contract_sha256"],
        "encrypted_size_bytes": len(row["ciphertext"]),
        "created_by": row["created_by"],
        "created_at": row["created_at"],
    }


def _patch_bundle_metadata(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "patch_bundle_id": row["patch_bundle_id"],
        "run_id": row["run_id"],
        "manifest_proposal_id": row["manifest_proposal_id"],
        "schema_version": row["schema_version"],
        "key_version": row["key_version"],
        "agent_id": row["agent_id"],
        "source_branch": row["source_branch"],
        "source_sha": row["source_sha"],
        "task_contract_sha256": row["task_contract_sha256"],
        "encrypted_size_bytes": len(row["ciphertext"]),
        "created_by": row["created_by"],
        "created_at": row["created_at"],
    }


class AgentProposalLedger:
    """Persist bounded proposals encrypted at rest and bound to an existing agent run.

    Proposal ciphertext lives in the same SQLite database as AgentRunLedger. The AES key
    lives only in the operating-system credential store. Run lifecycle and audit history
    remain owned by AgentRunLedger; this class appends proposal metadata events to that
    existing event table and does not create tasks, transition runs, dispatch providers,
    deliver messages, execute patches or modify repository files.
    """

    def __init__(
        self,
        run_ledger: AgentRunLedger,
        *,
        key_provider: ProposalKeyProvider | None = None,
    ) -> None:
        if not isinstance(run_ledger, AgentRunLedger):
            raise TypeError("run_ledger must be an AgentRunLedger.")
        self.run_ledger = run_ledger
        self.database_path = run_ledger.database_path
        if key_provider is None:
            key_provider = SystemKeyringProposalKeyProvider(self.database_path)
        if not callable(getattr(key_provider, "get_key", None)) or not callable(
            getattr(key_provider, "set_key", None)
        ):
            raise TypeError("key_provider must implement get_key() and set_key().")
        self.key_provider = key_provider
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database_path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=10000")
        return conn

    def _initialize(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS agent_proposal_key_state (
                    key_version INTEGER PRIMARY KEY CHECK (key_version = 1),
                    key_fingerprint TEXT NOT NULL CHECK (length(key_fingerprint) = 64),
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS agent_proposals (
                    proposal_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    proposal_type TEXT NOT NULL CHECK (
                        proposal_type IN (
                            'implementation_plan', 'patch_manifest',
                            'test_report', 'review_findings'
                        )
                    ),
                    schema_version INTEGER NOT NULL CHECK (schema_version = 1),
                    key_version INTEGER NOT NULL REFERENCES
                        agent_proposal_key_state(key_version) ON DELETE RESTRICT,
                    agent_id TEXT NOT NULL,
                    source_branch TEXT NOT NULL,
                    source_sha TEXT NOT NULL CHECK (length(source_sha) = 40),
                    task_contract_sha256 TEXT NOT NULL
                        CHECK (length(task_contract_sha256) = 64),
                    idempotency_key TEXT NOT NULL,
                    nonce BLOB NOT NULL CHECK (length(nonce) = 12),
                    ciphertext BLOB NOT NULL CHECK (length(ciphertext) BETWEEN 17 AND 1000016),
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(run_id, idempotency_key)
                );

                CREATE INDEX IF NOT EXISTS agent_proposals_run_idx
                    ON agent_proposals(run_id, created_at, proposal_id);

                -- Patch contents are a separate encrypted child artifact. Keeping this data
                -- outside the proposal-type CHECK constraint avoids rebuilding legacy tables.
                CREATE TABLE IF NOT EXISTS agent_patch_bundles (
                    patch_bundle_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    manifest_proposal_id TEXT NOT NULL REFERENCES
                        agent_proposals(proposal_id) ON DELETE RESTRICT,
                    schema_version INTEGER NOT NULL CHECK (schema_version = 1),
                    key_version INTEGER NOT NULL REFERENCES
                        agent_proposal_key_state(key_version) ON DELETE RESTRICT,
                    agent_id TEXT NOT NULL,
                    source_branch TEXT NOT NULL,
                    source_sha TEXT NOT NULL CHECK (length(source_sha) = 40),
                    task_contract_sha256 TEXT NOT NULL
                        CHECK (length(task_contract_sha256) = 64),
                    idempotency_key TEXT NOT NULL,
                    nonce BLOB NOT NULL CHECK (length(nonce) = 12),
                    ciphertext BLOB NOT NULL CHECK (length(ciphertext) BETWEEN 17 AND 1000016),
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(run_id, idempotency_key),
                    UNIQUE(run_id, manifest_proposal_id)
                );

                CREATE INDEX IF NOT EXISTS agent_patch_bundles_run_idx
                    ON agent_patch_bundles(run_id, created_at, patch_bundle_id);

                CREATE TRIGGER IF NOT EXISTS agent_patch_bundles_no_update
                BEFORE UPDATE ON agent_patch_bundles
                BEGIN
                    SELECT RAISE(ABORT, 'agent patch bundles are immutable');
                END;

                CREATE TRIGGER IF NOT EXISTS agent_patch_bundles_no_delete
                BEFORE DELETE ON agent_patch_bundles
                BEGIN
                    SELECT RAISE(ABORT, 'agent patch bundles cannot be deleted');
                END;

                CREATE TRIGGER IF NOT EXISTS agent_proposals_no_update
                BEFORE UPDATE ON agent_proposals
                BEGIN
                    SELECT RAISE(ABORT, 'agent proposals are immutable');
                END;

                CREATE TRIGGER IF NOT EXISTS agent_proposals_no_delete
                BEFORE DELETE ON agent_proposals
                BEGIN
                    SELECT RAISE(ABORT, 'agent proposals cannot be deleted');
                END;

                CREATE TRIGGER IF NOT EXISTS agent_proposal_key_state_no_update
                BEFORE UPDATE ON agent_proposal_key_state
                BEGIN
                    SELECT RAISE(ABORT, 'proposal key metadata is immutable');
                END;

                CREATE TRIGGER IF NOT EXISTS agent_proposal_key_state_no_delete
                BEFORE DELETE ON agent_proposal_key_state
                BEGIN
                    SELECT RAISE(ABORT, 'proposal key metadata cannot be deleted');
                END;
                """
            )

    def _load_key(self, conn: sqlite3.Connection, *, allow_create: bool) -> bytes:
        state = conn.execute(
            "SELECT key_version, key_fingerprint FROM agent_proposal_key_state WHERE key_version=?",
            (_KEY_VERSION,),
        ).fetchone()
        try:
            key = self.key_provider.get_key()
        except AgentProposalKeyUnavailable:
            raise
        except Exception:
            raise AgentProposalKeyUnavailable("The proposal key provider failed closed.") from None

        if state is not None:
            if key is None:
                raise AgentProposalKeyUnavailable(
                    "The proposal key is missing from the OS credential store; refusing to replace it."
                )
            if not isinstance(key, bytes) or len(key) != _KEY_BYTES:
                raise AgentProposalKeyUnavailable("The proposal key is not a valid 256-bit key.")
            fingerprint = hashlib.sha256(key).hexdigest()
            if not hmac.compare_digest(state["key_fingerprint"], fingerprint):
                raise AgentProposalKeyUnavailable(
                    "The OS credential store returned a different proposal key; refusing to continue."
                )
            return key

        existing_proposal = conn.execute("SELECT 1 FROM agent_proposals LIMIT 1").fetchone()
        if existing_proposal is not None:
            raise AgentProposalIntegrityError(
                "Proposal key metadata is missing while encrypted proposals still exist."
            )
        if key is None:
            if not allow_create:
                raise AgentProposalKeyUnavailable("No proposal encryption key has been provisioned.")
            key = AESGCM.generate_key(bit_length=256)
            try:
                self.key_provider.set_key(key)
                verified = self.key_provider.get_key()
            except AgentProposalKeyUnavailable:
                raise
            except Exception:
                raise AgentProposalKeyUnavailable(
                    "The proposal key could not be provisioned in the OS credential store."
                ) from None
            if not isinstance(verified, bytes) or not hmac.compare_digest(verified, key):
                raise AgentProposalKeyUnavailable(
                    "The proposal key could not be verified after OS credential-store provisioning."
                )
        if not isinstance(key, bytes) or len(key) != _KEY_BYTES:
            raise AgentProposalKeyUnavailable("The proposal key is not a valid 256-bit key.")
        fingerprint = hashlib.sha256(key).hexdigest()
        conn.execute(
            """
            INSERT INTO agent_proposal_key_state(key_version, key_fingerprint, created_at)
            VALUES (?, ?, ?)
            """,
            (_KEY_VERSION, fingerprint, _now()),
        )
        return key

    @staticmethod
    def _associated_data(row: dict[str, Any]) -> bytes:
        envelope = {
            "schema_version": row["schema_version"],
            "proposal_id": row["proposal_id"],
            "run_id": row["run_id"],
            "proposal_type": row["proposal_type"],
            "key_version": row["key_version"],
            "agent_id": row["agent_id"],
            "source_branch": row["source_branch"],
            "source_sha": row["source_sha"],
            "task_contract_sha256": row["task_contract_sha256"],
            "idempotency_key": row["idempotency_key"],
            "created_by": row["created_by"],
            "created_at": row["created_at"],
        }
        return json.dumps(
            envelope, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")

    @staticmethod
    def _patch_bundle_associated_data(row: dict[str, Any]) -> bytes:
        envelope = {
            "schema_version": row["schema_version"],
            "patch_bundle_id": row["patch_bundle_id"],
            "run_id": row["run_id"],
            "manifest_proposal_id": row["manifest_proposal_id"],
            "key_version": row["key_version"],
            "agent_id": row["agent_id"],
            "source_branch": row["source_branch"],
            "source_sha": row["source_sha"],
            "task_contract_sha256": row["task_contract_sha256"],
            "idempotency_key": row["idempotency_key"],
            "created_by": row["created_by"],
            "created_at": row["created_at"],
        }
        return json.dumps(
            envelope,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8", "strict")

    @staticmethod
    def _validate_run_binding(row: sqlite3.Row, run: sqlite3.Row) -> None:
        if (
            row["run_id"] != run["run_id"]
            or row["agent_id"] != run["agent_id"]
            or row["source_branch"] != run["source_branch"]
            or row["source_sha"] != run["source_sha"]
            or row["task_contract_sha256"] != run["task_contract_sha256"]
        ):
            raise AgentProposalIntegrityError(
                "Proposal provenance no longer matches its immutable source-bound run."
            )

    def _decrypt_row(
        self, conn: sqlite3.Connection, row: sqlite3.Row, run: sqlite3.Row
    ) -> dict[str, Any]:
        self._validate_run_binding(row, run)
        if row["schema_version"] != 1 or row["key_version"] != _KEY_VERSION:
            raise AgentProposalIntegrityError("The proposal uses an unsupported schema or key version.")
        if (
            len(row["nonce"]) != _NONCE_BYTES
            or not _TAG_BYTES + 1 <= len(row["ciphertext"]) <= _MAX_PROPOSAL_BYTES + _TAG_BYTES
        ):
            raise AgentProposalIntegrityError("The encrypted proposal envelope is malformed.")
        key = self._load_key(conn, allow_create=False)
        try:
            plaintext = AESGCM(key).decrypt(
                row["nonce"], row["ciphertext"], self._associated_data(dict(row))
            )
        except InvalidTag:
            raise AgentProposalIntegrityError(
                "Proposal authentication failed; ciphertext or its bound metadata was changed."
            ) from None
        except (TypeError, ValueError):
            raise AgentProposalIntegrityError("The encrypted proposal could not be authenticated.") from None
        try:
            proposal = json.loads(plaintext.decode("utf-8", "strict"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise AgentProposalIntegrityError("Authenticated proposal content is not valid JSON.") from None
        if not isinstance(proposal, dict):
            raise AgentProposalIntegrityError("Authenticated proposal content is not a JSON object.")
        return proposal

    def _decrypt_patch_bundle_row(
        self,
        conn: sqlite3.Connection,
        row: sqlite3.Row,
        run: sqlite3.Row,
    ) -> dict[str, Any]:
        self._validate_run_binding(row, run)
        if row["schema_version"] != 1 or row["key_version"] != _KEY_VERSION:
            raise AgentProposalIntegrityError(
                "The patch bundle uses an unsupported schema or key version."
            )
        if (
            len(row["nonce"]) != _NONCE_BYTES
            or not _TAG_BYTES + 1
            <= len(row["ciphertext"])
            <= _MAX_PATCH_BUNDLE_BYTES + _TAG_BYTES
        ):
            raise AgentProposalIntegrityError("The encrypted patch-bundle envelope is malformed.")

        manifest = conn.execute(
            """
            SELECT * FROM agent_proposals
            WHERE proposal_id=? AND run_id=? AND proposal_type='patch_manifest'
            """,
            (row["manifest_proposal_id"], row["run_id"]),
        ).fetchone()
        if manifest is None:
            raise AgentProposalIntegrityError(
                "The patch bundle's source-bound manifest is missing or invalid."
            )
        self._validate_run_binding(manifest, run)

        key = self._load_key(conn, allow_create=False)
        try:
            plaintext = AESGCM(key).decrypt(
                row["nonce"],
                row["ciphertext"],
                self._patch_bundle_associated_data(dict(row)),
            )
        except InvalidTag:
            raise AgentProposalIntegrityError(
                "Patch-bundle authentication failed; ciphertext or its bound metadata changed."
            ) from None
        except (TypeError, ValueError):
            raise AgentProposalIntegrityError(
                "The encrypted patch bundle could not be authenticated."
            ) from None
        try:
            bundle = json.loads(plaintext.decode("utf-8", "strict"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise AgentProposalIntegrityError(
                "Authenticated patch-bundle content is not valid JSON."
            ) from None
        if not isinstance(bundle, dict):
            raise AgentProposalIntegrityError(
                "Authenticated patch-bundle content is not a JSON object."
            )
        return bundle

    @staticmethod
    def _append_patch_bundle_event(
        conn: sqlite3.Connection,
        *,
        run_id: str,
        actor: str,
        patch_bundle_id: str,
        manifest_proposal_id: str,
        encrypted_size_bytes: int,
        created_at: str,
    ) -> None:
        row = conn.execute(
            "SELECT COALESCE(MAX(sequence), 0) AS n FROM agent_run_events WHERE run_id=?",
            (run_id,),
        ).fetchone()
        sequence = int(row["n"]) + 1
        details = json.dumps(
            {
                "patch_bundle_id": patch_bundle_id,
                "manifest_proposal_id": manifest_proposal_id,
                "encrypted_size_bytes": encrypted_size_bytes,
                "key_version": _KEY_VERSION,
                "content_stored_encrypted": True,
            },
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        conn.execute(
            """
            INSERT INTO agent_run_events(
                event_id, run_id, sequence, event_type, actor, details_json, created_at
            ) VALUES (?, ?, ?, 'patch_bundle_stored', ?, ?, ?)
            """,
            (str(uuid.uuid4()), run_id, sequence, actor, details, created_at),
        )

    @staticmethod
    def _append_run_event(
        conn: sqlite3.Connection,
        *,
        run_id: str,
        actor: str,
        proposal_id: str,
        proposal_type: str,
        encrypted_size_bytes: int,
        created_at: str,
    ) -> None:
        row = conn.execute(
            "SELECT COALESCE(MAX(sequence), 0) AS n FROM agent_run_events WHERE run_id=?",
            (run_id,),
        ).fetchone()
        sequence = int(row["n"]) + 1
        details = json.dumps(
            {
                "proposal_id": proposal_id,
                "proposal_type": proposal_type,
                "encrypted_size_bytes": encrypted_size_bytes,
                "key_version": _KEY_VERSION,
                "content_stored_encrypted": True,
            },
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        conn.execute(
            """
            INSERT INTO agent_run_events(
                event_id, run_id, sequence, event_type, actor, details_json, created_at
            ) VALUES (?, ?, ?, 'proposal_stored', ?, ?, ?)
            """,
            (str(uuid.uuid4()), run_id, sequence, actor, details, created_at),
        )

    def store_proposal(
        self,
        run_id: str,
        *,
        proposal_type: str,
        proposal: dict[str, Any],
        idempotency_key: str,
        actor: str,
        max_proposals_per_run: int | None = None,
        require_running_for_new: bool = False,
    ) -> tuple[dict[str, Any], bool]:
        if not isinstance(require_running_for_new, bool):
            raise AgentProposalError("require_running_for_new must be a boolean.")
        if max_proposals_per_run is not None and (
            isinstance(max_proposals_per_run, bool)
            or not isinstance(max_proposals_per_run, int)
            or not 1 <= max_proposals_per_run <= 500
        ):
            raise AgentProposalError("max_proposals_per_run must be between 1 and 500.")
        clean_run_id = _uuid(run_id, "run_id")
        clean_actor = _actor(actor)
        if not isinstance(proposal_type, str) or proposal_type not in _PROPOSAL_TYPES:
            raise AgentProposalError("proposal_type is not supported.")
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_RE.fullmatch(idempotency_key):
            raise AgentProposalError("idempotency_key must be 1-128 safe ASCII characters.")
        plaintext = _canonical_proposal(proposal)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            run = conn.execute(
                "SELECT * FROM agent_runs WHERE run_id=?", (clean_run_id,)
            ).fetchone()
            if run is None:
                raise AgentProposalNotFound("The source-bound agent run was not found.")
            if run["status"] not in _ALLOWED_RUN_STATES:
                raise AgentProposalError(
                    "Proposals can be stored only while a run is running or awaiting_review."
                )

            existing = conn.execute(
                """
                SELECT * FROM agent_proposals
                WHERE run_id=? AND idempotency_key=?
                """,
                (clean_run_id, idempotency_key),
            ).fetchone()
            if existing is not None:
                if existing["proposal_type"] != proposal_type:
                    raise AgentProposalConflict(
                        "The proposal idempotency key already belongs to a different proposal type."
                    )
                existing_run = conn.execute(
                    "SELECT * FROM agent_runs WHERE run_id=?", (clean_run_id,)
                ).fetchone()
                assert existing_run is not None
                existing_proposal = self._decrypt_row(conn, existing, existing_run)
                if not hmac.compare_digest(
                    _canonical_proposal(existing_proposal), plaintext
                ):
                    raise AgentProposalConflict(
                        "The proposal idempotency key already belongs to different content."
                    )
                result = _row_metadata(existing)
                conn.commit()
                return result, False

            # The transaction lock makes this check atomic with the run-state read.
            # Existing idempotent submissions above remain replayable after request-review,
            # but a fresh proposal cannot be appended after the review boundary.
            if require_running_for_new and run["status"] != "running":
                raise AgentProposalError(
                    "New proposals may be stored only while the run is running."
                )

            if max_proposals_per_run is not None:
                proposal_count = conn.execute(
                    "SELECT COUNT(*) AS n FROM agent_proposals WHERE run_id=?",
                    (clean_run_id,),
                ).fetchone()["n"]
                if proposal_count >= max_proposals_per_run:
                    raise AgentProposalError(
                        f"A run may contain no more than {max_proposals_per_run} immutable proposals."
                    )

            key = self._load_key(conn, allow_create=True)
            proposal_id = str(uuid.uuid4())
            created_at = _now()
            envelope = {
                "schema_version": 1,
                "proposal_id": proposal_id,
                "run_id": clean_run_id,
                "proposal_type": proposal_type,
                "key_version": _KEY_VERSION,
                "agent_id": run["agent_id"],
                "source_branch": run["source_branch"],
                "source_sha": run["source_sha"],
                "task_contract_sha256": run["task_contract_sha256"],
                "idempotency_key": idempotency_key,
                "created_by": clean_actor,
                "created_at": created_at,
            }
            nonce = os.urandom(_NONCE_BYTES)
            ciphertext = AESGCM(key).encrypt(
                nonce, plaintext, self._associated_data(envelope)
            )
            conn.execute(
                """
                INSERT INTO agent_proposals(
                    proposal_id, run_id, proposal_type, schema_version, key_version,
                    agent_id, source_branch, source_sha, task_contract_sha256,
                    idempotency_key, nonce, ciphertext, created_by, created_at
                ) VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    proposal_id,
                    clean_run_id,
                    proposal_type,
                    _KEY_VERSION,
                    run["agent_id"],
                    run["source_branch"],
                    run["source_sha"],
                    run["task_contract_sha256"],
                    idempotency_key,
                    nonce,
                    ciphertext,
                    clean_actor,
                    created_at,
                ),
            )
            self._append_run_event(
                conn,
                run_id=clean_run_id,
                actor=clean_actor,
                proposal_id=proposal_id,
                proposal_type=proposal_type,
                encrypted_size_bytes=len(ciphertext),
                created_at=created_at,
            )
            row = conn.execute(
                "SELECT * FROM agent_proposals WHERE proposal_id=?", (proposal_id,)
            ).fetchone()
            assert row is not None
            result = _row_metadata(row)
            conn.commit()
            return result, True
        except sqlite3.IntegrityError as exc:
            if conn.in_transaction:
                conn.rollback()
            raise AgentProposalConflict(
                "The proposal conflicted with an existing immutable record."
            ) from exc
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def get_proposal(self, proposal_id: str) -> dict[str, Any]:
        clean_id = _uuid(proposal_id, "proposal_id")
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM agent_proposals WHERE proposal_id=?", (clean_id,)
            ).fetchone()
            if row is None:
                raise AgentProposalNotFound("The proposal was not found.")
            run = conn.execute(
                "SELECT * FROM agent_runs WHERE run_id=?", (row["run_id"],)
            ).fetchone()
            if run is None:
                raise AgentProposalIntegrityError("The proposal's source-bound run is missing.")
            proposal = self._decrypt_row(conn, row, run)
            return {**_row_metadata(row), "proposal": proposal}
        finally:
            conn.close()

    def store_patch_bundle(
        self,
        run_id: str,
        *,
        manifest_proposal_id: str,
        patch_bundle: dict[str, Any],
        idempotency_key: str,
        actor: str,
        max_bundles_per_run: int = 4,
        require_running_for_new: bool = True,
    ) -> tuple[dict[str, Any], bool]:
        """Persist one source-bound patch bundle encrypted and linked to its manifest."""
        if (
            isinstance(max_bundles_per_run, bool)
            or not isinstance(max_bundles_per_run, int)
            or not 1 <= max_bundles_per_run <= 100
        ):
            raise AgentProposalError("max_bundles_per_run must be between 1 and 100.")
        if not isinstance(require_running_for_new, bool):
            raise AgentProposalError("require_running_for_new must be a boolean.")
        clean_run_id = _uuid(run_id, "run_id")
        clean_manifest_id = _uuid(manifest_proposal_id, "manifest_proposal_id")
        clean_actor = _actor(actor)
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_RE.fullmatch(idempotency_key):
            raise AgentProposalError("idempotency_key must be 1-128 safe ASCII characters.")
        if (
            not isinstance(patch_bundle, dict)
            or patch_bundle.get("manifest_proposal_id") != clean_manifest_id
        ):
            raise AgentProposalError(
                "patch_bundle must identify the exact manifest_proposal_id being stored."
            )
        plaintext = _canonical_proposal(patch_bundle)
        if len(plaintext) > _MAX_PATCH_BUNDLE_BYTES:
            raise AgentProposalError("patch bundle must fit within 1,000,000 UTF-8 bytes.")

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            run = conn.execute(
                "SELECT * FROM agent_runs WHERE run_id=?", (clean_run_id,)
            ).fetchone()
            if run is None:
                raise AgentProposalNotFound("The source-bound agent run was not found.")
            if run["status"] not in _ALLOWED_RUN_STATES:
                raise AgentProposalError(
                    "Patch bundles can be stored only while a run is running or awaiting_review."
                )

            manifest = conn.execute(
                """
                SELECT * FROM agent_proposals
                WHERE proposal_id=? AND run_id=? AND proposal_type='patch_manifest'
                """,
                (clean_manifest_id, clean_run_id),
            ).fetchone()
            if manifest is None:
                raise AgentProposalNotFound(
                    "The source-bound patch manifest was not found for this run."
                )
            self._validate_run_binding(manifest, run)

            existing = conn.execute(
                """
                SELECT * FROM agent_patch_bundles
                WHERE run_id=? AND idempotency_key=?
                """,
                (clean_run_id, idempotency_key),
            ).fetchone()
            if existing is not None:
                if existing["manifest_proposal_id"] != clean_manifest_id:
                    raise AgentProposalConflict(
                        "The patch-bundle idempotency key belongs to a different manifest."
                    )
                existing_run = conn.execute(
                    "SELECT * FROM agent_runs WHERE run_id=?", (clean_run_id,)
                ).fetchone()
                assert existing_run is not None
                existing_bundle = self._decrypt_patch_bundle_row(
                    conn, existing, existing_run
                )
                if not hmac.compare_digest(_canonical_proposal(existing_bundle), plaintext):
                    raise AgentProposalConflict(
                        "The patch-bundle idempotency key already belongs to different content."
                    )
                result = _patch_bundle_metadata(existing)
                conn.commit()
                return result, False

            if require_running_for_new and run["status"] != "running":
                raise AgentProposalError(
                    "New patch bundles may be stored only while the run is running."
                )

            existing_manifest_bundle = conn.execute(
                """
                SELECT patch_bundle_id FROM agent_patch_bundles
                WHERE run_id=? AND manifest_proposal_id=?
                """,
                (clean_run_id, clean_manifest_id),
            ).fetchone()
            if existing_manifest_bundle is not None:
                raise AgentProposalConflict(
                    "A patch bundle is already immutably stored for this manifest."
                )

            bundle_count = conn.execute(
                "SELECT COUNT(*) AS n FROM agent_patch_bundles WHERE run_id=?",
                (clean_run_id,),
            ).fetchone()["n"]
            if bundle_count >= max_bundles_per_run:
                raise AgentProposalError(
                    f"A run may contain no more than {max_bundles_per_run} patch bundles."
                )

            key = self._load_key(conn, allow_create=True)
            patch_bundle_id = str(uuid.uuid4())
            created_at = _now()
            envelope = {
                "schema_version": 1,
                "patch_bundle_id": patch_bundle_id,
                "run_id": clean_run_id,
                "manifest_proposal_id": clean_manifest_id,
                "key_version": _KEY_VERSION,
                "agent_id": run["agent_id"],
                "source_branch": run["source_branch"],
                "source_sha": run["source_sha"],
                "task_contract_sha256": run["task_contract_sha256"],
                "idempotency_key": idempotency_key,
                "created_by": clean_actor,
                "created_at": created_at,
            }
            nonce = os.urandom(_NONCE_BYTES)
            ciphertext = AESGCM(key).encrypt(
                nonce, plaintext, self._patch_bundle_associated_data(envelope)
            )
            conn.execute(
                """
                INSERT INTO agent_patch_bundles(
                    patch_bundle_id, run_id, manifest_proposal_id, schema_version,
                    key_version, agent_id, source_branch, source_sha,
                    task_contract_sha256, idempotency_key, nonce, ciphertext,
                    created_by, created_at
                ) VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    patch_bundle_id,
                    clean_run_id,
                    clean_manifest_id,
                    _KEY_VERSION,
                    run["agent_id"],
                    run["source_branch"],
                    run["source_sha"],
                    run["task_contract_sha256"],
                    idempotency_key,
                    nonce,
                    ciphertext,
                    clean_actor,
                    created_at,
                ),
            )
            self._append_patch_bundle_event(
                conn,
                run_id=clean_run_id,
                actor=clean_actor,
                patch_bundle_id=patch_bundle_id,
                manifest_proposal_id=clean_manifest_id,
                encrypted_size_bytes=len(ciphertext),
                created_at=created_at,
            )
            row = conn.execute(
                "SELECT * FROM agent_patch_bundles WHERE patch_bundle_id=?",
                (patch_bundle_id,),
            ).fetchone()
            assert row is not None
            result = _patch_bundle_metadata(row)
            conn.commit()
            return result, True
        except sqlite3.IntegrityError as exc:
            if conn.in_transaction:
                conn.rollback()
            raise AgentProposalConflict(
                "The patch bundle conflicted with an existing immutable record."
            ) from exc
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def get_patch_bundle(self, patch_bundle_id: str) -> dict[str, Any]:
        clean_id = _uuid(patch_bundle_id, "patch_bundle_id")
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM agent_patch_bundles WHERE patch_bundle_id=?",
                (clean_id,),
            ).fetchone()
            if row is None:
                raise AgentProposalNotFound("The patch bundle was not found.")
            run = conn.execute(
                "SELECT * FROM agent_runs WHERE run_id=?", (row["run_id"],)
            ).fetchone()
            if run is None:
                raise AgentProposalIntegrityError("The patch bundle's source-bound run is missing.")
            bundle = self._decrypt_patch_bundle_row(conn, row, run)
            return {**_patch_bundle_metadata(row), "patch_bundle": bundle}
        finally:
            conn.close()

    def list_patch_bundles(
        self, run_id: str, *, limit: int = 100
    ) -> list[dict[str, Any]]:
        clean_run_id = _uuid(run_id, "run_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise AgentProposalError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            exists = conn.execute(
                "SELECT 1 FROM agent_runs WHERE run_id=?", (clean_run_id,)
            ).fetchone()
            if exists is None:
                raise AgentProposalNotFound("The source-bound agent run was not found.")
            rows = conn.execute(
                """
                SELECT * FROM agent_patch_bundles
                WHERE run_id=?
                ORDER BY created_at ASC, patch_bundle_id
                LIMIT ?
                """,
                (clean_run_id, limit),
            ).fetchall()
        return [_patch_bundle_metadata(row) for row in rows]

    def list_proposals(self, run_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        clean_run_id = _uuid(run_id, "run_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise AgentProposalError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            exists = conn.execute(
                "SELECT 1 FROM agent_runs WHERE run_id=?", (clean_run_id,)
            ).fetchone()
            if exists is None:
                raise AgentProposalNotFound("The source-bound agent run was not found.")
            rows = conn.execute(
                """
                SELECT * FROM agent_proposals
                WHERE run_id=?
                ORDER BY created_at ASC, proposal_id
                LIMIT ?
                """,
                (clean_run_id, limit),
            ).fetchall()
        return [_row_metadata(row) for row in rows]
