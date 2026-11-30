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
from datetime import datetime, timezone
from pathlib import Path


_IMAGE_DIGEST = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:+-]*@sha256:[a-f0-9]{64}$")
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
                raise SandboxConfigurationError(
                    f"{name} must be between {minimum} and {maximum}."
                )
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
            or not Path(self.runtime_executable).is_