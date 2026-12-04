from __future__ import annotations

import argparse
import json
import os
import platform
import stat
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal


CheckStatus = Literal["pass", "fail", "unknown"]
_SUPPORTED_ARCHITECTURES = frozenset({"x86_64", "aarch64"})
_REQUIRED_CGROUP_CONTROLLERS = frozenset({"cpu", "memory", "io", "pids"})
_REQUIRED_SECCOMP_ACTIONS = frozenset({"kill_process", "trap", "errno", "trace", "allow"})
_REQUIRED_NAMESPACES = ("mnt", "net", "pid", "user")


@dataclass(frozen=True)
class HostFacts:
    """Read-only observations. None means that a required fact was not verified."""

    system: str
    machine: str
    effective_uid: int | None
    kvm_character_device: bool
    kvm_read_write_access: bool
    cgroup_v2_controllers: frozenset[str]
    seccomp_actions: frozenset[str]
    namespace_handles_present: bool
    firecracker_jailer_pair_verified: bool | None = None
    per_vm_identity_policy_verified: bool | None = None
    default_seccomp_policy_verified: bool | None = None
    kernel_and_microcode_patch_status_verified: bool | None = None
    deny_by_default_egress_verified: bool | None = None
    immutable_guest_image_digest_verified: bool | None = None
    storage_input_output_policy_verified: bool | None = None
    bounded_resource_policy_verified: bool | None = None
    monitoring_and_kill_watchdog_verified: bool | None = None


@dataclass(frozen=True)
class HostCheck:
    key: str
    status: CheckStatus
    required: bool
    detail: str


@dataclass(frozen=True)
class HostQualificationReport:
    checks: tuple[HostCheck, ...]

    @property
    def qualified(self) -> bool:
        return all(not check.required or check.status == "pass" for check in self.checks)

    @property
    def passed(self) -> int:
        return sum(check.status == "pass" for check in self.checks)

    @property
    def failed(self) -> int:
        return sum(check.status == "fail" for check in self.checks)

    @property
    def unknown(self) -> int:
        return sum(check.status == "unknown" for check in self.checks)


def evaluate_host_facts(facts: HostFacts) -> HostQualificationReport:
    """Evaluate facts without changing host state or starting any process."""
    checks: list[HostCheck] = []

    linux = facts.system == "Linux"
    checks.append(
        HostCheck(
            "linux_host",
            "pass" if linux else "fail",
            True,
            "Linux host detected." if linux else "A dedicated Linux host is required.",
        )
    )

    supported_arch = facts.machine.lower() in _SUPPORTED_ARCHITECTURES
    checks.append(
        HostCheck(
            "supported_architecture",
            "pass" if supported_arch else "fail",
            True,
            "Supported Firecracker host architecture detected."
            if supported_arch
            else "Host architecture must be x86_64 or aarch64.",
        )
    )

    non_root = facts.effective_uid is not None and facts.effective_uid != 0
    checks.append(
        HostCheck(
            "unprivileged_probe_identity",
            "pass" if non_root else "fail",
            True,
            "Probe is running as a non-root identity."
            if non_root
            else "Run the probe as a dedicated non-root identity; do not run agents as host root.",
        )
    )

    kvm_ok = facts.kvm_character_device and facts.kvm_read_write_access
    if not facts.kvm_character_device:
        kvm_detail = "/dev/kvm is missing or is not a character device."
    elif not facts.kvm_read_write_access:
        kvm_detail = "/dev/kvm is not accessible for both read and write by this identity."
    else:
        kvm_detail = "/dev/kvm is a character device and is accessible for read/write."
    checks.append(HostCheck("kvm_device", "pass" if kvm_ok else "fail", True, kvm_detail))

    missing_cgroups = sorted(_REQUIRED_CGROUP_CONTROLLERS - facts.cgroup_v2_controllers)
    cgroup_ok = not missing_cgroups
    checks.append(
        HostCheck(
            "cgroup_v2",
            "pass" if cgroup_ok else "fail",
            True,
            "Required cgroup v2 controllers are visible."
            if cgroup_ok
            else "Missing cgroup v2 controllers: " + ", ".join(missing_cgroups) + ".",
        )
    )

    missing_actions = sorted(_REQUIRED_SECCOMP_ACTIONS - facts.seccomp_actions)
    seccomp_ok = not missing_actions
    checks.append(
        HostCheck(
            "seccomp_kernel_support",
            "pass" if seccomp_ok else "fail",
            True,
            "Required seccomp actions are exposed by the kernel."
            if seccomp_ok
            else "Missing seccomp actions: " + ", ".join(missing_actions) + ".",
        )
    )

    checks.append(
        HostCheck(
            "namespace_interfaces",
            "pass" if facts.namespace_handles_present else "fail",
            True,
            "Expected namespace handles are present; this does not prove isolation policy."
            if facts.namespace_handles_present
            else "One or more expected namespace handles are missing.",
        )
    )

    checks.extend(
        (
            _attestation_check(
                "firecracker_jailer_pair",
                facts.firecracker_jailer_pair_verified,
                "Firecracker and its matching Jailer release, binary hashes and trusted paths.",
            ),
            _attestation_check(
                "per_vm_identity_policy",
                facts.per_vm_identity_policy_verified,
                "Unique non-privileged UID/GID and resource scope for each VM.",
            ),
            _attestation_check(
                "default_firecracker_seccomp_policy",
                facts.default_seccomp_policy_verified,
                "Default restrictive Firecracker seccomp filters active without weakening.",
            ),
            _attestation_check(
                "kernel_microcode_patch_status",
                facts.kernel_and_microcode_patch_status_verified,
                "Host and guest kernel plus host microcode patch status.",
            ),
            _attestation_check(
                "deny_by_default_network_egress",
                facts.deny_by_default_egress_verified,
                "Effective host firewall policy and adversarial egress-deny tests.",
            ),
            _attestation_check(
                "immutable_guest_image",
                facts.immutable_guest_image_digest_verified,
                "Pinned, immutable guest kernel and root filesystem image digests.",
            ),
            _attestation_check(
                "storage_input_output_boundary",
                facts.storage_input_output_policy_verified,
                "Immutable source input and separate bounded output-only storage channel.",
            ),
            _attestation_check(
                "bounded_resource_policy",
                facts.bounded_resource_policy_verified,
                "Enforced CPU, memory, process, disk, file-size, log and runtime limits.",
            ),
            _attestation_check(
                "monitoring_and_kill_watchdog",
                facts.monitoring_and_kill_watchdog_verified,
                "Independent host monitoring, hard timeout and out-of-band guest termination.",
            ),
        )
    )
    return HostQualificationReport(tuple(checks))


