from __future__ import annotations
import json
import re
import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from .contracts import TokenUsage
from .spend import SpendReservation
_PROVIDER = re.compile('^[a-z][a-z0-9_-]{0,63}$')
_MODEL = re.compile('^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$')
_TASK = re.compile('^[a-z][a-z0-9_-]{1,63}$')
_KEY = re.compile('^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$')
_SHA_REFERENCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/#-]{7,255}$")
_REASON_CODE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_MICRO_USD_PER_MILLION = 1000000
_MAX_RATE = 10 ** 15
_MAX_LIMIT = 10 ** 15
_MAX_PROMPT_BYTES = 100000
_PROMPT_OVERHEAD_TOKENS = 256
_OFFICIAL_PRICING_DOMAINS = {
    "openai": ("openai.com",),
    "anthropic": ("anthropic.com", "claude.com"),
    "google": ("google.com", "google.dev"),
    "gemini": ("google.com", "google.dev"),
    "google_gemini": ("google.com", "google.dev"),
    "deepseek": ("deepseek.com",),
    "groq": ("groq.com",),
}

class ProviderSpendError(RuntimeError):
    """Base class for fail-closed provider spend governance errors."""

class RateCardUnavailable(ProviderSpendError):
    pass

class SpendLimitMissing(ProviderSpendError):
    pass

class ProviderBudgetExceeded(ProviderSpendError):
    pass

class SpendReservationConflict(ProviderSpendError):
    pass

class SpendReservationNotFound(ProviderSpendError):
    pass

class SpendReservationStateError(ProviderSpendError):
    pass

@dataclass(frozen=True)
class RateCard:
    rate_card_id: str
    provider: str
    model: str
    version: int
    input_micro_usd_per_million: int
    cached_input_micro_usd_per_million: int
    output_micro_usd_per_million: int
    pricing_source_url: str
    pricing_review_reference: str
    pricing_reviewed_by: str
    pricing_reviewed_at: str
    valid_from: str
    expires_at: str
    created_by: str
    created_at: str
    revoked_at: str | None = None

@dataclass(frozen=True)
class SpendBudget:
    scope_type: str
    scope_key: str
    period: str
    limit_micro_usd: int
    updated_by: str
    updated_at: str

def _now(value: datetime | None=None) -> datetime:
    instant = value or datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError('Timestamps must be timezone-aware.')
    return instant.astimezone(timezone.utc)

def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec='microseconds')

def _safe_actor(actor: str) -> str:
    if not isinstance(actor, str) or not actor.strip() or len(actor) > 128 or any((ord(char) < 32 or ord(char) == 127 for char in actor)):
        raise ValueError('actor must contain 1-128 printable characters.')
    return actor.strip()

def _positive_integer(value: int, name: str, maximum: int=_MAX_LIMIT) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or (not 1 <= value <= maximum):
        raise ValueError(f'{name} must be an integer between 1 and {maximum}.')

def _cost_micro_usd(tokens_and_rates: tuple[tuple[int, int], ...]) -> int:
    numerator = sum((tokens * rate for tokens, rate in tokens_and_rates))
    if numerator < 0 or numerator > 10 ** 30:
        raise ValueError('The estimated provider cost exceeds the supported range.')
    return (numerator + _MICRO_USD_PER_MILLION - 1) // _MICRO_USD_PER_MILLION

def _prompt_token_ceiling(system_prompt: str, user_prompt: str) -> int:
    try:
        byte_count = len(system_prompt.encode('utf-8')) + len(user_prompt.encode('utf-8'))
    except UnicodeEncodeError:
        raise ValueError('Prompts must be valid UTF-8 text.') from None
    if byte_count > _MAX_PROMPT_BYTES:
        raise ValueError(f'Combined prompts cannot exceed {_MAX_PROMPT_BYTES} UTF-8 bytes.')
    return byte_count + _PROMPT_OVERHEAD_TOKENS

def _validate_pricing_source(provider: str, source_url: str) -> str:
    if not isinstance(source_url, str) or len(source_url) > 2048:
        raise ValueError('pricing_source_url must be an HTTPS URL from the provider official domain.')
    try:
        parsed = urlsplit(source_url)
        port = parsed.port
    except ValueError:
        raise ValueError('pricing_source_url is malformed.') from None
    domains = _OFFICIAL_PRICING_DOMAINS.get(provider)
    host = (parsed.hostname or '').lower().rstrip('.')
    trusted = bool(domains) and any(host == domain or host.endswith('.' + domain) for domain in domains)
    if (
        parsed.scheme != 'https'
        or not trusted
        or port not in (None, 443)
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or not parsed.path.startswith('/')
    ):
        raise ValueError('pricing_source_url must be HTTPS on the provider official domain, without credentials, query, or fragment.')
    return source_url


def _usage_payload(usage: TokenUsage) -> str:
    return json.dumps({'input_tokens': usage.input_tokens, 'output_tokens': usage.output_tokens, 'total_tokens': usage.total_tokens, 'cached_input_tokens': usage.cached_input_tokens, 'reasoning_output_tokens': usage.reasoning_output_tokens}, sort_keys=True, separators=(',', ':'))

