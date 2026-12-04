from __future__ import annotations

import json

from ai_company import sandbox_host_qualification as qualification


def _facts(**changes):
    values = {
        "system": "Linux",
        "machine": "x86_64",
        "effective_uid": 10001,
        "kvm_character_device": True,
        "kvm_read_write_access": True,
        "cgroup_v2_controllers": frozenset({"cpu", "memory", "io", "pids"}),
        "seccomp_actions": frozenset(
            {"kill_process", "trap", "errno", "trace", "allow"}
        ),
        "namespace_handles_present": True,
        "firecracker_jailer_pair_verified": True,
        "per_vm_identity_policy_verified": True,
        "default_seccomp_policy_verified": True,
        "kernel_and_microcode_patch_status_verified": True,
        "deny_by_default_egress_verified": True,
        "immutable_guest_image_digest_verified": True,
        "storage_input_output_policy_verified": True,
        "bounded_resource_policy_verified": True,
        "monitoring_and_kill_watchdog_verified": True,
    }
    values.update(changes)
    return qualification.HostFacts(**values)


def test_fully_attested_host_facts_are_required_for_qualification():
    report = qualification.evaluate_host_facts(_facts())

    assert report.qualified is True
    assert report.failed == 0
    assert report.unknown == 0


def test_missing_security_attestations_keep_host_unqualified():
    facts = _facts(
        firecracker_jailer_pair_verified=None,
        per_vm_identity_policy_verified=None,
        default_seccomp_policy_verified=None,
        kernel_and_microcode_patch_status_verified=None,
        deny_by_default_egress_verified=None,
        immutable_guest_image_digest_verified=None,
        storage_input_output_policy_verified=None,
        bounded_resource_policy_verified=None,
        monitoring_and_kill_watchdog_verified=None,
    )

    report = qualification.evaluate_host_facts(facts)

    assert report.qualified is False
    assert report.unknown == 9
    assert all(
        check.status == "unknown"
        for check in report.checks
        if check.key in {
            "firecracker_jailer_pair",
            "per_vm_identity_policy",
            "default_firecracker_seccomp_policy",
            "kernel_microcode_patch_status",
            "deny_by_default_network_egress",
            "immutable_guest_image",
            "storage_input_output_boundary",
            "bounded_resource_policy",
            "monitoring_and_kill_watchdog",
        }
    )


def test_host_rejects_non_linux_unsupported_architecture_and_root():
    report = qualification.evaluate_host_facts(
        _facts(system="Windows", machine="AMD64", effective_uid=0)
    )

    failed = {check.key for check in report.checks if check.status == "fail"}
    assert report.qualified is False
    assert {"linux_host", "supported_architecture", "unprivileged_probe_identity"} <= failed


def test_missing_kvm_cgroup_or_seccomp_capabilities_fail_closed():
    report = qualification.evaluate_host_facts(
        _facts(
            kvm_character_device=False,
            kvm_read_write_access=False,
            cgroup_v2_controllers=frozenset({"cpu", "pids"}),
            seccomp_actions=frozenset({"allow", "errno"}),
        )
    )

    failures = {check.key: check.detail for check in report.checks if check.status == "fail"}
    assert "kvm_device" in failures
    assert "cgroup_v2" in failures
    assert "seccomp_kernel_support" in failures
    assert "memory" in failures["cgroup_v2"]
    assert "trap" in failures["seccomp_kernel_support"]


def test_failed_security_attestation_is_not_reported_as_unknown():
    report = qualification.evaluate_host_facts(
        _facts(deny_by_default_egress_verified=False)
    )

    check = next(
        item for item in report.checks if item.key == "deny_by_default_network_egress"
    )
    assert check.status == "fail"
    assert report.qualified is False


def test_collect_host_facts_is_read_only_and_does_not_infer_unseen_controls(tmp_path):
    cgroup = tmp_path / "sys" / "fs" / "cgroup"
    seccomp = tmp_path / "proc" / "sys" / "kernel" / "seccomp"
    namespaces = tmp_path / "proc" / "self" / "ns"
    cgroup.mkdir(parents=True)
    seccomp.mkdir(parents=True)
    namespaces.mkdir(parents=True)
    (cgroup / "cgroup.controllers").write_text("cpu memory io pids", encoding="utf-8")
    (seccomp / "actions_avail").write_text(
        "kill_process trap errno trace allow", encoding="utf-8"
    )
    for name in ("mnt", "net", "pid", "user"):
        (namespaces / name).write_text("fixture", encoding="utf-8")

    before = sorted(str(path.relative_to(tmp_path)) for path in tmp_path.rglob("*"))
    facts = qualification.collect_host_facts(
        tmp_path,
        system="Linux",
        machine="x86_64",
        effective_uid=10001,
    )
    after = sorted(str(path.relative_to(tmp_path)) for path in tmp_path.rglob("*"))

    assert before == after
    assert facts.cgroup_v2_controllers == {"cpu", "memory", "io", "pids"}
    assert facts.seccomp_actions == {"kill_process", "trap", "errno", "trace", "allow"}
    assert facts.namespace_handles_present is True
    assert facts.kvm_character_device is False
    assert facts.firecracker_jailer_pair_verified is None
    assert facts.deny_by_default_egress_verified is None
    assert qualification.evaluate_host_facts(facts).qualified is False


def test_token_reader_rejects_oversized_proc_values(tmp_path):
    source = tmp_path / "actions_avail"
    source.write_bytes(b"allow " + b"x" * 4096)

    assert qualification._read_tokens(source) == frozenset()


def test_json_cli_is_sanitized_and_returns_nonzero_until_fully_attested(monkeypatch, capsys):
    monkeypatch.setattr(
        qualification,
        "collect_host_facts",
        lambda: _facts(
            firecracker_jailer_pair_verified=None,
            per_vm_identity_policy_verified=None,
            default_seccomp_policy_verified=None,
            kernel_and_microcode_patch_status_verified=None,
            deny_by_default_egress_verified=None,
            immutable_guest_image_digest_verified=None,
            storage_input_output_policy_verified=None,
            bounded_resource_policy_verified=None,
            monitoring_and_kill_watchdog_verified=None,
        ),
    )

    exit_code = qualification.main(["--json"])

    output = json.loads(capsys.readouterr().out)
    assert exit_code == 1
    assert output["qualified"] is False
    assert output["unknown"] == 9
    assert "path" not in output
    assert "credential" not in output
