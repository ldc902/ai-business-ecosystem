from __future__ import annotations

import json
import os
import re
import selectors
import signal
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

_IMAGE_DIGEST = re.compile(r"^(?:[A-Za-z0-9][A-Za-z0-9._/:+-]*@)?sha256:[a-f0-9]{64}$")
_CONTAINER_ID = re.compile(r"^[a-f0-9]{12,64}$")
_SOURCE_SHA = re.compile(r"^[a-f0-9]{40}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_MAX_CONTROL_OUTPUT = 4096


class SandboxConfigurationError(ValueError):
    """The sandbox's trusted runtime configuration is invalid."""


class SandboxBlocked(RuntimeError):
    """Proposal validation is not enabled or its prerequisites are unavailable."""


class SandboxLaunchError(RuntimeError):
    """The isolated validator could not be launched or safely cleaned up."""


@dataclass(frozen=True)
class SandboxLimits:
    """Hard bounds passed to the OCI runtime for one validator container."""

    memory_bytes: int = 1_073_741_824
    cpu_count: float = 1.0
    pids_limit: int = 64
    nofile_limit: int = 1024
    tmpfs_bytes: int = 67_108_864
    step_timeout_seconds: float = 120.0
    output_bytes_per_step: int = 262_144
    control_timeout_seconds: float = 10.0

    def __post_init__(self) -> None:
        integer_limits = {
            "memory_bytes": (self.memory_bytes, 128 * 1024 * 1024, 8 * 1024**3),
            "pids_limit": (self.pids_limit, 16, 512),
            "nofile_limit": (self.nofile_limit, 64, 8192),
            "tmpfs_bytes": (self.tmpfs_bytes, 4 * 1024**2, 512 * 1024**2),
            "output_bytes_per_step": (self.output_bytes_per_step, 1024, 4 * 1024**2),
        }
        for name, (value, minimum, maximum) in integer_limits.items():
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not minimum <= value <= maximum
            ):
                raise SandboxConfigurationError(f"{name} must be between {minimum} and {maximum}.")
        if (
            isinstance(self.cpu_count, bool)
            or not isinstance(self.cpu_count, (int, float))
            or not 0.1 <= self.cpu_count <= 4.0
        ):
            raise SandboxConfigurationError("cpu_count must be between 0.1 and 4.0.")
        if (
            isinstance(self.step_timeout_seconds, bool)
            or not isinstance(self.step_timeout_seconds, (int, float))
            or not 1 <= self.step_timeout_seconds <= 600
        ):
            raise SandboxConfigurationError("step_timeout_seconds must be between 1 and 600.")
        if (
            isinstance(self.control_timeout_seconds, bool)
            or not isinstance(self.control_timeout_seconds, (int, float))
            or not 1 <= self.control_timeout_seconds <= 30
        ):
            raise SandboxConfigurationError("control_timeout_seconds must be between 1 and 30.")


@dataclass(frozen=True)
class SandboxConfig:
    """Trusted host configuration; execution and security attestation default off.

    `security_attested` is an explicit deployment gate. It must only be enabled after
    a real OCI runtime and the exact image have passed the Stage 48 security acceptance
    tests on the target host. A fake runtime test is never sufficient evidence.
    """

    runtime_executable: str
    image_ref: str
    enabled: bool = False
    security_attested: bool = False
    validator_version: str = "python-fixed-v1"
    uid: int = 65532
    gid: int = 65532
    limits: SandboxLimits = field(default_factory=SandboxLimits)

    def __post_init__(self) -> None:
        if (
            not isinstance(self.runtime_executable, str)
            or not Path(self.runtime_executable).is_absolute()
        ):
            raise SandboxConfigurationError(
                "runtime_executable must be an absolute executable path."
            )
        if not isinstance(self.image_ref, str) or not _IMAGE_DIGEST.fullmatch(self.image_ref):
            raise SandboxConfigurationError(
                "image_ref must be pinned to an immutable registry digest or a local sha256 image ID."
            )
        if not isinstance(self.enabled, bool) or not isinstance(self.security_attested, bool):
            raise SandboxConfigurationError("enabled and security_attested must be booleans.")
        if not isinstance(self.validator_version, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}", self.validator_version
        ):
            raise SandboxConfigurationError("validator_version is invalid.")
        for name, value in (("uid", self.uid), ("gid", self.gid)):
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 2**31 - 1:
                raise SandboxConfigurationError(f"{name} must be a non-root numeric identity.")
        if not isinstance(self.limits, SandboxLimits):
            raise SandboxConfigurationError("limits must be a SandboxLimits instance.")