class ProviderSpendLedger:
    """SQLite ledger for immutable provider rate cards and atomic USD reservations.

    This is not an owner-authentication system. Keep ProviderSpendAdmin inside a trusted
    owner control plane; give agents only ProviderSpendExecutor. Amounts are integer USD
    micro-units. Reservations are conservative estimates, not provider-side billing caps.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError('database_path must be a non-empty path.')
        self.database_path = str(Path(database_path).expanduser())
        Path(self.database_path).resolve().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=15.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys=ON')
        connection.execute('PRAGMA busy_timeout=15000')
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute('PRAGMA journal_mode=WAL')
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS provider_rate_cards (
                    rate_card_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    version INTEGER NOT NULL CHECK(version >= 1),
                    input_micro_usd_per_million INTEGER NOT NULL CHECK(input_micro_usd_per_million > 0),
                    cached_input_micro_usd_per_million INTEGER NOT NULL CHECK(cached_input_micro_usd_per_million >= 0),
                    output_micro_usd_per_million INTEGER NOT NULL CHECK(output_micro_usd_per_million > 0),
                    pricing_source_url TEXT NOT NULL DEFAULT '',
                    pricing_review_reference TEXT NOT NULL DEFAULT '',
                    pricing_reviewed_by TEXT NOT NULL DEFAULT '',
                    pricing_reviewed_at TEXT NOT NULL DEFAULT '',
                    currency TEXT NOT NULL CHECK(currency = 'USD'),
                    valid_from TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    revoked_at TEXT,
                    UNIQUE(provider, model, version),
                    CHECK(cached_input_micro_usd_per_million <= input_micro_usd_per_million),
                    CHECK(valid_from < expires_at)
                );
                CREATE INDEX IF NOT EXISTS provider_rate_lookup_idx
                    ON provider_rate_cards(provider, model, valid_from, expires_at, revoked_at);
                CREATE TABLE IF NOT EXISTS provider_spend_limits (
                    scope_type TEXT NOT NULL CHECK(scope_type IN ('global', 'provider', 'task')),
                    scope_key TEXT NOT NULL,
                    period TEXT NOT NULL CHECK(period IN ('per_call', 'per_task', 'daily', 'monthly')),
                    limit_micro_usd INTEGER NOT NULL CHECK(limit_micro_usd > 0),
                    updated_by TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(scope_type, scope_key, period)
                );
                CREATE TABLE IF NOT EXISTS provider_spend_reservations (
                    reservation_id TEXT PRIMARY KEY,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    task_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    rate_card_id TEXT NOT NULL REFERENCES provider_rate_cards(rate_card_id),
                    input_token_ceiling INTEGER NOT NULL CHECK(input_token_ceiling > 0),
                    output_token_ceiling INTEGER NOT NULL CHECK(output_token_ceiling > 0),
                    reserved_cost_micro_usd INTEGER NOT NULL CHECK(reserved_cost_micro_usd > 0),
                    actual_cost_micro_usd INTEGER CHECK(actual_cost_micro_usd IS NULL OR actual_cost_micro_usd >= 0),
                    status TEXT NOT NULL CHECK(status IN ('reserved', 'committed', 'overage', 'released')),
                    usage_json TEXT,
                    reserved_at TEXT NOT NULL,
                    period_day TEXT NOT NULL,
                    period_month TEXT NOT NULL,
                    settled_at TEXT,
                    released_at TEXT,
                    release_evidence_ref TEXT
                );
                CREATE INDEX IF NOT EXISTS provider_spend_usage_idx
                    ON provider_spend_reservations(status, period_day, period_month, provider, task_id);
                CREATE TABLE IF NOT EXISTS provider_spend_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    reservation_id TEXT,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
            """)
            # Additive migration for databases created by earlier development snapshots.
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(provider_rate_cards)").fetchall()
            }
            for column in (
                "pricing_source_url",
                "pricing_review_reference",
                "pricing_reviewed_by",
                "pricing_reviewed_at",
            ):
                if column not in columns:
                    connection.execute(
                        f"ALTER TABLE provider_rate_cards ADD COLUMN {column} TEXT NOT NULL DEFAULT ''"
                    )

    def _admin_add_rate_card(self, *, provider: str, model: str, version: int, input_micro_usd_per_million: int, cached_input_micro_usd_per_million: int, output_micro_usd_per_million: int, pricing_source_url: str, pricing_review_reference: str, pricing_reviewed_by: str, valid_from: datetime, expires_at: datetime, created_by: str, now: datetime | None=None) -> RateCard:
        if not isinstance(provider, str) or not _PROVIDER.fullmatch(provider):
            raise ValueError('provider must be a lowercase provider identifier.')
        if not isinstance(model, str) or not _MODEL.fullmatch(model):
            raise ValueError('model must be an exact, safe model identifier.')
        _positive_integer(version, 'version', 1000000)
        _positive_integer(input_micro_usd_per_million, 'input_micro_usd_per_million', _MAX_RATE)
        _positive_integer(output_micro_usd_per_million, 'output_micro_usd_per_million', _MAX_RATE)
        if isinstance(cached_input_micro_usd_per_million, bool) or not isinstance(cached_input_micro_usd_per_million, int) or not 0 <= cached_input_micro_usd_per_million <= input_micro_usd_per_million:
            raise ValueError('cached input rate must be between zero and the regular input rate.')
        source_url = _validate_pricing_source(provider, pricing_source_url)
        if not isinstance(pricing_review_reference, str) or not _SHA_REFERENCE.fullmatch(pricing_review_reference):
            raise ValueError('pricing_review_reference must be a durable review reference of 8-256 safe characters.')
        reviewer = _safe_actor(pricing_reviewed_by)
        start, end = _now(valid_from), _now(expires_at)
        instant = _now(now)
        if end <= start or end <= instant or end - start > timedelta(days=90):
            raise ValueError('Rate card validity must be future-valid and no longer than 90 days.')
        actor, created_at, card_id = _safe_actor(created_by), _iso(instant), str(uuid.uuid4())
        connection = self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            overlaps = connection.execute("""SELECT COUNT(*) AS n FROM provider_rate_cards
                WHERE provider=? AND model=? AND revoked_at IS NULL AND valid_from < ? AND expires_at > ?""",
                (provider, model, _iso(end), _iso(start))).fetchone()['n']
            if overlaps:
                raise ProviderSpendError('A non-revoked rate card already overlaps this validity window.')
            connection.execute("""INSERT INTO provider_rate_cards(
                rate_card_id,provider,model,version,input_micro_usd_per_million,
                cached_input_micro_usd_per_million,output_micro_usd_per_million,
                pricing_source_url,pricing_review_reference,pricing_reviewed_by,pricing_reviewed_at,
                currency,valid_from,expires_at,created_by,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,'USD',?,?,?,?)""",
                (card_id, provider, model, version, input_micro_usd_per_million,
                 cached_input_micro_usd_per_million, output_micro_usd_per_million,
                 source_url, pricing_review_reference, reviewer, created_at,
                 _iso(start), _iso(end), actor, created_at))
            self._event(connection, None, 'rate_card_created', actor, {
                'provider': provider, 'model': model, 'version': version,
                'valid_from': _iso(start), 'expires_at': _iso(end),
                'pricing_source_url': source_url,
                'pricing_review_reference': pricing_review_reference,
                'pricing_reviewed_by': reviewer}, created_at)
            row = connection.execute('SELECT * FROM provider_rate_cards WHERE rate_card_id=?',
                                     (card_id,)).fetchone()
            connection.commit()
            return self._rate_card(row)
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _admin_set_limit(self, *, scope_type: str, scope_key: str, period: str, limit_micro_usd: int, configured_by: str, now: datetime | None=None) -> SpendBudget:
        if scope_type not in {'global', 'provider', 'task'} or period not in {'per_call', 'per_task', 'daily', 'monthly'}:
            raise ValueError('Unsupported spend limit scope or period.')
        if scope_type == 'global' and scope_key != 'global':
            raise ValueError("The global scope key must be 'global'.")
        if scope_type == 'provider' and (not isinstance(scope_key, str) or not _PROVIDER.fullmatch(scope_key)):
            raise ValueError('Provider scope key must be a provider identifier.')
        if scope_type == 'task' and (not isinstance(scope_key, str) or not _TASK.fullmatch(scope_key)):
            raise ValueError('Task scope key must be a safe task identifier.')
        if (scope_type == 'global' and period == 'per_task') or (scope_type == 'task' and period != 'per_task') or (scope_type == 'provider' and period not in {'daily', 'monthly'}):
            raise ValueError('This scope cannot configure the requested budget period.')
        _positive_integer(limit_micro_usd, 'limit_micro_usd', _MAX_LIMIT)
        actor, timestamp = _safe_actor(configured_by), _iso(_now(now))
        connection = self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            connection.execute("""INSERT INTO provider_spend_limits(
                scope_type,scope_key,period,limit_micro_usd,updated_by,updated_at)
                VALUES(?,?,?,?,?,?) ON CONFLICT(scope_type,scope_key,period) DO UPDATE SET
                limit_micro_usd=excluded.limit_micro_usd,updated_by=excluded.updated_by,
                updated_at=excluded.updated_at""",
                (scope_type, scope_key, period, limit_micro_usd, actor, timestamp))
            self._event(connection, None, 'spend_limit_set', actor, {
                'scope_type': scope_type, 'scope_key': scope_key, 'period': period,
                'limit_micro_usd': limit_micro_usd}, timestamp)
            row = connection.execute("""SELECT * FROM provider_spend_limits
                WHERE scope_type=? AND scope_key=? AND period=?""",
                (scope_type, scope_key, period)).fetchone()
            connection.commit()
            return SpendBudget(**dict(row))
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _admin_revoke_rate_card(self, rate_card_id: str, *, revoked_by: str, now: datetime | None=None) -> bool:
        actor, timestamp = _safe_actor(revoked_by), _iso(_now(now))
        connection = self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT revoked_at FROM provider_rate_cards WHERE rate_card_id=?',
                                     (rate_card_id,)).fetchone()
            if row is None:
                raise SpendReservationNotFound('Rate card was not found.')
            if row['revoked_at'] is not None:
                connection.commit()
                return False
            connection.execute('UPDATE provider_rate_cards SET revoked_at=? WHERE rate_card_id=?',
                                (timestamp, rate_card_id))
            self._event(connection, None, 'rate_card_revoked', actor,
                        {'rate_card_id': rate_card_id}, timestamp)
            connection.commit()
            return True
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _admin_release(self, reservation_id: str, *, released_by: str, evidence_ref: str, now: datetime | None=None) -> bool:
        actor = _safe_actor(released_by)
        if not isinstance(evidence_ref, str) or not _SHA_REFERENCE.fullmatch(evidence_ref):
            raise ValueError('evidence_ref must be a durable reference of 8-256 safe characters.')
        timestamp, connection = _iso(_now(now)), self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT * FROM provider_spend_reservations WHERE reservation_id=?',
                                     (reservation_id,)).fetchone()
            if row is None:
                raise SpendReservationNotFound('Spend reservation was not found.')
            if row['status'] == 'released':
                if row['release_evidence_ref'] == evidence_ref:
                    connection.commit()
                    return False
                raise SpendReservationConflict('Reservation was released against different evidence.')
            if row['status'] != 'reserved':
                raise SpendReservationStateError('Only unresolved reservations may be released.')
            connection.execute("""UPDATE provider_spend_reservations SET status='released',
                released_at=?,release_evidence_ref=? WHERE reservation_id=? AND status='reserved'""",
                (timestamp, evidence_ref, reservation_id))
            self._event(connection, reservation_id, 'reservation_released', actor,
                        {'evidence_ref': evidence_ref}, timestamp)
            connection.commit()
            return True
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _reserve(self, provider: str, model: str, request: Any, task_id: str,
                 idempotency_key: str, *, now: datetime | None=None) -> SpendReservation:
        if not isinstance(provider, str) or not _PROVIDER.fullmatch(provider):
            raise ValueError('provider must be a lowercase provider identifier.')
        if not isinstance(model, str) or not _MODEL.fullmatch(model):
            raise ValueError('model must be an exact model identifier.')
        if not isinstance(task_id, str) or not _TASK.fullmatch(task_id):
            raise ValueError('task_id must be a safe lowercase identifier.')
        if not isinstance(idempotency_key, str) or not _KEY.fullmatch(idempotency_key):
            raise ValueError('idempotency_key must be 1-128 safe ASCII characters.')
        if not hasattr(request, 'system_prompt') or not hasattr(request, 'user_prompt'):
            raise ValueError('A valid generation request is required.')
        input_ceiling = _prompt_token_ceiling(request.system_prompt, request.user_prompt)
        output_ceiling = request.max_output_tokens
        _positive_integer(output_ceiling, 'max_output_tokens', 4096)
        instant = _now(now)
        timestamp, day, month = _iso(instant), instant.strftime('%Y-%m-%d'), instant.strftime('%Y-%m')
        reservation_id, connection = str(uuid.uuid4()), self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            existing = connection.execute('SELECT 1 FROM provider_spend_reservations WHERE idempotency_key=?',
                                           (idempotency_key,)).fetchone()
            if existing:
                raise SpendReservationConflict('Idempotency key already exists; reconcile it, never replay it.')
            cards = connection.execute("""SELECT * FROM provider_rate_cards WHERE provider=? AND model=?
                AND revoked_at IS NULL AND pricing_source_url<>'' AND pricing_review_reference<>''
                AND valid_from<=? AND expires_at>?""",
                (provider, model, timestamp, timestamp)).fetchall()
            if len(cards) != 1:
                raise RateCardUnavailable('Exactly one current, non-revoked exact-model rate card is required.')
            card = cards[0]
            reserved = _cost_micro_usd(((input_ceiling, card['input_micro_usd_per_million']),
                                         (output_ceiling, card['output_micro_usd_per_million'])))
            if reserved <= 0:
                raise ProviderBudgetExceeded('The conservative per-call reservation must be positive.')
            required = (('global','global','per_call'),('global','global','daily'),
                        ('global','global','monthly'),('provider',provider,'daily'),
                        ('provider',provider,'monthly'),('task',task_id,'per_task'))
            for scope_type, scope_key, period in required:
                limit = connection.execute("""SELECT limit_micro_usd FROM provider_spend_limits
                    WHERE scope_type=? AND scope_key=? AND period=?""",
                    (scope_type, scope_key, period)).fetchone()
                if limit is None:
                    raise SpendLimitMissing(f'Required {scope_type}:{scope_key} {period} spend limit is missing.')
                used = 0
                if period != 'per_call':
                    where, params = self._scope_where(scope_type, scope_key)
                    clause = '' if period == 'per_task' else (' AND period_day=?' if period == 'daily' else ' AND period_month=?')
                    if period == 'daily':
                        params.append(day)
                    elif period == 'monthly':
                        params.append(month)
                    used = connection.execute(f"""SELECT COALESCE(SUM(CASE
                        WHEN status='reserved' THEN reserved_cost_micro_usd
                        WHEN status IN ('committed','overage') THEN actual_cost_micro_usd
                        ELSE 0 END),0) AS total FROM provider_spend_reservations
                        WHERE status IN ('reserved','committed','overage') AND {where}{clause}""",
                        tuple(params)).fetchone()['total']
                if used + reserved > limit['limit_micro_usd']:
                    raise ProviderBudgetExceeded(f'The {scope_type}:{scope_key} {period} budget would be exceeded.')
            connection.execute("""INSERT INTO provider_spend_reservations(
                reservation_id,idempotency_key,task_id,provider,model,rate_card_id,input_token_ceiling,
                output_token_ceiling,reserved_cost_micro_usd,status,reserved_at,period_day,period_month)
                VALUES(?,?,?,?,?,?,?,?,?,'reserved',?,?,?)""",
                (reservation_id,idempotency_key,task_id,provider,model,card['rate_card_id'],
                 input_ceiling,output_ceiling,reserved,timestamp,day,month))
            self._event(connection,reservation_id,'reservation_created','provider_executor',{
                'provider':provider,'model':model,'task_id':task_id,'rate_card_id':card['rate_card_id'],
                'reserved_cost_micro_usd':reserved,'input_token_ceiling':input_ceiling,
                'output_token_ceiling':output_ceiling},timestamp)
            connection.commit()
            return SpendReservation(reservation_id,provider,model,task_id,idempotency_key,reserved)
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _settle(self, reservation: SpendReservation, usage: TokenUsage,
                *, now: datetime | None=None) -> None:
        if not isinstance(usage, TokenUsage):
            raise ValueError('usage must be a validated TokenUsage object.')
        timestamp, usage_json = _iso(_now(now)), _usage_payload(usage)
        connection, overage = self._connect(), False
        try:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute("""SELECT r.*,c.input_micro_usd_per_million,
                c.cached_input_micro_usd_per_million,c.output_micro_usd_per_million
                FROM provider_spend_reservations r JOIN provider_rate_cards c
                ON c.rate_card_id=r.rate_card_id WHERE r.reservation_id=?""",
                (reservation.reservation_id,)).fetchone()
            if row is None:
                raise SpendReservationNotFound('Spend reservation was not found.')
            if (row['provider'],row['model'],row['task_id'],row['idempotency_key'],
                row['reserved_cost_micro_usd']) != (reservation.provider,reservation.model,
                reservation.task_id,reservation.idempotency_key,reservation.max_cost_micro_usd):
                raise SpendReservationConflict('Reservation identity does not match the ledger.')
            if row['status'] in {'committed','overage'}:
                if row['usage_json'] == usage_json:
                    overage = row['status'] == 'overage'
                    connection.commit()
                    if overage:
                        raise ProviderBudgetExceeded('Reported usage exceeded its reserved maximum.')
                    return
                raise SpendReservationConflict('A settled reservation cannot be changed.')
            if row['status'] != 'reserved':
                raise SpendReservationStateError('Only a reserved request can be settled.')
            actual = _cost_micro_usd((
                (usage.input_tokens-usage.cached_input_tokens,row['input_micro_usd_per_million']),
                (usage.cached_input_tokens,row['cached_input_micro_usd_per_million']),
                (usage.output_tokens,row['output_micro_usd_per_million'])))
            overage = (usage.input_tokens > row['input_token_ceiling']
                       or usage.output_tokens > row['output_token_ceiling']
                       or actual > row['reserved_cost_micro_usd'])
            status = 'overage' if overage else 'committed'
            connection.execute("""UPDATE provider_spend_reservations SET status=?,
                actual_cost_micro_usd=?,usage_json=?,settled_at=?
                WHERE reservation_id=? AND status='reserved'""",
                (status,actual,usage_json,timestamp,reservation.reservation_id))
            self._event(connection,reservation.reservation_id,'reservation_settled','provider_executor',{
                'status':status,'actual_cost_micro_usd':actual,
                'reserved_cost_micro_usd':row['reserved_cost_micro_usd'],
                'usage':json.loads(usage_json)},timestamp)
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()
        if overage:
            raise ProviderBudgetExceeded('Reported usage exceeded its reserved maximum.')

    @staticmethod
    def _scope_where(scope_type: str, scope_key: str) -> tuple[str, list[Any]]:
        if scope_type == 'global':
            return ('1=1', [])
        if scope_type == 'provider':
            return ('provider=?', [scope_key])
        return ('task_id=?', [scope_key])

    @staticmethod
    def _event(connection: sqlite3.Connection, reservation_id: str | None,
                event_type: str, actor: str, details: dict[str, Any], timestamp: str) -> None:
        connection.execute('INSERT INTO provider_spend_events(reservation_id,event_type,actor,details_json,created_at) VALUES(?,?,?,?,?)',
                           (reservation_id,event_type,actor,json.dumps(details,sort_keys=True,separators=(',',':')),timestamp))

    @staticmethod
    def _rate_card(row: sqlite3.Row) -> RateCard:
        return RateCard(**{key:row[key] for key in RateCard.__dataclass_fields__})

    def _cancel_unsent(
        self,
        reservation: SpendReservation,
        reason_code: str,
        *,
        now: datetime | None = None,
    ) -> bool:
        """Release a hold only when trusted wrapper code proves the adapter was not called."""
        if not isinstance(reservation, SpendReservation):
            raise ValueError("reservation must be a SpendReservation.")
        if not isinstance(reason_code, str) or not _REASON_CODE.fullmatch(reason_code):
            raise ValueError("reason_code must be a safe lowercase identifier.")
        timestamp = _iso(_now(now))
        evidence = "pre_send:" + reason_code
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM provider_spend_reservations WHERE reservation_id=?",
                (reservation.reservation_id,),
            ).fetchone()
            if row is None:
                raise SpendReservationNotFound("Spend reservation was not found.")
            identity = (
                row["provider"],
                row["model"],
                row["task_id"],
                row["idempotency_key"],
                row["reserved_cost_micro_usd"],
            )
            expected = (
                reservation.provider,
                reservation.model,
                reservation.task_id,
                reservation.idempotency_key,
                reservation.max_cost_micro_usd,
            )
            if identity != expected:
                raise SpendReservationConflict("Reservation identity does not match the ledger.")
            if row["status"] == "released":
                if row["release_evidence_ref"] == evidence:
                    connection.commit()
                    return False
                raise SpendReservationConflict("Reservation was released under a different reason.")
            if row["status"] != "reserved":
                raise SpendReservationStateError("Only an outstanding hold can be cancelled before send.")
            connection.execute(
                """UPDATE provider_spend_reservations SET status='released',
                   released_at=?,release_evidence_ref=?
                   WHERE reservation_id=? AND status='reserved'""",
                (timestamp, evidence, reservation.reservation_id),
            )
            self._event(
                connection,
                reservation.reservation_id,
                "reservation_cancelled_before_send",
                "provider_guard",
                {"reason_code": reason_code},
                timestamp,
            )
            connection.commit()
            return True
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def _admin_rate_cards(self, limit: int=100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError('limit must be between 1 and 1000.')
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT * FROM provider_rate_cards ORDER BY created_at DESC, provider, model LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def _admin_get_reservation(self, reservation_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            row = connection.execute("""SELECT reservation_id,idempotency_key,task_id,provider,model,
                rate_card_id,input_token_ceiling,output_token_ceiling,reserved_cost_micro_usd,
                actual_cost_micro_usd,status,usage_json,reserved_at,period_day,period_month,
                settled_at,released_at,release_evidence_ref FROM provider_spend_reservations
                WHERE reservation_id=?""",(reservation_id,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        result['usage'] = json.loads(result.pop('usage_json')) if result['usage_json'] else None
        return result

    def _admin_unresolved(self, limit: int=100) -> list[dict[str, Any]]:
        if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=1000:
            raise ValueError('limit must be between 1 and 1000.')
        with closing(self._connect()) as connection:
            rows = connection.execute("""SELECT reservation_id,idempotency_key,task_id,provider,model,
                reserved_cost_micro_usd,reserved_at,period_day,period_month
                FROM provider_spend_reservations WHERE status='reserved'
                ORDER BY reserved_at LIMIT ?""",(limit,)).fetchall()
        return [dict(row) for row in rows]

    def _admin_usage_summary(self) -> dict[str,int]:
        with closing(self._connect()) as connection:
            row = connection.execute("""SELECT
                COALESCE(SUM(CASE WHEN status='reserved' THEN reserved_cost_micro_usd ELSE 0 END),0) AS outstanding_micro_usd,
                COALESCE(SUM(CASE WHEN status='committed' THEN actual_cost_micro_usd ELSE 0 END),0) AS committed_micro_usd,
                COALESCE(SUM(CASE WHEN status='overage' THEN actual_cost_micro_usd ELSE 0 END),0) AS overage_micro_usd,
                SUM(CASE WHEN status='reserved' THEN 1 ELSE 0 END) AS unresolved_count
                FROM provider_spend_reservations""").fetchone()
        return {key:int(row[key] or 0) for key in row.keys()}

class ProviderSpendAdmin:
    """Privileged operations. Never pass this object to a model agent or worker."""
    def __init__(self, ledger: ProviderSpendLedger) -> None:
        self._ledger = ledger
    def add_rate_card(self, **kwargs: Any) -> RateCard:
        return self._ledger._admin_add_rate_card(**kwargs)
    def set_limit(self, **kwargs: Any) -> SpendBudget:
        return self._ledger._admin_set_limit(**kwargs)
    def revoke_rate_card(self, rate_card_id: str, *, revoked_by: str) -> bool:
        return self._ledger._admin_revoke_rate_card(rate_card_id,revoked_by=revoked_by)
    def release_unresolved(self, reservation_id: str, *, released_by: str, evidence_ref: str) -> bool:
        return self._ledger._admin_release(reservation_id,released_by=released_by,evidence_ref=evidence_ref)
    def get_reservation(self, reservation_id: str) -> dict[str,Any] | None:
        return self._ledger._admin_get_reservation(reservation_id)
    def list_unresolved(self, limit: int=100) -> list[dict[str,Any]]:
        return self._ledger._admin_unresolved(limit)
    def usage_summary(self) -> dict[str,int]:
        return self._ledger._admin_usage_summary()

class ProviderSpendExecutor:
    """Narrow agent/worker capability: reserve and settle only; never administer policy."""
    def __init__(self, ledger: ProviderSpendLedger) -> None:
        self._ledger = ledger
    def reserve(self, provider: str, model: str, request: Any, task_id: str,
                idempotency_key: str, *, now: datetime | None=None) -> SpendReservation:
        return self._ledger._reserve(provider,model,request,task_id,idempotency_key,now=now)
    def settle(self, reservation: SpendReservation, usage: TokenUsage) -> None:
        self._ledger._settle(reservation,usage)
)
_REASON_CODE = re.compile('^[a-z][a-z0-9_]{0,63}_MICRO_USD_PER_MILLION = 1000000
_MAX_RATE = 10 ** 15
_MAX_LIMIT = 10 ** 15
_MAX_PROMPT_BYTES = 100000
_PROMPT_OVERHEAD_TOKENS = 256
_OFFICIAL_PRICING_DOMAINS = {
    "openai": ("openai.com",),
    "anthropic": ("anthropic.com",),
    "google": ("google.com",),
    "gemini": ("google.com",),
    "google_gemini": ("google.com",),
    "deepseek": ("deepseek.com",),
    "groq": ("groq.com",),
}

class ProviderSpendError(RuntimeError):
    """Base class for fail-closed provider spend governance errors."""

class RateCardUnavailable(ProviderSpendError):
    pass

class SpendLimitMissing(ProviderSpendError):
    pass

class ProviderBudgetExceeded(ProviderSpendError):
    pass

class SpendReservationConflict(ProviderSpendError):
    pass

class SpendReservationNotFound(ProviderSpendError):
    pass

class SpendReservationStateError(ProviderSpendError):
    pass

@dataclass(frozen=True)
class RateCard:
    rate_card_id: str
    provider: str
    model: str
    version: int
    input_micro_usd_per_million: int
    cached_input_micro_usd_per_million: int
    output_micro_usd_per_million: int
    pricing_source_url: str
    pricing_review_reference: str
    pricing_reviewed_by: str
    pricing_reviewed_at: str
    valid_from: str
    expires_at: str
    created_by: str
    created_at: str
    revoked_at: str | None = None

@dataclass(frozen=True)
class SpendBudget:
    scope_type: str
    scope_key: str
    period: str
    limit_micro_usd: int
    updated_by: str
    updated_at: str

def _now(value: datetime | None=None) -> datetime:
    instant = value or datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError('Timestamps must be timezone-aware.')
    return instant.astimezone(timezone.utc)

def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec='microseconds')

def _safe_actor(actor: str) -> str:
    if not isinstance(actor, str) or not actor.strip() or len(actor) > 128 or any((ord(char) < 32 or ord(char) == 127 for char in actor)):
        raise ValueError('actor must contain 1-128 printable characters.')
    return actor.strip()

def _positive_integer(value: int, name: str, maximum: int=_MAX_LIMIT) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or (not 1 <= value <= maximum):
        raise ValueError(f'{name} must be an integer between 1 and {maximum}.')

def _cost_micro_usd(tokens_and_rates: tuple[tuple[int, int], ...]) -> int:
    numerator = sum((tokens * rate for tokens, rate in tokens_and_rates))
    if numerator < 0 or numerator > 10 ** 30:
        raise ValueError('The estimated provider cost exceeds the supported range.')
    return (numerator + _MICRO_USD_PER_MILLION - 1) // _MICRO_USD_PER_MILLION

def _prompt_token_ceiling(system_prompt: str, user_prompt: str) -> int:
    try:
        byte_count = len(system_prompt.encode('utf-8')) + len(user_prompt.encode('utf-8'))
    except UnicodeEncodeError:
        raise ValueError('Prompts must be valid UTF-8 text.') from None
    if byte_count > _MAX_PROMPT_BYTES:
        raise ValueError(f'Combined prompts cannot exceed {_MAX_PROMPT_BYTES} UTF-8 bytes.')
    return byte_count + _PROMPT_OVERHEAD_TOKENS

def _validate_pricing_source(provider: str, source_url: str) -> str:
    if not isinstance(source_url, str) or len(source_url) > 2048:
        raise ValueError('pricing_source_url must be an HTTPS URL from the provider official domain.')
    try:
        parsed = urlsplit(source_url)
        port = parsed.port
    except ValueError:
        raise ValueError('pricing_source_url is malformed.') from None
    domains = _OFFICIAL_PRICING_DOMAINS.get(provider)
    host = (parsed.hostname or '').lower().rstrip('.')
    trusted = bool(domains) and any(host == domain or host.endswith('.' + domain) for domain in domains)
    if (
        parsed.scheme != 'https'
        or not trusted
        or port not in (None, 443)
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or not parsed.path.startswith('/')
    ):
        raise ValueError('pricing_source_url must be HTTPS on the provider official domain, without credentials, query, or fragment.')
    return source_url


def _usage_payload(usage: TokenUsage) -> str:
    return json.dumps({'input_tokens': usage.input_tokens, 'output_tokens': usage.output_tokens, 'total_tokens': usage.total_tokens, 'cached_input_tokens': usage.cached_input_tokens, 'reasoning_output_tokens': usage.reasoning_output_tokens}, sort_keys=True, separators=(',', ':'))

class ProviderSpendLedger:
    """SQLite ledger for immutable provider rate cards and atomic USD reservations.

    This is not an owner-authentication system. Keep ProviderSpendAdmin inside a trusted
    owner control plane; give agents only ProviderSpendExecutor. Amounts are integer USD
    micro-units. Reservations are conservative estimates, not provider-side billing caps.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError('database_path must be a non-empty path.')
        self.database_path = str(Path(database_path).expanduser())
        Path(self.database_path).resolve().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=15.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys=ON')
        connection.execute('PRAGMA busy_timeout=15000')
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute('PRAGMA journal_mode=WAL')
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS provider_rate_cards (
                    rate_card_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    version INTEGER NOT NULL CHECK(version >= 1),
                    input_micro_usd_per_million INTEGER NOT NULL CHECK(input_micro_usd_per_million > 0),
                    cached_input_micro_usd_per_million INTEGER NOT NULL CHECK(cached_input_micro_usd_per_million >= 0),
                    output_micro_usd_per_million INTEGER NOT NULL CHECK(output_micro_usd_per_million > 0),
                    pricing_source_url TEXT NOT NULL DEFAULT '',
                    pricing_review_reference TEXT NOT NULL DEFAULT '',
                    pricing_reviewed_by TEXT NOT NULL DEFAULT '',
                    pricing_reviewed_at TEXT NOT NULL DEFAULT '',
                    currency TEXT NOT NULL CHECK(currency = 'USD'),
                    valid_from TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    revoked_at TEXT,
                    UNIQUE(provider, model, version),
                    CHECK(cached_input_micro_usd_per_million <= input_micro_usd_per_million),
                    CHECK(valid_from < expires_at)
                );
                CREATE INDEX IF NOT EXISTS provider_rate_lookup_idx
                    ON provider_rate_cards(provider, model, valid_from, expires_at, revoked_at);
                CREATE TABLE IF NOT EXISTS provider_spend_limits (
                    scope_type TEXT NOT NULL CHECK(scope_type IN ('global', 'provider', 'task')),
                    scope_key TEXT NOT NULL,
                    period TEXT NOT NULL CHECK(period IN ('per_call', 'per_task', 'daily', 'monthly')),
                    limit_micro_usd INTEGER NOT NULL CHECK(limit_micro_usd > 0),
                    updated_by TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(scope_type, scope_key, period)
                );
                CREATE TABLE IF NOT EXISTS provider_spend_reservations (
                    reservation_id TEXT PRIMARY KEY,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    task_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    rate_card_id TEXT NOT NULL REFERENCES provider_rate_cards(rate_card_id),
                    input_token_ceiling INTEGER NOT NULL CHECK(input_token_ceiling > 0),
                    output_token_ceiling INTEGER NOT NULL CHECK(output_token_ceiling > 0),
                    reserved_cost_micro_usd INTEGER NOT NULL CHECK(reserved_cost_micro_usd > 0),
                    actual_cost_micro_usd INTEGER CHECK(actual_cost_micro_usd IS NULL OR actual_cost_micro_usd >= 0),
                    status TEXT NOT NULL CHECK(status IN ('reserved', 'committed', 'overage', 'released')),
                    usage_json TEXT,
                    reserved_at TEXT NOT NULL,
                    period_day TEXT NOT NULL,
                    period_month TEXT NOT NULL,
                    settled_at TEXT,
                    released_at TEXT,
                    release_evidence_ref TEXT
                );
                CREATE INDEX IF NOT EXISTS provider_spend_usage_idx
                    ON provider_spend_reservations(status, period_day, period_month, provider, task_id);
                CREATE TABLE IF NOT EXISTS provider_spend_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    reservation_id TEXT,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
            """)
            # Additive migration for databases created by earlier development snapshots.
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(provider_rate_cards)").fetchall()
            }
            for column in (
                "pricing_source_url",
                "pricing_review_reference",
                "pricing_reviewed_by",
                "pricing_reviewed_at",
            ):
                if column not in columns:
                    connection.execute(
                        f"ALTER TABLE provider_rate_cards ADD COLUMN {column} TEXT NOT NULL DEFAULT ''"
                    )

    def _admin_add_rate_card(self, *, provider: str, model: str, version: int, input_micro_usd_per_million: int, cached_input_micro_usd_per_million: int, output_micro_usd_per_million: int, pricing_source_url: str, pricing_review_reference: str, pricing_reviewed_by: str, valid_from: datetime, expires_at: datetime, created_by: str, now: datetime | None=None) -> RateCard:
        if not isinstance(provider, str) or not _PROVIDER.fullmatch(provider):
            raise ValueError('provider must be a lowercase provider identifier.')
        if not isinstance(model, str) or not _MODEL.fullmatch(model):
            raise ValueError('model must be an exact, safe model identifier.')
        _positive_integer(version, 'version', 1000000)
        _positive_integer(input_micro_usd_per_million, 'input_micro_usd_per_million', _MAX_RATE)
        _positive_integer(output_micro_usd_per_million, 'output_micro_usd_per_million', _MAX_RATE)
        if isinstance(cached_input_micro_usd_per_million, bool) or not isinstance(cached_input_micro_usd_per_million, int) or not 0 <= cached_input_micro_usd_per_million <= input_micro_usd_per_million:
            raise ValueError('cached input rate must be between zero and the regular input rate.')
        source_url = _validate_pricing_source(provider, pricing_source_url)
        if not isinstance(pricing_review_reference, str) or not _SHA_REFERENCE.fullmatch(pricing_review_reference):
            raise ValueError('pricing_review_reference must be a durable review reference of 8-256 safe characters.')
        reviewer = _safe_actor(pricing_reviewed_by)
        start, end = _now(valid_from), _now(expires_at)
        instant = _now(now)
        if end <= start or end <= instant or end - start > timedelta(days=90):
            raise ValueError('Rate card validity must be future-valid and no longer than 90 days.')
        actor, created_at, card_id = _safe_actor(created_by), _iso(instant), str(uuid.uuid4())
        connection = self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            overlaps = connection.execute("""SELECT COUNT(*) AS n FROM provider_rate_cards
                WHERE provider=? AND model=? AND revoked_at IS NULL AND valid_from < ? AND expires_at > ?""",
                (provider, model, _iso(end), _iso(start))).fetchone()['n']
            if overlaps:
                raise ProviderSpendError('A non-revoked rate card already overlaps this validity window.')
            connection.execute("""INSERT INTO provider_rate_cards(
                rate_card_id,provider,model,version,input_micro_usd_per_million,
                cached_input_micro_usd_per_million,output_micro_usd_per_million,
                pricing_source_url,pricing_review_reference,pricing_reviewed_by,pricing_reviewed_at,
                currency,valid_from,expires_at,created_by,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,'USD',?,?,?,?)""",
                (card_id, provider, model, version, input_micro_usd_per_million,
                 cached_input_micro_usd_per_million, output_micro_usd_per_million,
                 source_url, pricing_review_reference, reviewer, created_at,
                 _iso(start), _iso(end), actor, created_at))
            self._event(connection, None, 'rate_card_created', actor, {
                'provider': provider, 'model': model, 'version': version,
                'valid_from': _iso(start), 'expires_at': _iso(end),
                'pricing_source_url': source_url,
                'pricing_review_reference': pricing_review_reference,
                'pricing_reviewed_by': reviewer}, created_at)
            row = connection.execute('SELECT * FROM provider_rate_cards WHERE rate_card_id=?',
                                     (card_id,)).fetchone()
            connection.commit()
            return self._rate_card(row)
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _admin_set_limit(self, *, scope_type: str, scope_key: str, period: str, limit_micro_usd: int, configured_by: str, now: datetime | None=None) -> SpendBudget:
        if scope_type not in {'global', 'provider', 'task'} or period not in {'per_call', 'per_task', 'daily', 'monthly'}:
            raise ValueError('Unsupported spend limit scope or period.')
        if scope_type == 'global' and scope_key != 'global':
            raise ValueError("The global scope key must be 'global'.")
        if scope_type == 'provider' and (not isinstance(scope_key, str) or not _PROVIDER.fullmatch(scope_key)):
            raise ValueError('Provider scope key must be a provider identifier.')
        if scope_type == 'task' and (not isinstance(scope_key, str) or not _TASK.fullmatch(scope_key)):
            raise ValueError('Task scope key must be a safe task identifier.')
        if (scope_type == 'global' and period == 'per_task') or (scope_type == 'task' and period != 'per_task') or (scope_type == 'provider' and period not in {'daily', 'monthly'}):
            raise ValueError('This scope cannot configure the requested budget period.')
        _positive_integer(limit_micro_usd, 'limit_micro_usd', _MAX_LIMIT)
        actor, timestamp = _safe_actor(configured_by), _iso(_now(now))
        connection = self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            connection.execute("""INSERT INTO provider_spend_limits(
                scope_type,scope_key,period,limit_micro_usd,updated_by,updated_at)
                VALUES(?,?,?,?,?,?) ON CONFLICT(scope_type,scope_key,period) DO UPDATE SET
                limit_micro_usd=excluded.limit_micro_usd,updated_by=excluded.updated_by,
                updated_at=excluded.updated_at""",
                (scope_type, scope_key, period, limit_micro_usd, actor, timestamp))
            self._event(connection, None, 'spend_limit_set', actor, {
                'scope_type': scope_type, 'scope_key': scope_key, 'period': period,
                'limit_micro_usd': limit_micro_usd}, timestamp)
            row = connection.execute("""SELECT * FROM provider_spend_limits
                WHERE scope_type=? AND scope_key=? AND period=?""",
                (scope_type, scope_key, period)).fetchone()
            connection.commit()
            return SpendBudget(**dict(row))
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _admin_revoke_rate_card(self, rate_card_id: str, *, revoked_by: str, now: datetime | None=None) -> bool:
        actor, timestamp = _safe_actor(revoked_by), _iso(_now(now))
        connection = self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT revoked_at FROM provider_rate_cards WHERE rate_card_id=?',
                                     (rate_card_id,)).fetchone()
            if row is None:
                raise SpendReservationNotFound('Rate card was not found.')
            if row['revoked_at'] is not None:
                connection.commit()
                return False
            connection.execute('UPDATE provider_rate_cards SET revoked_at=? WHERE rate_card_id=?',
                                (timestamp, rate_card_id))
            self._event(connection, None, 'rate_card_revoked', actor,
                        {'rate_card_id': rate_card_id}, timestamp)
            connection.commit()
            return True
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _admin_release(self, reservation_id: str, *, released_by: str, evidence_ref: str, now: datetime | None=None) -> bool:
        actor = _safe_actor(released_by)
        if not isinstance(evidence_ref, str) or not _SHA_REFERENCE.fullmatch(evidence_ref):
            raise ValueError('evidence_ref must be a durable reference of 8-256 safe characters.')
        timestamp, connection = _iso(_now(now)), self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT * FROM provider_spend_reservations WHERE reservation_id=?',
                                     (reservation_id,)).fetchone()
            if row is None:
                raise SpendReservationNotFound('Spend reservation was not found.')
            if row['status'] == 'released':
                if row['release_evidence_ref'] == evidence_ref:
                    connection.commit()
                    return False
                raise SpendReservationConflict('Reservation was released against different evidence.')
            if row['status'] != 'reserved':
                raise SpendReservationStateError('Only unresolved reservations may be released.')
            connection.execute("""UPDATE provider_spend_reservations SET status='released',
                released_at=?,release_evidence_ref=? WHERE reservation_id=? AND status='reserved'""",
                (timestamp, evidence_ref, reservation_id))
            self._event(connection, reservation_id, 'reservation_released', actor,
                        {'evidence_ref': evidence_ref}, timestamp)
            connection.commit()
            return True
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _reserve(self, provider: str, model: str, request: Any, task_id: str,
                 idempotency_key: str, *, now: datetime | None=None) -> SpendReservation:
        if not isinstance(provider, str) or not _PROVIDER.fullmatch(provider):
            raise ValueError('provider must be a lowercase provider identifier.')
        if not isinstance(model, str) or not _MODEL.fullmatch(model):
            raise ValueError('model must be an exact model identifier.')
        if not isinstance(task_id, str) or not _TASK.fullmatch(task_id):
            raise ValueError('task_id must be a safe lowercase identifier.')
        if not isinstance(idempotency_key, str) or not _KEY.fullmatch(idempotency_key):
            raise ValueError('idempotency_key must be 1-128 safe ASCII characters.')
        if not hasattr(request, 'system_prompt') or not hasattr(request, 'user_prompt'):
            raise ValueError('A valid generation request is required.')
        input_ceiling = _prompt_token_ceiling(request.system_prompt, request.user_prompt)
        output_ceiling = request.max_output_tokens
        _positive_integer(output_ceiling, 'max_output_tokens', 4096)
        instant = _now(now)
        timestamp, day, month = _iso(instant), instant.strftime('%Y-%m-%d'), instant.strftime('%Y-%m')
        reservation_id, connection = str(uuid.uuid4()), self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            existing = connection.execute('SELECT 1 FROM provider_spend_reservations WHERE idempotency_key=?',
                                           (idempotency_key,)).fetchone()
            if existing:
                raise SpendReservationConflict('Idempotency key already exists; reconcile it, never replay it.')
            cards = connection.execute("""SELECT * FROM provider_rate_cards WHERE provider=? AND model=?
                AND revoked_at IS NULL AND pricing_source_url<>'' AND pricing_review_reference<>''
                AND valid_from<=? AND expires_at>?""",
                (provider, model, timestamp, timestamp)).fetchall()
            if len(cards) != 1:
                raise RateCardUnavailable('Exactly one current, non-revoked exact-model rate card is required.')
            card = cards[0]
            reserved = _cost_micro_usd(((input_ceiling, card['input_micro_usd_per_million']),
                                         (output_ceiling, card['output_micro_usd_per_million'])))
            if reserved <= 0:
                raise ProviderBudgetExceeded('The conservative per-call reservation must be positive.')
            required = (('global','global','per_call'),('global','global','daily'),
                        ('global','global','monthly'),('provider',provider,'daily'),
                        ('provider',provider,'monthly'),('task',task_id,'per_task'))
            for scope_type, scope_key, period in required:
                limit = connection.execute("""SELECT limit_micro_usd FROM provider_spend_limits
                    WHERE scope_type=? AND scope_key=? AND period=?""",
                    (scope_type, scope_key, period)).fetchone()
                if limit is None:
                    raise SpendLimitMissing(f'Required {scope_type}:{scope_key} {period} spend limit is missing.')
                used = 0
                if period != 'per_call':
                    where, params = self._scope_where(scope_type, scope_key)
                    clause = '' if period == 'per_task' else (' AND period_day=?' if period == 'daily' else ' AND period_month=?')
                    if period == 'daily':
                        params.append(day)
                    elif period == 'monthly':
                        params.append(month)
                    used = connection.execute(f"""SELECT COALESCE(SUM(CASE
                        WHEN status='reserved' THEN reserved_cost_micro_usd
                        WHEN status IN ('committed','overage') THEN actual_cost_micro_usd
                        ELSE 0 END),0) AS total FROM provider_spend_reservations
                        WHERE status IN ('reserved','committed','overage') AND {where}{clause}""",
                        tuple(params)).fetchone()['total']
                if used + reserved > limit['limit_micro_usd']:
                    raise ProviderBudgetExceeded(f'The {scope_type}:{scope_key} {period} budget would be exceeded.')
            connection.execute("""INSERT INTO provider_spend_reservations(
                reservation_id,idempotency_key,task_id,provider,model,rate_card_id,input_token_ceiling,
                output_token_ceiling,reserved_cost_micro_usd,status,reserved_at,period_day,period_month)
                VALUES(?,?,?,?,?,?,?,?,?,'reserved',?,?,?)""",
                (reservation_id,idempotency_key,task_id,provider,model,card['rate_card_id'],
                 input_ceiling,output_ceiling,reserved,timestamp,day,month))
            self._event(connection,reservation_id,'reservation_created','provider_executor',{
                'provider':provider,'model':model,'task_id':task_id,'rate_card_id':card['rate_card_id'],
                'reserved_cost_micro_usd':reserved,'input_token_ceiling':input_ceiling,
                'output_token_ceiling':output_ceiling},timestamp)
            connection.commit()
            return SpendReservation(reservation_id,provider,model,task_id,idempotency_key,reserved)
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _settle(self, reservation: SpendReservation, usage: TokenUsage,
                *, now: datetime | None=None) -> None:
        if not isinstance(usage, TokenUsage):
            raise ValueError('usage must be a validated TokenUsage object.')
        timestamp, usage_json = _iso(_now(now)), _usage_payload(usage)
        connection, overage = self._connect(), False
        try:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute("""SELECT r.*,c.input_micro_usd_per_million,
                c.cached_input_micro_usd_per_million,c.output_micro_usd_per_million
                FROM provider_spend_reservations r JOIN provider_rate_cards c
                ON c.rate_card_id=r.rate_card_id WHERE r.reservation_id=?""",
                (reservation.reservation_id,)).fetchone()
            if row is None:
                raise SpendReservationNotFound('Spend reservation was not found.')
            if (row['provider'],row['model'],row['task_id'],row['idempotency_key'],
                row['reserved_cost_micro_usd']) != (reservation.provider,reservation.model,
                reservation.task_id,reservation.idempotency_key,reservation.max_cost_micro_usd):
                raise SpendReservationConflict('Reservation identity does not match the ledger.')
            if row['status'] in {'committed','overage'}:
                if row['usage_json'] == usage_json:
                    overage = row['status'] == 'overage'
                    connection.commit()
                    if overage:
                        raise ProviderBudgetExceeded('Reported usage exceeded its reserved maximum.')
                    return
                raise SpendReservationConflict('A settled reservation cannot be changed.')
            if row['status'] != 'reserved':
                raise SpendReservationStateError('Only a reserved request can be settled.')
            actual = _cost_micro_usd((
                (usage.input_tokens-usage.cached_input_tokens,row['input_micro_usd_per_million']),
                (usage.cached_input_tokens,row['cached_input_micro_usd_per_million']),
                (usage.output_tokens,row['output_micro_usd_per_million'])))
            overage = (usage.input_tokens > row['input_token_ceiling']
                       or usage.output_tokens > row['output_token_ceiling']
                       or actual > row['reserved_cost_micro_usd'])
            status = 'overage' if overage else 'committed'
            connection.execute("""UPDATE provider_spend_reservations SET status=?,
                actual_cost_micro_usd=?,usage_json=?,settled_at=?
                WHERE reservation_id=? AND status='reserved'""",
                (status,actual,usage_json,timestamp,reservation.reservation_id))
            self._event(connection,reservation.reservation_id,'reservation_settled','provider_executor',{
                'status':status,'actual_cost_micro_usd':actual,
                'reserved_cost_micro_usd':row['reserved_cost_micro_usd'],
                'usage':json.loads(usage_json)},timestamp)
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()
        if overage:
            raise ProviderBudgetExceeded('Reported usage exceeded its reserved maximum.')

    @staticmethod
    def _scope_where(scope_type: str, scope_key: str) -> tuple[str, list[Any]]:
        if scope_type == 'global':
            return ('1=1', [])
        if scope_type == 'provider':
            return ('provider=?', [scope_key])
        return ('task_id=?', [scope_key])

    @staticmethod
    def _event(connection: sqlite3.Connection, reservation_id: str | None,
                event_type: str, actor: str, details: dict[str, Any], timestamp: str) -> None:
        connection.execute('INSERT INTO provider_spend_events(reservation_id,event_type,actor,details_json,created_at) VALUES(?,?,?,?,?)',
                           (reservation_id,event_type,actor,json.dumps(details,sort_keys=True,separators=(',',':')),timestamp))

    @staticmethod
    def _rate_card(row: sqlite3.Row) -> RateCard:
        return RateCard(**{key:row[key] for key in RateCard.__dataclass_fields__})

    def _admin_rate_cards(self, limit: int=100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError('limit must be between 1 and 1000.')
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT * FROM provider_rate_cards ORDER BY created_at DESC, provider, model LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def _admin_get_reservation(self, reservation_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            row = connection.execute("""SELECT reservation_id,idempotency_key,task_id,provider,model,
                rate_card_id,input_token_ceiling,output_token_ceiling,reserved_cost_micro_usd,
                actual_cost_micro_usd,status,usage_json,reserved_at,period_day,period_month,
                settled_at,released_at,release_evidence_ref FROM provider_spend_reservations
                WHERE reservation_id=?""",(reservation_id,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        result['usage'] = json.loads(result.pop('usage_json')) if result['usage_json'] else None
        return result

    def _admin_unresolved(self, limit: int=100) -> list[dict[str, Any]]:
        if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=1000:
            raise ValueError('limit must be between 1 and 1000.')
        with closing(self._connect()) as connection:
            rows = connection.execute("""SELECT reservation_id,idempotency_key,task_id,provider,model,
                reserved_cost_micro_usd,reserved_at,period_day,period_month
                FROM provider_spend_reservations WHERE status='reserved'
                ORDER BY reserved_at LIMIT ?""",(limit,)).fetchall()
        return [dict(row) for row in rows]

    def _admin_usage_summary(self) -> dict[str,int]:
        with closing(self._connect()) as connection:
            row = connection.execute("""SELECT
                COALESCE(SUM(CASE WHEN status='reserved' THEN reserved_cost_micro_usd ELSE 0 END),0) AS outstanding_micro_usd,
                COALESCE(SUM(CASE WHEN status='committed' THEN actual_cost_micro_usd ELSE 0 END),0) AS committed_micro_usd,
                COALESCE(SUM(CASE WHEN status='overage' THEN actual_cost_micro_usd ELSE 0 END),0) AS overage_micro_usd,
                SUM(CASE WHEN status='reserved' THEN 1 ELSE 0 END) AS unresolved_count
                FROM provider_spend_reservations""").fetchone()
        return {key:int(row[key] or 0) for key in row.keys()}

class ProviderSpendAdmin:
    """Privileged operations. Never pass this object to a model agent or worker."""
    def __init__(self, ledger: ProviderSpendLedger) -> None:
        self._ledger = ledger
    def add_rate_card(self, **kwargs: Any) -> RateCard:
        return self._ledger._admin_add_rate_card(**kwargs)
    def set_limit(self, **kwargs: Any) -> SpendBudget:
        return self._ledger._admin_set_limit(**kwargs)
    def revoke_rate_card(self, rate_card_id: str, *, revoked_by: str) -> bool:
        return self._ledger._admin_revoke_rate_card(rate_card_id,revoked_by=revoked_by)
    def release_unresolved(self, reservation_id: str, *, released_by: str, evidence_ref: str) -> bool:
        return self._ledger._admin_release(reservation_id,released_by=released_by,evidence_ref=evidence_ref)
    def get_reservation(self, reservation_id: str) -> dict[str,Any] | None:
        return self._ledger._admin_get_reservation(reservation_id)
    def list_unresolved(self, limit: int=100) -> list[dict[str,Any]]:
        return self._ledger._admin_unresolved(limit)
    def usage_summary(self) -> dict[str,int]:
        return self._ledger._admin_usage_summary()

class ProviderSpendExecutor:
    """Narrow agent/worker capability: reserve and settle only; never administer policy."""
    def __init__(self, ledger: ProviderSpendLedger) -> None:
        self._ledger = ledger
    def reserve(self, provider: str, model: str, request: Any, task_id: str,
                idempotency_key: str, *, now: datetime | None=None) -> SpendReservation:
        return self._ledger._reserve(provider,model,request,task_id,idempotency_key,now=now)
    def settle(self, reservation: SpendReservation, usage: TokenUsage) -> None:
        self._ledger._settle(reservation,usage)
)
_MICRO_USD_PER_MILLION = 1000000
_MAX_RATE = 10 ** 15
_MAX_LIMIT = 10 ** 15
_MAX_PROMPT_BYTES = 100000
_PROMPT_OVERHEAD_TOKENS = 256
_OFFICIAL_PRICING_DOMAINS = {
    "openai": ("openai.com",),
    "anthropic": ("anthropic.com",),
    "google": ("google.com",),
    "gemini": ("google.com",),
    "google_gemini": ("google.com",),
    "deepseek": ("deepseek.com",),
    "groq": ("groq.com",),
}

class ProviderSpendError(RuntimeError):
    """Base class for fail-closed provider spend governance errors."""

class RateCardUnavailable(ProviderSpendError):
    pass

class SpendLimitMissing(ProviderSpendError):
    pass

class ProviderBudgetExceeded(ProviderSpendError):
    pass

class SpendReservationConflict(ProviderSpendError):
    pass

class SpendReservationNotFound(ProviderSpendError):
    pass

class SpendReservationStateError(ProviderSpendError):
    pass

@dataclass(frozen=True)
class RateCard:
    rate_card_id: str
    provider: str
    model: str
    version: int
    input_micro_usd_per_million: int
    cached_input_micro_usd_per_million: int
    output_micro_usd_per_million: int
    pricing_source_url: str
    pricing_review_reference: str
    pricing_reviewed_by: str
    pricing_reviewed_at: str
    valid_from: str
    expires_at: str
    created_by: str
    created_at: str
    revoked_at: str | None = None

@dataclass(frozen=True)
class SpendBudget:
    scope_type: str
    scope_key: str
    period: str
    limit_micro_usd: int
    updated_by: str
    updated_at: str

def _now(value: datetime | None=None) -> datetime:
    instant = value or datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError('Timestamps must be timezone-aware.')
    return instant.astimezone(timezone.utc)

def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec='microseconds')

def _safe_actor(actor: str) -> str:
    if not isinstance(actor, str) or not actor.strip() or len(actor) > 128 or any((ord(char) < 32 or ord(char) == 127 for char in actor)):
        raise ValueError('actor must contain 1-128 printable characters.')
    return actor.strip()

def _positive_integer(value: int, name: str, maximum: int=_MAX_LIMIT) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or (not 1 <= value <= maximum):
        raise ValueError(f'{name} must be an integer between 1 and {maximum}.')

def _cost_micro_usd(tokens_and_rates: tuple[tuple[int, int], ...]) -> int:
    numerator = sum((tokens * rate for tokens, rate in tokens_and_rates))
    if numerator < 0 or numerator > 10 ** 30:
        raise ValueError('The estimated provider cost exceeds the supported range.')
    return (numerator + _MICRO_USD_PER_MILLION - 1) // _MICRO_USD_PER_MILLION

def _prompt_token_ceiling(system_prompt: str, user_prompt: str) -> int:
    try:
        byte_count = len(system_prompt.encode('utf-8')) + len(user_prompt.encode('utf-8'))
    except UnicodeEncodeError:
        raise ValueError('Prompts must be valid UTF-8 text.') from None
    if byte_count > _MAX_PROMPT_BYTES:
        raise ValueError(f'Combined prompts cannot exceed {_MAX_PROMPT_BYTES} UTF-8 bytes.')
    return byte_count + _PROMPT_OVERHEAD_TOKENS

def _validate_pricing_source(provider: str, source_url: str) -> str:
    if not isinstance(source_url, str) or len(source_url) > 2048:
        raise ValueError('pricing_source_url must be an HTTPS URL from the provider official domain.')
    try:
        parsed = urlsplit(source_url)
        port = parsed.port
    except ValueError:
        raise ValueError('pricing_source_url is malformed.') from None
    domains = _OFFICIAL_PRICING_DOMAINS.get(provider)
    host = (parsed.hostname or '').lower().rstrip('.')
    trusted = bool(domains) and any(host == domain or host.endswith('.' + domain) for domain in domains)
    if (
        parsed.scheme != 'https'
        or not trusted
        or port not in (None, 443)
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or not parsed.path.startswith('/')
    ):
        raise ValueError('pricing_source_url must be HTTPS on the provider official domain, without credentials, query, or fragment.')
    return source_url


def _usage_payload(usage: TokenUsage) -> str:
    return json.dumps({'input_tokens': usage.input_tokens, 'output_tokens': usage.output_tokens, 'total_tokens': usage.total_tokens, 'cached_input_tokens': usage.cached_input_tokens, 'reasoning_output_tokens': usage.reasoning_output_tokens}, sort_keys=True, separators=(',', ':'))

class ProviderSpendLedger:
    """SQLite ledger for immutable provider rate cards and atomic USD reservations.

    This is not an owner-authentication system. Keep ProviderSpendAdmin inside a trusted
    owner control plane; give agents only ProviderSpendExecutor. Amounts are integer USD
    micro-units. Reservations are conservative estimates, not provider-side billing caps.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError('database_path must be a non-empty path.')
        self.database_path = str(Path(database_path).expanduser())
        Path(self.database_path).resolve().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=15.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys=ON')
        connection.execute('PRAGMA busy_timeout=15000')
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute('PRAGMA journal_mode=WAL')
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS provider_rate_cards (
                    rate_card_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    version INTEGER NOT NULL CHECK(version >= 1),
                    input_micro_usd_per_million INTEGER NOT NULL CHECK(input_micro_usd_per_million > 0),
                    cached_input_micro_usd_per_million INTEGER NOT NULL CHECK(cached_input_micro_usd_per_million >= 0),
                    output_micro_usd_per_million INTEGER NOT NULL CHECK(output_micro_usd_per_million > 0),
                    pricing_source_url TEXT NOT NULL DEFAULT '',
                    pricing_review_reference TEXT NOT NULL DEFAULT '',
                    pricing_reviewed_by TEXT NOT NULL DEFAULT '',
                    pricing_reviewed_at TEXT NOT NULL DEFAULT '',
                    currency TEXT NOT NULL CHECK(currency = 'USD'),
                    valid_from TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    revoked_at TEXT,
                    UNIQUE(provider, model, version),
                    CHECK(cached_input_micro_usd_per_million <= input_micro_usd_per_million),
                    CHECK(valid_from < expires_at)
                );
                CREATE INDEX IF NOT EXISTS provider_rate_lookup_idx
                    ON provider_rate_cards(provider, model, valid_from, expires_at, revoked_at);
                CREATE TABLE IF NOT EXISTS provider_spend_limits (
                    scope_type TEXT NOT NULL CHECK(scope_type IN ('global', 'provider', 'task')),
                    scope_key TEXT NOT NULL,
                    period TEXT NOT NULL CHECK(period IN ('per_call', 'per_task', 'daily', 'monthly')),
                    limit_micro_usd INTEGER NOT NULL CHECK(limit_micro_usd > 0),
                    updated_by TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(scope_type, scope_key, period)
                );
                CREATE TABLE IF NOT EXISTS provider_spend_reservations (
                    reservation_id TEXT PRIMARY KEY,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    task_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    rate_card_id TEXT NOT NULL REFERENCES provider_rate_cards(rate_card_id),
                    input_token_ceiling INTEGER NOT NULL CHECK(input_token_ceiling > 0),
                    output_token_ceiling INTEGER NOT NULL CHECK(output_token_ceiling > 0),
                    reserved_cost_micro_usd INTEGER NOT NULL CHECK(reserved_cost_micro_usd > 0),
                    actual_cost_micro_usd INTEGER CHECK(actual_cost_micro_usd IS NULL OR actual_cost_micro_usd >= 0),
                    status TEXT NOT NULL CHECK(status IN ('reserved', 'committed', 'overage', 'released')),
                    usage_json TEXT,
                    reserved_at TEXT NOT NULL,
                    period_day TEXT NOT NULL,
                    period_month TEXT NOT NULL,
                    settled_at TEXT,
                    released_at TEXT,
                    release_evidence_ref TEXT
                );
                CREATE INDEX IF NOT EXISTS provider_spend_usage_idx
                    ON provider_spend_reservations(status, period_day, period_month, provider, task_id);
                CREATE TABLE IF NOT EXISTS provider_spend_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    reservation_id TEXT,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
            """)
            # Additive migration for databases created by earlier development snapshots.
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(provider_rate_cards)").fetchall()
            }
            for column in (
                "pricing_source_url",
                "pricing_review_reference",
                "pricing_reviewed_by",
                "pricing_reviewed_at",
            ):
                if column not in columns:
                    connection.execute(
                        f"ALTER TABLE provider_rate_cards ADD COLUMN {column} TEXT NOT NULL DEFAULT ''"
                    )

    def _admin_add_rate_card(self, *, provider: str, model: str, version: int, input_micro_usd_per_million: int, cached_input_micro_usd_per_million: int, output_micro_usd_per_million: int, pricing_source_url: str, pricing_review_reference: str, pricing_reviewed_by: str, valid_from: datetime, expires_at: datetime, created_by: str, now: datetime | None=None) -> RateCard:
        if not isinstance(provider, str) or not _PROVIDER.fullmatch(provider):
            raise ValueError('provider must be a lowercase provider identifier.')
        if not isinstance(model, str) or not _MODEL.fullmatch(model):
            raise ValueError('model must be an exact, safe model identifier.')
        _positive_integer(version, 'version', 1000000)
        _positive_integer(input_micro_usd_per_million, 'input_micro_usd_per_million', _MAX_RATE)
        _positive_integer(output_micro_usd_per_million, 'output_micro_usd_per_million', _MAX_RATE)
        if isinstance(cached_input_micro_usd_per_million, bool) or not isinstance(cached_input_micro_usd_per_million, int) or not 0 <= cached_input_micro_usd_per_million <= input_micro_usd_per_million:
            raise ValueError('cached input rate must be between zero and the regular input rate.')
        source_url = _validate_pricing_source(provider, pricing_source_url)
        if not isinstance(pricing_review_reference, str) or not _SHA_REFERENCE.fullmatch(pricing_review_reference):
            raise ValueError('pricing_review_reference must be a durable review reference of 8-256 safe characters.')
        reviewer = _safe_actor(pricing_reviewed_by)
        start, end = _now(valid_from), _now(expires_at)
        instant = _now(now)
        if end <= start or end <= instant or end - start > timedelta(days=90):
            raise ValueError('Rate card validity must be future-valid and no longer than 90 days.')
        actor, created_at, card_id = _safe_actor(created_by), _iso(instant), str(uuid.uuid4())
        connection = self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            overlaps = connection.execute("""SELECT COUNT(*) AS n FROM provider_rate_cards
                WHERE provider=? AND model=? AND revoked_at IS NULL AND valid_from < ? AND expires_at > ?""",
                (provider, model, _iso(end), _iso(start))).fetchone()['n']
            if overlaps:
                raise ProviderSpendError('A non-revoked rate card already overlaps this validity window.')
            connection.execute("""INSERT INTO provider_rate_cards(
                rate_card_id,provider,model,version,input_micro_usd_per_million,
                cached_input_micro_usd_per_million,output_micro_usd_per_million,
                pricing_source_url,pricing_review_reference,pricing_reviewed_by,pricing_reviewed_at,
                currency,valid_from,expires_at,created_by,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,'USD',?,?,?,?)""",
                (card_id, provider, model, version, input_micro_usd_per_million,
                 cached_input_micro_usd_per_million, output_micro_usd_per_million,
                 source_url, pricing_review_reference, reviewer, created_at,
                 _iso(start), _iso(end), actor, created_at))
            self._event(connection, None, 'rate_card_created', actor, {
                'provider': provider, 'model': model, 'version': version,
                'valid_from': _iso(start), 'expires_at': _iso(end),
                'pricing_source_url': source_url,
                'pricing_review_reference': pricing_review_reference,
                'pricing_reviewed_by': reviewer}, created_at)
            row = connection.execute('SELECT * FROM provider_rate_cards WHERE rate_card_id=?',
                                     (card_id,)).fetchone()
            connection.commit()
            return self._rate_card(row)
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _admin_set_limit(self, *, scope_type: str, scope_key: str, period: str, limit_micro_usd: int, configured_by: str, now: datetime | None=None) -> SpendBudget:
        if scope_type not in {'global', 'provider', 'task'} or period not in {'per_call', 'per_task', 'daily', 'monthly'}:
            raise ValueError('Unsupported spend limit scope or period.')
        if scope_type == 'global' and scope_key != 'global':
            raise ValueError("The global scope key must be 'global'.")
        if scope_type == 'provider' and (not isinstance(scope_key, str) or not _PROVIDER.fullmatch(scope_key)):
            raise ValueError('Provider scope key must be a provider identifier.')
        if scope_type == 'task' and (not isinstance(scope_key, str) or not _TASK.fullmatch(scope_key)):
            raise ValueError('Task scope key must be a safe task identifier.')
        if (scope_type == 'global' and period == 'per_task') or (scope_type == 'task' and period != 'per_task') or (scope_type == 'provider' and period not in {'daily', 'monthly'}):
            raise ValueError('This scope cannot configure the requested budget period.')
        _positive_integer(limit_micro_usd, 'limit_micro_usd', _MAX_LIMIT)
        actor, timestamp = _safe_actor(configured_by), _iso(_now(now))
        connection = self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            connection.execute("""INSERT INTO provider_spend_limits(
                scope_type,scope_key,period,limit_micro_usd,updated_by,updated_at)
                VALUES(?,?,?,?,?,?) ON CONFLICT(scope_type,scope_key,period) DO UPDATE SET
                limit_micro_usd=excluded.limit_micro_usd,updated_by=excluded.updated_by,
                updated_at=excluded.updated_at""",
                (scope_type, scope_key, period, limit_micro_usd, actor, timestamp))
            self._event(connection, None, 'spend_limit_set', actor, {
                'scope_type': scope_type, 'scope_key': scope_key, 'period': period,
                'limit_micro_usd': limit_micro_usd}, timestamp)
            row = connection.execute("""SELECT * FROM provider_spend_limits
                WHERE scope_type=? AND scope_key=? AND period=?""",
                (scope_type, scope_key, period)).fetchone()
            connection.commit()
            return SpendBudget(**dict(row))
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _admin_revoke_rate_card(self, rate_card_id: str, *, revoked_by: str, now: datetime | None=None) -> bool:
        actor, timestamp = _safe_actor(revoked_by), _iso(_now(now))
        connection = self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT revoked_at FROM provider_rate_cards WHERE rate_card_id=?',
                                     (rate_card_id,)).fetchone()
            if row is None:
                raise SpendReservationNotFound('Rate card was not found.')
            if row['revoked_at'] is not None:
                connection.commit()
                return False
            connection.execute('UPDATE provider_rate_cards SET revoked_at=? WHERE rate_card_id=?',
                                (timestamp, rate_card_id))
            self._event(connection, None, 'rate_card_revoked', actor,
                        {'rate_card_id': rate_card_id}, timestamp)
            connection.commit()
            return True
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _admin_release(self, reservation_id: str, *, released_by: str, evidence_ref: str, now: datetime | None=None) -> bool:
        actor = _safe_actor(released_by)
        if not isinstance(evidence_ref, str) or not _SHA_REFERENCE.fullmatch(evidence_ref):
            raise ValueError('evidence_ref must be a durable reference of 8-256 safe characters.')
        timestamp, connection = _iso(_now(now)), self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT * FROM provider_spend_reservations WHERE reservation_id=?',
                                     (reservation_id,)).fetchone()
            if row is None:
                raise SpendReservationNotFound('Spend reservation was not found.')
            if row['status'] == 'released':
                if row['release_evidence_ref'] == evidence_ref:
                    connection.commit()
                    return False
                raise SpendReservationConflict('Reservation was released against different evidence.')
            if row['status'] != 'reserved':
                raise SpendReservationStateError('Only unresolved reservations may be released.')
            connection.execute("""UPDATE provider_spend_reservations SET status='released',
                released_at=?,release_evidence_ref=? WHERE reservation_id=? AND status='reserved'""",
                (timestamp, evidence_ref, reservation_id))
            self._event(connection, reservation_id, 'reservation_released', actor,
                        {'evidence_ref': evidence_ref}, timestamp)
            connection.commit()
            return True
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _reserve(self, provider: str, model: str, request: Any, task_id: str,
                 idempotency_key: str, *, now: datetime | None=None) -> SpendReservation:
        if not isinstance(provider, str) or not _PROVIDER.fullmatch(provider):
            raise ValueError('provider must be a lowercase provider identifier.')
        if not isinstance(model, str) or not _MODEL.fullmatch(model):
            raise ValueError('model must be an exact model identifier.')
        if not isinstance(task_id, str) or not _TASK.fullmatch(task_id):
            raise ValueError('task_id must be a safe lowercase identifier.')
        if not isinstance(idempotency_key, str) or not _KEY.fullmatch(idempotency_key):
            raise ValueError('idempotency_key must be 1-128 safe ASCII characters.')
        if not hasattr(request, 'system_prompt') or not hasattr(request, 'user_prompt'):
            raise ValueError('A valid generation request is required.')
        input_ceiling = _prompt_token_ceiling(request.system_prompt, request.user_prompt)
        output_ceiling = request.max_output_tokens
        _positive_integer(output_ceiling, 'max_output_tokens', 4096)
        instant = _now(now)
        timestamp, day, month = _iso(instant), instant.strftime('%Y-%m-%d'), instant.strftime('%Y-%m')
        reservation_id, connection = str(uuid.uuid4()), self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            existing = connection.execute('SELECT 1 FROM provider_spend_reservations WHERE idempotency_key=?',
                                           (idempotency_key,)).fetchone()
            if existing:
                raise SpendReservationConflict('Idempotency key already exists; reconcile it, never replay it.')
            cards = connection.execute("""SELECT * FROM provider_rate_cards WHERE provider=? AND model=?
                AND revoked_at IS NULL AND pricing_source_url<>'' AND pricing_review_reference<>''
                AND valid_from<=? AND expires_at>?""",
                (provider, model, timestamp, timestamp)).fetchall()
            if len(cards) != 1:
                raise RateCardUnavailable('Exactly one current, non-revoked exact-model rate card is required.')
            card = cards[0]
            reserved = _cost_micro_usd(((input_ceiling, card['input_micro_usd_per_million']),
                                         (output_ceiling, card['output_micro_usd_per_million'])))
            if reserved <= 0:
                raise ProviderBudgetExceeded('The conservative per-call reservation must be positive.')
            required = (('global','global','per_call'),('global','global','daily'),
                        ('global','global','monthly'),('provider',provider,'daily'),
                        ('provider',provider,'monthly'),('task',task_id,'per_task'))
            for scope_type, scope_key, period in required:
                limit = connection.execute("""SELECT limit_micro_usd FROM provider_spend_limits
                    WHERE scope_type=? AND scope_key=? AND period=?""",
                    (scope_type, scope_key, period)).fetchone()
                if limit is None:
                    raise SpendLimitMissing(f'Required {scope_type}:{scope_key} {period} spend limit is missing.')
                used = 0
                if period != 'per_call':
                    where, params = self._scope_where(scope_type, scope_key)
                    clause = '' if period == 'per_task' else (' AND period_day=?' if period == 'daily' else ' AND period_month=?')
                    if period == 'daily':
                        params.append(day)
                    elif period == 'monthly':
                        params.append(month)
                    used = connection.execute(f"""SELECT COALESCE(SUM(CASE
                        WHEN status='reserved' THEN reserved_cost_micro_usd
                        WHEN status IN ('committed','overage') THEN actual_cost_micro_usd
                        ELSE 0 END),0) AS total FROM provider_spend_reservations
                        WHERE status IN ('reserved','committed','overage') AND {where}{clause}""",
                        tuple(params)).fetchone()['total']
                if used + reserved > limit['limit_micro_usd']:
                    raise ProviderBudgetExceeded(f'The {scope_type}:{scope_key} {period} budget would be exceeded.')
            connection.execute("""INSERT INTO provider_spend_reservations(
                reservation_id,idempotency_key,task_id,provider,model,rate_card_id,input_token_ceiling,
                output_token_ceiling,reserved_cost_micro_usd,status,reserved_at,period_day,period_month)
                VALUES(?,?,?,?,?,?,?,?,?,'reserved',?,?,?)""",
                (reservation_id,idempotency_key,task_id,provider,model,card['rate_card_id'],
                 input_ceiling,output_ceiling,reserved,timestamp,day,month))
            self._event(connection,reservation_id,'reservation_created','provider_executor',{
                'provider':provider,'model':model,'task_id':task_id,'rate_card_id':card['rate_card_id'],
                'reserved_cost_micro_usd':reserved,'input_token_ceiling':input_ceiling,
                'output_token_ceiling':output_ceiling},timestamp)
            connection.commit()
            return SpendReservation(reservation_id,provider,model,task_id,idempotency_key,reserved)
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _settle(self, reservation: SpendReservation, usage: TokenUsage,
                *, now: datetime | None=None) -> None:
        if not isinstance(usage, TokenUsage):
            raise ValueError('usage must be a validated TokenUsage object.')
        timestamp, usage_json = _iso(_now(now)), _usage_payload(usage)
        connection, overage = self._connect(), False
        try:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute("""SELECT r.*,c.input_micro_usd_per_million,
                c.cached_input_micro_usd_per_million,c.output_micro_usd_per_million
                FROM provider_spend_reservations r JOIN provider_rate_cards c
                ON c.rate_card_id=r.rate_card_id WHERE r.reservation_id=?""",
                (reservation.reservation_id,)).fetchone()
            if row is None:
                raise SpendReservationNotFound('Spend reservation was not found.')
            if (row['provider'],row['model'],row['task_id'],row['idempotency_key'],
                row['reserved_cost_micro_usd']) != (reservation.provider,reservation.model,
                reservation.task_id,reservation.idempotency_key,reservation.max_cost_micro_usd):
                raise SpendReservationConflict('Reservation identity does not match the ledger.')
            if row['status'] in {'committed','overage'}:
                if row['usage_json'] == usage_json:
                    overage = row['status'] == 'overage'
                    connection.commit()
                    if overage:
                        raise ProviderBudgetExceeded('Reported usage exceeded its reserved maximum.')
                    return
                raise SpendReservationConflict('A settled reservation cannot be changed.')
            if row['status'] != 'reserved':
                raise SpendReservationStateError('Only a reserved request can be settled.')
            actual = _cost_micro_usd((
                (usage.input_tokens-usage.cached_input_tokens,row['input_micro_usd_per_million']),
                (usage.cached_input_tokens,row['cached_input_micro_usd_per_million']),
                (usage.output_tokens,row['output_micro_usd_per_million'])))
            overage = (usage.input_tokens > row['input_token_ceiling']
                       or usage.output_tokens > row['output_token_ceiling']
                       or actual > row['reserved_cost_micro_usd'])
            status = 'overage' if overage else 'committed'
            connection.execute("""UPDATE provider_spend_reservations SET status=?,
                actual_cost_micro_usd=?,usage_json=?,settled_at=?
                WHERE reservation_id=? AND status='reserved'""",
                (status,actual,usage_json,timestamp,reservation.reservation_id))
            self._event(connection,reservation.reservation_id,'reservation_settled','provider_executor',{
                'status':status,'actual_cost_micro_usd':actual,
                'reserved_cost_micro_usd':row['reserved_cost_micro_usd'],
                'usage':json.loads(usage_json)},timestamp)
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()
        if overage:
            raise ProviderBudgetExceeded('Reported usage exceeded its reserved maximum.')

    @staticmethod
    def _scope_where(scope_type: str, scope_key: str) -> tuple[str, list[Any]]:
        if scope_type == 'global':
            return ('1=1', [])
        if scope_type == 'provider':
            return ('provider=?', [scope_key])
        return ('task_id=?', [scope_key])

    @staticmethod
    def _event(connection: sqlite3.Connection, reservation_id: str | None,
                event_type: str, actor: str, details: dict[str, Any], timestamp: str) -> None:
        connection.execute('INSERT INTO provider_spend_events(reservation_id,event_type,actor,details_json,created_at) VALUES(?,?,?,?,?)',
                           (reservation_id,event_type,actor,json.dumps(details,sort_keys=True,separators=(',',':')),timestamp))

    @staticmethod
    def _rate_card(row: sqlite3.Row) -> RateCard:
        return RateCard(**{key:row[key] for key in RateCard.__dataclass_fields__})

    def _admin_rate_cards(self, limit: int=100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError('limit must be between 1 and 1000.')
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT * FROM provider_rate_cards ORDER BY created_at DESC, provider, model LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def _admin_get_reservation(self, reservation_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            row = connection.execute("""SELECT reservation_id,idempotency_key,task_id,provider,model,
                rate_card_id,input_token_ceiling,output_token_ceiling,reserved_cost_micro_usd,
                actual_cost_micro_usd,status,usage_json,reserved_at,period_day,period_month,
                settled_at,released_at,release_evidence_ref FROM provider_spend_reservations
                WHERE reservation_id=?""",(reservation_id,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        result['usage'] = json.loads(result.pop('usage_json')) if result['usage_json'] else None
        return result

    def _admin_unresolved(self, limit: int=100) -> list[dict[str, Any]]:
        if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=1000:
            raise ValueError('limit must be between 1 and 1000.')
        with closing(self._connect()) as connection:
            rows = connection.execute("""SELECT reservation_id,idempotency_key,task_id,provider,model,
                reserved_cost_micro_usd,reserved_at,period_day,period_month
                FROM provider_spend_reservations WHERE status='reserved'
                ORDER BY reserved_at LIMIT ?""",(limit,)).fetchall()
        return [dict(row) for row in rows]

    def _admin_usage_summary(self) -> dict[str,int]:
        with closing(self._connect()) as connection:
            row = connection.execute("""SELECT
                COALESCE(SUM(CASE WHEN status='reserved' THEN reserved_cost_micro_usd ELSE 0 END),0) AS outstanding_micro_usd,
                COALESCE(SUM(CASE WHEN status='committed' THEN actual_cost_micro_usd ELSE 0 END),0) AS committed_micro_usd,
                COALESCE(SUM(CASE WHEN status='overage' THEN actual_cost_micro_usd ELSE 0 END),0) AS overage_micro_usd,
                SUM(CASE WHEN status='reserved' THEN 1 ELSE 0 END) AS unresolved_count
                FROM provider_spend_reservations""").fetchone()
        return {key:int(row[key] or 0) for key in row.keys()}

class ProviderSpendAdmin:
    """Privileged operations. Never pass this object to a model agent or worker."""
    def __init__(self, ledger: ProviderSpendLedger) -> None:
        self._ledger = ledger
    def add_rate_card(self, **kwargs: Any) -> RateCard:
        return self._ledger._admin_add_rate_card(**kwargs)
    def set_limit(self, **kwargs: Any) -> SpendBudget:
        return self._ledger._admin_set_limit(**kwargs)
    def revoke_rate_card(self, rate_card_id: str, *, revoked_by: str) -> bool:
        return self._ledger._admin_revoke_rate_card(rate_card_id,revoked_by=revoked_by)
    def release_unresolved(self, reservation_id: str, *, released_by: str, evidence_ref: str) -> bool:
        return self._ledger._admin_release(reservation_id,released_by=released_by,evidence_ref=evidence_ref)
    def get_reservation(self, reservation_id: str) -> dict[str,Any] | None:
        return self._ledger._admin_get_reservation(reservation_id)
    def list_unresolved(self, limit: int=100) -> list[dict[str,Any]]:
        return self._ledger._admin_unresolved(limit)
    def usage_summary(self) -> dict[str,int]:
        return self._ledger._admin_usage_summary()

class ProviderSpendExecutor:
    """Narrow agent/worker capability: reserve and settle only; never administer policy."""
    def __init__(self, ledger: ProviderSpendLedger) -> None:
        self._ledger = ledger
    def reserve(self, provider: str, model: str, request: Any, task_id: str,
                idempotency_key: str, *, now: datetime | None=None) -> SpendReservation:
        return self._ledger._reserve(provider,model,request,task_id,idempotency_key,now=now)
    def settle(self, reservation: SpendReservation, usage: TokenUsage) -> None:
        self._ledger._settle(reservation,usage)
