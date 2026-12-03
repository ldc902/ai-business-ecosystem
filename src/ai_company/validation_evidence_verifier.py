from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PureWindowsPath
from typing import Any
import uuid


_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")
_MAX_MANIFEST_BYTES = 64 * 1024
_MAX_LOG_BYTES = 1024 * 1024
_MAX_DIFF_BYTES = 2 * 1024 * 1024
_MAX_JUNIT_BYTES = 2 * 1024 * 1024
_OUTPUT_DIRECTORY = ".agent-validation"
_TOP_LEVEL_KEYS = {
    "evidence_schema",
    "run_id",
    "recorded_at_utc",
    "evidence_status",
    "source",
    "execution",
    "junit",
    "checkout_after_test",
    "limitations",
}
_SOURCE_KEYS = {
    "branch",
    "commit_sha",
    "first_parent_sha",
    "diff_path",
    "diff_sha256",
    "diff_size_bytes",
}
_EXECUTION_KEYS = {
    "command",
    "python_executable",
    "python_version",
    "platform",
    "pytest_version",
    "started_at_utc",
    "finished_at_utc",
    "duration_seconds",
    "timeout_seconds",
    "exit_code",
    "timed_out",
    "output_limit_reached",
    "output_capture_incomplete",
    "log_path",
    "log_sha256",
    "log_size_bytes",
}
_JUNIT_KEYS = {"path", "sha256", "size_bytes", "counts", "error"}
_CHECKOUT_KEYS = {"branch_unchanged", "head_unchanged", "working_tree_clean"}


class ValidationEvidenceVerificationError(RuntimeError):
    """A local validation evidence bundle is malformed, altered or source-inconsistent."""


@dataclass(frozen=True, slots=True)
class ValidationEvidenceVerification:
    """Read-only verification result; never an owner acceptance or completion decision."""

    run_id: str
    evidence_status: str
    verification_status: str
    source_branch: str
    source_sha: str
    test_count: int | None
    passed_count: int | None
    failure_count: int | None
    error_count: int | None
    skipped_count: int | None
    verified_files: tuple[str, ...]