@dataclass(frozen=True)
class ValidatorCommand:
    command_id: str
    argv: tuple[str, ...]


# Fixed repository-owned profile. Model output cannot supply commands or arguments.
VALIDATOR_PROFILE: tuple[ValidatorCommand, ...] = (
    ValidatorCommand("compile", ("python", "-m", "compileall", "-q", "src", "tests", "scripts")),
    ValidatorCommand("lint", ("python", "-m", "ruff", "check", "src", "tests", "scripts")),
    ValidatorCommand(
        "format",
        ("python", "-m", "ruff", "format", "--check", "src", "tests", "scripts"),
    ),
    ValidatorCommand("tests", ("python", "-m", "pytest", "-q", "-p", "no:cacheprovider")),
)

# A focused real-runtime acceptance profile. This is only used by the trusted CI
# smoke harness to prove the OCI boundary; proposal validation keeps VALIDATOR_PROFILE
# above and continues to run the complete repository lint/test commands.
_SANDBOX_ACCEPTANCE_PATHS = (
    "src/ai_company/proposal_sandbox.py",
    "src/ai_company/proposal_snapshot.py",
    "src/ai_company/proposal_validation.py",
    "scripts/smoke_test_oci_sandbox.py",
    "tests/_windows_acl.py",
    "tests/test_proposal_sandbox.py",
    "tests/test_proposal_snapshot.py",
    "tests/test_proposal_validation.py",
)
_SANDBOX_ACCEPTANCE_FORMAT_PATHS = (
    "src/ai_company/proposal_sandbox.py",
    "scripts/smoke_test_oci_sandbox.py",
    "tests/test_proposal_sandbox.py",
)
SANDBOX_ACCEPTANCE_PROFILE: tuple[ValidatorCommand, ...] = (
    ValidatorCommand("compile", ("python", "-m", "compileall", "-q", "src", "tests", "scripts")),
    ValidatorCommand(
        "lint",
        ("python", "-m", "ruff", "check", *_SANDBOX_ACCEPTANCE_PATHS),
    ),
    ValidatorCommand(
        "format",
        ("python", "-m", "ruff", "format", "--check", *_SANDBOX_ACCEPTANCE_FORMAT_PATHS),
    ),
    ValidatorCommand(
        "tests",
        (
            "python",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            # Fake OCI executables from test_proposal_sandbox.py require an executable
            # tmp_path; this smoke profile deliberately mounts /tmp with noexec.
            # The fake-runtime unit tests run in the normal Windows/Ubuntu CI matrix.
            "tests/test_proposal_snapshot.py",
            "tests/test_proposal_validation.py",
            "tests/test_proposal_validation_ledger.py",
            "tests/test_proposal_validation_api.py",
            "tests/test_proposal_validation_config.py",
        ),
    ),
)


@dataclass(frozen=True)
class ValidatorStepResult:
    command_id: str
    started_at: str
    finished_at: str
    exit_code: int | None
    timed_out: bool
    output: str
    output_truncated: bool
    cleanup_verified: bool
    failure_code: str | None


@dataclass(frozen=True)
class ValidatorRunResult:
    success: bool
    failure_code: str | None
    image_ref: str
    validator_version: str
    source_sha: str
    manifest_sha256: str
    steps: tuple[ValidatorStepResult, ...]


@dataclass(frozen=True)
class _AttachedResult:
    exit_code: int | None
    output: bytes
    output_truncated: bool
    timed_out: bool


