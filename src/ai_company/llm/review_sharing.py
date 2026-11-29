from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from .data_sharing import (
    DataShareGrantConflict,
    DataShareGrantExhausted,
    DataShareNotAuthorized,
    DataSharePermit,
    DataSharingError,
    payload_fingerprint,
)


_TASK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_PROVIDER = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
_ROLE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_REFERENCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/#-]{7,255}$")
_REQUIRED_ROLES = {"research", "strategy", "critic", "executive"}
_OPTIONAL_ROLES = {"research_secondary"}
_ALLOWED_PROVIDERS = {"openai", "deepseek", "groq"}
_MAX_PAYLOAD_BYTES = 100000


class ReviewShareError(DataSharingError):
    """Base class for review-scoped business-council sharing failures."""


class ReviewShareExpired(ReviewShareError):
    pass


class ReviewShareRouteMismatch(ReviewShareError):
    pass


@dataclass(frozen=True)
class ReviewShareGrant:
    grant_id: str
    task_id: str
    routes: dict[str, dict[str, str]]
    data_scope: str
    max_payload_bytes: int
    max_uses: int
    use_count: int
    expires_at: str
    status: str
    approved_by: str
    approval_reference: str
    created_at: str
    revoked_at: str | None = None


def _now(value: datetime | None = None) -> datetime:
    instant = value or datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("Timestamps must be timezone-aware.")
    return instant.astimezone(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _actor(value: str, name: str) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 128
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        raise ValueError(f"{name} must contain 1-128 printable characters.")
    return value.strip()


def _normalize_routes(routes: dict[str, Any]) -> dict[str, dict[str, str]]:
    if not isinstance(routes, dict) or not _REQUIRED_ROLES.issubset(routes):
        raise ValueError("Review sharing requires exact routes for all four required roles.")
    if set(routes) - (_REQUIRED_ROLES | _OPTIONAL_ROLES):
        raise ValueError("Review sharing contains an unsupported agent role.")
    if not 4 <= len(routes) <= 5:
        raise ValueError("A review may authorize only four or five role routes.")

    normalized: dict[str, dict[str, str]] = {}
    for role, route in routes.items():
        if not isinstance(role, str) or not _ROLE.fullmatch(role):
            raise ValueError("Every review role must be a safe lowercase identifier.")
        if not isinstance(route, dict) or set(route) != {"provider", "model"}:
            raise ValueError("Every review route must contain exactly provider and model.")
        provider, model = route["provider"], route["model"]
        if not isinstance(provider, str) or provider not in _ALLOWED_PROVIDERS:
            raise ValueError("Review route uses an unsupported text-chat provider.")
        if not isinstance(model, str) or not _MODEL.fullmatch(model):
            raise ValueError("Review route model must be an exact model identifier.")
        normalized[role] = {"provider": provider, "model": model}
    return dict(sorted(normalized.items()))


class BusinessReviewSharingLedger:
    """One consent scope for a whole review, with one-use-per-role prompt authorization.

    The initial public-business-information attestation authorizes the named council
    routes for this one task and short expiry only. Every generated prompt is still
    screened, hashed, byte-bounded, checked against the exact role/provider/model route,
    and recorded separately at send time. Prompt bodies are never persisted here.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty path.")
        self.database_path = str(Path(database_path).expanduser())
        Path(self.database_path).resolve().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path, timeout=15.0, isolation_level=None
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=15000")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS business_review_share_grants (
                    grant_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL UNIQUE,
                    routes_json TEXT NOT NULL,
                    data_scope TEXT NOT NULL CHECK(data_scope='public_business_information'),
                    max_payload_bytes INTEGER NOT NULL CHECK(max_payload_bytes BETWEEN 1 AND 100000),
                    max_uses INTEGER NOT NULL CHECK(max_uses BETWEEN 4 AND 5),
                    use_count INTEGER NOT NULL DEFAULT 0 CHECK(use_count BETWEEN 0 AND max_uses),
                    expires_at TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('active','revoked')),
                    approved_by TEXT NOT NULL,
                    approval_reference TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    revoked_at TEXT
                );
                CREATE TABLE IF NOT EXISTS business_review_share_uses (
                    grant_id TEXT NOT NULL REFERENCES business_review_share_grants(grant_id),
                    role TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL CHECK(length(payload_sha256)=64),
                    payload_bytes INTEGER NOT NULL CHECK(payload_bytes BETWEEN 1 AND 100000),
                    use_number INTEGER NOT NULL CHECK(use_number BETWEEN 1 AND 5),
                    authorized_at TEXT NOT NULL,
                    PRIMARY KEY(grant_id, role)
                );
                CREATE TABLE IF NOT EXISTS business_review_share_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    grant_id TEXT,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS business_review_share_task_idx
                    ON business_review_share_grants(task_id, status, expires_at);
                """
            )

    def _create_review_grant(
        self,
        *,
        task_id: str,
        routes: dict[str, Any],
        data_scope: str,
        max_payload_bytes: int,
        expires_at: datetime,
        approved_by: str,
        approval_reference: str,
        now: datetime | None = None,
    ) -> ReviewShareGrant:
        if not isinstance(task_id, str) or not _TASK.fullmatch(task_id):
            raise ValueError("task_id must be a safe review identifier.")
        normalized_routes = _normalize_routes(routes)
        if data_scope != "public_business_information":
            raise ValueError("Live business-review sharing requires public_business_information.")
        if (
            isinstance(max_payload_bytes, bool)
            or not isinstance(max_payload_bytes, int)
            or not 1 <= max_payload_bytes <= _MAX_PAYLOAD_BYTES
        ):
            raise ValueError("max_payload_bytes must be between 1 and 100000.")
        actor = _actor(approved_by, "approved_by")
        if not isinstance(approval_reference, str) or not _REFERENCE.fullmatch(approval_reference):
            raise ValueError("approval_reference must be a durable safe review-consent reference.")
        instant = _now(now)
        expiry = _now(expires_at)
        if expiry <= instant or expiry - instant > timedelta(hours=1):
            raise ValueError("Review consent expiry must be in the future and no more than one hour.")
        timestamp, expiry_text, grant_id = _iso(instant), _iso(expiry), str(uuid.uuid4())
        route_json = json.dumps(
            normalized_routes, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        )
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT grant_id FROM business_review_share_grants WHERE task_id=?",
                (task_id,),
            ).fetchone()
            if existing is not None:
                raise DataShareGrantConflict("A review-scoped sharing grant already exists for this task.")
            connection.execute(
                """
                INSERT INTO business_review_share_grants(
                    grant_id,task_id,routes_json,data_scope,max_payload_bytes,max_uses,
                    use_count,expires_at,status,approved_by,approval_reference,created_at
                ) VALUES(?,?,?,?,?,?,0,?,'active',?,?,?)
                """,
                (
                    grant_id,
                    task_id,
                    route_json,
                    data_scope,
                    max_payload_bytes,
                    len(normalized_routes),
                    expiry_text,
                    actor,
                    approval_reference,
                    timestamp,
                ),
            )
            self._event(
                connection,
                grant_id,
                "review_share_grant_created",
                actor,
                {
                    "task_id": task_id,
                    "routes": normalized_routes,
                    "data_scope": data_scope,
                    "max_payload_bytes": max_payload_bytes,
                    "max_uses": len(normalized_routes),
                    "expires_at": expiry_text,
                },
                timestamp,
            )
            row = connection.execute(
                "SELECT * FROM business_review_share_grants WHERE grant_id=?",
                (grant_id,),
            ).fetchone()
            connection.commit()
            return self._grant(row)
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
        role: str,
        now: datetime | None = None,
    ) -> DataSharePermit:
        if not isinstance(task_id, str) or not _TASK.fullmatch(task_id):
            raise DataShareNotAuthorized("The review task identifier is invalid.")
        if not isinstance(role, str) or role not in (_REQUIRED_ROLES | _OPTIONAL_ROLES):
            raise DataShareNotAuthorized("The role is outside the review consent scope.")
        if not isinstance(provider, str) or provider not in _ALLOWED_PROVIDERS:
            raise DataShareNotAuthorized("The provider is outside the review consent scope.")
        if not isinstance(model, str) or not _MODEL.fullmatch(model):
            raise DataShareNotAuthorized("The model identifier is invalid.")
        try:
            payload_hash, payload_bytes = payload_fingerprint(
                request.system_prompt, request.user_prompt
            )
        except (AttributeError, TypeError, ValueError):
            raise DataShareNotAuthorized("The provider prompt failed consent-boundary validation.") from None
        timestamp = _iso(_now(now))
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT * FROM business_review_share_grants
                WHERE task_id=? AND status='active'
                """,
                (task_id,),
            ).fetchone()
            if row is None:
                raise DataShareNotAuthorized("No active review-scoped sharing grant exists.")
            if row["expires_at"] <= timestamp:
                raise ReviewShareExpired("The review-scoped sharing grant has expired.")
            routes = json.loads(row["routes_json"])
            route = routes.get(role)
            if route is None or route != {"provider": provider, "model": model}:
                raise ReviewShareRouteMismatch("The role/provider/model does not match the approved review route.")
            if payload_bytes > row["max_payload_bytes"]:
                raise DataShareNotAuthorized("The prompt exceeds the review-approved payload byte ceiling.")
            if row["use_count"] >= row["max_uses"]:
                raise DataShareGrantExhausted("The review-scoped sharing grant has no remaining role calls.")
            previous = connection.execute(
                """
                SELECT 1 FROM business_review_share_uses WHERE grant_id=? AND role=?
                """,
                (row["grant_id"], role),
            ).fetchone()
            if previous is not None:
                raise DataShareGrantConflict("This agent role has already consumed its review-scoped grant.")
            use_number = row["use_count"] + 1
            updated = connection.execute(
                """
                UPDATE business_review_share_grants SET use_count=?
                WHERE grant_id=? AND status='active' AND use_count=?
                """,
                (use_number, row["grant_id"], row["use_count"]),
            )
            if updated.rowcount != 1:
                raise DataShareGrantConflict("The review-scoped grant changed during authorization.")
            connection.execute(
                """
                INSERT INTO business_review_share_uses(
                    grant_id,role,provider,model,payload_sha256,payload_bytes,
                    use_number,authorized_at
                ) VALUES(?,?,?,?,?,?,?,?)
                """,
                (
                    row["grant_id"],
                    role,
                    provider,
                    model,
                    payload_hash,
                    payload_bytes,
                    use_number,
                    timestamp,
                ),
            )
            self._event(
                connection,
                row["grant_id"],
                "review_prompt_authorized",
                "provider_executor",
                {
                    "task_id": task_id,
                    "role": role,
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

    def _revoke(
        self, grant_id: str, *, revoked_by: str, now: datetime | None = None
    ) -> bool:
        if not isinstance(grant_id, str) or not grant_id.strip() or len(grant_id) > 128:
            raise ValueError("grant_id must be a non-empty identifier.")
        actor, timestamp = _actor(revoked_by, "revoked_by"), _iso(_now(now))
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status FROM business_review_share_grants WHERE grant_id=?",
                (grant_id,),
            ).fetchone()
            if row is None:
                connection.commit()
                return False
            if row["status"] == "revoked":
                connection.commit()
                return False
            connection.execute(
                """
                UPDATE business_review_share_grants
                SET status='revoked',revoked_at=?
                WHERE grant_id=? AND status='active'
                """,
                (timestamp, grant_id),
            )
            self._event(
                connection, grant_id, "review_share_grant_revoked", actor, {}, timestamp
            )
            connection.commit()
            return True
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _get_grant(self, task_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM business_review_share_grants WHERE task_id=?",
                (task_id,),
            ).fetchone()
        return self._grant_payload(row) if row is not None else None

    def _events(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000.")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT event_id,grant_id,event_type,actor,details_json,created_at
                FROM business_review_share_events ORDER BY event_id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        output = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item.pop("details_json"))
            output.append(item)
        return output

    @staticmethod
    def _event(
        connection: sqlite3.Connection,
        grant_id: str,
        event_type: str,
        actor: str,
        details: dict[str, Any],
        timestamp: str,
    ) -> None:
        connection.execute(
            """
            INSERT INTO business_review_share_events(
                grant_id,event_type,actor,details_json,created_at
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

    @staticmethod
    def _grant(row: sqlite3.Row) -> ReviewShareGrant:
        return ReviewShareGrant(
            grant_id=row["grant_id"],
            task_id=row["task_id"],
            routes=json.loads(row["routes_json"]),
            data_scope=row["data_scope"],
            max_payload_bytes=row["max_payload_bytes"],
            max_uses=row["max_uses"],
            use_count=row["use_count"],
            expires_at=row["expires_at"],
            status=row["status"],
            approved_by=row["approved_by"],
            approval_reference=row["approval_reference"],
            created_at=row["created_at"],
            revoked_at=row["revoked_at"],
        )

    @classmethod
    def _grant_payload(cls, row: sqlite3.Row) -> dict[str, Any]:
        grant = cls._grant(row)
        return {
            "grant_id": grant.grant_id,
            "task_id": grant.task_id,
            "routes": grant.routes,
            "data_scope": grant.data_scope,
            "max_payload_bytes": grant.max_payload_bytes,
            "max_uses": grant.max_uses,
            "use_count": grant.use_count,
            "expires_at": grant.expires_at,
            "status": grant.status,
            "approved_by": grant.approved_by,
            "approval_reference": grant.approval_reference,
            "created_at": grant.created_at,
            "revoked_at": grant.revoked_at,
        }


class BusinessReviewSharingAdmin:
    """Privileged review-grant facade; keep it inside trusted orchestration code."""

    def __init__(self, ledger: BusinessReviewSharingLedger) -> None:
        self._ledger = ledger

    def create_review_grant(self, **kwargs: Any) -> ReviewShareGrant:
        return self._ledger._create_review_grant(**kwargs)

    def revoke(self, grant_id: str, *, revoked_by: str) -> bool:
        return self._ledger._revoke(grant_id, revoked_by=revoked_by)

    def get_grant(self, task_id: str) -> dict[str, Any] | None:
        return self._ledger._get_grant(task_id)

    def list_events(self, limit: int = 100) -> list[dict[str, Any]]:
        return self._ledger._events(limit)


class BusinessReviewSharingExecutor:
    """Narrow role-scoped gate for live council prompts; no grant-administration rights."""

    def __init__(self, ledger: BusinessReviewSharingLedger) -> None:
        self._ledger = ledger

    def authorize(
        self,
        provider: str,
        model: str,
        request: Any,
        task_id: str,
        *,
        role: str | None = None,
    ) -> DataSharePermit:
        if role is None:
            raise DataShareNotAuthorized("The review-scoped gate requires an agent role.")
        return self._ledger._authorize(
            provider, model, request, task_id, role=role
        )


class DenyAllBusinessReviewSharingGate:
    """Deny live council data transfer unless a review-specific grant is configured."""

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
            "No review-scoped business-council sharing grant is configured."
        )
