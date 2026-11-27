from __future__ import annotations

import codecs
import hashlib
import http.client
import ipaddress
import json
import re
import socket
import sqlite3
import ssl
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Any, Sequence
from urllib.parse import parse_qsl, urljoin, urlsplit

from .config import ensure_database_directory


MAX_SOURCE_URL_LENGTH = 2048
MAX_SOURCE_BYTES = 256_000
MAX_EXTRACTED_CHARS = 120_000
MAX_REDIRECTS = 2
MAX_CONNECTION_ADDRESSES = 2
DEFAULT_TIMEOUT_SECONDS = 8.0
UNTRUSTED_SOURCE_LABEL = "untrusted_external_data"
_ALLOWED_CONTENT_TYPES = frozenset(
    {
        "text/html",
        "application/xhtml+xml",
        "text/plain",
        "application/json",
        "application/ld+json",
        "application/xml",
        "text/xml",
        "application/rss+xml",
        "application/atom+xml",
    }
)
_CONTENT_TYPE_CHARSET = re.compile(r"(?:^|;)\s*charset\s*=\s*[\"']?([^;\"'\s]+)", re.I)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class SourceIngestionError(RuntimeError):
    """A safe, non-sensitive source-ingestion failure."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class SourcePolicy:
    """Explicit exact-host allowlist and strict network/resource limits."""

    allowed_hosts: tuple[str, ...]
    allowed_urls: tuple[str, ...] = ()
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    max_bytes: int = MAX_SOURCE_BYTES
    max_redirects: int = MAX_REDIRECTS

    def __post_init__(self) -> None:
        if isinstance(self.allowed_hosts, (str, bytes)) or not self.allowed_hosts:
            raise ValueError("allowed_hosts must be a non-empty sequence of exact hostnames.")
        normalized: list[str] = []
        for host in self.allowed_hosts:
            if not isinstance(host, str):
                raise ValueError("Every allowed host must be a string.")
            item = _normalize_hostname(host)
            if not item or item.startswith("*."):
                raise ValueError("Wildcards and empty hostnames are not supported.")
            try:
                ipaddress.ip_address(item)
            except ValueError:
                pass
            else:
                raise ValueError("IP-literal allowlist entries are not supported.")
            normalized.append(item)
        if len(set(normalized)) != len(normalized):
            raise ValueError("allowed_hosts must not contain duplicates.")

        if isinstance(self.allowed_urls, (str, bytes)):
            raise ValueError("allowed_urls must be a sequence of exact HTTPS URLs.")
        exact_urls: list[str] = []
        sensitive_query_names = {
            "token", "access_token", "refresh_token", "api_key", "apikey",
            "secret", "password", "passwd", "auth", "authorization",
            "session", "sessionid", "signature", "sig", "code",
        }
        for exact_url in self.allowed_urls:
            if not isinstance(exact_url, str) or not exact_url or len(exact_url) > MAX_SOURCE_URL_LENGTH:
                raise ValueError("allowed_urls contains an invalid URL.")
            try:
                parsed_url = urlsplit(exact_url)
                exact_host = _normalize_hostname(parsed_url.hostname or "")
                exact_port = parsed_url.port
            except (ValueError, UnicodeError):
                raise ValueError("allowed_urls contains an invalid URL.") from None
            if (
                parsed_url.scheme.lower() != "https"
                or exact_host not in normalized
                or parsed_url.username is not None
                or parsed_url.password is not None
                or parsed_url.fragment
                or exact_port not in (None, 443)
                or not parsed_url.path.startswith("/")
            ):
                raise ValueError("allowed_urls must be absolute HTTPS URLs on an allowed exact host.")
            query_names = {
                key.lower()
                for key, _value in parse_qsl(parsed_url.query, keep_blank_values=True)
            }
            # Query parameters may only be used for fixed public document identifiers.
            if query_names.intersection(sensitive_query_names):
                raise ValueError("allowed_urls cannot include credential-like query parameters.")
            canonical = f"https://{exact_host}{parsed_url.path}"
            if parsed_url.query:
                canonical += f"?{parsed_url.query}"
            exact_urls.append(canonical)
        if len(set(exact_urls)) != len(exact_urls):
            raise ValueError("allowed_urls must not contain duplicates.")
        object.__setattr__(self, "allowed_urls", tuple(sorted(exact_urls)))

        if isinstance(self.timeout_seconds, bool) or not isinstance(self.timeout_seconds, (int, float)):
            raise ValueError("timeout_seconds must be a number.")
        if not 1.0 <= float(self.timeout_seconds) <= 30.0:
            raise ValueError("timeout_seconds must be between 1 and 30 seconds.")
        if isinstance(self.max_bytes, bool) or not isinstance(self.max_bytes, int):
            raise ValueError("max_bytes must be an integer.")
        if not 1 <= self.max_bytes <= MAX_SOURCE_BYTES:
            raise ValueError(f"max_bytes must be between 1 and {MAX_SOURCE_BYTES}.")
        if isinstance(self.max_redirects, bool) or not isinstance(self.max_redirects, int):
            raise ValueError("max_redirects must be an integer.")
        if not 0 <= self.max_redirects <= MAX_REDIRECTS:
            raise ValueError(f"max_redirects must be between 0 and {MAX_REDIRECTS}.")
        object.__setattr__(self, "allowed_hosts", tuple(sorted(normalized)))


@dataclass(frozen=True)
class SourceDocument:
    """Fetched public text plus immutable provenance and untrusted-data marking."""

    requested_url: str
    final_url: str
    source_host: str
    retrieved_at: str
    status_code: int
    content_type: str
    title: str
    text: str
    content_sha256: str
    trust_label: str = UNTRUSTED_SOURCE_LABEL


@dataclass(frozen=True)
class EvidenceRecord:
    evidence_id: str
    requested_url: str
    final_url: str
    source_host: str
    retrieved_at: str
    status_code: int
    content_type: str
    title: str
    text: str
    content_sha256: str
    trust_label: str


def _normalize_hostname(hostname: str) -> str:
    if not isinstance(hostname, str):
        raise ValueError("hostname must be a string.")
    value = hostname.strip().rstrip(".").lower()
    if not value or any(ord(char) < 33 or ord(char) == 127 for char in value):
        raise ValueError("hostname is invalid.")
    try:
        return value.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise ValueError("hostname is not a valid IDNA name.") from exc


def _validate_source_url(
    url: str,
    *,
    allowed_hosts: Sequence[str],
    required_host: str | None = None,
    allowed_urls: Sequence[str] = (),
) -> tuple[str, str, str]:
    if (
        not isinstance(url, str)
        or not url
        or len(url) > MAX_SOURCE_URL_LENGTH
        or url != url.strip()
        or any(ord(char) < 32 or ord(char) == 127 for char in url)
    ):
        raise SourceIngestionError("invalid_source_url")

    try:
        parsed = urlsplit(url)
        hostname = _normalize_hostname(parsed.hostname or "")
        port = parsed.port
    except (ValueError, UnicodeError):
        raise SourceIngestionError("invalid_source_url") from None

    if (
        parsed.scheme.lower() != "https"
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or port not in (None, 443)
    ):
        raise SourceIngestionError("source_url_not_permitted")
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        raise SourceIngestionError("ip_literal_source_not_permitted")

    if hostname not in set(allowed_hosts):
        raise SourceIngestionError("source_host_not_allowlisted")
    if required_host is not None and hostname != required_host:
        raise SourceIngestionError("cross_host_redirect_blocked")

    path = parsed.path or "/"
    if not path.startswith("/"):
        raise SourceIngestionError("invalid_source_path")
    canonical_url = f"https://{hostname}{path}"
    if parsed.query:
        canonical_url += f"?{parsed.query}"
        if canonical_url not in set(allowed_urls):
            raise SourceIngestionError("source_query_string_not_permitted")
    request_target = path + (f"?{parsed.query}" if parsed.query else "")
    return canonical_url, hostname, request_target


def _resolve_public_addresses(hostname: str) -> tuple[str, ...]:
    """Resolve once and reject the request if any answer is not a globally routable IP."""
    try:
        answers = socket.getaddrinfo(
            hostname,
            443,
            type=socket.SOCK_STREAM,
            proto=socket.IPPROTO_TCP,
        )
    except OSError:
        raise SourceIngestionError("source_dns_failed") from None

    addresses: list[str] = []
    for answer in answers:
        raw_address = answer[4][0]
        try:
            address = ipaddress.ip_address(raw_address)
        except ValueError:
            raise SourceIngestionError("source_dns_invalid_address") from None
        if not address.is_global:
            raise SourceIngestionError("source_dns_non_public_address")
        normalized = address.compressed
        if normalized not in addresses:
            addresses.append(normalized)

    if not addresses:
        raise SourceIngestionError("source_dns_empty")
    return tuple(addresses)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS connection pinned to a prevalidated public IP while preserving TLS SNI."""

    def __init__(self, hostname: str, pinned_ip: str, timeout_seconds: float) -> None:
        super().__init__(
            hostname,
            port=443,
            timeout=timeout_seconds,
            context=ssl.create_default_context(),
        )
        self._pinned_ip = pinned_ip

    def connect(self) -> None:
        raw_socket = socket.create_connection(
            (self._pinned_ip, self.port),
            timeout=self.timeout,
        )
        try:
            self.sock = self._context.wrap_socket(
                raw_socket,
                server_hostname=self.host,
            )
        except BaseException:
            raw_socket.close()
            raise


