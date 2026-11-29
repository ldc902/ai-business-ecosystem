from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext
from enum import Enum
import hashlib
import json
import re
import sqlite3
from typing import Mapping


_SOURCE_ENDPOINT = "/user/balance"
_ACCOUNT_REFERENCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,127}$")
_ACTOR_REFERENCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@-]{0,63}$")
_AMOUNT_TEXT = re.compile(r"^[0-9]{1,30}(?:\.[0-9]{1,18})?$")
_OBSERVATION_ID = re.compile(r"^deepseek-balance-[a-f0-9]{64}$")
_DIGEST = re.compile(r"^[a-f0-9]{64}$")
_ALLOWED_TOP_LEVEL_FIELDS = frozenset({"is_available", "balance_infos"})
_ALLOWED_BALANCE_FIELDS = frozenset(
    {"currency", "total_balance", "granted_balance", "topped_up_balance"}
)


class DeepSeekBalanceError(ValueError):
    """A DeepSeek account-balance snapshot or journal operation is invalid."""


class DeepSeekBalanceConflict(RuntimeError):
    """An immutable balance observation ID already exists with different content."""


class DeepSeekBalanceCurrency(str, Enum):
    CNY = "CNY"
    USD = "USD"


def _utc(value: datetime, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise DeepSeekBalanceError(f"{name} must be a timezone-aware datetime.")
    return value.astimezone(timezone.utc)


def _amount(value: object, name: str) -> Decimal:
    """Parse the provider's decimal-string money fields without binary floats."""
    if (
        not isinstance(value, str)
        or len(value) > 64
        or not _AMOUNT_TEXT.fullmatch(value)
    ):
        raise DeepSeekBalanceError(
            f"{name} must be a non-negative decimal string with bounded precision."
        )
    try:
        result = Decimal(value)
    except InvalidOperation:
        raise DeepSeekBalanceError(f"{name} is not a valid decimal amount.") from None
    if not result.is_finite() or result < 0:
        raise DeepSeekBalanceError(f"{name} must be finite and non-negative.")
    return result


def _decimal_text(value: Decimal) -> str:
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        raise DeepSeekBalanceError("balance amounts must be finite non-negative Decimal values.")
    rendered = format(value, "f")
    if len(rendered) > 64 or not _AMOUNT_TEXT.fullmatch(rendered):
        raise DeepSeekBalanceError(
            "balance Decimal values must fit the supported non-negative precision bounds."
        )
    return rendered


@dataclass(frozen=True)
class DeepSeekBalanceInfo:
    """One currency row from GET /user/balance."""

    currency: DeepSeekBalanceCurrency
    total_balance: Decimal
    granted_balance: Decimal
    topped_up_balance: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.currency, DeepSeekBalanceCurrency):
            raise DeepSeekBalanceError("currency must be CNY or USD.")
        for name in ("total_balance", "granted_balance", "topped_up_balance"):
            try:
                _decimal_text(getattr(self, name))
            except DeepSeekBalanceError:
                raise DeepSeekBalanceError(
                    f"{name} must be a finite non-negative Decimal value within supported precision."
                ) from None

    @property
    def components_match_total(self) -> bool:
        """A consistency indicator only; it does not infer spend or account activity."""
        with localcontext() as context:
            context.prec = 64
            return self.total_balance == self.granted_balance + self.topped_up_balance

    def canonical_payload(self) -> dict[str, str | bool]:
        return {
            "currency": self.currency.value,
            "total_balance": _decimal_text(self.total_balance),
            "granted_balance": _decimal_text(self.granted_balance),
            "topped_up_balance": _decimal_text(self.topped_up_balance),
        }


