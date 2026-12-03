from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

from .config import ensure_database_directory
from .governance import ActionClass, classify_action


_ACTION = re.compile(r"^[a-z][a-z0-9_.:-]{0,127}$")
_SCOPE = re.compile(r"^[a-z][a-z0-9_.:-]{0,63}$")
_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_HASH = re.compile(r"^[a-f0-9]{64}$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_ERROR_CODE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_MAX_MINOR_UNITS = 10**15
_MAX_USES = 10
_MAX_PAYLOAD_BYTES = 128_000


class ApprovalError(PermissionError):
    """Base error for missing, invalid, or exhausted owner approvals."""


class ApprovalNotFound(ApprovalError):
    """The requested approval grant does not exist."""


class ApprovalScopeMismatch(ApprovalError):
    """The requested action differs from the exact approved scope."""


class ApprovalExpired(ApprovalError):
    """The approval grant has expired or been revoked."""


class ApprovalExhausted(ApprovalError):
    """The approval grant has no remaining uses."""


class BudgetExceeded(ApprovalError):
    """The action exceeds its approval cap or configured spending budget."""


class BudgetLimitMissing(ApprovalError):
    """No explicit budget limit exists for a requested spending scope."""


class ReservationConflict(ApprovalError):
    """An idempotency key was reused with different data or a closed reservation."""


@dataclass(frozen=True)
class ApprovalGrant:
    approval_id: str
    action: str
    action_class: str
    target: str
    request_hash: str
    max_amount_minor: int | None
    currency: str | None
    expires_at: str
    max_uses: int
    use_count: int
    status: str
    approved_by: str
    approval_reference: str
    created_at: str


@dataclass(frozen=True)
class BudgetReservation:
    reservation_id: str
    idempotency_key: str
    approval_id: str
    action: str
    action_class: str
    target: str
    request_hash: str
    scope: str
    amount_minor: int
    actual_amount_minor: int | None
    currency: str | None
    status: str
    period_day: str
    period_month: str
    created_at: str
    updated_at: str


def _timestamp(value: datetime | None = None) -> str:
    instant = value or datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("Timestamps must be timezone-aware.")
    return instant.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _positive_or_zero_integer(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer.")
    if not 0 <= value <= _MAX_MINOR_UNITS:
        raise ValueError(f"{name} must be between 0 and {_MAX_MINOR_UNITS}.")


def request_fingerprint(payload: dict[str, Any]) -> str:
    """Hash a canonical JSON request so an approval cannot be reused for edited content."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object.")

    def validate_tree(value: Any) -> None:
        if isinstance(value, dict):
            if any(not isinstance(key, str) for key in value):
                raise ValueError("All JSON object keys must be strings.")
            for nested in value.values():
                validate_tree(nested)
        elif isinstance(value, list):
            for nested in value:
                validate_tree(nested)
        elif value is None or isinstance(value, (str, bool, int, float)):
            return
        else:
            raise ValueError("payload must contain only JSON-compatible values.")

    validate_tree(payload)
    try:
        encoded = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("payload must contain finite JSON-compatible values.") from exc
    if len(encoded) > _MAX_PAYLOAD_BYTES:
        raise ValueError(f"payload exceeds the {_MAX_PAYLOAD_BYTES}-byte limit.")
    return hashlib.sha256(encoded).hexdigest()


def _approval_from_row(row: sqlite3.Row | None) -> ApprovalGrant | None:
    if row is None:
        return None
    return ApprovalGrant(**dict(row))


def _reservation_from_row(row: sqlite3.Row | None) -> BudgetReservation | None:
    if row is None:
        return None
    return BudgetReservation(**dict(row))


class ApprovalLedger:
    """SQLite ledger for exact-scope approvals and bounded spending reservations.

    SECURITY BOUNDARY:
    - This object is the persistence repository, not an execution capability. Never pass it
      directly to an agent or worker.
    - Owner-side code receives ApprovalAdmin; worker-side code receives ApprovalExecutor only.
    - The repository records an approval assertion; it does not authenticate the human who
      made it. A separate owner-authenticated interface must call ApprovalAdmin.
    - A reservation must be created immediately before an external side effect. Uncertain
      outcomes must not be released or repeated automatically.
    """

    def __init__(self, database_path: str) -> None:
        self.database_path = database_path
        ensure_database_directory(database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database_path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _initialize(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS approval_grants (
                    approval_id TEXT PRIMARY KEY,
                    action TEXT NOT NULL,
                    action_class TEXT NOT NULL CHECK (
                        action_class IN ('external_read', 'external_write', 'financial')
                    ),
                    target TEXT NOT NULL,
                    request_hash TEXT NOT NULL,
                    max_amount_minor INTEGER,
                    currency TEXT,
                    expires_at TEXT NOT NULL,
                    max_uses INTEGER NOT NULL CHECK (max_uses BETWEEN 1 AND 10),
                    use_count INTEGER NOT NULL DEFAULT 0 CHECK (use_count >= 0),
                    status TEXT NOT NULL CHECK (status IN ('active', 'revoked')),
                    approved_by TEXT NOT NULL,
                    approval_reference TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS approval_scope_idx
                    ON approval_grants(action, target, request_hash, status, expires_at);

                CREATE TABLE IF NOT EXISTS budget_limits (
                    scope TEXT NOT NULL,
                    period TEXT NOT NULL CHECK (period IN ('daily', 'monthly')),
                    currency TEXT NOT NULL,
                    limit_minor INTEGER NOT NULL CHECK (limit_minor >= 0),
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(scope, period, currency)
                );

                CREATE TABLE IF NOT EXISTS budget_reservations (
                    reservation_id TEXT PRIMARY KEY,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    approval_id TEXT NOT NULL REFERENCES approval_grants(approval_id),
                    action TEXT NOT NULL,
                    action_class TEXT NOT NULL CHECK (
                        action_class IN ('external_read', 'external_write', 'financial')
                    ),
                    target TEXT NOT NULL,
                    request_hash TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    amount_minor INTEGER NOT NULL CHECK (amount_minor >= 0),
                    actual_amount_minor INTEGER CHECK (
                        actual_amount_minor IS NULL OR actual_amount_minor >= 0
                    ),
                    currency TEXT,
                    status TEXT NOT NULL CHECK (status IN ('reserved', 'committed', 'released')),
                    period_day TEXT NOT NULL,
                    period_month TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS budget_daily_usage_idx
                    ON budget_reservations(scope, currency, period_day, status);
                CREATE INDEX IF NOT EXISTS budget_monthly_usage_idx
                    ON budget_reservations(scope, currency, period_month, status);

                CREATE TABLE IF NOT EXISTS governance_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    approval_id TEXT,
                    reservation_id TEXT,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    @staticmethod
    def _validate_action(action: str) -> None:
        if not isinstance(action, str) or not _ACTION.fullmatch(action):
            raise ValueError("action must be a validated lowercase action identifier.")

    @staticmethod
    def _validate_target(target: str) -> None:
        if (
            not isinstance(target, str)
            or not target
            or len(target) > 512
            or target != target.strip()
            or any(ord(char) < 32 or ord(char) == 127 for char in target)
        ):
            raise ValueError("target must be an exact, non-empty, printable identifier of at most 512 characters.")
        if "://" in target:
            parsed = urlsplit(target)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError(
                    "URL targets must use HTTPS and cannot contain credentials, query strings, or fragments."
                )

    @staticmethod
    def _validate_hash(request_hash: str) -> None:
        if not isinstance(request_hash, str) or not _HASH.fullmatch(request_hash):
            raise ValueError("request_hash must be a lowercase SHA-256 hex digest.")

    @staticmethod
    def _validate_actor(actor: str, field: str = "actor") -> None:
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 128:
            raise ValueError(f"{field} must contain 1-128 characters.")

    @staticmethod
    def _validate_currency(currency: str) -> None:
        if not isinstance(currency, str) or not _CURRENCY.fullmatch(currency):
            raise ValueError("currency must be a three-letter uppercase code.")
        if currency != "VND":
            raise ValueError("Only VND is enabled until currency-specific minor-unit rules are configured.")

    @staticmethod
    def _append_event(
        conn: sqlite3.Connection,
        event_type: str,
        actor: str,
        details: dict[str, Any],
        *,
        approval_id: str | None = None,
        reservation_id: str | None = None,
        now: str,
    ) -> None:
        conn.execute(
            """
            INSERT INTO governance_events (
                event_type, actor, approval_id, reservation_id, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                event_type,
                actor,
                approval_id,
                reservation_id,
                json.dumps(details, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                now,
            ),
        )

    def _grant_approval(
        self,
        *,
        action: str,
        action_class: ActionClass | str,
        target: str,
        request_hash: str,
        expires_at: datetime,
        approved_by: str,
        approval_reference: str,
        max_uses: int = 1,
        max_amount_minor: int | None = None,
        currency: str | None = None,
        now: datetime | None = None,
    ) -> ApprovalGrant:
        """Create a narrowly scoped grant. This method is for a trusted owner-only path."""
        self._validate_action(action)
        try:
            action_class = ActionClass(action_class)
        except ValueError as exc:
            raise ValueError("action_class must be a supported ActionClass value.") from exc
        detected_class = classify_action(action)
        if detected_class != action_class:
            raise ApprovalScopeMismatch(
                "The approval class must exactly match the application's conservative action classification."
            )
        approvable_classes = {
            ActionClass.EXTERNAL_READ,
            ActionClass.EXTERNAL_WRITE,
            ActionClass.FINANCIAL,
        }
        if action_class not in approvable_classes:
            raise ApprovalError(
                "Internal actions do not need grants; identity/legal/security-sensitive actions "
                "must remain human-only and cannot be delegated to a worker."
            )
        self._validate_target(target)
        self._validate_hash(request_hash)
        self._validate_actor(approved_by, "approved_by")
        if not isinstance(approval_reference, str) or not approval_reference.strip() or len(approval_reference) > 256:
            raise ValueError("approval_reference must contain 1-256 characters.")
        if isinstance(max_uses, bool) or not isinstance(max_uses, int) or not 1 <= max_uses <= _MAX_USES:
            raise ValueError(f"max_uses must be between 1 and {_MAX_USES}.")
        if action_class == ActionClass.FINANCIAL:
            if max_amount_minor is None:
                raise ValueError("Financial approvals require a positive spending cap.")
            _positive_or_zero_integer(max_amount_minor, "max_amount_minor")
            if max_amount_minor <= 0:
                raise ValueError("max_amount_minor must be greater than zero.")
            self._validate_currency(currency)  # type: ignore[arg-type]
        elif max_amount_minor is not None or currency is not None:
            raise ValueError("Only financial approvals may contain a spending cap and currency.")

        current_dt = now or datetime.now(timezone.utc)
        current = _timestamp(current_dt)
        expiry = _timestamp(expires_at)
        if expiry <= current:
            raise ValueError("Approval expiry must be in the future.")

        approval_id = str(uuid.uuid4())
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT INTO approval_grants (
                    approval_id, action, action_class, target, request_hash, max_amount_minor,
                    currency, expires_at, max_uses, use_count, status, approved_by,
                    approval_reference, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 'active', ?, ?, ?)
                """,
                (
                    approval_id,
                    action,
                    action_class.value,
                    target,
                    request_hash,
                    max_amount_minor,
                    currency,
                    expiry,
                    max_uses,
                    approved_by.strip(),
                    approval_reference.strip(),
                    current,
                ),
            )
            row = conn.execute(
                "SELECT * FROM approval_grants WHERE approval_id=?",
                (approval_id,),
            ).fetchone()
            self._append_event(
                conn,
                "approval_granted",
                approved_by.strip(),
                {
                    "action": action,
                    "action_class": action_class.value,
                    "target": target,
                    "request_hash": request_hash,
                    "max_amount_minor": max_amount_minor,
                    "currency": currency,
                    "expires_at": expiry,
                    "max_uses": max_uses,
                },
                approval_id=approval_id,
                now=current,
            )
            conn.commit()
            result = _approval_from_row(row)
            assert result is not None
            return result
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _revoke_approval(
        self,
        approval_id: str,
        *,
        revoked_by: str,
        now: datetime | None = None,
    ) -> bool:
        self._validate_actor(revoked_by, "revoked_by")
        current = _timestamp(now)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.execute(
                """
                UPDATE approval_grants
                SET status='revoked'
                WHERE approval_id=? AND status='active'
                """,
                (approval_id,),
            )
            if cursor.rowcount:
                self._append_event(
                    conn,
                    "approval_revoked",
                    revoked_by.strip(),
                    {},
                    approval_id=approval_id,
                    now=current,
                )
            conn.commit()
            return cursor.rowcount == 1
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _set_budget_limit(
        self,
        *,
        scope: str,
        period: str,
        currency: str,
        limit_minor: int,
        configured_by: str,
        now: datetime | None = None,
    ) -> None:
        """Set a hard daily/monthly ceiling. No row means spending is denied."""
        if not isinstance(scope, str) or not _SCOPE.fullmatch(scope):
            raise ValueError("scope must be a validated lowercase identifier.")
        if period not in {"daily", "monthly"}:
            raise ValueError("period must be 'daily' or 'monthly'.")
        self._validate_currency(currency)
        _positive_or_zero_integer(limit_minor, "limit_minor")
        self._validate_actor(configured_by, "configured_by")
        current = _timestamp(now)

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT INTO budget_limits (scope, period, currency, limit_minor, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(scope, period, currency)
                DO UPDATE SET limit_minor=excluded.limit_minor, updated_at=excluded.updated_at
                """,
                (scope, period, currency, limit_minor, current),
            )
            self._append_event(
                conn,
                "budget_limit_set",
                configured_by.strip(),
                {
                    "scope": scope,
                    "period": period,
                    "currency": currency,
                    "limit_minor": limit_minor,
                },
                now=current,
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _reserve(
        self,
        *,
        approval_id: str,
        idempotency_key: str,
        action: str,
        target: str,
        request_hash: str,
        amount_minor: int = 0,
        currency: str | None = None,
        scope: str = "global",
        actor: str = "worker",
        now: datetime | None = None,
    ) -> BudgetReservation:
        """Atomically consume one exact approval use and reserve budget before side effects.

        For spending, both daily and monthly limits must be explicitly configured. A missing
        limit, missing approval, expired grant, or mismatch fails closed. The caller should
        execute the external action only after receiving a 'reserved' result.
        """
        if not isinstance(approval_id, str) or not approval_id:
            raise ValueError("approval_id is required.")
        if not isinstance(idempotency_key, str) or not _KEY.fullmatch(idempotency_key):
            raise ValueError("idempotency_key must contain 1-128 safe ASCII characters.")
        self._validate_action(action)
        self._validate_target(target)
        self._validate_hash(request_hash)
        _positive_or_zero_integer(amount_minor, "amount_minor")
        if amount_minor == 0:
            if currency is not None:
                self._validate_currency(currency)
        else:
            self._validate_currency(currency)  # type: ignore[arg-type]
        if not isinstance(scope, str) or not _SCOPE.fullmatch(scope):
            raise ValueError("scope must be a validated lowercase identifier.")
        self._validate_actor(actor)

        current_dt = now or datetime.now(timezone.utc)
        current = _timestamp(current_dt)
        instant = current_dt.astimezone(timezone.utc)
        period_day = instant.date().isoformat()
        period_month = instant.strftime("%Y-%m")

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")

            existing = conn.execute(
                "SELECT * FROM budget_reservations WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                same_request = (
                    existing["approval_id"] == approval_id
                    and existing["action"] == action
                    and existing["target"] == target
                    and existing["request_hash"] == request_hash
                    and existing["scope"] == scope
                    and existing["amount_minor"] == amount_minor
                    and existing["currency"] == currency
                )
                if not same_request:
                    raise ReservationConflict(
                        "The idempotency key belongs to a different action or payload."
                    )
                if existing["status"] == "reserved":
                    current_grant = conn.execute(
                        "SELECT status, expires_at FROM approval_grants WHERE approval_id=?",
                        (existing["approval_id"],),
                    ).fetchone()
                    if (
                        current_grant is None
                        or current_grant["status"] != "active"
                        or current_grant["expires_at"] <= current
                    ):
                        raise ApprovalExpired(
                            "The approval expired or was revoked before this reservation was completed."
                        )
                    raise ReservationConflict(
                        "This action already has an outstanding reservation. Reconcile its status "
                        "before attempting any external side effect."
                    )
                if existing["status"] == "committed":
                    raise ReservationConflict(
                        "This action is already committed and must not be executed again."
                    )
                raise ReservationConflict(
                    "This idempotency key belongs to a released reservation and cannot be reused."
                )

            grant = conn.execute(
                "SELECT * FROM approval_grants WHERE approval_id=?",
                (approval_id,),
            ).fetchone()
            if grant is None:
                raise ApprovalNotFound("No matching owner approval exists.")
            if grant["status"] != "active" or grant["expires_at"] <= current:
                raise ApprovalExpired("The approval is revoked or expired.")
            if grant["use_count"] >= grant["max_uses"]:
                raise ApprovalExhausted("The approval has no remaining uses.")
            if (
                grant["action"] != action
                or grant["target"] != target
                or grant["request_hash"] != request_hash
            ):
                raise ApprovalScopeMismatch(
                    "Action, destination, and request fingerprint must exactly match the approval."
                )

            if grant["action_class"] == ActionClass.FINANCIAL.value:
                if amount_minor <= 0 or currency != grant["currency"]:
                    raise BudgetExceeded(
                        "Financial approvals require a positive amount in the approved currency."
                    )
            elif amount_minor != 0 or currency is not None:
                raise BudgetExceeded(
                    "Non-financial approvals cannot authorize any spending."
                )

            if amount_minor > 0:
                if grant["max_amount_minor"] is None or grant["currency"] != currency:
                    raise BudgetExceeded("This approval does not authorize this currency or spending.")
                if amount_minor > grant["max_amount_minor"]:
                    raise BudgetExceeded("The amount exceeds the approval's per-action cap.")

                limits = conn.execute(
                    """
                    SELECT period, limit_minor FROM budget_limits
                    WHERE scope=? AND currency=? AND period IN ('daily', 'monthly')
                    """,
                    (scope, currency),
                ).fetchall()
                configured = {row["period"]: row["limit_minor"] for row in limits}
                if "daily" not in configured or "monthly" not in configured:
                    raise BudgetLimitMissing(
                        "Both daily and monthly budget limits must be configured before spending."
                    )

                daily_used = conn.execute(
                    """
                    SELECT COALESCE(SUM(
                        CASE WHEN status='committed' THEN actual_amount_minor ELSE amount_minor END
                    ), 0) AS total
                    FROM budget_reservations
                    WHERE scope=? AND currency=? AND period_day=?
                      AND status IN ('reserved', 'committed')
                    """,
                    (scope, currency, period_day),
                ).fetchone()["total"]
                monthly_used = conn.execute(
                    """
                    SELECT COALESCE(SUM(
                        CASE WHEN status='committed' THEN actual_amount_minor ELSE amount_minor END
                    ), 0) AS total
                    FROM budget_reservations
                    WHERE scope=? AND currency=? AND period_month=?
                      AND status IN ('reserved', 'committed')
                    """,
                    (scope, currency, period_month),
                ).fetchone()["total"]
                if daily_used + amount_minor > configured["daily"]:
                    raise BudgetExceeded("The daily budget ceiling would be exceeded.")
                if monthly_used + amount_minor > configured["monthly"]:
                    raise BudgetExceeded("The monthly budget ceiling would be exceeded.")

            reservation_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO budget_reservations (
                    reservation_id, idempotency_key, approval_id, action, action_class, target,
                    request_hash, scope, amount_minor, currency, status,
                    period_day, period_month, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'reserved', ?, ?, ?, ?)
                """,
                (
                    reservation_id,
                    idempotency_key,
                    approval_id,
                    action,
                    grant["action_class"],
                    target,
                    request_hash,
                    scope,
                    amount_minor,
                    currency,
                    period_day,
                    period_month,
                    current,
                    current,
                ),
            )
            conn.execute(
                "UPDATE approval_grants SET use_count=use_count+1 WHERE approval_id=?",
                (approval_id,),
            )
            row = conn.execute(
                "SELECT * FROM budget_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            self._append_event(
                conn,
                "action_reserved",
                actor.strip(),
                {
                    "action": action,
                    "action_class": grant["action_class"],
                    "target": target,
                    "request_hash": request_hash,
                    "scope": scope,
                    "amount_minor": amount_minor,
                    "currency": currency,
                    "period_day": period_day,
                    "period_month": period_month,
                },
                approval_id=approval_id,
                reservation_id=reservation_id,
                now=current,
            )
            conn.commit()
            result = _reservation_from_row(row)
            assert result is not None
            return result
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _settle(
        self,
        reservation_id: str,
        *,
        actual_amount_minor: int,
        actor: str,
        now: datetime | None = None,
    ) -> BudgetReservation:
        """Commit a reserved action at or below its reserved amount."""
        _positive_or_zero_integer(actual_amount_minor, "actual_amount_minor")
        self._validate_actor(actor)
        current = _timestamp(now)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM budget_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if row is None:
                raise ReservationConflict("The budget reservation does not exist.")
            if row["status"] == "committed":
                if row["actual_amount_minor"] != actual_amount_minor:
                    raise ReservationConflict("A committed reservation cannot be settled differently.")
                conn.commit()
                result = _reservation_from_row(row)
                assert result is not None
                return result
            if row["status"] != "reserved":
                raise ReservationConflict("Only an active reservation can be settled.")
            if actual_amount_minor > row["amount_minor"]:
                raise BudgetExceeded("Actual spending exceeds the approved reservation.")

            conn.execute(
                """
                UPDATE budget_reservations
                SET actual_amount_minor=?, status='committed', updated_at=?
                WHERE reservation_id=? AND status='reserved'
                """,
                (actual_amount_minor, current, reservation_id),
            )
            updated = conn.execute(
                "SELECT * FROM budget_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            self._append_event(
                conn,
                "action_settled",
                actor.strip(),
                {
                    "actual_amount_minor": actual_amount_minor,
                    "currency": row["currency"],
                },
                approval_id=row["approval_id"],
                reservation_id=reservation_id,
                now=current,
            )
            conn.commit()
            result = _reservation_from_row(updated)
            assert result is not None
            return result
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _release(
        self,
        reservation_id: str,
        *,
        reason_code: str,
        actor: str,
        now: datetime | None = None,
    ) -> BudgetReservation:
        """Release only when the caller knows no side effect occurred.

        Do not release after timeouts or uncertain network outcomes; reconcile those manually.
        """
        if not isinstance(reason_code, str) or not _ERROR_CODE.fullmatch(reason_code):
            raise ValueError("reason_code must be a short machine-readable code.")
        self._validate_actor(actor)
        current = _timestamp(now)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM budget_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if row is None or row["status"] != "reserved":
                raise ReservationConflict("Only an active reservation can be released.")
            conn.execute(
                """
                UPDATE budget_reservations
                SET status='released', updated_at=?
                WHERE reservation_id=? AND status='reserved'
                """,
                (current, reservation_id),
            )
            updated = conn.execute(
                "SELECT * FROM budget_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            self._append_event(
                conn,
                "action_released",
                actor.strip(),
                {"reason_code": reason_code},
                approval_id=row["approval_id"],
                reservation_id=reservation_id,
                now=current,
            )
            conn.commit()
            result = _reservation_from_row(updated)
            assert result is not None
            return result
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_approval(self, approval_id: str) -> ApprovalGrant | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM approval_grants WHERE approval_id=?",
                (approval_id,),
            ).fetchone()
        return _approval_from_row(row)

    def get_reservation(self, reservation_id: str) -> BudgetReservation | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM budget_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
        return _reservation_from_row(row)

    def get_reservation_by_key(self, idempotency_key: str) -> BudgetReservation | None:
        if not isinstance(idempotency_key, str) or not _KEY.fullmatch(idempotency_key):
            raise ValueError("idempotency_key must contain 1-128 safe ASCII characters.")
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM budget_reservations WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
        return _reservation_from_row(row)

    def list_events(self, *, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM governance_events ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item.pop("details_json"))
            items.append(item)
        return items



class ApprovalAdmin:
    """Privileged owner-side capability. Never pass this object to an agent or worker."""

    def __init__(self, ledger: ApprovalLedger) -> None:
        if not isinstance(ledger, ApprovalLedger):
            raise TypeError("ledger must be an ApprovalLedger.")
        self.__ledger = ledger

    def grant(self, **approval: Any) -> ApprovalGrant:
        return self.__ledger._grant_approval(**approval)

    def revoke(
        self,
        approval_id: str,
        *,
        revoked_by: str,
        now: datetime | None = None,
    ) -> bool:
        return self.__ledger._revoke_approval(
            approval_id,
            revoked_by=revoked_by,
            now=now,
        )

    def set_budget_limit(self, **limit: Any) -> None:
        self.__ledger._set_budget_limit(**limit)


class ApprovalExecutor:
    """Narrow reservation capability for an eventual governed tool executor.

    Give workers this facade only. It does not expose approval creation, revocation, budget
    configuration, or a method to enumerate/raise grants.
    """

    def __init__(self, ledger: ApprovalLedger) -> None:
        if not isinstance(ledger, ApprovalLedger):
            raise TypeError("ledger must be an ApprovalLedger.")
        self.__ledger = ledger

    def get_approval(self, approval_id: str) -> ApprovalGrant | None:
        """Read-only scope check for a downstream governed executor."""
        return self.__ledger.get_approval(approval_id)

    def reserve(self, **request: Any) -> BudgetReservation:
        return self.__ledger._reserve(**request)

    def settle(
        self,
        reservation_id: str,
        *,
        actual_amount_minor: int,
        actor: str,
        now: datetime | None = None,
    ) -> BudgetReservation:
        return self.__ledger._settle(
            reservation_id,
            actual_amount_minor=actual_amount_minor,
            actor=actor,
            now=now,
        )

    def release(
        self,
        reservation_id: str,
        *,
        reason_code: str,
        actor: str,
        now: datetime | None = None,
    ) -> BudgetReservation:
        return self.__ledger._release(
            reservation_id,
            reason_code=reason_code,
            actor=actor,
            now=now,
        )


    def get_reservation_by_key(self, idempotency_key: str) -> BudgetReservation | None:
        """Read-only reconciliation after a lost/ambiguous reserve response."""
        return self.__ledger.get_reservation_by_key(idempotency_key)
