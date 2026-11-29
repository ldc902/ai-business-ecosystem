"""Owner-supplied OpenAI Usage Dashboard cost-export intake contracts.

The current vendor documentation prescribes export settings but does not publish a
machine-verifiable signature format or a stable CSV column schema. This module therefore
validates bounded CSV structure and records a content-bound manifest only. It does not
interpret cost values, reconcile invoices, authenticate the organization, or retain CSV
contents.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from enum import Enum
import csv
import hashlib
import io
import json
import re


MAX_OPENAI_COST_EXPORT_BYTES = 20 * 1024 * 1024
MAX_OPENAI_COST_EXPORT_ROWS = 250_000
MAX_OPENAI_COST_EXPORT_COLUMNS = 128
MAX_OPENAI_COST_EXPORT_FIELD_CHARS = 16_384

_SAFE_EXPORT_REFERENCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,127}$")


class OpenAIConsoleExportIntakeBlocker(str, Enum):
    """Why an imported dashboard CSV is not independently verified evidence."""

    PROVIDER_SIGNATURE_NOT_ATTACHED = "provider_signature_not_attached"
    ORGANIZATION_BINDING_IS_OWNER_DECLARED = "organization_binding_is_owner_declared"
    CSV_COLUMN_SCHEMA_NOT_VENDOR_CONTRACTED = "csv_column_schema_not_vendor_contracted"
    OPERATOR_SOURCE_ATTESTATION_MISSING = "operator_source_attestation_missing"


@dataclass(frozen=True)
class OpenAIConsoleCostExportDeclaration:
    """Owner-declared settings for one Usage Dashboard Cost data export.

    These fields record the operator's declared export settings. They are not read from
    provider-signed metadata and do not independently prove how the file was generated.
    """

    organization_reference: str
    service_period_start: date
    service_period_end: date
    exported_at: datetime
    project_reference: str | None = None
    invoice_reference: str | None = None
    group_by: str = "line_item"
    file_format: str = "csv"
    time_interval: str = "1d"
    operator_attested_official_console_export: bool = False

    def __post_init__(self) -> None:
        if (
            not isinstance(self.organization_reference, str)
            or not _SAFE_EXPORT_REFERENCE.fullmatch(self.organization_reference)
        ):
            raise ValueError("organization_reference must be a safe non-secret reference.")
        if type(self.service_period_start) is not date:
            raise ValueError("service_period_start must be a date without a time component.")
        if type(self.service_period_end) is not date:
            raise ValueError("service_period_end must be a date without a time component.")
        if self.service_period_end < self.service_period_start:
            raise ValueError("service_period_end must not precede service_period_start.")
        if (
            not isinstance(self.exported_at, datetime)
            or self.exported_at.tzinfo is None
            or self.exported_at.utcoffset() is None
        ):
            raise ValueError("exported_at must be a timezone-aware datetime.")
        object.__setattr__(self, "exported_at", self.exported_at.astimezone(timezone.utc))
        for field_name in ("project_reference", "invoice_reference"):
            value = getattr(self, field_name)
            if value is not None and (
                not isinstance(value, str) or not _SAFE_EXPORT_REFERENCE.fullmatch(value)
            ):
                raise ValueError(f"{field_name} must be None or a safe non-secret reference.")
        if self.group_by != "line_item":
            raise ValueError("OpenAI Cost data intake requires group_by='line_item'.")
        if self.file_format != "csv":
            raise ValueError("OpenAI Cost data intake requires file_format='csv'.")
        if self.time_interval != "1d":
            raise ValueError("OpenAI Cost data intake requires time_interval='1d'.")
        if type(self.operator_attested_official_console_export) is not bool:
            raise ValueError("operator_attested_official_console_export must be a boolean.")

    @property
    def project_scope(self) -> str:
        return "single_project" if self.project_reference is not None else "all_projects"


@dataclass(frozen=True)
class OpenAIConsoleCostExportIntake:
    """Bounded CSV manifest; it is not an invoice, receipt, or verified billing record."""

    organization_reference: str
    service_period_start: date
    service_period_end: date
    exported_at: datetime
    project_reference: str | None
    project_scope: str
    invoice_reference: str | None
    group_by: str
    file_format: str
    time_interval: str
    operator_attested_official_console_export: bool
    raw_csv_sha256: str
    header_sha256: str
    manifest_sha256: str
    byte_count: int
    data_row_count: int
    columns: tuple[str, ...]
    blockers: tuple[OpenAIConsoleExportIntakeBlocker, ...]

    def __post_init__(self) -> None:
        if (
            not isinstance(self.organization_reference, str)
            or not _SAFE_EXPORT_REFERENCE.fullmatch(self.organization_reference)
        ):
            raise ValueError("organization_reference must be a safe non-secret reference.")
        if type(self.service_period_start) is not date or type(self.service_period_end) is not date:
            raise ValueError("service period values must be dates without time components.")
        if self.service_period_end < self.service_period_start:
            raise ValueError("service_period_end must not precede service_period_start.")
        if (
            not isinstance(self.exported_at, datetime)
            or self.exported_at.tzinfo is None
            or self.exported_at.utcoffset() is None
        ):
            raise ValueError("exported_at must be a timezone-aware datetime.")
        object.__setattr__(self, "exported_at", self.exported_at.astimezone(timezone.utc))
        for field_name in ("project_reference", "invoice_reference"):
            value = getattr(self, field_name)
            if value is not None and (
                not isinstance(value, str) or not _SAFE_EXPORT_REFERENCE.fullmatch(value)
            ):
                raise ValueError(f"{field_name} must be None or a safe non-secret reference.")
        expected_scope = "single_project" if self.project_reference is not None else "all_projects"
        if self.project_scope != expected_scope:
            raise ValueError("project_scope must match the declared project_reference.")
        if (self.group_by, self.file_format, self.time_interval) != ("line_item", "csv", "1d"):
            raise ValueError(
                "export settings do not match the supported OpenAI Cost data contract."
            )
        if type(self.operator_attested_official_console_export) is not bool:
            raise ValueError("operator_attested_official_console_export must be a boolean.")
        for field_name in ("raw_csv_sha256", "header_sha256", "manifest_sha256"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
                raise ValueError(f"{field_name} must be a lowercase SHA-256 digest.")
        if (
            isinstance(self.byte_count, bool)
            or not isinstance(self.byte_count, int)
            or not 1 <= self.byte_count <= MAX_OPENAI_COST_EXPORT_BYTES
        ):
            raise ValueError("byte_count is outside the allowed export size.")
        if (
            isinstance(self.data_row_count, bool)
            or not isinstance(self.data_row_count, int)
            or not 0 <= self.data_row_count <= MAX_OPENAI_COST_EXPORT_ROWS
        ):
            raise ValueError("data_row_count is outside the allowed export row limit.")
        if not isinstance(self.columns, tuple) or not self.columns:
            raise ValueError("columns must be a non-empty immutable tuple.")
        if len(self.columns) > MAX_OPENAI_COST_EXPORT_COLUMNS:
            raise ValueError("columns exceeds the allowed export column limit.")
        if any(not isinstance(item, str) or not item.strip() for item in self.columns):
            raise ValueError("columns must contain non-empty strings.")
        normalized_columns = tuple(item.strip().casefold() for item in self.columns)
        if len(set(normalized_columns)) != len(normalized_columns):
            raise ValueError("columns must be unique after trimming and case folding.")
        if self.header_sha256 != _sha256_json({"columns": list(self.columns)}):
            raise ValueError("header_sha256 does not match the declared columns.")
        expected_manifest = _intake_manifest_payload(
            organization_reference=self.organization_reference,
            service_period_start=self.service_period_start,
            service_period_end=self.service_period_end,
            exported_at=self.exported_at,
            project_reference=self.project_reference,
            invoice_reference=self.invoice_reference,
            operator_attested=self.operator_attested_official_console_export,
            raw_csv_sha256=self.raw_csv_sha256,
            header_sha256=self.header_sha256,
            byte_count=self.byte_count,
            data_row_count=self.data_row_count,
            columns=self.columns,
        )
        if self.manifest_sha256 != _sha256_json(expected_manifest):
            raise ValueError("manifest_sha256 does not match the intake metadata.")
        if not isinstance(self.blockers, tuple) or any(
            not isinstance(item, OpenAIConsoleExportIntakeBlocker) for item in self.blockers
        ):
            raise ValueError("blockers must be an immutable tuple of intake blocker enums.")
        expected_blockers = _intake_blockers(
            self.operator_attested_official_console_export
        )
        if self.blockers != expected_blockers:
            raise ValueError("blockers must exactly match the fail-closed intake policy.")

    @property
    def verification_status(self) -> str:
        return "blocked"

    @property
    def provenance(self) -> str:
        return "owner_submitted_unverified"

    @property
    def source_authenticated(self) -> bool:
        return False

    @property
    def independently_verified(self) -> bool:
        return False

    @property
    def invoice_reconciled(self) -> bool:
        return False

    @property
    def settlement_eligible(self) -> bool:
        return False

    @property
    def automatic_rollup_permitted(self) -> bool:
        return False

    @property
    def empty_export(self) -> bool:
        return self.data_row_count == 0

    @property
    def zero_cost_inferred(self) -> bool:
        """A header-only export is missing data, not proof of zero cost."""
        return False

    def as_dict(self) -> dict[str, object]:
        """Return metadata only; never return or retain raw CSV cells."""
        return {
            "provider": "openai",
            "source": "official_console_export",
            "export_kind": "cost_data",
            "provenance": self.provenance,
            "organization_reference": self.organization_reference,
            "project_scope": self.project_scope,
            "project_reference": self.project_reference,
            "invoice_reference": self.invoice_reference,
            "service_period_start": self.service_period_start.isoformat(),
            "service_period_end": self.service_period_end.isoformat(),
            "exported_at": self.exported_at.isoformat().replace("+00:00", "Z"),
            "group_by": self.group_by,
            "file_format": self.file_format,
            "time_interval": self.time_interval,
            "operator_attested_official_console_export": (
                self.operator_attested_official_console_export
            ),
            "raw_csv_sha256": self.raw_csv_sha256,
            "header_sha256": self.header_sha256,
            "manifest_sha256": self.manifest_sha256,
            "byte_count": self.byte_count,
            "data_row_count": self.data_row_count,
            "columns": list(self.columns),
            "empty_export": self.empty_export,
            "zero_cost_inferred": self.zero_cost_inferred,
            "verification_status": self.verification_status,
            "blocking_reasons": [item.value for item in self.blockers],
            "source_authenticated": self.source_authenticated,
            "independently_verified": self.independently_verified,
            "invoice_reconciled": self.invoice_reconciled,
            "settlement_eligible": self.settlement_eligible,
            "automatic_rollup_permitted": self.automatic_rollup_permitted,
        }


def _intake_blockers(
    operator_attested: bool,
) -> tuple[OpenAIConsoleExportIntakeBlocker, ...]:
    blockers = (
        OpenAIConsoleExportIntakeBlocker.PROVIDER_SIGNATURE_NOT_ATTACHED,
        OpenAIConsoleExportIntakeBlocker.ORGANIZATION_BINDING_IS_OWNER_DECLARED,
        OpenAIConsoleExportIntakeBlocker.CSV_COLUMN_SCHEMA_NOT_VENDOR_CONTRACTED,
    )
    if not operator_attested:
        blockers += (OpenAIConsoleExportIntakeBlocker.OPERATOR_SOURCE_ATTESTATION_MISSING,)
    return blockers


def _sha256_json(payload: dict[str, object]) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _intake_manifest_payload(
    *,
    organization_reference: str,
    service_period_start: date,
    service_period_end: date,
    exported_at: datetime,
    project_reference: str | None,
    invoice_reference: str | None,
    operator_attested: bool,
    raw_csv_sha256: str,
    header_sha256: str,
    byte_count: int,
    data_row_count: int,
    columns: tuple[str, ...],
) -> dict[str, object]:
    return {
        "provider": "openai",
        "source": "official_console_export",
        "export_kind": "cost_data",
        "provenance": "owner_submitted_unverified",
        "organization_reference": organization_reference,
        "project_reference": project_reference,
        "invoice_reference": invoice_reference,
        "service_period_start": service_period_start.isoformat(),
        "service_period_end": service_period_end.isoformat(),
        "exported_at": exported_at.isoformat().replace("+00:00", "Z"),
        "group_by": "line_item",
        "file_format": "csv",
        "time_interval": "1d",
        "operator_attested_official_console_export": operator_attested,
        "raw_csv_sha256": raw_csv_sha256,
        "header_sha256": header_sha256,
        "byte_count": byte_count,
        "data_row_count": data_row_count,
        "columns": list(columns),
    }


def assess_openai_console_cost_export(
    csv_bytes: bytes,
    declaration: OpenAIConsoleCostExportDeclaration,
) -> OpenAIConsoleCostExportIntake:
    """Validate bounded CSV structure and produce an unverified cost-export manifest.

    OpenAI's current Help Center guidance prescribes Cost data, Line item grouping, CSV,
    daily intervals, and invoice service dates in UTC. The cited guidance does not publish
    a stable CSV header schema or a provider signature format. Consequently this function
    checks only CSV structure, records headers and a raw-file digest, and does not parse,
    sum, or reconcile cost values.
    """
    if not isinstance(declaration, OpenAIConsoleCostExportDeclaration):
        raise ValueError("declaration must be an OpenAIConsoleCostExportDeclaration.")
    if not isinstance(csv_bytes, bytes):
        raise ValueError("csv_bytes must be raw bytes.")
    if not 1 <= len(csv_bytes) <= MAX_OPENAI_COST_EXPORT_BYTES:
        raise ValueError("CSV byte size is outside the allowed export limit.")

    try:
        decoded = csv_bytes.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV export must be valid UTF-8 (an optional BOM is allowed).") from exc
    if "\x00" in decoded:
        raise ValueError("CSV export must not contain NUL characters.")

    stream = io.StringIO(decoded, newline="")
    reader = csv.reader(stream, strict=True)
    try:
        header = next(reader)
    except StopIteration as exc:
        raise ValueError("CSV export must contain a header row.") from exc
    except csv.Error as exc:
        raise ValueError("CSV header is malformed.") from exc

    if not header or len(header) > MAX_OPENAI_COST_EXPORT_COLUMNS:
        raise ValueError("CSV header has an invalid number of columns.")
    if any(
        not isinstance(item, str)
        or not item.strip()
        or len(item) > MAX_OPENAI_COST_EXPORT_FIELD_CHARS
        for item in header
    ):
        raise ValueError("CSV headers must be non-empty bounded strings.")
    normalized_headers = tuple(item.strip().casefold() for item in header)
    if len(set(normalized_headers)) != len(normalized_headers):
        raise ValueError("CSV headers must be unique after trimming and case folding.")

    row_count = 0
    try:
        for row in reader:
            if not row:
                raise ValueError("CSV export must not contain blank records.")
            if len(row) != len(header):
                raise ValueError("Every CSV record must match the header column count.")
            if any(len(item) > MAX_OPENAI_COST_EXPORT_FIELD_CHARS for item in row):
                raise ValueError("CSV field exceeds the allowed character limit.")
            row_count += 1
            if row_count > MAX_OPENAI_COST_EXPORT_ROWS:
                raise ValueError("CSV export exceeds the allowed data-row limit.")
    except csv.Error as exc:
        raise ValueError("CSV export contains malformed quoting or record structure.") from exc

    header_sha256 = _sha256_json({"columns": header})
    raw_csv_sha256 = hashlib.sha256(csv_bytes).hexdigest()
    manifest_payload = _intake_manifest_payload(
        organization_reference=declaration.organization_reference,
        service_period_start=declaration.service_period_start,
        service_period_end=declaration.service_period_end,
        exported_at=declaration.exported_at,
        project_reference=declaration.project_reference,
        invoice_reference=declaration.invoice_reference,
        operator_attested=declaration.operator_attested_official_console_export,
        raw_csv_sha256=raw_csv_sha256,
        header_sha256=header_sha256,
        byte_count=len(csv_bytes),
        data_row_count=row_count,
        columns=tuple(header),
    )
    manifest_sha256 = _sha256_json(manifest_payload)

    return OpenAIConsoleCostExportIntake(
        organization_reference=declaration.organization_reference,
        service_period_start=declaration.service_period_start,
        service_period_end=declaration.service_period_end,
        exported_at=declaration.exported_at,
        project_reference=declaration.project_reference,
        project_scope=declaration.project_scope,
        invoice_reference=declaration.invoice_reference,
        group_by=declaration.group_by,
        file_format=declaration.file_format,
        time_interval=declaration.time_interval,
        operator_attested_official_console_export=(
            declaration.operator_attested_official_console_export
        ),
        raw_csv_sha256=raw_csv_sha256,
        header_sha256=header_sha256,
        manifest_sha256=manifest_sha256,
        byte_count=len(csv_bytes),
        data_row_count=row_count,
        columns=tuple(header),
        blockers=_intake_blockers(
            declaration.operator_attested_official_console_export
        ),
    )