def _attestation_check(key: str, verified: bool | None, subject: str) -> HostCheck:
    if verified is True:
        return HostCheck(key, "pass", True, subject + " Verified.")
    if verified is False:
        return HostCheck(key, "fail", True, subject + " Failed verification.")
    detail = subject + " Not verified; host qualification remains blocked."
    return HostCheck(key, "unknown", True, detail)


def _read_tokens(path: Path) -> frozenset[str]:
    try:
        with path.open("rb") as stream:
            raw = stream.read(4097)
        if len(raw) > 4096:
            return frozenset()
        return frozenset(raw.decode("utf-8").split())
    except (OSError, UnicodeError):
        return frozenset()


def collect_host_facts(
    root: Path = Path("/"),
    *,
    system: str | None = None,
    machine: str | None = None,
    effective_uid: int | None = None,
) -> HostFacts:
    """Collect bounded read-only host facts. No shell, subprocess, writes or privilege changes."""
    host_system = system if system is not None else platform.system()
    host_machine = machine if machine is not None else platform.machine()
    if effective_uid is None and hasattr(os, "geteuid"):
        try:
            effective_uid = os.geteuid()
        except OSError:
            effective_uid = None

    kvm_path = root / "dev" / "kvm"
    try:
        kvm_character_device = stat.S_ISCHR(kvm_path.lstat().st_mode)
    except OSError:
        kvm_character_device = False
    try:
        kvm_read_write_access = os.access(kvm_path, os.R_OK | os.W_OK)
    except OSError:
        kvm_read_write_access = False

    cgroup_controllers = _read_tokens(root / "sys" / "fs" / "cgroup" / "cgroup.controllers")
    seccomp_actions = _read_tokens(
        root / "proc" / "sys" / "kernel" / "seccomp" / "actions_avail"
    )
    namespace_root = root / "proc" / "self" / "ns"
    namespaces_present = all((namespace_root / name).exists() for name in _REQUIRED_NAMESPACES)

    # These controls cannot be proven by checking file existence or installed binaries.
    # They remain unknown until a separate, authenticated host-attestation contract exists.
    return HostFacts(
        system=host_system,
        machine=host_machine,
        effective_uid=effective_uid,
        kvm_character_device=kvm_character_device,
        kvm_read_write_access=kvm_read_write_access,
        cgroup_v2_controllers=cgroup_controllers,
        seccomp_actions=seccomp_actions,
        namespace_handles_present=namespaces_present,
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-ecosystem-sandbox-host-check",
        description=(
            "Read-only Firecracker host capability preflight. This command never installs, "
            "starts, configures or executes a sandbox."
        ),
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print a machine-readable report without host paths or sensitive values.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    report = evaluate_host_facts(collect_host_facts())
    if args.json:
        print(
            json.dumps(
                {
                    "qualified": report.qualified,
                    "passed": report.passed,
                    "failed": report.failed,
                    "unknown": report.unknown,
                    "checks": [asdict(check) for check in report.checks],
                },
                sort_keys=True,
            )
        )
    else:
        print("Firecracker host qualification (read-only preflight)")
        print(f"Qualified: {'YES' if report.qualified else 'NO'}")
        print(
            f"Checks: {report.passed} passed, {report.failed} failed, "
            f"{report.unknown} unverified"
        )
        for check in report.checks:
            print(f"[{check.status.upper()}] {check.key}: {check.detail}")
        if not report.qualified:
            print("No sandbox was started or configured. Code execution remains disabled.")
    return 0 if report.qualified else 1


if __name__ == "__main__":
    raise SystemExit(main())