class LocalValidationEvidenceVerifier:
    """Verify the integrity and internal consistency of one Stage 80 local evidence bundle.

    The verifier checks hashes, fixed paths, canonical manifest encoding, JUnit counts,
    recorded execution policy, the pinned Git commit and its exact first-parent diff.
    It does not establish who created the files or whether a process really executed:
    the manifest is unsigned and this directory is local mutable storage.
    """

    def __init__(self, repository_root: str | Path) -> None:
        try:
            root = Path(repository_root).expanduser().resolve(strict=True)
        except (OSError, RuntimeError):
            raise ValueError("repository_root must be an existing directory.") from None
        if not root.is_dir():
            raise ValueError("repository_root must be an existing directory.")
        self.repository_root = root
        self.output_root = root / _OUTPUT_DIRECTORY
        if self.output_root.is_symlink():
            raise ValueError("The validation evidence directory cannot be a symbolic link.")

    @staticmethod
    def _read_regular_file(path: Path, *, max_bytes: int, label: str) -> bytes:
        if path.is_symlink():
            raise ValidationEvidenceVerificationError(f"{label} cannot be a symbolic link.")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        try:
            descriptor = os.open(str(path), flags)
        except OSError:
            raise ValidationEvidenceVerificationError(f"{label} is missing or cannot be read.") from None
        try:
            details = os.fstat(descriptor)
            if not stat.S_ISREG(details.st_mode) or details.st_size > max_bytes:
                raise ValidationEvidenceVerificationError(f"{label} is not a bounded regular file.")
            with os.fdopen(descriptor, "rb") as stream:
                descriptor = -1
                value = stream.read(max_bytes + 1)
            if len(value) > max_bytes:
                raise ValidationEvidenceVerificationError(f"{label} exceeds its byte limit.")
            return value
        finally:
            if descriptor >= 0:
                os.close(descriptor)

    @staticmethod
    def _load_canonical_manifest(raw: bytes) -> dict[str, Any]:
        def reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            result: dict[str, Any] = {}
            for key, value in pairs:
                if key in result:
                    raise ValidationEvidenceVerificationError("The manifest contains duplicate JSON keys.")
                result[key] = value
            return result

        try:
            value = json.loads(
                raw.decode("utf-8", "strict"),
                object_pairs_hook=reject_duplicates,
                parse_constant=lambda _value: (_ for _ in ()).throw(
                    ValidationEvidenceVerificationError("The manifest contains a non-finite JSON number.")
                ),
            )
        except ValidationEvidenceVerificationError:
            raise
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ValidationEvidenceVerificationError("The manifest is not valid UTF-8 JSON.") from None
        if not isinstance(value, dict):
            raise ValidationEvidenceVerificationError("The manifest root must be a JSON object.")
        try:
            canonical = (
                json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
                + "\n"
            ).encode("utf-8")
        except (TypeError, ValueError):
            raise ValidationEvidenceVerificationError("The manifest cannot be canonically encoded.") from None
        if canonical != raw:
            raise ValidationEvidenceVerificationError("The manifest is not in canonical JSON encoding.")
        return value

    def _git(self, *args: str, max_output_bytes: int = _MAX_DIFF_BYTES) -> bytes:
        environment = {
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "WINDIR": os.environ.get("WINDIR", ""),
            "PATHEXT": os.environ.get("PATHEXT", ""),
            "LANG": "C",
            "LC_ALL": "C",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_OPTIONAL_LOCKS": "0",
        }
        try:
            process = subprocess.Popen(
                ["git", "-C", str(self.repository_root), *args],
                cwd=str(self.repository_root),
                env=environment,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                shell=False,
            )
        except OSError:
            raise ValidationEvidenceVerificationError("The pinned Git commit could not be inspected safely.") from None

        captured = bytearray()
        output_limit_reached = threading.Event()
        read_failed = threading.Event()

        def drain_output() -> None:
            stream = process.stdout
            if stream is None:
                read_failed.set()
                return
            while True:
                try:
                    chunk = stream.read(8192)
                except (OSError, ValueError):
                    read_failed.set()
                    return
                if not chunk:
                    return
                remaining = max_output_bytes - len(captured)
                if len(chunk) > remaining:
                    if remaining > 0:
                        captured.extend(chunk[:remaining])
                    output_limit_reached.set()
                    return
                captured.extend(chunk)

        reader = threading.Thread(target=drain_output, name="evidence-verifier-git-output", daemon=True)
        reader.start()
        deadline = time.monotonic() + 20
        timed_out = False
        while process.poll() is None:
            if output_limit_reached.is_set():
                process.kill()
                break
            if time.monotonic() >= deadline:
                timed_out = True
                process.kill()
                break
            time.sleep(0.02)

        try:
            return_code = process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            return_code = process.wait(timeout=5)
            timed_out = True
        reader.join(timeout=5)
        capture_incomplete = reader.is_alive() or read_failed.is_set()
        if reader.is_alive() and process.stdout is not None:
            try:
                process.stdout.close()
            except OSError:
                pass
            reader.join(timeout=1)

        if (
            return_code != 0
            or timed_out
            or output_limit_reached.is_set()
            or capture_incomplete
        ):
            raise ValidationEvidenceVerificationError("The pinned Git source or diff could not be verified.")
        return bytes(captured)

    @staticmethod
    def _hash_and_size(data: bytes, expected_sha: Any, expected_size: Any, label: str) -> None:
        if (
            not isinstance(expected_sha, str)
            or not _SHA256_RE.fullmatch(expected_sha)
            or isinstance(expected_size, bool)
            or not isinstance(expected_size, int)
            or expected_size < 0
        ):
            raise ValidationEvidenceVerificationError(f"{label} digest or size metadata is invalid.")
        if len(data) != expected_size or hashlib.sha256(data).hexdigest() != expected_sha:
            raise ValidationEvidenceVerificationError(f"{label} digest or byte count does not match.")

    @staticmethod
    def _parse_junit(content: bytes) -> dict[str, int]:
        if b"<!DOCTYPE" in content.upper() or b"<!ENTITY" in content.upper():
            raise ValidationEvidenceVerificationError("The JUnit report contains a prohibited XML declaration.")
        try:
            root = ET.fromstring(content)
        except ET.ParseError:
            raise ValidationEvidenceVerificationError("The JUnit report is malformed XML.") from None
        suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
        if not suites:
            raise ValidationEvidenceVerificationError("The JUnit report has no test-suite summary.")
        totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
        for suite in suites:
            for key in totals:
                raw = suite.attrib.get(key)
                if not isinstance(raw, str) or not raw.isdigit():
                    raise ValidationEvidenceVerificationError("The JUnit report has incomplete test counts.")
                totals[key] += int(raw)
        totals["passed"] = totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"]
        if totals["passed"] < 0:
            raise ValidationEvidenceVerificationError("The JUnit report contains inconsistent test counts.")
        return totals

    @staticmethod
    def _validate_timestamp(value: Any, label: str) -> datetime:
        if not isinstance(value, str) or len(value) > 64:
            raise ValidationEvidenceVerificationError(f"The {label} timestamp is invalid.")
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            raise ValidationEvidenceVerificationError(f"The {label} timestamp is invalid.") from None
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValidationEvidenceVerificationError(f"The {label} timestamp must include a timezone.")
        return parsed

    @staticmethod
    def _validate_fixed_command(
        command: Any,
        *,
        python_executable: Any,
        run_junit_path: Path,
        recorded_junit_path: str,
    ) -> None:
        if not isinstance(command, list) or len(command) != 9 or not all(
            isinstance(item, str) and item for item in command
        ):
            raise ValidationEvidenceVerificationError("The recorded test command is malformed.")
        executable = command[0]
        native_name = Path(executable).name
        windows_name = PureWindowsPath(executable).name
        if (
            not (Path(executable).is_absolute() or PureWindowsPath(executable).is_absolute())
            or not isinstance(python_executable, str)
            or python_executable not in {native_name, windows_name}
            or command[1:7] != ["-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml"]
            or command[7] != str(run_junit_path)
            or command[8] != "tests"
            or recorded_junit_path != f"{_OUTPUT_DIRECTORY}/{run_junit_path.parent.name}/junit.xml"
        ):
            raise ValidationEvidenceVerificationError("The recorded command differs from the fixed pytest policy.")

    def verify(self, run_id: str) -> ValidationEvidenceVerification:
        """Verify a fixed run directory read-only; consistency is not authenticated execution or approval."""
        try:
            if not isinstance(run_id, str) or str(uuid.UUID(run_id)) != run_id:
                raise ValueError
        except (ValueError, TypeError, AttributeError):
            raise ValidationEvidenceVerificationError("run_id must be a canonical UUID.") from None

        if self.output_root.is_symlink() or not self.output_root.is_dir():
            raise ValidationEvidenceVerificationError("The validation evidence directory is missing or unsafe.")
        run_directory = self.output_root / run_id
        if run_directory.is_symlink() or not run_directory.is_dir():
            raise ValidationEvidenceVerificationError("The requested validation run directory is missing or unsafe.")

        manifest_path = run_directory / "manifest.json"
        raw_manifest = self._read_regular_file(
            manifest_path,
            max_bytes=_MAX_MANIFEST_BYTES,
            label="The validation manifest",
        )
        manifest = self._load_canonical_manifest(raw_manifest)
        if set(manifest) != _TOP_LEVEL_KEYS or manifest.get("evidence_schema") != "operator-validation-evidence-v1":
            raise ValidationEvidenceVerificationError("The manifest schema or top-level fields are unsupported.")
        if manifest.get("run_id") != run_id:
            raise ValidationEvidenceVerificationError("The manifest run identifier does not match its directory.")
        self._validate_timestamp(manifest.get("recorded_at_utc"), "recorded-at")

        source = manifest.get("source")
        execution = manifest.get("execution")
        junit = manifest.get("junit")
        checkout = manifest.get("checkout_after_test")
        if (
            not isinstance(source, dict)
            or set(source) != _SOURCE_KEYS
            or not isinstance(execution, dict)
            or set(execution) != _EXECUTION_KEYS
            or not isinstance(junit, dict)
            or set(junit) != _JUNIT_KEYS
            or not isinstance(checkout, dict)
            or set(checkout) != _CHECKOUT_KEYS
        ):
            raise ValidationEvidenceVerificationError("The manifest contains missing or unexpected evidence fields.")

        branch = source.get("branch")
        source_sha = source.get("commit_sha")
        parent_sha = source.get("first_parent_sha")
        if (
            not isinstance(branch, str)
            or not _BRANCH_RE.fullmatch(branch)
            or not isinstance(source_sha, str)
            or not _SHA_RE.fullmatch(source_sha)
            or not isinstance(parent_sha, str)
            or not _SHA_RE.fullmatch(parent_sha)
        ):
            raise ValidationEvidenceVerificationError("The pinned source identity is malformed.")

        diff_relative = f"{_OUTPUT_DIRECTORY}/{run_id}/source-diff.patch"
        log_relative = f"{_OUTPUT_DIRECTORY}/{run_id}/stdout.log"
        junit_relative = f"{_OUTPUT_DIRECTORY}/{run_id}/junit.xml"
        if source.get("diff_path") != diff_relative or execution.get("log_path") != log_relative or junit.get("path") != junit_relative:
            raise ValidationEvidenceVerificationError("An evidence path does not match the fixed run directory.")

        # Confirm the immutable commit and its first parent directly from Git objects.
        actual_parent = self._git("rev-parse", "--verify", f"{source_sha}^")
        if actual_parent.decode("ascii", "strict").strip() != parent_sha:
            raise ValidationEvidenceVerificationError("The recorded first parent does not match the pinned Git commit.")
        self._git("cat-file", "-e", f"{source_sha}^{{commit}}", max_output_bytes=1024)

        diff_bytes = self._read_regular_file(
            run_directory / "source-diff.patch",
            max_bytes=_MAX_DIFF_BYTES,
            label="The source diff",
        )
        self._hash_and_size(diff_bytes, source.get("diff_sha256"), source.get("diff_size_bytes"), "Source diff")
        actual_diff = self._git(
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-renames",
            "--binary",
            parent_sha,
            source_sha,
            "--",
        )
        if actual_diff != diff_bytes:
            raise ValidationEvidenceVerificationError("The saved source diff does not match the exact Git commit diff.")

        log_bytes = self._read_regular_file(
            run_directory / "stdout.log",
            max_bytes=_MAX_LOG_BYTES,
            label="The pytest process log",
        )
        self._hash_and_size(log_bytes, execution.get("log_sha256"), execution.get("log_size_bytes"), "Process log")

        expected_junit_path = run_directory / "junit.xml"
        recorded_command = execution.get("command")
        self._validate_fixed_command(
            recorded_command,
            python_executable=execution.get("python_executable"),
            run_junit_path=expected_junit_path,
            recorded_junit_path=junit.get("path"),
        )

        version = execution.get("python_version")
        pytest_version = execution.get("pytest_version")
        platform_value = execution.get("platform")
        if (
            not isinstance(version, str)
            or not version
            or len(version) > 64
            or not isinstance(pytest_version, str)
            or not pytest_version.startswith("pytest ")
            or len(pytest_version) > 512
            or not isinstance(platform_value, str)
            or not platform_value
            or len(platform_value) > 512
        ):
            raise ValidationEvidenceVerificationError("The recorded runtime identity is malformed.")

        started_at = self._validate_timestamp(execution.get("started_at_utc"), "start")
        finished_at = self._validate_timestamp(execution.get("finished_at_utc"), "finish")
        recorded_at = self._validate_timestamp(manifest.get("recorded_at_utc"), "recorded-at")
        duration = execution.get("duration_seconds")
        timeout = execution.get("timeout_seconds")
        exit_code = execution.get("exit_code")
        timed_out = execution.get("timed_out")
        output_limit = execution.get("output_limit_reached")
        capture_incomplete = execution.get("output_capture_incomplete")
        if (
            isinstance(duration, bool)
            or not isinstance(duration, (int, float))
            or duration < 0
            or duration > 3600
            or isinstance(timeout, bool)
            or not isinstance(timeout, int)
            or not 1 <= timeout <= 600
            or isinstance(exit_code, bool)
            or not isinstance(exit_code, int)
            or not isinstance(timed_out, bool)
            or not isinstance(output_limit, bool)
            or not isinstance(capture_incomplete, bool)
            or finished_at < started_at
            or recorded_at < finished_at
        ):
            raise ValidationEvidenceVerificationError("The recorded process timing or outcome fields are invalid.")
        elapsed = (finished_at - started_at).total_seconds()
        if abs(elapsed - float(duration)) > 2.0:
            raise ValidationEvidenceVerificationError("The recorded process duration does not match its timestamps.")

        junit_bytes: bytes | None = None
        counts: dict[str, int] | None = None
        junit_error = junit.get("error")
        junit_sha = junit.get("sha256")
        junit_size = junit.get("size_bytes")
        if expected_junit_path.exists() or expected_junit_path.is_symlink():
            junit_bytes = self._read_regular_file(
                expected_junit_path,
                max_bytes=_MAX_JUNIT_BYTES,
                label="The JUnit report",
            )
            self._hash_and_size(junit_bytes, junit_sha, junit_size, "JUnit report")
            try:
                counts = self._parse_junit(junit_bytes)
            except ValidationEvidenceVerificationError:
                if not isinstance(junit_error, str) or not junit_error:
                    raise
        else:
            if junit_sha is not None or junit_size is not None or not isinstance(junit_error, str) or not junit_error:
                raise ValidationEvidenceVerificationError("Missing JUnit report metadata is inconsistent.")

        recorded_counts = junit.get("counts")
        if counts is not None:
            if recorded_counts != counts or junit_error is not None:
                raise ValidationEvidenceVerificationError("The JUnit counts or error metadata do not match the report.")
        elif recorded_counts is not None:
            raise ValidationEvidenceVerificationError("The manifest claims test counts without a valid JUnit report.")

        for key in _CHECKOUT_KEYS:
            if not isinstance(checkout.get(key), bool):
                raise ValidationEvidenceVerificationError("The post-test checkout result contains invalid flags.")

        # The verifier checks current Git objects, not mutable working-tree state; source diff is commit-derived.
        expected_status = "incomplete" if (
            timed_out or output_limit or capture_incomplete or counts is None
        ) else (
            "passed" if (
                exit_code == 0
                and counts["failures"] == 0
                and counts["errors"] == 0
                and counts["passed"] > 0
                and all(checkout.values())
            ) else "failed"
        )
        if manifest.get("evidence_status") != expected_status:
            raise ValidationEvidenceVerificationError("The recorded evidence status contradicts its process and test evidence.")

        limitations = manifest.get("limitations")
        if not isinstance(limitations, list) or not all(isinstance(item, str) for item in limitations):
            raise ValidationEvidenceVerificationError("The evidence limitations must be a list of strings.")

        verified_files = ["manifest.json", "source-diff.patch", "stdout.log"]
        if junit_bytes is not None:
            verified_files.append("junit.xml")
        return ValidationEvidenceVerification(
            run_id=run_id,
            evidence_status=expected_status,
            verification_status="locally_consistent",
            source_branch=branch,
            source_sha=source_sha,
            test_count=counts["tests"] if counts is not None else None,
            passed_count=counts["passed"] if counts is not None else None,
            failure_count=counts["failures"] if counts is not None else None,
            error_count=counts["errors"] if counts is not None else None,
            skipped_count=counts["skipped"] if counts is not None else None,
            verified_files=tuple(verified_files),
        )
