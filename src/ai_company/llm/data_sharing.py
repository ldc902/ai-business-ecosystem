from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


_PROVIDER = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
_TASK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_REFERENCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/#-]{7,255}$")
_MAX_PAYLOAD_BYTES = 100_000


class DataSharingError(PermissionError):
    """Base class for exact-scope provider data-sharing failures."""


class DataShareNotAuthorized(DataSharingError):
    """No active owner grant matches this exact task/provider/model/payload."""


class DataShareGrantExpired(DataSharingError):
    """The exact-scope data-sharing grant has expired or been revoked."""


class DataShareGrantExhausted(DataSharingError):
    """The exact-scope data-sharing grant has no remaining uses."""


class DataShareGrantConflict(DataSharingError):
    """Multiple matching grants or a conflicting grant operation exists."""


@dataclass(frozen=True)
class ProviderDataShareGrant:
    grant_id: str
    task_id: str
    provider: str
    model: str
    payload_sha256: str
    max_payload_bytes: int
    expires_at: str
    max_uses: int
    use_count: int
    status: str
    approved_by: str
    approval_reference: str
    created_at: str
    revoked_at: str | None = None


@dataclass(frozen=True)
class DataSharePermit:
    grant_id: str
    task_id: str
    provider: str
    model: str
    payload_sha256: str
    payload_bytes: int
    use_number: int
    authorized_at: str