class _VisibleTextParser(HTMLParser):
    """Extract visible text while excluding active or user-input HTML regions."""

    _BLOCKED = frozenset(
        {"script", "style", "noscript", "template", "svg", "canvas", "iframe", "form"}
    )
    _TITLE_TAG = "title"

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._blocked_depth = 0
        self._title_depth = 0
        self._text_parts: list[str] = []
        self._title_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lowered = tag.lower()
        if lowered in self._BLOCKED:
            self._blocked_depth += 1
        if lowered == self._TITLE_TAG:
            self._title_depth += 1
        if lowered in {"br", "p", "div", "li", "tr", "h1", "h2", "h3", "section"}:
            self._text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        lowered = tag.lower()
        if lowered == self._TITLE_TAG and self._title_depth:
            self._title_depth -= 1
        if lowered in self._BLOCKED and self._blocked_depth:
            self._blocked_depth -= 1
        if lowered in {"p", "div", "li", "tr", "h1", "h2", "h3", "section"}:
            self._text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._blocked_depth:
            return
        value = data.strip()
        if not value:
            return
        self._text_parts.append(" " + value)
        if self._title_depth:
            self._title_parts.append(value)

    def finish(self) -> tuple[str, str]:
        text = _normalize_visible_text("".join(self._text_parts))
        title = _normalize_visible_text(" ".join(self._title_parts))[:300]
        return title, text


