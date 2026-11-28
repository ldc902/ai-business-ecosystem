from __future__ import annotations

from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any

from sqlalchemy import URL, create_engine, event, make_url
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import ArgumentError
from sqlalchemy.pool import StaticPool


class DatabaseConfigurationError(ValueError):
    """The supplied database URL or pool configuration is unsupported."""


class Database:
    """Small SQLAlchemy Core engine boundary shared by application stores.

    Stage 06B wires this boundary to the task/audit store first. PostgreSQL URL
    construction is supported for integration work, but production configuration
    remains SQLite-only until every durable store has migrated and passed the
    PostgreSQL concurrency test suite.
    """

    def __init__(
        self,
        database_url: str | URL,
        *,
        pool_size: int = 5,
        max_overflow: int = 5,
        pool_timeout: float = 30.0,
        sqlite_timeout: float = 10.0,
    ) -> None:
        if isinstance(pool_size, bool) or not isinstance(pool_size, int) or pool_size < 1:
            raise DatabaseConfigurationError("pool_size must be a positive integer.")
        if (
            isinstance(max_overflow, bool)
            or not isinstance(max_overflow, int)
            or max_overflow < 0
        ):
            raise DatabaseConfigurationError("max_overflow must be a non-negative integer.")
        if (
            isinstance(pool_timeout, bool)
            or not isinstance(pool_timeout, (int, float))
            or pool_timeout <= 0
        ):
            raise DatabaseConfigurationError("pool_timeout must be a positive number.")
        if (
            isinstance(sqlite_timeout, bool)
            or not isinstance(sqlite_timeout, (int, float))
            or sqlite_timeout <= 0
        ):
            raise DatabaseConfigurationError("sqlite_timeout must be a positive number.")

        url = self._parse_url(database_url)
        backend = url.get_backend_name()
        engine_options: dict[str, Any] = {"pool_pre_ping": True}

        if backend == "sqlite":
            url = url.set(drivername="sqlite+pysqlite")
            database_name = url.database
            connect_args: dict[str, Any] = {
                "check_same_thread": False,
                "timeout": float(sqlite_timeout),
            }
            if database_name in (None, "", ":memory:"):
                engine_options["poolclass"] = StaticPool
            else:
                database_path = Path(database_name).expanduser()
                database_path.parent.mkdir(parents=True, exist_ok=True)
                url = url.set(database=str(database_path.resolve()))
                engine_options.update(
                    pool_size=pool_size,
                    max_overflow=max_overflow,
                    pool_timeout=float(pool_timeout),
                )
            engine_options["connect_args"] = connect_args
        elif backend == "postgresql":
            if url.drivername not in {"postgresql", "postgresql+psycopg"}:
                raise DatabaseConfigurationError(
                    "Only the PostgreSQL psycopg 3 driver is supported."
                )
            url = url.set(drivername="postgresql+psycopg")
            engine_options.update(
                pool_size=pool_size,
                max_overflow=max_overflow,
                pool_timeout=float(pool_timeout),
            )
        else:
            raise DatabaseConfigurationError(
                "Only SQLite and PostgreSQL database URLs are supported."
            )

        self._dialect_name = backend
        self.engine: Engine = create_engine(url, **engine_options)

        if backend == "sqlite":
            busy_timeout_ms = max(1, int(round(float(sqlite_timeout) * 1000)))
            self._install_sqlite_connection_pragmas(busy_timeout_ms)

    @staticmethod
    def _parse_url(database_url: str | URL) -> URL:
        if isinstance(database_url, URL):
            url = database_url
        elif isinstance(database_url, str) and database_url.strip():
            try:
                url = make_url(database_url.strip())
            except (ArgumentError, TypeError, ValueError):
                raise DatabaseConfigurationError(
                    "database_url must be a valid SQLAlchemy URL."
                ) from None
        else:
            raise DatabaseConfigurationError("database_url must be a non-empty URL.")

        if url.get_backend_name() not in {"sqlite", "postgresql"}:
            raise DatabaseConfigurationError(
                "Only SQLite and PostgreSQL database URLs are supported."
            )
        return url

    @classmethod
    def from_sqlite_path(cls, database_path: str, **kwargs: Any) -> Database:
        """Create a SQLite database from the repository's existing path setting."""
        if not isinstance(database_path, str) or not database_path.strip():
            raise DatabaseConfigurationError("database_path must be a non-empty string.")

        if database_path == ":memory:":
            return cls(URL.create("sqlite+pysqlite", database=":memory:"), **kwargs)

        path = Path(database_path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        return cls(URL.create("sqlite+pysqlite", database=str(path.resolve())), **kwargs)

    @classmethod
    def from_url(cls, database_url: str | URL, **kwargs: Any) -> Database:
        """Create a database from a SQLAlchemy URL without connecting eagerly."""
        return cls(database_url, **kwargs)

    @property
    def dialect_name(self) -> str:
        """Return the backend name without exposing database credentials."""
        return self._dialect_name

    def connect(self) -> Connection:
        """Open a connection; the caller owns its context/close lifecycle."""
        return self.engine.connect()

    def begin(self) -> AbstractContextManager[Connection]:
        """Open a transaction that commits on success and rolls back on error."""
        return self.engine.begin()

    def dispose(self) -> None:
        """Release pooled connections; safe to call more than once."""
        self.engine.dispose()

    def _install_sqlite_connection_pragmas(self, busy_timeout_ms: int) -> None:
        @event.listens_for(self.engine, "connect")
        def _enable_sqlite_integrity(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute(f"PRAGMA busy_timeout={busy_timeout_ms}")
            finally:
                cursor.close()

    def __repr__(self) -> str:
        return f"Database(dialect={self._dialect_name!r})"
