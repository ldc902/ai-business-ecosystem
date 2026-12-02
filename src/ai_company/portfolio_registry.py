from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from urllib.parse import urlsplit
from typing import Any, Iterable


_PRODUCT_ID = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
_BRANCH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")
_SHA = re.compile(r"^[0-9a-f]{7,64}$")
_IDEMPOTENCY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_WORK_ITEM_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
_ADJUDICATION_TRANSITION_TARGETS = frozenset({"accepted", "rejected", "blocked"})
_ADJUDICATION_STATUS_BY_VERDICT = {
    "supports_all_criteria": "accepted",
    "changes_requested": "rejected",
    "rejected": "rejected",
    "insufficient_evidence": "blocked",
    "requires_domain_expert": "blocked",
}

_PRODUCT_STATES = frozenset({
    "discovery", "development", "validation", "pilot_ready", "live", "paused", "retired"
})
_WORK_STATES = frozenset({
    "backlog", "queued", "planning", "proposal_ready", "validation_running",
    "validation_passed", "validation_failed", "owner_review", "accepted",
    "rejected", "blocked", "done", "cancelled"
})
_PRODUCT_TRANSITIONS = {
    "discovery": frozenset({"development", "paused", "retired"}),
    "development": frozenset({"validation", "paused", "retired"}),
    "validation": frozenset({"development", "pilot_ready", "paused"}),
    "pilot_ready": frozenset({"validation", "live", "paused"}),
    "live": frozenset({"paused", "retired"}),
    "paused": frozenset({"development", "validation", "pilot_ready", "retired"}),
    "retired": frozenset(),
}
_TRANSITIONS = {
    "backlog": frozenset({"queued", "blocked", "cancelled"}),
    "queued": frozenset({"planning", "blocked", "cancelled"}),
    "planning": frozenset({"proposal_ready", "blocked", "cancelled"}),
    "proposal_ready": frozenset({"validation_running", "owner_review", "blocked", "rejected"}),
    "validation_running": frozenset({"validation_passed", "validation_failed", "blocked"}),
    "validation_passed": frozenset({"owner_review", "blocked"}),
    "validation_failed": frozenset({"planning", "blocked", "cancelled"}),
    "owner_review": frozenset({"accepted", "rejected", "blocked"}),
    "accepted": frozenset({"done"}),
    "rejected": frozenset({"backlog", "cancelled"}),
    "blocked": frozenset({"backlog", "queued", "cancelled"}),
    "done": frozenset(),
    "cancelled": frozenset(),
}
_MAX_JSON_BYTES = 24_000


class PortfolioError(ValueError):
    """A portfolio record or transition failed validation."""


class PortfolioConflict(PortfolioError):
    """An idempotency key or record identity conflicts with existing data."""