def _normalize_visible_text(value: str) -> str:
    # Keep paragraphs separated while removing repeated whitespace from malformed HTML.
    lines = [re.sub(r"\s+", " ", line).strip() for line in value.splitlines()]
    return "\n".join(line for line in lines if line)[:MAX_EXTRACTED_CHARS]


def _extract_text(body: bytes, content_type: str) -> tuple[str, str]:
    charset_match = _CONTENT_TYPE_CHARSET.search(content_type)
    charset = charset_match.group(1) if charset_match else "utf-8"
    try:
        codecs.lookup(charset)
    except LookupError:
        raise SourceIngestionError("source_charset_not_supported") from None
    decoded = body.decode(charset, errors="replace")
    if content_type.split(";", 1)[0].strip().lower() in {
        "text/html",
        "application/xhtml+xml",
    }:
        parser = _VisibleTextParser()
        try:
            parser.feed(decoded)
            parser.close()
        except Exception:
            raise SourceIngestionError("source_html_parse_failed") from None
        title, text = parser.finish()
    else:
        title = ""
        text = _normalize_visible_text(decoded)
    if not text:
        raise SourceIngestionError("source_has_no_text")
    return title, text


class PublicSourceFetcher:
    """Bounded, HTTPS-only, exact-host public text fetcher with SSRF protections.

    There are no cookies, credentials, proxy inheritance, POST requests, or cross-host
    redirects. The hostname is allowlisted, all DNS answers must be global public IPs,
    and the TCP connection is pinned to a validated IP while TLS still validates the
    original hostname. The response is never treated as instructions.
    """

    def __init__(self, policy: SourcePolicy) -> None:
        if not isinstance(policy, SourcePolicy):
            raise TypeError("policy must be a SourcePolicy.")
        self.policy = policy

    def fetch(self, url: str) -> SourceDocument:
        requested_url, initial_host, _ = _validate_source_url(
            url,
            allowed_hosts=self.policy.allowed_hosts,
            allowed_urls=self.policy.allowed_urls,
        )
        current_url = requested_url

        for redirect_count in range(self.policy.max_redirects + 1):
            canonical_url, hostname, path = _validate_source_url(
                current_url,
                allowed_hosts=self.policy.allowed_hosts,
                required_host=initial_host,
                allowed_urls=self.policy.allowed_urls,
            )
            addresses = _resolve_public_addresses(hostname)
            response = None
            connection = None
            last_error: OSError | None = None

            for address in addresses[:MAX_CONNECTION_ADDRESSES]:
                try:
                    connection = _PinnedHTTPSConnection(
                        hostname,
                        address,
                        float(self.policy.timeout_seconds),
                    )
                    connection.request(
                        "GET",
                        path,
                        headers={
                            "User-Agent": "AIBusinessEcosystemResearch/1.0",
                            "Accept": "text/html,application/xhtml+xml,text/plain,application/json,application/xml,application/rss+xml,application/atom+xml",
                            "Accept-Encoding": "identity",
                            "Connection": "close",
                        },
                    )
                    response = connection.getresponse()
                    break
                except (OSError, ssl.SSLError, http.client.HTTPException) as exc:
                    last_error = exc
                    if connection is not None:
                        connection.close()
                    connection = None

            if response is None or connection is None:
                # Do not expose arbitrary lower-level network errors in task records.
                raise SourceIngestionError("source_connection_failed") from last_error

            try:
                status = int(response.status)
                location = response.getheader("Location")
                if status in {301, 302, 303, 307, 308}:
                    if not location or redirect_count >= self.policy.max_redirects:
                        raise SourceIngestionError("source_redirect_limit")
                    redirected = urljoin(canonical_url, location)
                    _, redirect_host, _ = _validate_source_url(
                        redirected,
                        allowed_hosts=self.policy.allowed_hosts,
                        required_host=initial_host,
                        allowed_urls=self.policy.allowed_urls,
                    )
                    if redirect_host != initial_host:
                        raise SourceIngestionError("cross_host_redirect_blocked")
                    current_url = redirected
                    continue
                if status != 200:
                    raise SourceIngestionError("source_http_status_not_ok")

                raw_content_type = response.getheader("Content-Type", "") or ""
                mime_type = raw_content_type.split(";", 1)[0].strip().lower()
                if mime_type not in _ALLOWED_CONTENT_TYPES:
                    raise SourceIngestionError("source_content_type_not_allowed")
                content_encoding = (response.getheader("Content-Encoding", "identity") or "identity").lower()
                if content_encoding not in {"", "identity"}:
                    raise SourceIngestionError("source_content_encoding_not_allowed")
                content_length = response.getheader("Content-Length")
                if content_length is not None:
                    try:
                        declared_length = int(content_length)
                    except ValueError:
                        raise SourceIngestionError("source_content_length_invalid") from None
                    if declared_length < 0 or declared_length > self.policy.max_bytes:
                        raise SourceIngestionError("source_response_too_large")

                body = response.read(self.policy.max_bytes + 1)
                if len(body) > self.policy.max_bytes:
                    raise SourceIngestionError("source_response_too_large")
                title, text = _extract_text(body, raw_content_type)
                retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
                digest = hashlib.sha256(body).hexdigest()
                return SourceDocument(
                    requested_url=requested_url,
                    final_url=canonical_url,
                    source_host=hostname,
                    retrieved_at=retrieved_at,
                    status_code=status,
                    content_type=mime_type,
                    title=title,
                    text=text,
                    content_sha256=digest,
                )
            finally:
                connection.close()

        raise SourceIngestionError("source_redirect_limit")