class ProposalSandboxRunner:
    """Fail-closed runner for fixed validation commands in an OCI container.

    The input workspace must already be a disposable, allowlisted snapshot prepared by a
    separate trusted materializer. It is mounted read-only. This class has no copy-back,
    patch-apply, shell-string, provider, or deployment capability.
    """

    def __init__(self, config: SandboxConfig) -> None:
        if not isinstance(config, SandboxConfig):
            raise TypeError("config must be SandboxConfig.")
        self.config = config

    @staticmethod
    def _minimal_environment() -> dict[str, str]:
        return {
            "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "HOME": "/nonexistent",
            "LANG": "C",
            "LC_ALL": "C",
        }

    def _capture_process(
        self,
        argv: tuple[str, ...] | list[str],
        *,
        output_limit: int,
        timeout_seconds: float,
        start_failure_code: str,
    ) -> _AttachedResult:
        try:
            process = subprocess.Popen(
                list(argv),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env=self._minimal_environment(),
                shell=False,
                start_new_session=True,
                bufsize=0,
            )
        except OSError:
            raise SandboxLaunchError(start_failure_code) from None
        if process.stdout is None:
            process.kill()
            process.wait()
            raise SandboxLaunchError(start_failure_code)

        selector = selectors.DefaultSelector()
        selector.register(process.stdout, selectors.EVENT_READ)
        captured = bytearray()
        overflow = False
        timed_out = False
        deadline = time.monotonic() + timeout_seconds
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    timed_out = True
                    break
                events = selector.select(min(0.1, remaining))
                for key, _mask in events:
                    chunk = os.read(key.fileobj.fileno(), 8192)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    available = output_limit - len(captured)
                    if available > 0:
                        captured.extend(chunk[:available])
                    if len(chunk) > available:
                        overflow = True
                if overflow:
                    break
                if process.poll() is not None and not selector.get_map():
                    break
                if process.poll() is not None and not events:
                    # Drain any last bytes before deciding the pipe has closed.
                    continue
            if timed_out or overflow:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    process.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait(timeout=1.0)
            else:
                process.wait(timeout=1.0)
        finally:
            selector.close()
            process.stdout.close()
        return _AttachedResult(
            exit_code=process.returncode,
            output=bytes(captured),
            output_truncated=overflow,
            timed_out=timed_out,
        )

    def _control(self, arguments: tuple[str, ...]) -> bytes:
        result = self._capture_process(
            [self.config.runtime_executable, *arguments],
            output_limit=_MAX_CONTROL_OUTPUT,
            timeout_seconds=self.config.limits.control_timeout_seconds,
            start_failure_code="sandbox_runtime_unavailable",
        )
        if result.timed_out:
            raise SandboxLaunchError("sandbox_runtime_control_timeout")
        if result.output_truncated:
            raise SandboxLaunchError("sandbox_runtime_control_output_exceeded")
        if result.exit_code != 0:
            raise SandboxLaunchError("sandbox_runtime_control_failed")
        return result.output

    def _verify_image(self) -> None:
        if self.config.image_ref.startswith("sha256:"):
            # A local image ID is immutable and supports disposable acceptance images
            # without publishing them to an external registry.
            output = self._control(
                (
                    "image",
                    "inspect",
                    "--format={{.Id}}",
                    self.config.image_ref,
                )
            )
            try:
                image_id = output.decode("utf-8", errors="strict").strip()
            except UnicodeDecodeError:
                raise SandboxLaunchError("sandbox_image_inspect_invalid") from None
            if image_id != self.config.image_ref:
                raise SandboxLaunchError("sandbox_image_digest_mismatch")
            return

        output = self._control(
            (
                "image",
                "inspect",
                "--format={{json .RepoDigests}}",
                self.config.image_ref,
            )
        )
        try:
            repo_digests = json.loads(output.decode("utf-8", errors="strict").strip())
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise SandboxLaunchError("sandbox_image_inspect_invalid") from None
        if not isinstance(repo_digests, list) or self.config.image_ref not in repo_digests:
            raise SandboxLaunchError("sandbox_image_digest_mismatch")


    def _verify_runtime_security(self) -> None:
        """Require host seccomp and mandatory access control before using the runtime."""
        output = self._control(("info", "--format={{json .SecurityOptions}}"))
        try:
            options = json.loads(output.decode("utf-8", errors="strict").strip())
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise SandboxLaunchError("sandbox_runtime_security_info_invalid") from None
        if not isinstance(options, list) or any(not isinstance(item, str) for item in options):
            raise SandboxLaunchError("sandbox_runtime_security_info_invalid")

        normalized = {item.casefold() for item in options}
        seccomp_active = any(
            item.startswith("name=seccomp,") and "unconfined" not in item
            for item in normalized
        )
        mandatory_access_control = any(
            item == "name=apparmor"
            or item == "name=selinux"
            or item.startswith(("name=apparmor,", "name=selinux,"))
            for item in normalized
        )
        if not seccomp_active:
            raise SandboxLaunchError("sandbox_runtime_seccomp_unavailable")
        if not mandatory_access_control:
            raise SandboxLaunchError("sandbox_runtime_mandatory_access_control_unavailable")

    @staticmethod
    def _validate_snapshot(workspace: str | Path, source_sha: str, manifest_sha256: str) -> Path:
        if not isinstance(source_sha, str) or not _SOURCE_SHA.fullmatch(source_sha):
            raise SandboxConfigurationError("source_sha must be a full lowercase Git commit SHA.")
        if not isinstance(manifest_sha256, str) or not _SHA256.fullmatch(manifest_sha256):
            raise SandboxConfigurationError("manifest_sha256 must be a lowercase SHA-256 digest.")
        try:
            raw_path = Path(workspace).expanduser()
            if not raw_path.is_absolute() or raw_path.is_symlink():
                raise SandboxConfigurationError(
                    "workspace must be an absolute, non-symlink directory."
                )
            resolved = raw_path.resolve(strict=True)
        except (OSError, RuntimeError):
            raise SandboxBlocked("sandbox_workspace_unavailable") from None
        if not resolved.is_dir() or resolved == Path("/"):
            raise SandboxConfigurationError("workspace must be a non-root directory.")
        # The container receives no writable bind mount. The host-side materializer is
        # responsible for producing a clean snapshot with no credentials or .git folder.
        return resolved

    def _create_argv(
        self, workspace: Path, command: ValidatorCommand, container_name: str
    ) -> tuple[str, ...]:
        limits = self.config.limits
        mount = f"type=bind,source={workspace},target=/workspace,readonly"
        if "," in str(workspace):
            raise SandboxConfigurationError(
                "workspace paths containing commas are not supported by OCI mount syntax."
            )
        tmpfs = (
            f"/tmp:rw,noexec,nosuid,nodev,size={limits.tmpfs_bytes},"
            f"uid={self.config.uid},gid={self.config.gid}"
        )
        return (
            "create",
            "--name",
            container_name,
            "--label",
            "ai-ecosystem.proposal-validator=true",
            "--network=none",
            "--read-only",
            "--user",
            f"{self.config.uid}:{self.config.gid}",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true",
            "--pids-limit",
            str(limits.pids_limit),
            "--memory",
            str(limits.memory_bytes),
            "--memory-swap",
            str(limits.memory_bytes),
            "--cpus",
            str(limits.cpu_count),
            "--ulimit",
            f"nofile={limits.nofile_limit}:{limits.nofile_limit}",
            "--mount",
            mount,
            "--tmpfs",
            tmpfs,
            "--workdir",
            "/workspace",
            "--env",
            "PATH=/usr/local/bin:/usr/bin:/bin",
            "--env",
            "HOME=/tmp",
            "--env",
            "TMPDIR=/tmp",
            "--env",
            "DATABASE_PATH=/tmp/ai-ecosystem-validation.sqlite3",
            "--env",
            "PYTHONDONTWRITEBYTECODE=1",
            "--env",
            "PYTHONPYCACHEPREFIX=/tmp/pycache",
            "--env",
            "PYTHONNOUSERSITE=1",
            "--env",
            "RUFF_CACHE_DIR=/tmp/ruff-cache",
            "--entrypoint",
            "/usr/local/bin/python",
            self.config.image_ref,
            *command.argv[1:],
        )


    def _verify_container_configuration(self, container_id: str, workspace: Path) -> None:
        """Inspect the created container and fail closed before starting its process."""
        template = (
            '{{printf "network=%s\\nreadonly_root=%t\\nuser=%s\\npids=%d\\n'
            'memory=%d\\nmemory_swap=%d\\nnano_cpus=%d\\n" '
            '.HostConfig.NetworkMode .HostConfig.ReadonlyRootfs .Config.User '
            '.HostConfig.PidsLimit .HostConfig.Memory .HostConfig.MemorySwap '
            '.HostConfig.NanoCpus}}'
            '{{range .HostConfig.CapDrop}}{{printf "cap_drop=%s\\n" .}}{{end}}'
            '{{range .HostConfig.SecurityOpt}}{{printf "security_opt=%s\\n" .}}{{end}}'
            '{{range $path, $options := .HostConfig.Tmpfs}}{{printf "tmpfs=%s|%s\\n" $path $options}}{{end}}'
            '{{range .HostConfig.Ulimits}}{{printf "ulimit=%s|%d|%d\\n" .Name .Soft .Hard}}{{end}}'
            '{{range .Mounts}}{{printf "mount=%s|%s|%s|%t\\n" .Type .Source .Destination .RW}}{{end}}'
        )
        output = self._control(("inspect", f"--format={template}", container_id))
        try:
            rendered = output.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            raise SandboxLaunchError("sandbox_container_inspect_invalid_encoding") from None

        scalar_keys = {
            "network",
            "readonly_root",
            "user",
            "pids",
            "memory",
            "memory_swap",
            "nano_cpus",
        }
        repeated_keys = {"cap_drop", "security_opt", "tmpfs", "ulimit", "mount"}
        scalar_values: dict[str, str] = {}
        repeated_values: dict[str, list[str]] = {key: [] for key in repeated_keys}
        for line in rendered.splitlines():
            if not line.strip():
                continue
            key, separator, value = line.partition("=")
            if not separator:
                raise SandboxLaunchError("sandbox_container_inspect_invalid_separator")
            if key not in scalar_keys and key not in repeated_keys:
                raise SandboxLaunchError("sandbox_container_inspect_unexpected_field")
            if key in scalar_keys:
                if key in scalar_values:
                    raise SandboxLaunchError("sandbox_container_inspect_duplicate_field")
                scalar_values[key] = value
            else:
                repeated_values[key].append(value)

        limits = self.config.limits
        expected_scalars = {
            "network": "none",
            "readonly_root": "true",
            "user": f"{self.config.uid}:{self.config.gid}",
            "pids": str(limits.pids_limit),
            "memory": str(limits.memory_bytes),
            "memory_swap": str(limits.memory_bytes),
            "nano_cpus": str(round(limits.cpu_count * 1_000_000_000)),
        }
        mismatches = [
            f"scalar_{key}"
            for key, expected in expected_scalars.items()
            if scalar_values.get(key) != expected
        ]
        if repeated_values["cap_drop"] != ["ALL"]:
            mismatches.append("cap_drop")
        if repeated_values["security_opt"] != ["no-new-privileges:true"]:
            mismatches.append("security_opt")

        tmpfs_entries = repeated_values["tmpfs"]
        if len(tmpfs_entries) != 1:
            mismatches.append("tmpfs_entry_count")
        else:
            tmpfs_path, separator, tmpfs_options = tmpfs_entries[0].partition("|")
            required_tmpfs_options = {
                "rw",
                "noexec",
                "nosuid",
                "nodev",
                f"size={limits.tmpfs_bytes}",
                f"uid={self.config.uid}",
                f"gid={self.config.gid}",
            }
            if (
                not separator
                or tmpfs_path != "/tmp"
                or not required_tmpfs_options.issubset(set(tmpfs_options.split(",")))
            ):
                mismatches.append("tmpfs_options")

        expected_ulimit = f"nofile|{limits.nofile_limit}|{limits.nofile_limit}"
        if repeated_values["ulimit"] != [expected_ulimit]:
            mismatches.append("ulimit")

        expected_bind = f"bind|{workspace}|/workspace|false"
        workspace_mount_seen = False
        for mount in repeated_values["mount"]:
            parts = mount.split("|")
            if len(parts) != 4:
                raise SandboxLaunchError("sandbox_container_inspect_invalid_mount_shape")
            mount_type, source, destination, writable = parts
            if (
                mount_type == "bind"
                and source == str(workspace)
                and destination == "/workspace"
                and writable == "false"
            ):
                if workspace_mount_seen:
                    mismatches.append("duplicate_workspace_mount")
                workspace_mount_seen = True
            elif mount_type == "tmpfs" and destination == "/tmp" and writable == "true":
                continue
            else:
                mismatches.append("unexpected_mount")
        if not workspace_mount_seen or expected_bind not in repeated_values["mount"]:
            mismatches.append("workspace_mount")

        if mismatches:
            raise SandboxLaunchError(
                "sandbox_container_configuration_mismatch_" + "_".join(mismatches)
            )

    def _attached_start(
        self, container_id: str, output_limit: int, timeout_seconds: float
    ) -> _AttachedResult:
        return self._capture_process(
            [self.config.runtime_executable, "start", "--attach", container_id],
            output_limit=output_limit,
            timeout_seconds=timeout_seconds,
            start_failure_code="sandbox_runtime_start_failed",
        )

    def _cleanup(self, container_name: str, container_id: str | None) -> bool:
        # The generated name is known even if `create` returns malformed output. Query
        # by that name first: filtering by an invalid/untrusted returned ID could falsely
        # report that an orphaned container had disappeared.
        del container_id
        try:
            remaining = self._control(
                ("ps", "--all", "--quiet", "--filter", f"name={container_name}")
            )
            if not remaining.strip():
                return True
            self._control(("rm", "--force", container_name))
            remaining_after_remove = self._control(
                ("ps", "--all", "--quiet", "--filter", f"name={container_name}")
            )
        except SandboxLaunchError:
            return False
        return not remaining_after_remove.strip()

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat(timespec="milliseconds")

    def run_profile(
        self,
        workspace: str | Path,
        *,
        source_sha: str,
        manifest_sha256: str,
        profile: tuple[ValidatorCommand, ...] = VALIDATOR_PROFILE,
    ) -> ValidatorRunResult:
        """Run an allowlisted repository profile; never fall back to host execution."""
        if not isinstance(profile, tuple) or profile not in (
            VALIDATOR_PROFILE,
            SANDBOX_ACCEPTANCE_PROFILE,
        ):
            raise SandboxConfigurationError("validator profile is not repository-allowlisted.")
        snapshot = self._validate_snapshot(workspace, source_sha, manifest_sha256)
        if not self.config.enabled:
            raise SandboxBlocked("sandbox_execution_disabled")
        if not self.config.security_attested:
            raise SandboxBlocked("sandbox_security_not_attested")
        runtime_path = Path(self.config.runtime_executable)
        if not runtime_path.is_file() or not os.access(runtime_path, os.X_OK):
            raise SandboxBlocked("sandbox_runtime_unavailable")
        self._verify_runtime_security()
        self._verify_image()

        step_results: list[ValidatorStepResult] = []
        for command in profile:
            started = self._now()
            container_name = f"ai-ecosystem-validator-{uuid.uuid4().hex}"
            container_id: str | None = None
            exit_code: int | None = None
            timed_out = False
            output = b""
            output_truncated = False
            failure_code: str | None = None
            cleanup_verified = False
            try:
                created = self._control(self._create_argv(snapshot, command, container_name))
                candidate_id = created.decode("ascii", errors="strict").strip()
                if not _CONTAINER_ID.fullmatch(candidate_id):
                    raise SandboxLaunchError("sandbox_container_id_invalid")
                container_id = candidate_id
                self._verify_container_configuration(container_id, snapshot)
                attached = self._attached_start(
                    container_id,
                    self.config.limits.output_bytes_per_step,
                    self.config.limits.step_timeout_seconds,
                )
                exit_code = attached.exit_code
                output = attached.output
                output_truncated = attached.output_truncated
                timed_out = attached.timed_out
                if timed_out:
                    failure_code = "sandbox_step_timeout"
                elif output_truncated:
                    failure_code = "sandbox_output_limit_exceeded"
                elif exit_code != 0:
                    failure_code = "validator_command_failed"
            except SandboxLaunchError as exc:
                failure_code = str(exc)
            except (UnicodeDecodeError, OSError, subprocess.SubprocessError):
                failure_code = "sandbox_launch_failed"
            finally:
                cleanup_verified = self._cleanup(container_name, container_id)

            finished = self._now()
            if not cleanup_verified:
                failure_code = "sandbox_cleanup_unverified"
            step_results.append(
                ValidatorStepResult(
                    command_id=command.command_id,
                    started_at=started,
                    finished_at=finished,
                    exit_code=exit_code,
                    timed_out=timed_out,
                    output=output.decode("utf-8", errors="replace"),
                    output_truncated=output_truncated,
                    cleanup_verified=cleanup_verified,
                    failure_code=failure_code,
                )
            )
            if failure_code is not None:
                return ValidatorRunResult(
                    success=False,
                    failure_code=failure_code,
                    image_ref=self.config.image_ref,
                    validator_version=self.config.validator_version,
                    source_sha=source_sha,
                    manifest_sha256=manifest_sha256,
                    steps=tuple(step_results),
                )

        return ValidatorRunResult(
            success=True,
            failure_code=None,
            image_ref=self.config.image_ref,
            validator_version=self.config.validator_version,
            source_sha=source_sha,
            manifest_sha256=manifest_sha256,
            steps=tuple(step_results),
        )
