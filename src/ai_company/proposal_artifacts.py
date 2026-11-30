from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from typing import Any

from .config import ensure_database_directory
from .development.contracts import (
    DevelopmentContractError,
    DevelopmentTask,
    ProposedFileChange,
    validate_patch_manifest,
)
from .development.orchestrator import ProposedChange


_PLAN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_GIT_SHA = re.compile(r"^[a-f0-9]{40}$")
_PROVIDER = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
_ADAPTER_VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_IDEMPOTENCY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_APPROVAL_REFERENCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/#-]{7,255}$")
_MAX_SUMMARY_BYTES = 8_000
_MAX_PROMPT_BYTES = 1_000_000
_MAX_CONTENT_BYTES = 5_000_000


class ProposalArtifactError(ValueError):
    """A proposal artifact failed its source, task, content, or storage contract."""


class ProposalArtifactConflict(ProposalArtifactError):
    """An idempotency or immutable proposal identity conflicts with stored content."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _digest_text(value: str) -> tuple[str, int]:
    try:
        encoded = value.encode("utf-8", errors="strict")
    except UnicodeEncodeError:
        raise ProposalArtifactError("Proposal text must be valid UTF-8.") from None
    if b"\x00" in encoded:
        raise ProposalArtifactError("Proposal text cannot contain NUL bytes.")
    return hashlib.sha256(encoded).hexdigest(), len(encoded)


def _validate_identifier(value: str, pattern: re.Pattern[str], field: str) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ProposalArtifactError(f"{field} is invalid.")
    return value


class ProposalArtifactStore:
    """Immutable, local-first storage for complete model-proposed file contents.

    This store persists inert proposal data only. It has no filesystem writer, checkout
    manager, shell, test executor, GitHub client, or deployment capability. Proposal
    content is deliberately excluded from metadata and audit responses.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        ensure_database_directory(database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path,
            timeout=15.0,
            isolation_level=None,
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
                CREATE TABLE IF NOT EXISTS proposal_artifacts (
                    proposal_id TEXT PRIMARY KEY,
                    work_item_id TEXT NOT NULL REFERENCES portfolio_work_items(work_item_id),
                    product_id TEXT NOT NULL REFERENCES portfolio_products(product_id),
                    repository_url TEXT NOT NULL,
                    source_branch TEXT NOT NULL,
                    source_sha TEXT NOT NULL CHECK (length(source_sha)=40),
                    plan_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('implementer', 'test_engineer')),
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    adapter_version TEXT NOT NULL,
                    objective_sha256 TEXT NOT NULL CHECK (length(objective_sha256)=64),
                    acceptance_sha256 TEXT NOT NULL CHECK (length(acceptance_sha256)=64),
                    task_fingerprint TEXT NOT NULL CHECK (length(task_fingerprint)=64),
                    prompt_sha256 TEXT NOT NULL CHECK (length(prompt_sha256)=64),
                    prompt_bytes INTEGER NOT NULL CHECK (prompt_bytes BETWEEN 0 AND 1000000),
                    summary TEXT NOT NULL,
                    manifest_json TEXT NOT NULL,
                    content_json TEXT NOT NULL,
                    artifact_sha256 TEXT NOT NULL CHECK (length(artifact_sha256)=64),
                    actor TEXT NOT NULL,
                    approval_reference TEXT,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    UNIQUE(work_item_id, source_sha, task_fingerprint)
                );

                CREATE INDEX IF NOT EXISTS proposal_artifacts_work_item_idx
                    ON proposal_artifacts(work_item_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS proposal_artifact_events (
                    event_id TEXT PRIMARY KEY,
                    proposal_id TEXT NOT NULL REFERENCES proposal_artifacts(proposal_id),
                    event_type TEXT NOT NULL CHECK (event_type IN ('proposal_stored')),
                    actor TEXT NOT NULL,
                    artifact_sha256 TEXT NOT NULL CHECK (length(artifact_sha256)=64),
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS proposal_artifact_events_proposal_idx
                    ON proposal_artifact_events(proposal_id, created_at, event_id);

                CREATE TRIGGER IF NOT EXISTS proposal_artifacts_no_update
                BEFORE UPDATE ON proposal_artifacts
                BEGIN
                    SELECT RAISE(ABORT, 'proposal artifacts are immutable');
                END;

                CREATE TRIGGER IF NOT EXISTS proposal_artifacts_no_delete
                BEFORE DELETE ON proposal_artifacts
                BEGIN
                    SELECT RAISE(ABORT, 'proposal artifacts are immutable');
                END;

                CREATE TRIGGER IF NOT EXISTS proposal_artifact_events_no_update
                BEFORE UPDATE ON proposal_artifact_events
                BEGIN
                    SELECT RAISE(ABORT, 'proposal artifact events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS proposal_artifact_events_no_delete
                BEFORE DELETE ON proposal_artifact_events
                BEGIN
                    SELECT RAISE(ABORT, 'proposal artifact events are append-only');
                END;
                """
            )

    @staticmethod
    def _prepare_changes(
        task: DevelopmentTask,
        changes: tuple[ProposedChange, ...],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        if not isinstance(task, DevelopmentTask):
            raise ProposalArtifactError("task must be a validated DevelopmentTask.")
        if not isinstance(changes, tuple) or not changes or len(changes) > 50:
            raise ProposalArtifactError("changes must contain between 1 and 50 proposed files.")
        manifests: list[ProposedFileChange] = []
        content_records: list[dict[str, Any]] = []
        for change in changes:
            if not isinstance(change, ProposedChange):
                raise ProposalArtifactError("changes contains an invalid ProposedChange.")
            digest, size = _digest_text(change.content)
            if digest != change.content_sha256:
                raise ProposalArtifactError("A proposed file content hash does not match its bytes.")
            manifests.append(
                ProposedFileChange(
                    path=change.path,
                    operation=change.operation,
                    content_sha256=digest,
                    content_bytes=size,
                )
            )
            content_records.append(
                {
                    "path": change.path,
                    "operation": change.operation,
                    "content_sha256": digest,
                    "content_bytes": size,
                    "content": change.content,
                }
            )
        try:
            validate_patch_manifest(task, tuple(manifests))
        except DevelopmentContractError as exc:
            raise ProposalArtifactError(str(exc)) from None

        paths = sorted(item["path"].casefold() for item in content_records)
        for index, path in enumerate(paths):
            if any(other.startswith(path + "/") for other in paths[index + 1 :]):
                raise ProposalArtifactError("A file path cannot also be a parent directory.")

        total_bytes = sum(item["content_bytes"] for item in content_records)
        if total_bytes > _MAX_CONTENT_BYTES:
            raise ProposalArtifactError("Proposal content exceeds the 5 MB total limit.")
        manifest_records = [
            {key: item[key] for key in ("path", "operation", "content_sha256", "content_bytes")}
            for item in content_records
        ]
        manifest_records.sort(key=lambda item: item["path"].casefold())
        content_records.sort(key=lambda item: item["path"].casefold())
        return manifest_records, content_records

    def store_proposal(
        self,
        *,
        work_item_id: str,
        source_branch: str,
        source_sha: str,
        plan_id: str,
        task: DevelopmentTask,
        provider: str,
        model: str,
        adapter_version: str,
        prompt_sha256: str,
        prompt_bytes: int,
        summary: str,
        changes: tuple[ProposedChange, ...],
        actor: str,
        idempotency_key: str,
        approval_reference: str | None = None,
        live_provider_request: bool = False,
    ) -> dict[str, Any]:
        """Persist one full proposal bound to the current product/work-item source snapshot."""
        _validate_identifier(plan_id, _PLAN_ID, "plan_id")
        _validate_identifier(provider, _PROVIDER, "provider")
        _validate_identifier(model, _MODEL, "model")
        _validate_identifier(adapter_version, _ADAPTER_VERSION, "adapter_version")
        _validate_identifier(actor, _ACTOR, "actor")
        _validate_identifier(idempotency_key, _IDEMPOTENCY, "idempotency_key")
        if not isinstance(source_branch, str) or not source_branch.strip() or len(source_branch) > 128:
            raise ProposalArtifactError("source_branch is invalid.")
        if not isinstance(source_sha, str) or not _GIT_SHA.fullmatch(source_sha):
            raise ProposalArtifactError("source_sha must be a full lowercase 40-character commit SHA.")
        if not isinstance(prompt_sha256, str) or not _SHA256.fullmatch(prompt_sha256):
            raise ProposalArtifactError("prompt_sha256 must be a lowercase SHA-256 digest.")
        if isinstance(prompt_bytes, bool) or not isinstance(prompt_bytes, int):
            raise ProposalArtifactError("prompt_bytes must be an integer.")
        if not 0 <= prompt_bytes <= _MAX_PROMPT_BYTES:
            raise ProposalArtifactError("prompt_bytes exceeds the 1 MB prompt limit.")
        if not isinstance(summary, str) or not summary.strip() or len(summary.encode("utf-8")) > _MAX_SUMMARY_BYTES:
            raise ProposalArtifactError("summary must contain 1-2000 UTF-8 characters.")
        if not isinstance(live_provider_request, bool):
            raise ProposalArtifactError("live_provider_request must be a boolean.")
        if live_provider_request:
            _validate_identifier(approval_reference, _APPROVAL_REFERENCE, "approval_reference")
        elif approval_reference is not None:
            _validate_identifier(approval_reference, _APPROVAL_REFERENCE, "approval_reference")
        if task.role not in {"implementer", "test_engineer"}:
            raise ProposalArtifactError("Only implementer and test_engineer roles may store file proposals.")
        if not task.allowed_paths:
            raise ProposalArtifactError("A writable task must carry an explicit path allowlist.")

        manifest, content_records = self._prepare_changes(task, changes)
        objective_sha = hashlib.sha256(task.objective.encode("utf-8")).hexdigest()
        acceptance_json = _canonical_json(list(task.acceptance_criteria))
        acceptance_sha = hashlib.sha256(acceptance_json.encode("utf-8")).hexdigest()
        task_fingerprint_payload = {
            "task_id": task.task_id,
            "role": task.role,
            "objective_sha256": objective_sha,
            "acceptance_sha256": acceptance_sha,
            "allowed_paths": list(task.allowed_paths),
            "depends_on": list(task.depends_on),
            "prompt_sha256": prompt_sha256,
        }
        task_fingerprint = hashlib.sha256(
            _canonical_json(task_fingerprint_payload).encode("utf-8")
        ).hexdigest()
        manifest_json = _canonical_json(manifest)
        content_json = _canonical_json(content_records)
        if len(content_json.encode("utf-8")) > _MAX_CONTENT_BYTES + 1_000_000:
            raise ProposalArtifactError("Serialized proposal content exceeds the storage limit.")

        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """SELECT w.*, p.repository_url, p.branch, p.head_sha
                   FROM portfolio_work_items AS w
                   JOIN portfolio_products AS p ON p.product_id=w.product_id
                   WHERE w.work_item_id=?""",
                (work_item_id,),
            ).fetchone()
            if row is None:
                raise ProposalArtifactError("work_item_id was not found.")
            if row["status"] not in {"planning", "proposal_ready"}:
                raise ProposalArtifactError("work item must be planning or proposal_ready to store a proposal.")
            if row["branch"] != source_branch or row["head_sha"] != source_sha:
                raise ProposalArtifactError("Proposal source snapshot is stale or differs from the product record.")
            if row["objective"] != task.objective:
                raise ProposalArtifactError("DevelopmentTask objective differs from the persisted work item.")
            if json.loads(row["acceptance_criteria_json"]) != list(task.acceptance_criteria):
                raise ProposalArtifactError("DevelopmentTask acceptance criteria differ from the persisted work item.")
            if json.loads(row["path_allowlist_json"]) != list(task.allowed_paths):
                raise ProposalArtifactError("DevelopmentTask path allowlist differs from the persisted work item.")

            artifact_payload = {
                "work_item_id": work_item_id,
                "product_id": row["product_id"],
                "repository_url": row["repository_url"],
                "source_branch": source_branch,
                "source_sha": source_sha,
                "plan_id": plan_id,
                "task_id": task.task_id,
                "role": task.role,
                "provider": provider,
                "model": model,
                "adapter_version": adapter_version,
                "objective_sha256": objective_sha,
                "acceptance_sha256": acceptance_sha,
                "task_fingerprint": task_fingerprint,
                "prompt_sha256": prompt_sha256,
                "prompt_bytes": prompt_bytes,
                "summary": summary.strip(),
                "manifest": manifest,
                "contents": content_records,
                "actor": actor,
                "approval_reference": approval_reference,
            }
            artifact_sha = hashlib.sha256(
                _canonical_json(artifact_payload).encode("utf-8")
            ).hexdigest()

            existing_rows = connection.execute(
                """SELECT proposal_id, artifact_sha256, idempotency_key
                   FROM proposal_artifacts
                   WHERE idempotency_key=? OR
                         (work_item_id=? AND source_sha=? AND task_fingerprint=?)""",
                (idempotency_key, work_item_id, source_sha, task_fingerprint),
            ).fetchall()
            if len(existing_rows) > 1:
                raise ProposalArtifactConflict(
                    "Idempotency key and proposal fingerprint resolve to different artifacts."
                )
            if existing_rows:
                existing = existing_rows[0]
                if existing["artifact_sha256"] != artifact_sha:
                    raise ProposalArtifactConflict("Proposal identity already exists with different content.")
                connection.commit()
                return self.get_metadata(existing["proposal_id"])

            proposal_id = str(uuid.uuid4())
            created_at = _utc_now()
            connection.execute(
                """INSERT INTO proposal_artifacts(
                    proposal_id, work_item_id, product_id, repository_url, source_branch,
                    source_sha, plan_id, task_id, role, provider, model, adapter_version,
                    objective_sha256, acceptance_sha256, task_fingerprint, prompt_sha256,
                    prompt_bytes, summary, manifest_json, content_json, artifact_sha256,
                    actor, approval_reference, idempotency_key, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    proposal_id, work_item_id, row["product_id"], row["repository_url"],
                    source_branch, source_sha, plan_id, task.task_id, task.role, provider,
                    model, adapter_version, objective_sha, acceptance_sha, task_fingerprint,
                    prompt_sha256, prompt_bytes, summary.strip(), manifest_json, content_json,
                    artifact_sha, actor, approval_reference, idempotency_key, created_at,
                ),
            )
            connection.execute(
                """INSERT INTO proposal_artifact_events(
                    event_id, proposal_id, event_type, actor, artifact_sha256, created_at
                ) VALUES (?, ?, 'proposal_stored', ?, ?, ?)""",
                (str(uuid.uuid4()), proposal_id, actor, artifact_sha, created_at),
            )
            connection.commit()
        except sqlite3.IntegrityError as exc:
            connection.rollback()
            raise ProposalArtifactConflict("Proposal artifact uniqueness or relationship constraint failed.") from None
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return self.get_metadata(proposal_id)

    def get_metadata(self, proposal_id: str) -> dict[str, Any]:
        if not isinstance(proposal_id, str) or not re.fullmatch(r"^[0-9a-f-]{36}$", proposal_id):
            raise ProposalArtifactError("proposal_id is invalid.")
        with closing(self._connect()) as connection:
            row = connection.execute(
                """SELECT proposal_id, work_item_id, product_id, repository_url,
                          source_branch, source_sha, plan_id, task_id, role, provider,
                          model, adapter_version, objective_sha256, acceptance_sha256,
                          task_fingerprint, prompt_sha256, prompt_bytes, summary,
                          manifest_json, artifact_sha256, actor, approval_reference,
                          idempotency_key, created_at
                   FROM proposal_artifacts WHERE proposal_id=?""",
                (proposal_id,),
            ).fetchone()
        if row is None:
            raise ProposalArtifactError("proposal_id was not found.")
        result = dict(row)
        result["manifest"] = json.loads(result.pop("manifest_json"))
        return result

    def _load_content_for_validation(self, proposal_id: str) -> list[dict[str, Any]]:
        """Return full file contents to trusted local code only; never used by queue/status APIs."""
        if not isinstance(proposal_id, str) or not re.fullmatch(r"^[0-9a-f-]{36}$", proposal_id):
            raise ProposalArtifactError("proposal_id is invalid.")
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT content_json FROM proposal_artifacts WHERE proposal_id=?",
                (proposal_id,),
            ).fetchone()
        if row is None:
            raise ProposalArtifactError("proposal_id was not found.")
        try:
            content = json.loads(row["content_json"])
        except (TypeError, ValueError):
            raise RuntimeError("Stored proposal content is corrupt.") from None
        if not isinstance(content, list) or any(not isinstance(item, dict) for item in content):
            raise RuntimeError("Stored proposal content is corrupt.")
        return content

    def list_metadata(
        self,
        *,
        work_item_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """List metadata only; proposal file contents are never selected here."""
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ProposalArtifactError("limit must be between 1 and 100.")
        if work_item_id is not None and (
            not isinstance(work_item_id, str)
            or not re.fullmatch(r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$", work_item_id)
        ):
            raise ProposalArtifactError("work_item_id must be a canonical UUID.")
        with closing(self._connect()) as connection:
            if work_item_id is None:
                rows = connection.execute(
                    "SELECT proposal_id FROM proposal_artifacts ORDER BY created_at DESC, proposal_id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT proposal_id FROM proposal_artifacts WHERE work_item_id=? ORDER BY created_at DESC, proposal_id DESC LIMIT ?",
                    (work_item_id, limit),
                ).fetchall()
        return [self.get_metadata(row["proposal_id"]) for row in rows]

    def get_content_preview(
        self,
        proposal_id: str,
        *,
        max_bytes: int = 65_536,
    ) -> dict[str, Any]:
        """Return an owner-facing, bounded preview; never return more than max_bytes."""
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or not 1 <= max_bytes <= 65_536:
            raise ProposalArtifactError("max_bytes must be between 1 and 65536.")
        content_records = self._load_content_for_validation(proposal_id)
        previews: list[dict[str, Any]] = []
        returned_bytes = 0
        total_bytes = 0
        truncated = False
        for item in content_records:
            if not isinstance(item.get("path"), str) or not isinstance(item.get("operation"), str):
                raise RuntimeError("Stored proposal content is corrupt.")
            content = item.get("content")
            if not isinstance(content, str):
                raise RuntimeError("Stored proposal content is corrupt.")
            digest, byte_count = _digest_text(content)
            if digest != item.get("content_sha256") or byte_count != item.get("content_bytes"):
                raise RuntimeError("Stored proposal content failed its integrity check.")
            encoded = content.encode("utf-8")
            total_bytes += byte_count
            remaining = max_bytes - returned_bytes
            preview_bytes = encoded[:remaining]
            preview = preview_bytes.decode("utf-8", errors="ignore")
            actual_preview_bytes = len(preview.encode("utf-8"))
            returned_bytes += actual_preview_bytes
            item_truncated = actual_preview_bytes < byte_count
            truncated = truncated or item_truncated
            previews.append(
                {
                    "path": item["path"],
                    "operation": item["operation"],
                    "content_sha256": digest,
                    "content_bytes": byte_count,
                    "preview": preview,
                    "preview_bytes": actual_preview_bytes,
                    "preview_truncated": item_truncated,
                }
            )
        return {
            "proposal_id": proposal_id,
            "max_bytes": max_bytes,
            "total_content_bytes": total_bytes,
            "returned_bytes": returned_bytes,
            "truncated": truncated,
            "files": previews,
        }

    def list_events(self, proposal_id: str) -> list[dict[str, Any]]:
        if not isinstance(proposal_id, str) or not re.fullmatch(r"^[0-9a-f-]{36}$", proposal_id):
            raise ProposalArtifactError("proposal_id is invalid.")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """SELECT event_id, proposal_id, event_type, actor, artifact_sha256, created_at
                   FROM proposal_artifact_events WHERE proposal_id=?
                   ORDER BY created_at, event_id""",
                (proposal_id,),
            ).fetchall()
        return [dict(row) for row in rows]