def _now(value: datetime | None = None) -> datetime:
    instant = value or datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("Timestamps must be timezone-aware.")
    return instant.astimezone(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _actor(value: str) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 128
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        raise ValueError("approved_by must contain 1-128 printable characters.")
    return value.strip()


def payload_fingerprint(system_prompt: str, user_prompt: str) -> tuple[str, int]:
    """Hash only the exact prompt pair; never persist prompt text in the consent ledger."""
    if not isinstance(system_prompt, str) or not isinstance(user_prompt, str):
        raise TypeError("Prompts must be strings.")
    try:
        encoded = json.dumps(
            {"system_prompt": system_prompt, "user_prompt": user_prompt},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError):
        raise ValueError("Prompts must be valid finite UTF-8 text.") from None
    if not encoded or len(encoded) > _MAX_PAYLOAD_BYTES:
        raise ValueError(f"Combined provider payload cannot exceed {_MAX_PAYLOAD_BYTES} bytes.")
    return hashlib.sha256(encoded).hexdigest(), len(encoded)


class ProviderDataSharingLedger:
    """Exact-scope owner grants for sending prompt data to one model provider.

    Grants authorize only the hash of one system/user prompt pair, bound to a task,
    provider, model, expiry, payload byte ceiling, and use count. Prompt text is never
    written to this ledger. This is a consent record, not a DLP classifier or proof that
    an owner understood provider retention terms.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty path.")
        self.database_path = str(Path(database_path).expanduser())
        Path(self.database_path).resolve().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=15.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=15000")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS provider_data_share_grants (
                    grant_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL CHECK(length(payload_sha256)=64),
                    max_payload_bytes INTEGER NOT NULL CHECK(max_payload_bytes BETWEEN 1 AND 100000),
                    expires_at TEXT NOT NULL,
                    max_uses INTEGER NOT NULL CHECK(max_uses BETWEEN 1 AND 10),
                    use_count INTEGER NOT NULL DEFAULT 0 CHECK(use_count >= 0),
                    status TEXT NOT NULL CHECK(status IN ('active', 'revoked')),
                    approved_by TEXT NOT NULL,
                    approval_reference TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    revoked_at TEXT
                );
                CREATE INDEX IF NOT EXISTS provider_data_share_lookup_idx
                    ON provider_data_share_grants(
                        task_id, provider, model, payload_sha256, status, expires_at
                    );
                CREATE TABLE IF NOT EXISTS provider_data_share_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    grant_id TEXT,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def _admin_create_grant(
        self,
        *,
        task_id: str,
        provider: str,
        model: str,
        payload_sha256: str,
        max_payload_bytes: int,
        expires_at: datetime,
        max_uses: int,
        approved_by: str,
        approval_reference: str,
        now: datetime | None = None,
    ) -> ProviderDataShareGrant:
        if not isinstance(task_id, str) or not _TASK.fullmatch(task_id):
            raise ValueError("task_id must be a safe lowercase identifier.")
        if not isinstance(provider, str) or not _PROVIDER.fullmatch(provider):
            raise ValueError("provider must be a lowercase provider identifier.")
        if not isinstance(model, str) or not _MODEL.fullmatch(model):
            raise ValueError("model must be an exact, safe model identifier.")
        if not isinstance(payload_sha256, str) or not _SHA256.fullmatch(payload_sha256):
            raise ValueError("payload_sha256 must be a lowercase SHA-256 digest.")
        if (
            isinstance(max_payload_bytes, bool)
            or not isinstance(max_payload_bytes, int)
            or not 1 <= max_payload_bytes <= _MAX_PAYLOAD_BYTES
        ):
            raise ValueError(f"max_payload_bytes must be between 1 and {_MAX_PAYLOAD_BYTES}.")
        if isinstance(max_uses, bool) or not isinstance(max_uses, int) or not 1 <= max_uses <= 10:
            raise ValueError("max_uses must be between 1 and 10.")
        if not isinstance(approval_reference, str) or not _REFERENCE.fullmatch(approval_reference):
            raise ValueError("approval_reference must be a durable 8-256 character reference.")

        instant, expiry = _now(now), _now(expires_at)
        if expiry <= instant or expiry - instant > timedelta(days=30):
            raise ValueError("Data-sharing grant expiry must be future-dated and no more than 30 days away.")
        actor = _actor(approved_by)
        timestamp, grant_id = _iso(instant), str(uuid.uuid4())
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            duplicate = connection.execute(
                """
                SELECT COUNT(*) AS n FROM provider_data_share_grants
                WHERE task_id=? AND provider=? AND model=? AND payload_sha256=?
                  AND status='active' AND expires_at>?
                """,
                (task_id, provider, model, payload_sha256, timestamp),
            ).fetchone()["n"]
            if duplicate:
                raise DataShareGrantConflict(
                    "An active grant already exists for this exact task/provider/model/payload."
                )
            connection.execute(
                """
                INSERT INTO provider_data_share_grants(
                    grant_id, task_id, provider, model, payload_sha256, max_payload_bytes,
                    expires_at, max_uses, status, approved_by, approval_reference, created_at
                ) VALUES(?,?,?,?,?,?,?,?,'active',?,?,?)
                """,
                (
                    grant_id,
                    task_id,
                    provider,
                    model,
                    payload_sha256,
                    max_payload_bytes,
                    _iso(expiry),
                    max_uses,
                    actor,
                    approval_reference,
                    timestamp,
                ),
            )
            self._event(
                connection,
                grant_id,
                "data_share_grant_created",
                actor,
                {
                    "task_id": task_id,
                    "provider": provider,
                    "model": model,
                    "payload_sha256": payload_sha256,
                    "payload_bytes_max": max_payload_bytes,
                    "expires_at": _iso(expiry),
                    "max_uses": max_uses,
                    "approval_reference": approval_reference,
                },
                timestamp,
            )
            row = connection.execute(
                "SELECT * FROM provider_data_share_grants WHERE grant_id=?",
                (grant_id,),
            ).fetchone()
            connection.commit()
            return ProviderDataShareGrant(**dict(row))
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _admin_revoke(self, grant_id: str, *, revoked_by: str, now: datetime | None = None) -> bool:
        actor, timestamp = _actor(revoked_by), _iso(_now(now))
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status FROM provider_data_share_grants WHERE grant_id=?",
                (grant_id,),
            ).fetchone()
            if row is None:
                raise DataShareNotAuthorized("Data-sharing grant was not found.")
            if row["status"] == "revoked":
                connection.commit()
                return False
            connection.execute(
                "UPDATE provider_data_share_grants SET status='revoked', revoked_at=? WHERE grant_id=? AND status='active'",
                (timestamp, grant_id),
            )
            self._event(connection, grant_id, "data_share_grant_revoked", actor, {}, timestamp)
            connection.commit()
            return True
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _authorize(
        self,
        provider: str,
        model: str,
        request: Any,
        task_id: str,
        *,
        now: datetime | None = None,
    ) -> DataSharePermit:
        if not isinstance(task_id, str) or not _TASK.fullmatch(task_id):
            raise ValueError("task_id must be a safe lowercase identifier.")
        if not isinstance(provider, str) or not _PROVIDER.fullmatch(provider):
            raise ValueError("provider must be a lowercase provider identifier.")
        if not isinstance(model, str) or not _MODEL.fullmatch(model):
            raise ValueError("model must be an exact model identifier.")
        payload_hash, payload_bytes = payload_fingerprint(
            request.system_prompt, request.user_prompt
        )
        timestamp = _iso(_now(now))
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                """
                SELECT * FROM provider_data_share_grants
                WHERE task_id=? AND provider=? AND model=? AND payload_sha256=?
                  AND status='active' AND expires_at>?
                """,
                (task_id, provider, model, payload_hash, timestamp),
            ).fetchall()
            if not rows:
                raise DataShareNotAuthorized(
                    "No active owner grant matches this exact task, provider, model, and payload."
                )
            if len(rows) != 1:
                raise DataShareGrantConflict("Multiple active grants match the same exact data scope.")
            row = rows[0]
            if payload_bytes > row["max_payload_bytes"]:
                raise DataShareNotAuthorized("The exact payload exceeds the approved byte ceiling.")
            if row["use_count"] >= row["max_uses"]:
                raise DataShareGrantExhausted("The exact data-sharing grant has no remaining uses.")
            use_number = row["use_count"] + 1
            updated = connection.execute(
                """
                UPDATE provider_data_share_grants SET use_count=?
                WHERE grant_id=? AND status='active' AND use_count=?
                """,
                (use_number, row["grant_id"], row["use_count"]),
            )
            if updated.rowcount != 1:
                raise DataShareGrantConflict("The data-sharing grant changed during authorization.")
            self._event(
                connection,
                row["grant_id"],
                "data_share_authorized",
                "provider_executor",
                {
                    "task_id": task_id,
                    "provider": provider,
                    "model": model,
                    "payload_sha256": payload_hash,
                    "payload_bytes": payload_bytes,
                    "use_number": use_number,
                },
                timestamp,
            )
            connection.commit()
            return DataSharePermit(
                grant_id=row["grant_id"],
                task_id=task_id,
                provider=provider,
                model=model,
                payload_sha256=payload_hash,
                payload_bytes=payload_bytes,
                use_number=use_number,
                authorized_at=timestamp,
            )
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _event(
        connection: sqlite3.Connection,
        grant_id: str | None,
        event_type: str,
        actor: str,
        details: dict[str, Any],
        timestamp: str,
    ) -> None:
        connection.execute(
            """
            INSERT INTO provider_data_share_events(
                grant_id, event_type, actor, details_json, created_at
            ) VALUES(?,?,?,?,?)
            """,
            (
                grant_id,
                event_type,
                actor,
                json.dumps(details, sort_keys=True, separators=(",", ":")),
                timestamp,
            ),
        )

    def _admin_list(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000.")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT grant_id, task_id, provider, model, payload_sha256, max_payload_bytes,
                       expires_at, max_uses, use_count, status, approved_by,
                       approval_reference, created_at, revoked_at
                FROM provider_data_share_grants ORDER BY created_at DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def _admin_events(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000.")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT event_id, grant_id, event_type, actor, details_json, created_at
                FROM provider_data_share_events ORDER BY event_id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item.pop("details_json"))
            items.append(item)
        return items


class ProviderDataSharingAdmin:
    """Privileged grant/revocation facade; never pass this object to agents."""

    def __init__(self, ledger: ProviderDataSharingLedger) -> None:
        self._ledger = ledger

    def create_grant(self, **kwargs: Any) -> ProviderDataShareGrant:
        return self._ledger._admin_create_grant(**kwargs)

    def revoke(self, grant_id: str, *, revoked_by: str) -> bool:
        return self._ledger._admin_revoke(grant_id, revoked_by=revoked_by)

    def list_grants(self, limit: int = 100) -> list[dict[str, Any]]:
        return self._ledger._admin_list(limit)

    def list_events(self, limit: int = 100) -> list[dict[str, Any]]:
        return self._ledger._admin_events(limit)


class ProviderDataSharingExecutor:
    """Narrow provider-call capability: consume one exact owner grant."""

    def __init__(self, ledger: ProviderDataSharingLedger) -> None:
        self._ledger = ledger

    def authorize(
        self,
        provider: str,
        model: str,
        request: Any,
        task_id: str,
        *,
        role: str | None = None,
        now: datetime | None = None,
    ) -> DataSharePermit:
        return self._ledger._authorize(provider, model, request, task_id, now=now)


class DenyAllProviderDataSharingGate:
    """Default policy: no prompt data may leave the system without an exact owner grant."""

    def authorize(
        self,
        provider: str,
        model: str,
        request: Any,
        task_id: str,
        *,
        role: str | None = None,
    ) -> DataSharePermit:
        raise DataShareNotAuthorized(
            "No exact owner data-sharing grant is configured for this provider request."
        )
