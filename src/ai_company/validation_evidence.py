from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import stat
import subprocess
import sys
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")
_MAX_LOG_BYTES = 1024 * 1024
_MAX_DIFF_BYTES = 2 * 1024 * 1024
_MAX_JUNIT_BYTES = 2 * 1024 * 1024
_DEFAULT_TIMEOUT_SECONDS = 300
_MAX_TIMEOUT_SECONDS = 600
_OUTPUT_DIRECTORY = ".agent-validation"


class ValidationEvidenceError(RuntimeError):
    """A source-pinned operator validation run could not be recorded safely."""


@dataclass(frozen=True, slots=True)
class ValidationEvidenceResult:
    """A local receipt describing one operator-invoked pytest run."""

    run_id: str
    status: str
    evidence_directory: str
    manifest_path: str
    pytest_exit_code: int | None
    tests: int | None
    passed: int | None
    failures: int | None
    errors: int | None
    skipped: int | None


class LocalValidationEvidenceRunner:
    """Run only the repository's fixed pytest suite and persist bounded local evidence.

    This is a deliberately separate operator command. The agent runtime and reviewer do
    not receive this runner or a tool that can invoke it. It is not an OS sandbox: pytest
    executes repository test code as the current user, so the operator must trust the
    pinned checkout before invoking it.
    """

    def __init__(self, repository_root: str | Path) -> None:
        try:
            root = Path(repository_root).expanduser().resolve(strict=True)
        except (OSError, RuntimeError):
            raise ValueError("repository_root must be an existing directory.") from None
        if not root.is_dir():
            raise ValueError("repository_root must be an existing directory.")
        output_root = root / _OUTPUT_DIRECTORY
        if output_root.is_symlink():
            raise ValueError("The validation evidence directory cannot be a symbolic link.")
        self.repository_root = root
        self.output_root = output_root

    @staticmethod
    def _run_bounded(
        argv: list[str],
        *,
        cwd: Path,
        env: dict[str, str],
        timeout_seconds: float,
        max_output_bytes: int,
    ) -> tuple[bytes, int | None, bool, bool, bool]:
        """Run without a shell while enforcing time and captured-output limits."""
        try:
            process = subprocess.Popen(
                argv,
                cwd=str(cwd),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                shell=False,
            )
        except OSError:
            raise ValidationEvidenceError("A required local validation process could not start.") from None

        captured = bytearray()
        output_limit_reached = threading.Event()

        def drain_output() -> None:
            stream = process.stdout
            if stream is None:
                return
            while True:
                try:
                    chunk = stream.read(8192)
                except (OSError, ValueError):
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

        reader = threading.Thread(target=drain_output, name="validation-output-reader", daemon=True)
        reader.start()
        deadline = time.monotonic() + timeout_seconds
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
        capture_incomplete = reader.is_alive()
        if capture_incomplete and process.stdout is not None:
            try:
                process.stdout.close()
            except OSError:
                pass
            reader.join(timeout=1)

        return bytes(captured), return_code, timed_out, output_limit_reached.is_set(), capture_incomplete

    @staticmethod
    def _process_environment(home: Path, temporary: Path) -> dict[str, str]:
        """Keep secrets, proxy settings, user Python paths and plugin hooks out of pytest."""
        allowed = (
            "PATH",
            "SYSTEMROOT",
            "WINDIR",
            "PATHEXT",
            "COMSPEC",
            "LANG",
            "LC_ALL",
            "LC_CTYPE",
        )
        environment = {key: os.environ[key] for key in allowed if key in os.environ}
        environment.update(
            {
                "HOME": str(home),
                "USERPROFILE": str(home),
                "TEMP": str(temporary),
                "TMP": str(temporary),
                "TMPDIR": str(temporary),
                "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONNOUSERSITE": "1",
            }
        )
        return environment

    @staticmethod
    def _write_exclusive(path: Path, content: bytes) -> None:
        flags = (
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_BINARY", 0)
        )
        try:
            descriptor = os.open(str(path), flags, 0o600)
        except OSError:
            raise ValidationEvidenceError("A validation evidence file could not be created exclusively.") from None
        try:
            with os.fdopen(descriptor, "wb") as stream:
                descriptor = -1
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
        except OSError:
            try:
                if path.exists() and not path.is_symlink():
                    path.unlink()
            except OSError:
                pass
            raise ValidationEvidenceError("A validation evidence file could not be written completely.") from None
        finally:
            if descriptor >= 0:
                os.close(descriptor)

    @staticmethod
    def _read_regular_file(path: Path, *, max_bytes: int) -> bytes:
        if path.is_symlink():
            raise ValidationEvidenceError("The pytest report cannot be a symbolic link.")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        try:
            descriptor = os.open(str(path), flags)
        except OSError:
            raise ValidationEvidenceError("The pytest JUnit report is missing or cannot be read.") from None
        try:
            details = os.fstat(descriptor)
            if not stat.S_ISREG(details.st_mode) or details.st_size > max_bytes:
                raise ValidationEvidenceError("The pytest JUnit report is not a bounded regular file.")
            with os.fdopen(descriptor, "rb") as stream:
                descriptor = -1
                content = stream.read(max_bytes + 1)
            if len(content) > max_bytes:
                raise ValidationEvidenceError("The pytest JUnit report exceeded its byte limit.")
            return content
        finally:
            if descriptor >= 0:
                os.close(descriptor)

    def _git(self, *args: str, max_output_bytes: int = 64 * 1024) -> bytes:
        environment = self._process_environment(
            self.repository_root,
            self.repository_root,
        )
        output, return_code, timed_out, exceeded, capture_incomplete = self._run_bounded(
            ["git", "-C", str(self.repository_root), *args],
            cwd=self.repository_root,
            env=environment,
            timeout_seconds=20,
            max_output_bytes=max_output_bytes,
        )
        if timed_out or exceeded or capture_incomplete or return_code != 0:
            raise ValidationEvidenceError("The source checkout could not be verified by Git.")
        return output

    def _verify_checkout(self, expected_branch: str, expected_sha: str) -> tuple[str, str, bytes]:
        top_level = Path(
            self._git("rev-parse", "--show-toplevel").decode("utf-8", "strict").strip()
        ).resolve(strict=True)
        if top_level != self.repository_root:
            raise ValidationEvidenceError("The command must run against the exact repository root.")

        branch = self._git("branch", "--show-current").decode("utf-8", "strict").strip()
        source_sha = self._git("rev-parse", "--verify", "HEAD").decode("ascii", "strict").strip()
        if branch != expected_branch or source_sha != expected_sha:
            raise ValidationEvidenceError("The checkout does not match the required branch and full commit SHA.")

        status = self._git("status", "--porcelain=v1", "--untracked-files=all")
        if status:
            raise ValidationEvidenceError("The checkout is not clean; commit or remove local changes before validation.")

        parent_line = self._git("rev-list", "--parents", "-n", "1", "HEAD").decode("ascii", "strict").strip()
        parent_parts = parent_line.split()
        if len(parent_parts) < 2 or parent_parts[0] != expected_sha:
            raise ValidationEvidenceError("The pinned source commit must have a verifiable parent commit.")
        return branch, source_sha, status

    @staticmethod
    def _parse_junit(content: bytes) -> dict[str, int]:
        if b"<!DOCTYPE" in content.upper() or b"<!ENTITY" in content.upper():
            raise ValidationEvidenceError("The pytest JUnit report contains a prohibited XML declaration.")
        try:
            root = ET.fromstring(content)
        except ET.ParseError:
            raise ValidationEvidenceError("The pytest JUnit report is malformed XML.") from None

        suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
        if not suites:
            raise ValidationEvidenceError("The pytest JUnit report has no test-suite summary.")

        totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
        for suite in suites:
            for key in totals:
                raw_value = suite.attrib.get(key)
                if raw_value is None or not raw_value.isdigit():
                    raise ValidationEvidenceError("The pytest JUnit report has incomplete test counts.")
                totals[key] += int(raw_value)
        totals["passed"] = totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"]
        if totals["passed"] < 0:
            raise ValidationEvidenceError("The pytest JUnit report contains inconsistent test counts.")
        return totals

    def run(
        self,
        *,
        expected_branch: str,
        expected_sha: str,
        timeout_seconds: int = _DEFAULT_TIMEOUT_SECONDS,
    ) -> ValidationEvidenceResult:
        """Run the fixed tests/ suite and save source, test and process evidence locally."""
        if not isinstance(expected_branch, str) or not _BRANCH_RE.fullmatch(expected_branch):
            raise ValidationEvidenceError("expected_branch must be a valid Git branch name.")
        if not isinstance(expected_sha, str) or not _SHA_RE.fullmatch(expected_sha):
            raise ValidationEvidenceError("expected_sha must be a full lowercase 40-character Git SHA.")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int):
            raise ValidationEvidenceError("timeout_seconds must be an integer.")
        if not 1 <= timeout_seconds <= _MAX_TIMEOUT_SECONDS:
            raise ValidationEvidenceError(f"timeout_seconds must be between 1 and {_MAX_TIMEOUT_SECONDS}.")

        tests_directory = self.repository_root / "tests"
        if tests_directory.is_symlink() or not tests_directory.is_dir():
            raise ValidationEvidenceError("The fixed tests directory is missing or is not a regular directory.")

        branch, source_sha, _ = self._verify_checkout(expected_branch, expected_sha)
        parent_parts = self._git("rev-list", "--parents", "-n", "1", "HEAD").decode("ascii", "strict").strip().split()
        parent_sha = parent_parts[1]
        diff_bytes = self._git(
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-renames",
            "--binary",
            parent_sha,
            source_sha,
            "--",
            max_output_bytes=_MAX_DIFF_BYTES,
        )

        if self.output_root.is_symlink():
            raise ValidationEvidenceError("The validation evidence directory cannot be a symbolic link.")
        try:
            self.output_root.mkdir(mode=0o700, exist_ok=True)
        except OSError:
            raise ValidationEvidenceError("The local validation evidence directory could not be created.") from None
        if self.output_root.is_symlink() or not self.output_root.is_dir():
            raise ValidationEvidenceError("The local validation evidence path is not a regular directory.")

        run_id = str(uuid.uuid4())
        run_directory = self.output_root / run_id
        try:
            run_directory.mkdir(mode=0o700)
            temporary_directory = run_directory / "tmp"
            home_directory = run_directory / "home"
            temporary_directory.mkdir(mode=0o700)
            home_directory.mkdir(mode=0o700)
        except OSError:
            raise ValidationEvidenceError("A unique validation run directory could not be created.") from None

        relative_directory = f"{_OUTPUT_DIRECTORY}/{run_id}"
        diff_path = run_directory / "source-diff.patch"
        log_path = run_directory / "stdout.log"
        junit_path = run_directory / "junit.xml"
        manifest_path = run_directory / "manifest.json"
        self._write_exclusive(diff_path, diff_bytes)

        environment = self._process_environment(home_directory, temporary_directory)
        version_output, version_code, version_timeout, version_overflow, version_capture_incomplete = self._run_bounded(
            [sys.executable, "-m", "pytest", "--version"],
            cwd=self.repository_root,
            env=environment,
            timeout_seconds=15,
            max_output_bytes=16 * 1024,
        )
        if version_code != 0 or version_timeout or version_overflow or version_capture_incomplete:
            raise ValidationEvidenceError("The local pytest version could not be established.")

        command = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "--junitxml",
            str(junit_path),
            "tests",
        ]
        started_at = datetime.now(timezone.utc)
        start_clock = time.monotonic()
        output, exit_code, timed_out, output_limit_reached, output_capture_incomplete = self._run_bounded(
            command,
            cwd=self.repository_root,
            env=environment,
            timeout_seconds=timeout_seconds,
            max_output_bytes=_MAX_LOG_BYTES,
        )
        duration_seconds = round(time.monotonic() - start_clock, 3)
        finished_at = datetime.now(timezone.utc)
        self._write_exclusive(log_path, output)

        junit_counts: dict[str, int] | None = None
        junit_error: str | None = None
        junit_bytes: bytes | None = None
        try:
            junit_bytes = self._read_regular_file(junit_path, max_bytes=_MAX_JUNIT_BYTES)
            junit_counts = self._parse_junit(junit_bytes)
        except ValidationEvidenceError as exc:
            junit_error = str(exc)

        postflight_ok = True
        postflight: dict[str, bool] = {
            "branch_unchanged": False,
            "head_unchanged": False,
            "working_tree_clean": False,
        }
        try:
            final_branch = self._git("branch", "--show-current").decode("utf-8", "strict").strip()
            final_sha = self._git("rev-parse", "--verify", "HEAD").decode("ascii", "strict").strip()
            final_status = self._git("status", "--porcelain=v1", "--untracked-files=all")
            postflight = {
                "branch_unchanged": final_branch == branch,
                "head_unchanged": final_sha == source_sha,
                "working_tree_clean": not bool(final_status),
            }
            postflight_ok = all(postflight.values())
        except (ValidationEvidenceError, UnicodeDecodeError):
            postflight_ok = False

        report_sha = hashlib.sha256(junit_bytes).hexdigest() if junit_bytes is not None else None
        report_size = len(junit_bytes) if junit_bytes is not None else None
        log_sha = hashlib.sha256(output).hexdigest()
        diff_sha = hashlib.sha256(diff_bytes).hexdigest()
        execution_complete = (
            not timed_out
            and not output_limit_reached
            and not output_capture_incomplete
            and junit_counts is not None
        )
        test_passed = (
            exit_code == 0
            and junit_counts is not None
            and junit_counts["failures"] == 0
            and junit_counts["errors"] == 0
            and junit_counts["passed"] > 0
        )
        if execution_complete and test_passed and postflight_ok:
            evidence_status = "passed"
        elif timed_out or output_limit_reached or output_capture_incomplete or junit_counts is None:
            evidence_status = "incomplete"
        else:
            evidence_status = "failed"

        manifest: dict[str, Any] = {
            "evidence_schema": "operator-validation-evidence-v1",
            "run_id": run_id,
            "recorded_at_utc": finished_at.isoformat(),
            "evidence_status": evidence_status,
            "source": {
                "branch": branch,
                "commit_sha": source_sha,
                "first_parent_sha": parent_sha,
                "diff_path": f"{relative_directory}/source-diff.patch",
                "diff_sha256": diff_sha,
                "diff_size_bytes": len(diff_bytes),
            },
            "execution": {
                "command": command,
                "python_executable": Path(sys.executable).name,
                "python_version": platform.python_version(),
                "platform": platform.platform(),
                "pytest_version": version_output.decode("utf-8", "replace").strip()[:512],
                "started_at_utc": started_at.isoformat(),
                "finished_at_utc": finished_at.isoformat(),
                "duration_seconds": duration_seconds,
                "timeout_seconds": timeout_seconds,
                "exit_code": exit_code,
                "timed_out": timed_out,
                "output_limit_reached": output_limit_reached,
                "output_capture_incomplete": output_capture_incomplete,
                "log_path": f"{relative_directory}/stdout.log",
                "log_sha256": log_sha,
                "log_size_bytes": len(output),
            },
            "junit": {
                "path": f"{relative_directory}/junit.xml",
                "sha256": report_sha,
                "size_bytes": report_size,
                "counts": junit_counts,
                "error": junit_error,
            },
            "checkout_after_test": postflight,
            "limitations": [
                "This report is a local operator execution record, not a digital signature or third-party attestation.",
                "The pytest process runs repository test code as the current operating-system user and is not an OS sandbox.",
                "Tests may have side effects or tamper with local files; inspect the checkout and evidence before relying on this report.",
                "A passing test run does not prove acceptance criteria, factual claims, or external actions.",
            ],
        }
        manifest_bytes = (
            json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n"
        ).encode("utf-8")
        self._write_exclusive(manifest_path, manifest_bytes)

        return ValidationEvidenceResult(
            run_id=run_id,
            status=evidence_status,
            evidence_directory=relative_directory,
            manifest_path=f"{relative_directory}/manifest.json",
            pytest_exit_code=exit_code,
            tests=junit_counts["tests"] if junit_counts is not None else None,
            passed=junit_counts["passed"] if junit_counts is not None else None,
            failures=junit_counts["failures"] if junit_counts is not None else None,
            errors=junit_counts["errors"] if junit_counts is not None else None,
            skipped=junit_counts["skipped"] if junit_counts is not None else None,
        )