class PortfolioNotFound(PortfolioError):
    """The referenced product or work item does not exist."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _text(value: Any, field: str, maximum: int, minimum: int = 1) -> str:
    if not isinstance(value, str):
        raise PortfolioError(f"{field} must be text.")
    normalized = value.strip()
    if not minimum <= len(normalized) <= maximum:
        raise PortfolioError(f"{field} must contain {minimum}-{maximum} characters.")
    if any(ord(char) < 32 or ord(char) == 127 for char in normalized):
        raise PortfolioError(f"{field} cannot contain control characters.")
    return normalized


def _strings(values: Iterable[str], field: str, *, max_items: int, max_length: int) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)) or not isinstance(values, (list, tuple)):
        raise PortfolioError(f"{field} must be a list of strings.")
    if len(values) > max_items:
        raise PortfolioError(f"{field} cannot contain more than {max_items} entries.")
    result = tuple(_text(item, field, max_length) for item in values)
    if len(set(result)) != len(result):
        raise PortfolioError(f"{field} cannot contain duplicates.")
    return result


def _json_list(values: tuple[str, ...]) -> str:
    encoded = json.dumps(values, ensure_ascii=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > _MAX_JSON_BYTES:
        raise PortfolioError("Portfolio list data exceeds the storage limit.")
    return encoded


def _actor(value: str) -> str:
    if not isinstance(value, str) or not _ACTOR.fullmatch(value):
        raise PortfolioError("actor must be a validated audit identifier.")
    return value


def _safe_repository_url(value: str) -> str:
    url = _text(value, "repository_url", 500)
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise PortfolioError(
            "repository_url must be a public HTTPS URL without credentials, query, or fragment."
        )
    return url


def _safe_branch(value: str) -> str:
    branch = _text(value, "branch", 128)
    if (
        not _BRANCH.fullmatch(branch)
        or ".." in branch
        or "//" in branch
        or branch.endswith(("/", "."))
        or branch.endswith(".lock")
    ):
        raise PortfolioError("branch is not a valid safe branch reference.")
    return branch


def _optional_sha(value: str | None, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not _SHA.fullmatch(value):
        raise PortfolioError(f"{field} must be a 7-64 character lowercase hexadecimal commit SHA.")
    return value


def _product_from_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "product_id": row["product_id"],
        "name": row["name"],
        "description": row["description"],
        "repository_url": row["repository_url"],
        "branch": row["branch"],
        "pull_request_number": row["pull_request_number"],
        "base_sha": row["base_sha"],
        "head_sha": row["head_sha"],
        "lifecycle_status": row["lifecycle_status"],
        "platforms": json.loads(row["platforms_json"]),
        "release_blockers": json.loads(row["release_blockers_json"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _work_item_from_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "work_item_id": row["work_item_id"],
        "product_id": row["product_id"],
        "objective": row["objective"],
        "acceptance_criteria": json.loads(row["acceptance_criteria_json"]),
        "path_allowlist": json.loads(row["path_allowlist_json"]),
        "dependencies": json.loads(row["dependencies_json"]),
        "priority": row["priority"],
        "idempotency_key": row["idempotency_key"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


class PortfolioRegistry:
    """Durable, append-audited product and work-item registry.

    This registry stores plans and state only. It does not execute code, call model
    providers, write to GitHub, publish listings, contact customers, or spend funds.
    SQLite deployment is single-instance only, matching the current application topology.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        from .config import ensure_database_directory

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
                CREATE TABLE IF NOT EXISTS portfolio_products (
                    product_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    repository_url TEXT NOT NULL,
                    branch TEXT NOT NULL,
                    pull_request_number INTEGER,
                    base_sha TEXT,
                    head_sha TEXT,
                    lifecycle_status TEXT NOT NULL CHECK (
                        lifecycle_status IN (
                            'discovery', 'development', 'validation',
                            'pilot_ready', 'live', 'paused', 'retired'
                        )
                    ),
                    platforms_json TEXT NOT NULL,
                    release_blockers_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS portfolio_products_status_idx
                    ON portfolio_products(lifecycle_status, updated_at DESC);

                CREATE TABLE IF NOT EXISTS portfolio_work_items (
                    work_item_id TEXT PRIMARY KEY,
                    product_id TEXT NOT NULL REFERENCES portfolio_products(product_id),
                    objective TEXT NOT NULL,
                    acceptance_criteria_json TEXT NOT NULL,
                    path_allowlist_json TEXT NOT NULL,
                    dependencies_json TEXT NOT NULL,
                    priority INTEGER NOT NULL CHECK (priority BETWEEN 1 AND 100),
                    idempotency_key TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL CHECK (
                        status IN (
                            'backlog', 'queued', 'planning', 'proposal_ready',
                            'validation_running', 'validation_passed', 'validation_failed',
                            'owner_review', 'accepted', 'rejected', 'blocked', 'done', 'cancelled'
                        )
                    ),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS portfolio_work_items_status_idx
                    ON portfolio_work_items(status, priority DESC, created_at);

                CREATE INDEX IF NOT EXISTS portfolio_work_items_product_idx
                    ON portfolio_work_items(product_id, status, priority DESC);

                CREATE TABLE IF NOT EXISTS portfolio_events (
                    event_id TEXT PRIMARY KEY,
                    entity_type TEXT NOT NULL CHECK (entity_type IN ('product', 'work_item')),
                    entity_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS portfolio_events_entity_idx
                    ON portfolio_events(entity_type, entity_id, created_at DESC);

                CREATE TRIGGER IF NOT EXISTS portfolio_events_no_update
                BEFORE UPDATE ON portfolio_events
                BEGIN
                    SELECT RAISE(ABORT, 'portfolio events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS portfolio_events_no_delete
                BEFORE DELETE ON portfolio_events
                BEGIN
                    SELECT RAISE(ABORT, 'portfolio events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS portfolio_product_identity_immutable
                BEFORE UPDATE OF product_id, created_at ON portfolio_products
                BEGIN
                    SELECT RAISE(ABORT, 'portfolio product identity is immutable');
                END;

                CREATE TRIGGER IF NOT EXISTS portfolio_work_item_identity_immutable
                BEFORE UPDATE OF work_item_id, product_id, idempotency_key, created_at
                ON portfolio_work_items
                BEGIN
                    SELECT RAISE(ABORT, 'portfolio work-item identity is immutable');
                END;

                CREATE TABLE IF NOT EXISTS portfolio_owner_adjudication_transitions (
                    transition_id TEXT PRIMARY KEY,
                    work_item_id TEXT NOT NULL REFERENCES portfolio_work_items(work_item_id)
                        ON DELETE RESTRICT,
                    adjudication_id TEXT NOT NULL UNIQUE REFERENCES owner_run_adjudications(adjudication_id)
                        ON DELETE RESTRICT,
                    owner_id TEXT NOT NULL,
                    new_status TEXT NOT NULL CHECK (new_status IN ('accepted', 'rejected', 'blocked')),
                    reason TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    request_hash TEXT NOT NULL CHECK (length(request_hash)=64),
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS portfolio_adjudication_transitions_work_item_idx
                    ON portfolio_owner_adjudication_transitions(work_item_id, created_at DESC);

                CREATE TRIGGER IF NOT EXISTS portfolio_owner_adjudication_transitions_no_update
                BEFORE UPDATE ON portfolio_owner_adjudication_transitions
                BEGIN
                    SELECT RAISE(ABORT, 'owner adjudication transitions are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS portfolio_owner_adjudication_transitions_no_delete
                BEFORE DELETE ON portfolio_owner_adjudication_transitions
                BEGIN
                    SELECT RAISE(ABORT, 'owner adjudication transitions are append-only');
                END;
                """
            )

    @staticmethod
    def _record_event(
        conn: sqlite3.Connection,
        *,
        entity_type: str,
        entity_id: str,
        event_type: str,
        actor: str,
        details: dict[str, Any],
    ) -> None:
        encoded = json.dumps(
            details, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        if len(encoded.encode("utf-8")) > _MAX_JSON_BYTES:
            raise PortfolioError("Portfolio event details exceed the storage limit.")
        conn.execute(
            """
            INSERT INTO portfolio_events(
                event_id, entity_type, entity_id, event_type, actor, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (str(uuid.uuid4()), entity_type, entity_id, event_type, actor, encoded, _now()),
        )

    def register_product(
        self,
        *,
        product_id: str,
        name: str,
        description: str,
        repository_url: str,
        branch: str,
        lifecycle_status: str,
        platforms: list[str] | tuple[str, ...] = (),
        release_blockers: list[str] | tuple[str, ...] = (),
        pull_request_number: int | None = None,
        base_sha: str | None = None,
        head_sha: str | None = None,
        actor: str = "bootstrap",
    ) -> dict[str, Any]:
        if not isinstance(product_id, str) or not _PRODUCT_ID.fullmatch(product_id):
            raise PortfolioError("product_id must be a lowercase identifier.")
        clean_name = _text(name, "name", 160)
        clean_description = _text(description, "description", 2000)
        clean_url = _safe_repository_url(repository_url)
        clean_branch = _safe_branch(branch)
        if lifecycle_status not in {"discovery", "development"}:
            raise PortfolioError(
                "New products must begin in discovery or development and advance through audited transitions."
            )
        clean_platforms = _strings(platforms, "platforms", max_items=12, max_length=40)
        clean_blockers = _strings(release_blockers, "release_blockers", max_items=30, max_length=300)
        if pull_request_number is not None and (
            isinstance(pull_request_number, bool)
            or not isinstance(pull_request_number, int)
            or pull_request_number < 1
        ):
            raise PortfolioError("pull_request_number must be a positive integer or null.")
        clean_base_sha = _optional_sha(base_sha, "base_sha")
        clean_head_sha = _optional_sha(head_sha, "head_sha")
        clean_actor = _actor(actor)
        created = _now()
        platforms_json = _json_list(clean_platforms)
        blockers_json = _json_list(clean_blockers)

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM portfolio_products WHERE product_id=?", (product_id,)
            ).fetchone()
            if row is not None:
                existing = _product_from_row(row)
                requested = {
                    "product_id": product_id,
                    "name": clean_name,
                    "description": clean_description,
                    "repository_url": clean_url,
                    "branch": clean_branch,
                    "pull_request_number": pull_request_number,
                    "base_sha": clean_base_sha,
                    "head_sha": clean_head_sha,
                    "lifecycle_status": lifecycle_status,
                    "platforms": list(clean_platforms),
                    "release_blockers": list(clean_blockers),
                }
                comparable = {key: existing[key] for key in requested}
                if comparable != requested:
                    raise PortfolioConflict("product_id already exists with different data.")
                conn.commit()
                return existing
            conn.execute(
                """
                INSERT INTO portfolio_products(
                    product_id, name, description, repository_url, branch,
                    pull_request_number, base_sha, head_sha, lifecycle_status,
                    platforms_json, release_blockers_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    product_id, clean_name, clean_description, clean_url, clean_branch,
                    pull_request_number, clean_base_sha, clean_head_sha, lifecycle_status,
                    platforms_json, blockers_json, created, created,
                ),
            )
            self._record_event(
                conn, entity_type="product", entity_id=product_id, event_type="created",
                actor=clean_actor, details={"lifecycle_status": lifecycle_status, "branch": clean_branch},
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.get_product(product_id)  # type: ignore[return-value]

    def get_product(self, product_id: str) -> dict[str, Any] | None:
        if not isinstance(product_id, str) or not _PRODUCT_ID.fullmatch(product_id):
            raise PortfolioError("product_id is invalid.")
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM portfolio_products WHERE product_id=?", (product_id,)
            ).fetchone()
        return _product_from_row(row) if row is not None else None

    def transition_product(
        self,
        product_id: str,
        *,
        new_status: str,
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        if not isinstance(product_id, str) or not _PRODUCT_ID.fullmatch(product_id):
            raise PortfolioError("product_id is invalid.")
        if new_status not in _PRODUCT_STATES:
            raise PortfolioError("new_status is not recognized.")
        clean_actor = _actor(actor)
        clean_reason = _text(reason, "reason", 500, minimum=5)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM portfolio_products WHERE product_id=?", (product_id,)
            ).fetchone()
            if row is None:
                raise PortfolioNotFound("product_id was not found.")
            current = row["lifecycle_status"]
            if current == new_status:
                conn.commit()
                return _product_from_row(row)
            if new_status not in _PRODUCT_TRANSITIONS[current]:
                raise PortfolioError(f"product transition {current} -> {new_status} is not allowed.")
            release_blockers = json.loads(row["release_blockers_json"])
            if new_status in {"pilot_ready", "live"} and release_blockers:
                raise PortfolioError(
                    "Products with unresolved release blockers cannot be pilot_ready or live."
                )
            updated = _now()
            conn.execute(
                "UPDATE portfolio_products SET lifecycle_status=?, updated_at=? WHERE product_id=?",
                (new_status, updated, product_id),
            )
            self._record_event(
                conn, entity_type="product", entity_id=product_id, event_type="lifecycle_changed",
                actor=clean_actor,
                details={"from": current, "to": new_status, "reason": clean_reason},
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.get_product(product_id)  # type: ignore[return-value]


    def update_release_blockers(
        self,
        product_id: str,
        *,
        release_blockers: list[str] | tuple[str, ...],
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        """Replace release-blocker declarations with an owner-attributed audit event.

        Clearing a blocker is an owner assertion, not independently verified evidence.
        Promotion to pilot_ready/live remains blocked while any blocker is present.
        """
        if not isinstance(product_id, str) or not _PRODUCT_ID.fullmatch(product_id):
            raise PortfolioError("product_id is invalid.")
        clean_blockers = _strings(
            release_blockers, "release_blockers", max_items=30, max_length=300
        )
        clean_actor = _actor(actor)
        clean_reason = _text(reason, "reason", 500, minimum=5)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM portfolio_products WHERE product_id=?", (product_id,)
            ).fetchone()
            if row is None:
                raise PortfolioNotFound("product_id was not found.")
            previous = json.loads(row["release_blockers_json"])
            requested = list(clean_blockers)
            if previous == requested:
                conn.commit()
                return _product_from_row(row)
            if requested and row["lifecycle_status"] in {"pilot_ready", "live"}:
                raise PortfolioError(
                    "Pilot-ready or live products cannot be assigned unresolved release blockers."
                )
            updated = _now()
            conn.execute(
                """
                UPDATE portfolio_products
                SET release_blockers_json=?, updated_at=?
                WHERE product_id=?
                """,
                (_json_list(clean_blockers), updated, product_id),
            )
            self._record_event(
                conn,
                entity_type="product",
                entity_id=product_id,
                event_type="release_blockers_changed",
                actor=clean_actor,
                details={
                    "from": previous,
                    "to": requested,
                    "reason": clean_reason,
                    "owner_asserted_resolution": len(requested) < len(previous),
                },
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.get_product(product_id)  # type: ignore[return-value]

    def list_products(self, *, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise PortfolioError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM portfolio_products ORDER BY updated_at DESC, product_id LIMIT ?",
                (limit,),
            ).fetchall()
        return [_product_from_row(row) for row in rows]

    def create_work_item(
        self,
        *,
        product_id: str,
        objective: str,
        acceptance_criteria: list[str] | tuple[str, ...],
        path_allowlist: list[str] | tuple[str, ...],
        dependencies: list[str] | tuple[str, ...] = (),
        priority: int = 50,
        idempotency_key: str,
        actor: str = "bootstrap",
    ) -> dict[str, Any]:
        if not isinstance(product_id, str) or not _PRODUCT_ID.fullmatch(product_id):
            raise PortfolioError("product_id is invalid.")
        clean_objective = _text(objective, "objective", 2000, minimum=10)
        clean_criteria = _strings(acceptance_criteria, "acceptance_criteria", max_items=20, max_length=500)
        if not clean_criteria:
            raise PortfolioError("acceptance_criteria must contain at least one criterion.")
        clean_paths = _strings(path_allowlist, "path_allowlist", max_items=100, max_length=240)
        if not clean_paths:
            raise PortfolioError("path_allowlist must contain at least one explicit repository path.")
        for path in clean_paths:
            if (
                path.startswith(("/", "\\"))
                or "\\" in path
                or any(part in {"", ".", ".."} for part in path.split("/"))
            ):
                raise PortfolioError("path_allowlist entries must be safe relative repository paths.")
        clean_dependencies = _strings(dependencies, "dependencies", max_items=30, max_length=64)
        if isinstance(priority, bool) or not isinstance(priority, int) or not 1 <= priority <= 100:
            raise PortfolioError("priority must be an integer from 1 to 100.")
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY.fullmatch(idempotency_key):
            raise PortfolioError("idempotency_key must be 1-128 safe ASCII characters.")
        clean_actor = _actor(actor)
        criteria_json = _json_list(clean_criteria)
        paths_json = _json_list(clean_paths)
        dependencies_json = _json_list(clean_dependencies)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute(
                "SELECT 1 FROM portfolio_products WHERE product_id=?", (product_id,)
            ).fetchone() is None:
                raise PortfolioNotFound("product_id was not found.")
            row = conn.execute(
                "SELECT * FROM portfolio_work_items WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if row is not None:
                existing = _work_item_from_row(row)
                requested = {
                    "product_id": product_id,
                    "objective": clean_objective,
                    "acceptance_criteria": list(clean_criteria),
                    "path_allowlist": list(clean_paths),
                    "dependencies": list(clean_dependencies),
                    "priority": priority,
                }
                comparable = {key: existing[key] for key in requested}
                if comparable != requested:
                    raise PortfolioConflict("idempotency_key was reused for different work.")
                conn.commit()
                return existing
            work_item_id = str(uuid.uuid4())
            created = _now()
            conn.execute(
                """
                INSERT INTO portfolio_work_items(
                    work_item_id, product_id, objective, acceptance_criteria_json,
                    path_allowlist_json, dependencies_json, priority, idempotency_key,
                    status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'backlog', ?, ?)
                """,
                (
                    work_item_id, product_id, clean_objective, criteria_json,
                    paths_json, dependencies_json, priority, idempotency_key, created, created,
                ),
            )
            self._record_event(
                conn, entity_type="work_item", entity_id=work_item_id, event_type="created",
                actor=clean_actor, details={"product_id": product_id, "status": "backlog"},
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.get_work_item(work_item_id)  # type: ignore[return-value]

    def get_work_item(self, work_item_id: str) -> dict[str, Any] | None:
        if not isinstance(work_item_id, str) or not _WORK_ITEM_ID.fullmatch(work_item_id):
            raise PortfolioError("work_item_id must be a canonical UUID.")
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM portfolio_work_items WHERE work_item_id=?", (work_item_id,)
            ).fetchone()
        return _work_item_from_row(row) if row is not None else None

    def list_work_items(
        self,
        *,
        product_id: str | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise PortfolioError("limit must be between 1 and 500.")
        if product_id is not None and (
            not isinstance(product_id, str) or not _PRODUCT_ID.fullmatch(product_id)
        ):
            raise PortfolioError("product_id is invalid.")
        if status is not None and status not in _WORK_STATES:
            raise PortfolioError("status is not recognized.")
        clauses: list[str] = []
        params: list[Any] = []
        if product_id is not None:
            clauses.append("product_id=?")
            params.append(product_id)
        if status is not None:
            clauses.append("status=?")
            params.append(status)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        params.append(limit)
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM portfolio_work_items" + where
                + " ORDER BY priority DESC, created_at, work_item_id LIMIT ?",
                tuple(params),
            ).fetchall()
        return [_work_item_from_row(row) for row in rows]

    def transition_work_item(
        self,
        work_item_id: str,
        *,
        new_status: str,
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        if not isinstance(work_item_id, str) or not _WORK_ITEM_ID.fullmatch(work_item_id):
            raise PortfolioError("work_item_id must be a canonical UUID.")
        if new_status not in _WORK_STATES:
            raise PortfolioError("new_status is not recognized.")
        clean_actor = _actor(actor)
        clean_reason = _text(reason, "reason", 500, minimum=5)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM portfolio_work_items WHERE work_item_id=?", (work_item_id,)
            ).fetchone()
            if row is None:
                raise PortfolioNotFound("work_item_id was not found.")
            current = row["status"]
            if current == new_status:
                conn.commit()
                return _work_item_from_row(row)
            if current == "owner_review" and new_status in _ADJUDICATION_TRANSITION_TARGETS:
                raise PortfolioError(
                    "owner_review transitions require a matching source-bound owner adjudication."
                )
            if current == "accepted" and new_status == "done":
                raise PortfolioError(
                    "accepted work items require a separate completion-evidence gate before done."
                )
            if new_status not in _TRANSITIONS[current]:
                raise PortfolioError(f"transition {current} -> {new_status} is not allowed.")
            updated = _now()
            conn.execute(
                "UPDATE portfolio_work_items SET status=?, updated_at=? WHERE work_item_id=?",
                (new_status, updated, work_item_id),
            )
            self._record_event(
                conn, entity_type="work_item", entity_id=work_item_id, event_type="status_changed",
                actor=clean_actor,
                details={"from": current, "to": new_status, "reason": clean_reason},
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.get_work_item(work_item_id)  # type: ignore[return-value]


    def transition_work_item_from_adjudication(
        self,
        work_item_id: str,
        *,
        adjudication_id: str,
        new_status: str,
        owner_id: str,
        reason: str,
        idempotency_key: str,
    ) -> tuple[dict[str, Any], bool, str]:
        """Atomically apply one owner adjudication to an owner_review work item.

        Only the owner verdict mapped to the requested portfolio state is accepted.
        This transition does not change the agent run, publish code, or mark work done.
        """
        if not isinstance(work_item_id, str) or not _WORK_ITEM_ID.fullmatch(work_item_id):
            raise PortfolioError("work_item_id must be a canonical UUID.")
        if not isinstance(adjudication_id, str) or not _WORK_ITEM_ID.fullmatch(adjudication_id):
            raise PortfolioError("adjudication_id must be a canonical UUID.")
        if not isinstance(new_status, str) or new_status not in _ADJUDICATION_TRANSITION_TARGETS:
            raise PortfolioError("new_status must be accepted, rejected, or blocked.")
        clean_owner = _actor(owner_id)
        clean_reason = _text(reason, "reason", 500, minimum=5)
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY.fullmatch(idempotency_key):
            raise PortfolioError("idempotency_key is invalid.")
        request_data = {
            "work_item_id": work_item_id,
            "adjudication_id": adjudication_id,
            "owner_id": clean_owner,
            "new_status": new_status,
            "reason": clean_reason,
        }
        request_json = json.dumps(
            request_data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        try:
            request_bytes = request_json.encode("utf-8", "strict")
        except UnicodeEncodeError:
            raise PortfolioError("Owner transition request must be valid UTF-8.") from None
        if len(request_bytes) > _MAX_JSON_BYTES:
            raise PortfolioError("Owner transition request exceeds the storage limit.")
        request_hash = hashlib.sha256(request_bytes).hexdigest()

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            replay = conn.execute(
                "SELECT * FROM portfolio_owner_adjudication_transitions WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if replay is not None:
                if (
                    replay["work_item_id"] != work_item_id
                    or replay["adjudication_id"] != adjudication_id
                    or replay["request_hash"] != request_hash
                ):
                    raise PortfolioConflict("Owner transition idempotency key conflicts with immutable history.")
                row = conn.execute(
                    "SELECT * FROM portfolio_work_items WHERE work_item_id=?",
                    (work_item_id,),
                ).fetchone()
                if row is None:
                    raise PortfolioNotFound("work_item_id was not found.")
                conn.commit()
                return _work_item_from_row(row), False, replay["transition_id"]

            prior = conn.execute(
                "SELECT transition_id FROM portfolio_owner_adjudication_transitions WHERE adjudication_id=?",
                (adjudication_id,),
            ).fetchone()
            if prior is not None:
                raise PortfolioConflict("This owner adjudication has already been applied to a work item.")

            evidence = conn.execute(
                """
                SELECT o.adjudication_id, o.run_id, o.task_contract_sha256, o.owner_id,
                       o.verdict, o.artifact_bytes_verified, o.artifact_sha256,
                       r.work_item_id, r.status AS run_status, r.task_contract_sha256 AS run_contract_sha256
                FROM owner_run_adjudications AS o
                JOIN agent_runs AS r ON r.run_id = o.run_id
                WHERE o.adjudication_id=?
                """,
                (adjudication_id,),
            ).fetchone()
            if evidence is None:
                raise PortfolioNotFound("Source-bound owner adjudication was not found.")
            if (
                evidence["owner_id"] != clean_owner
                or evidence["work_item_id"] != work_item_id
                or evidence["task_contract_sha256"] != evidence["run_contract_sha256"]
                or evidence["run_status"] != "awaiting_review"
            ):
                raise PortfolioError("Owner adjudication does not match the current owner, run, contract, or work item.")
            expected_status = _ADJUDICATION_STATUS_BY_VERDICT.get(evidence["verdict"])
            if expected_status != new_status:
                raise PortfolioError("Requested work-item state does not match the immutable owner verdict.")
            if new_status in {"accepted", "rejected"} and (
                evidence["artifact_bytes_verified"] != 1
                or not isinstance(evidence["artifact_sha256"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", evidence["artifact_sha256"])
            ):
                raise PortfolioError(
                    "Accept/reject transitions require a byte-verified artifact with a valid SHA-256 digest."
                )

            row = conn.execute(
                "SELECT * FROM portfolio_work_items WHERE work_item_id=?",
                (work_item_id,),
            ).fetchone()
            if row is None:
                raise PortfolioNotFound("work_item_id was not found.")
            current = row["status"]
            if current != "owner_review":
                raise PortfolioError("Only an owner_review work item can consume an adjudication.")
            if new_status not in _TRANSITIONS[current]:
                raise PortfolioError(f"transition {current} -> {new_status} is not allowed.")

            transition_id = str(uuid.uuid4())
            created_at = _now()
            conn.execute(
                """
                INSERT INTO portfolio_owner_adjudication_transitions (
                    transition_id, work_item_id, adjudication_id, owner_id,
                    new_status, reason, idempotency_key, request_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    transition_id, work_item_id, adjudication_id, clean_owner,
                    new_status, clean_reason, idempotency_key, request_hash, created_at,
                ),
            )
            conn.execute(
                "UPDATE portfolio_work_items SET status=?, updated_at=? WHERE work_item_id=?",
                (new_status, created_at, work_item_id),
            )
            self._record_event(
                conn,
                entity_type="work_item",
                entity_id=work_item_id,
                event_type="owner_adjudication_applied",
                actor=clean_owner,
                details={
                    "from": current,
                    "to": new_status,
                    "adjudication_id": adjudication_id,
                    "run_id": evidence["run_id"],
                    "task_contract_sha256": evidence["task_contract_sha256"],
                    "artifact_sha256": evidence["artifact_sha256"],
                    "verdict": evidence["verdict"],
                    "reason": clean_reason,
                    "transition_id": transition_id,
                },
            )
            updated = conn.execute(
                "SELECT * FROM portfolio_work_items WHERE work_item_id=?",
                (work_item_id,),
            ).fetchone()
            conn.commit()
            assert updated is not None
            return _work_item_from_row(updated), True, transition_id
        except sqlite3.IntegrityError as exc:
            if conn.in_transaction:
                conn.rollback()
            raise PortfolioConflict("Owner adjudication transition conflicts with immutable history.") from exc
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def list_events(
        self,
        *,
        entity_type: str,
        entity_id: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if entity_type not in {"product", "work_item"}:
            raise PortfolioError("entity_type must be product or work_item.")
        if not isinstance(entity_id, str) or not entity_id or len(entity_id) > 64:
            raise PortfolioError("entity_id is invalid.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise PortfolioError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT event_id, entity_type, entity_id, event_type, actor, details_json, created_at
                FROM portfolio_events
                WHERE entity_type=? AND entity_id=?
                ORDER BY rowid DESC LIMIT ?
                """,
                (entity_type, entity_id, limit),
            ).fetchall()
        return [
            {
                "event_id": row["event_id"],
                "entity_type": row["entity_type"],
                "entity_id": row["entity_id"],
                "event_type": row["event_type"],
                "actor": row["actor"],
                "details": json.loads(row["details_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]