class EvidenceStore:
    """Durable provenance store; duplicate URL+content snapshots are idempotent."""

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        ensure_database_directory(database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database_path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    def _initialize(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS research_evidence (
                    evidence_id TEXT PRIMARY KEY,
                    requested_url TEXT NOT NULL,
                    final_url TEXT NOT NULL,
                    source_host TEXT NOT NULL,
                    retrieved_at TEXT NOT NULL,
                    status_code INTEGER NOT NULL CHECK (status_code = 200),
                    content_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    text_content TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    trust_label TEXT NOT NULL CHECK (
                        trust_label = 'untrusted_external_data'
                    ),
                    UNIQUE(final_url, content_sha256)
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS research_evidence_recent_idx
                ON research_evidence(retrieved_at DESC, evidence_id)
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS research_evidence_host_idx
                ON research_evidence(source_host, retrieved_at DESC)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS research_host_fetch_slots (
                    source_host TEXT PRIMARY KEY,
                    next_allowed_at TEXT NOT NULL
                )
                """
            )

    @staticmethod
    def _from_row(row: sqlite3.Row | None) -> EvidenceRecord | None:
        if row is None:
            return None
        return EvidenceRecord(
            evidence_id=row["evidence_id"],
            requested_url=row["requested_url"],
            final_url=row["final_url"],
            source_host=row["source_host"],
            retrieved_at=row["retrieved_at"],
            status_code=int(row["status_code"]),
            content_type=row["content_type"],
            title=row["title"],
            text=row["text_content"],
            content_sha256=row["content_sha256"],
            trust_label=row["trust_label"],
        )

    def reserve_host_fetch_slot(
        self,
        source_host: str,
        *,
        minimum_interval_seconds: int = 30,
        now: datetime | None = None,
    ) -> float:
        """Atomically reserve the next fetch slot for a host across worker processes.

        Returns zero when this caller owns the slot. Otherwise returns the number of
        seconds until the stored slot becomes available; callers must wait and retry.
        """
        host = _normalize_hostname(source_host)
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise ValueError("source_host must be a hostname, not an IP address.")
        if (
            isinstance(minimum_interval_seconds, bool)
            or not isinstance(minimum_interval_seconds, int)
            or not 1 <= minimum_interval_seconds <= 3600
        ):
            raise ValueError("minimum_interval_seconds must be between 1 and 3600.")
        instant = now or datetime.now(timezone.utc)
        if instant.tzinfo is None or instant.utcoffset() is None:
            raise ValueError("now must be timezone-aware.")
        current = instant.astimezone(timezone.utc)
        current_text = current.isoformat(timespec="microseconds")
        next_text = (
            current
            + timedelta(seconds=minimum_interval_seconds)
        ).isoformat(timespec="microseconds")

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT next_allowed_at FROM research_host_fetch_slots WHERE source_host=?",
                (host,),
            ).fetchone()
            if row is not None:
                next_allowed = datetime.fromisoformat(row["next_allowed_at"])
                if next_allowed.tzinfo is None or next_allowed.utcoffset() is None:
                    raise RuntimeError("Stored research host throttle timestamp is invalid.")
                delay = (next_allowed.astimezone(timezone.utc) - current).total_seconds()
                if delay > 0:
                    conn.commit()
                    return delay
            conn.execute(
                """
                INSERT INTO research_host_fetch_slots(source_host, next_allowed_at)
                VALUES (?, ?)
                ON CONFLICT(source_host) DO UPDATE SET next_allowed_at=excluded.next_allowed_at
                """,
                (host, next_text),
            )
            conn.commit()
            return 0.0
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def save(self, document: SourceDocument) -> EvidenceRecord:
        if not isinstance(document, SourceDocument):
            raise TypeError("document must be a SourceDocument.")
        if (
            document.trust_label != UNTRUSTED_SOURCE_LABEL
            or document.status_code != 200
            or not _SHA256.fullmatch(document.content_sha256)
            or len(document.text.encode("utf-8")) > MAX_EXTRACTED_CHARS * 4
        ):
            raise ValueError("document failed provenance or size validation.")
        if document.content_type not in _ALLOWED_CONTENT_TYPES:
            raise ValueError("document content_type is not supported.")
        evidence_id = str(uuid.uuid4())
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT OR IGNORE INTO research_evidence (
                    evidence_id, requested_url, final_url, source_host, retrieved_at,
                    status_code, content_type, title, text_content, content_sha256, trust_label
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    evidence_id,
                    document.requested_url,
                    document.final_url,
                    document.source_host,
                    document.retrieved_at,
                    document.status_code,
                    document.content_type,
                    document.title[:300],
                    document.text,
                    document.content_sha256,
                    UNTRUSTED_SOURCE_LABEL,
                ),
            )
            row = conn.execute(
                """
                SELECT * FROM research_evidence
                WHERE final_url=? AND content_sha256=?
                """,
                (document.final_url, document.content_sha256),
            ).fetchone()
            conn.commit()
            record = self._from_row(row)
            assert record is not None
            return record
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get(self, evidence_id: str) -> EvidenceRecord | None:
        if not isinstance(evidence_id, str) or not evidence_id or len(evidence_id) > 64:
            raise ValueError("evidence_id is invalid.")
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM research_evidence WHERE evidence_id=?",
                (evidence_id,),
            ).fetchone()
        return self._from_row(row)

    def list_recent(self, *, limit: int = 50) -> list[EvidenceRecord]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM research_evidence ORDER BY retrieved_at DESC, evidence_id LIMIT ?",
                (limit,),
            ).fetchall()
        return [record for row in rows if (record := self._from_row(row)) is not None]


def serialize_untrusted_evidence(records: Sequence[EvidenceRecord]) -> str:
    """Serialize evidence as data only; the caller must place this in a user/data message.

    This function deliberately emits no tool names, executable markup, or authority fields.
    It labels each text body as untrusted and retains the exact provenance needed to cite it.
    """
    if isinstance(records, (str, bytes)):
        raise ValueError("records must be a sequence of EvidenceRecord values.")
    items: list[dict[str, Any]] = []
    for record in records:
        if not isinstance(record, EvidenceRecord):
            raise TypeError("records may contain only EvidenceRecord values.")
        if record.trust_label != UNTRUSTED_SOURCE_LABEL:
            raise ValueError("Only untrusted external evidence may be serialized.")
        items.append(
            {
                "evidence_id": record.evidence_id,
                "source_url": record.final_url,
                "retrieved_at": record.retrieved_at,
                "content_sha256": record.content_sha256,
                "trust": UNTRUSTED_SOURCE_LABEL,
                "title": record.title,
                "text_data_only": record.text,
            }
        )
    return json.dumps(items, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