@dataclass(frozen=True)
class DeepSeekAccountBalanceObservation:
    """Immutable current-balance snapshot; never usage, spend, or settlement evidence."""

    account_reference: str
    observed_at: datetime
    is_available: bool
    balance_infos: tuple[DeepSeekBalanceInfo, ...]
    source_endpoint: str = _SOURCE_ENDPOINT

    def __post_init__(self) -> None:
        if (
            not isinstance(self.account_reference, str)
            or not _ACCOUNT_REFERENCE.fullmatch(self.account_reference)
        ):
            raise DeepSeekBalanceError(
                "account_reference must be a non-secret 3-128 character account label."
            )
        object.__setattr__(self, "observed_at", _utc(self.observed_at, "observed_at"))
        if type(self.is_available) is not bool:
            raise DeepSeekBalanceError("is_available must be a boolean.")
        if self.source_endpoint != _SOURCE_ENDPOINT:
            raise DeepSeekBalanceError("source_endpoint must be the documented /user/balance path.")
        if not isinstance(self.balance_infos, tuple) or not self.balance_infos:
            raise DeepSeekBalanceError("balance_infos must be a non-empty immutable tuple.")
        if len(self.balance_infos) > 2:
            raise DeepSeekBalanceError("balance_infos cannot contain more than CNY and USD.")
        if any(not isinstance(item, DeepSeekBalanceInfo) for item in self.balance_infos):
            raise DeepSeekBalanceError("balance_infos must contain DeepSeekBalanceInfo values.")
        currencies = [item.currency for item in self.balance_infos]
        if len(currencies) != len(set(currencies)):
            raise DeepSeekBalanceError("balance_infos cannot contain duplicate currencies.")
        object.__setattr__(
            self,
            "balance_infos",
            tuple(sorted(self.balance_infos, key=lambda item: item.currency.value)),
        )

    @property
    def provider(self) -> str:
        return "deepseek"

    @property
    def evidence_class(self) -> str:
        return "account_balance"

    @property
    def settlement_eligible(self) -> bool:
        return False

    @property
    def usage_evidence(self) -> bool:
        return False

    def canonical_payload(self) -> dict[str, object]:
        return {
            "provider": self.provider,
            "account_reference": self.account_reference,
            "source_endpoint": self.source_endpoint,
            "observed_at": self.observed_at.isoformat().replace("+00:00", "Z"),
            "is_available": self.is_available,
            "balance_infos": [item.canonical_payload() for item in self.balance_infos],
        }

    @property
    def content_sha256(self) -> str:
        encoded = json.dumps(
            self.canonical_payload(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    @property
    def observation_id(self) -> str:
        return "deepseek-balance-" + self.content_sha256

    @classmethod
    def from_payload(cls, payload: object) -> "DeepSeekAccountBalanceObservation":
        if not isinstance(payload, Mapping) or set(payload) != {
            "provider", "account_reference", "source_endpoint", "observed_at",
            "is_available", "balance_infos",
        }:
            raise DeepSeekBalanceError("stored balance observation has an unexpected payload shape.")
        if payload.get("provider") != "deepseek":
            raise DeepSeekBalanceError("stored balance observation provider is invalid.")
        timestamp = payload.get("observed_at")
        if not isinstance(timestamp, str):
            raise DeepSeekBalanceError("stored observed_at must be a timestamp string.")
        try:
            observed_at = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError:
            raise DeepSeekBalanceError("stored observed_at is invalid.") from None
        raw_infos = payload.get("balance_infos")
        if not isinstance(raw_infos, list):
            raise DeepSeekBalanceError("stored balance_infos must be a list.")
        infos: list[DeepSeekBalanceInfo] = []
        for raw in raw_infos:
            if not isinstance(raw, Mapping) or set(raw) != _ALLOWED_BALANCE_FIELDS:
                raise DeepSeekBalanceError("stored balance entry has an unexpected payload shape.")
            try:
                currency = DeepSeekBalanceCurrency(raw["currency"])
            except (ValueError, TypeError):
                raise DeepSeekBalanceError("stored currency must be CNY or USD.") from None
            infos.append(
                DeepSeekBalanceInfo(
                    currency=currency,
                    total_balance=_amount(raw["total_balance"], "total_balance"),
                    granted_balance=_amount(raw["granted_balance"], "granted_balance"),
                    topped_up_balance=_amount(raw["topped_up_balance"], "topped_up_balance"),
                )
            )
        return cls(
            account_reference=payload["account_reference"],
            observed_at=observed_at,
            is_available=payload["is_available"],
            balance_infos=tuple(infos),
            source_endpoint=payload["source_endpoint"],
        )


def parse_deepseek_balance_response(
    response: object,
    *,
    account_reference: str,
    observed_at: datetime,
) -> DeepSeekAccountBalanceObservation:
    """Normalize a provider response without network access or account credentials."""
    if not isinstance(response, Mapping):
        raise DeepSeekBalanceError("DeepSeek balance response must be a JSON object.")
    if set(response) != _ALLOWED_TOP_LEVEL_FIELDS:
        raise DeepSeekBalanceError("DeepSeek balance response has unexpected or missing fields.")
    available = response.get("is_available")
    if type(available) is not bool:
        raise DeepSeekBalanceError("is_available must be a boolean.")
    raw_infos = response.get("balance_infos")
    if not isinstance(raw_infos, list) or not raw_infos:
        raise DeepSeekBalanceError("balance_infos must be a non-empty array.")
    if len(raw_infos) > 2:
        raise DeepSeekBalanceError("balance_infos cannot contain more than CNY and USD.")
    infos: list[DeepSeekBalanceInfo] = []
    for raw in raw_infos:
        if not isinstance(raw, Mapping) or set(raw) != _ALLOWED_BALANCE_FIELDS:
            raise DeepSeekBalanceError("balance entry has unexpected or missing fields.")
        try:
            currency = DeepSeekBalanceCurrency(raw["currency"])
        except (ValueError, TypeError):
            raise DeepSeekBalanceError("currency must be CNY or USD.") from None
        infos.append(
            DeepSeekBalanceInfo(
                currency=currency,
                total_balance=_amount(raw["total_balance"], "total_balance"),
                granted_balance=_amount(raw["granted_balance"], "granted_balance"),
                topped_up_balance=_amount(raw["topped_up_balance"], "topped_up_balance"),
            )
        )
    return DeepSeekAccountBalanceObservation(
        account_reference=account_reference,
        observed_at=observed_at,
        is_available=available,
        balance_infos=tuple(infos),
    )


def _actor(value: str) -> str:
    if not isinstance(value, str) or not _ACTOR_REFERENCE.fullmatch(value):
        raise DeepSeekBalanceError("recorded_by must be a safe 1-64 character actor reference.")
    return value


def _recorded_at(value: datetime | None) -> str:
    instant = datetime.now(timezone.utc) if value is None else _utc(value, "recorded_at")
    return instant.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _record_digest(payload_json: str, recorded_by: str, recorded_at: str) -> str:
    envelope = json.dumps(
        {
            "observation": json.loads(payload_json),
            "recorded_by": recorded_by,
            "recorded_at": recorded_at,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(envelope).hexdigest()


class DeepSeekAccountBalanceJournal:
    """Append-only account-balance journal, isolated from usage and reservation ledgers.

    Store only opaque account labels and balance snapshots. API keys, auth headers,
    payment details, provider request IDs and reservation IDs have no input fields.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise DeepSeekBalanceError("database_path must be a non-empty string.")
        self.database_path = database_path
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=15.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=15000")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS deepseek_account_balance_observations(
                    observation_id TEXT PRIMARY KEY,
                    account_reference TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    is_available INTEGER NOT NULL CHECK(is_available IN (0,1)),
                    currencies_json TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL CHECK(length(content_sha256)=64),
                    recorded_by TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    record_sha256 TEXT NOT NULL CHECK(length(record_sha256)=64)
                );
                CREATE INDEX IF NOT EXISTS deepseek_balance_account_time_idx
                    ON deepseek_account_balance_observations(account_reference, observed_at);
                CREATE TRIGGER IF NOT EXISTS deepseek_balance_observations_no_update
                    BEFORE UPDATE ON deepseek_account_balance_observations
                    BEGIN
                        SELECT RAISE(ABORT, 'DeepSeek balance observations are immutable');
                    END;
                CREATE TRIGGER IF NOT EXISTS deepseek_balance_observations_no_delete
                    BEFORE DELETE ON deepseek_account_balance_observations
                    BEGIN
                        SELECT RAISE(ABORT, 'DeepSeek balance observations are immutable');
                    END;
                """
            )

    @staticmethod
    def _view(row: sqlite3.Row) -> dict[str, object]:
        result: dict[str, object] = {
            "observation_id": row["observation_id"],
            "account_reference": row["account_reference"],
            "recorded_by": row["recorded_by"],
            "recorded_at": row["recorded_at"],
            "content_sha256": row["content_sha256"],
            "record_sha256": row["record_sha256"],
            "observation": None,
            "integrity_status": "invalid",
            "integrity_error": "balance_observation_integrity_check_failed",
            "settlement_eligible": False,
            "usage_evidence": False,
        }
        try:
            payload = json.loads(row["payload_json"])
            observation = DeepSeekAccountBalanceObservation.from_payload(payload)
            canonical_json = json.dumps(
                observation.canonical_payload(),
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
            )
            currencies_json = json.dumps(
                [item.currency.value for item in observation.balance_infos],
                separators=(",", ":"),
            )
            if canonical_json != row["payload_json"]:
                raise DeepSeekBalanceError("balance payload is not canonical.")
            if observation.observation_id != row["observation_id"]:
                raise DeepSeekBalanceError("balance observation ID does not match the row key.")
            if observation.account_reference != row["account_reference"]:
                raise DeepSeekBalanceError("account reference does not match the indexed row.")
            if observation.observed_at.isoformat().replace("+00:00", "Z") != row["observed_at"]:
                raise DeepSeekBalanceError("observed_at does not match the indexed row.")
            if int(observation.is_available) != row["is_available"]:
                raise DeepSeekBalanceError("availability flag does not match the indexed row.")
            if currencies_json != row["currencies_json"]:
                raise DeepSeekBalanceError("currency list does not match the indexed row.")
            if observation.content_sha256 != row["content_sha256"]:
                raise DeepSeekBalanceError("balance content digest mismatch.")
            actor = _actor(row["recorded_by"])
            recorded_instant = datetime.fromisoformat(row["recorded_at"].replace("Z", "+00:00"))
            recorded = _recorded_at(recorded_instant)
            if recorded != row["recorded_at"]:
                raise DeepSeekBalanceError("recorded_at is not canonical UTC.")
            if _record_digest(row["payload_json"], actor, recorded) != row["record_sha256"]:
                raise DeepSeekBalanceError("balance record digest mismatch.")
        except (TypeError, ValueError, KeyError, json.JSONDecodeError):
            return result

        result.update(
            {
                "observation": observation.canonical_payload(),
                "integrity_status": "valid",
                "integrity_error": None,
                "is_available": observation.is_available,
                "balance_infos": [
                    {
                        **item.canonical_payload(),
                        "components_match_total": item.components_match_total,
                    }
                    for item in observation.balance_infos
                ],
            }
        )
        return result

    def record(
        self,
        observation: DeepSeekAccountBalanceObservation,
        *,
        recorded_by: str,
        now: datetime | None = None,
    ) -> dict[str, object]:
        if not isinstance(observation, DeepSeekAccountBalanceObservation):
            raise DeepSeekBalanceError(
                "observation must be a DeepSeekAccountBalanceObservation."
            )
        actor = _actor(recorded_by)
        recorded = _recorded_at(now)
        payload_json = json.dumps(
            observation.canonical_payload(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        )
        currencies_json = json.dumps(
            [item.currency.value for item in observation.balance_infos],
            separators=(",", ":"),
        )
        record_sha256 = _record_digest(payload_json, actor, recorded)
        with closing(self._connect()) as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")
                existing = connection.execute(
                    "SELECT * FROM deepseek_account_balance_observations WHERE observation_id=?",
                    (observation.observation_id,),
                ).fetchone()
                if existing is not None:
                    existing_view = self._view(existing)
                    if (
                        existing_view["integrity_status"] == "valid"
                        and existing["content_sha256"] == observation.content_sha256
                    ):
                        connection.commit()
                        return {**existing_view, "created": False}
                    raise DeepSeekBalanceConflict(
                        "Balance observation ID already exists with different or invalid immutable content."
                    )
                connection.execute(
                    """INSERT INTO deepseek_account_balance_observations(
                        observation_id,account_reference,observed_at,is_available,
                        currencies_json,payload_json,content_sha256,recorded_by,recorded_at,
                        record_sha256
                    ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (
                        observation.observation_id,
                        observation.account_reference,
                        observation.observed_at.isoformat().replace("+00:00", "Z"),
                        int(observation.is_available),
                        currencies_json,
                        payload_json,
                        observation.content_sha256,
                        actor,
                        recorded,
                        record_sha256,
                    ),
                )
                row = connection.execute(
                    "SELECT * FROM deepseek_account_balance_observations WHERE observation_id=?",
                    (observation.observation_id,),
                ).fetchone()
                connection.commit()
                return {**self._view(row), "created": True}
            except Exception:
                if connection.in_transaction:
                    connection.rollback()
                raise

    def get(self, observation_id: str) -> dict[str, object] | None:
        if not isinstance(observation_id, str) or not _OBSERVATION_ID.fullmatch(observation_id):
            raise DeepSeekBalanceError("observation_id is invalid.")
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM deepseek_account_balance_observations WHERE observation_id=?",
                (observation_id,),
            ).fetchone()
        return self._view(row) if row is not None else None

    def list(
        self,
        *,
        account_reference: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, object]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise DeepSeekBalanceError("limit must be an integer between 1 and 1000.")
        if account_reference is not None and (
            not isinstance(account_reference, str)
            or not _ACCOUNT_REFERENCE.fullmatch(account_reference)
        ):
            raise DeepSeekBalanceError("account_reference is invalid.")
        with closing(self._connect()) as connection:
            if account_reference is None:
                rows = connection.execute(
                    """SELECT * FROM deepseek_account_balance_observations
                    ORDER BY substr(observed_at, 1, 19) DESC,
                        CAST(
                            CASE WHEN length(observed_at) = 20
                                THEN '0'
                                ELSE substr(observed_at, 21, 6)
                            END AS INTEGER
                        ) DESC,
                        rowid DESC
                    LIMIT ?""",
                    (limit,),
                ).fetchall()
            else:
                rows = connection.execute(
                    """SELECT * FROM deepseek_account_balance_observations
                    WHERE account_reference=?
                    ORDER BY substr(observed_at, 1, 19) DESC,
                        CAST(
                            CASE WHEN length(observed_at) = 20
                                THEN '0'
                                ELSE substr(observed_at, 21, 6)
                            END AS INTEGER
                        ) DESC,
                        rowid DESC
                    LIMIT ?""",
                    (account_reference, limit),
                ).fetchall()
        return [self._view(row) for row in rows]
