from __future__ import annotations

import json
from pathlib import Path

import pytest

from ai_company.proposal_sandbox import (
    SANDBOX_ACCEPTANCE_PROFILE,
    VALIDATOR_PROFILE,
    ProposalSandboxRunner,
    SandboxBlocked,
    SandboxConfig,
    SandboxConfigurationError,
    SandboxLaunchError,
    SandboxLimits,
    ValidatorCommand,
)

IMAGE_REF = "registry.example.test/ai-validator@sha256:" + "a" * 64
LOCAL_IMAGE_ID = "sha256:" + "f" * 64
SOURCE_SHA = "b" * 40
MANIFEST_SHA = "c" * 64
CONTAINER_ID = "d" * 64


def fake_runtime(tmp_path: Path, *, mode: str = "normal") -> tuple[Path, Path]:
    state_path = tmp_path / "runtime-state.json"
    script_path = tmp_path / "fake-oci-runtime"
    script = f"""#!/usr/bin/python3
import json
import os
import pathlib
import sys
import time

state_path = pathlib.Path({str(state_path)!r})
mode = {mode!r}
try:
    state = json.loads(state_path.read_text(encoding="utf-8"))
except FileNotFoundError:
    state = {{"calls": [], "removed": [], "containers": {{}}, "mounts": {{}}}}
args = sys.argv[1:]
state["calls"].append(args)
state_path.write_text(json.dumps(state), encoding="utf-8")
if args[:2] == ["info", "--format={{{{json .SecurityOptions}}}}"]:
    if mode == "runtime_seccomp_unconfined":
        print(json.dumps(["name=apparmor", "name=seccomp,profile=unconfined", "name=cgroupns"]))
    elif mode == "runtime_mac_missing":
        print(json.dumps(["name=seccomp,profile=builtin", "name=cgroupns"]))
    else:
        print(json.dumps(["name=apparmor", "name=seccomp,profile=builtin", "name=cgroupns"]))
elif args[:2] == ["image", "inspect"]:
    state["runtime_environment"] = sorted(os.environ)
    state_path.write_text(json.dumps(state), encoding="utf-8")
    if args[2:3] == ["--format={{{{.Id}}}}"]:
        image_id = "sha256:" + "e" * 64 if mode == "local_image_id_mismatch" else {LOCAL_IMAGE_ID!r}
        print(image_id)
    elif mode == "control_output_overflow":
        print("X" * 8192)
    elif mode == "control_timeout":
        time.sleep(2.0)
    elif mode == "image_mismatch":
        print(json.dumps(["registry.example.test/ai-validator@sha256:" + "e" * 64]))
    else:
        print(json.dumps([{IMAGE_REF!r}]))
elif args and args[0] == "create":
    if mode == "create_failure":
        sys.exit(1)
    name = args[args.index("--name") + 1]
    container_id = "invalid-id" if mode == "malformed_container_id" else format(
        len(state["containers"]) + 1, "064x"
    )
    state["containers"][name] = container_id
    mount = args[args.index("--mount") + 1]
    state["mounts"][name] = next(part[7:] for part in mount.split(",") if part.startswith("source="))
    state_path.write_text(json.dumps(state), encoding="utf-8")
    print(container_id)
elif args and args[0] == "inspect":
    container_id = args[-1]
    name = next((key for key, value in state["containers"].items() if value == container_id), None)
    if name is None:
        sys.exit(3)
    network = "bridge" if mode == "container_config_mismatch" else "none"
    print(json.dumps({
        "host_config": {
            "NetworkMode": network,
            "ReadonlyRootfs": True,
            "PidsLimit": 64,
            "Memory": 1073741824,
            "MemorySwap": 1073741824,
            "NanoCpus": 1000000000,
            "Privileged": False,
            "CapDrop": ["ALL"],
            "CapAdd": [],
            "SecurityOpt": ["no-new-privileges:true"],
            "Tmpfs": {"/tmp": "rw,noexec,nosuid,nodev,size=67108864,uid=65532,gid=65532"},
            "Ulimits": [{"Name": "nofile", "Soft": 1024, "Hard": 1024}],
        },
        "user": "65532:65532",
        "mounts": [{
            "Type": "bind",
            "Source": state["mounts"][name],
            "Destination": "/workspace",
            "RW": False,
        }],
    }))
elif args[:2] == ["start", "--attach"]:
    if mode == "timeout":
        time.sleep(2.0)
    elif mode == "output_overflow":
        sys.stdout.write("X" * 4096)
        sys.stdout.flush()
    else:
        print("validator output")
    if mode == "command_failure":
        sys.exit(7)
elif args and args[0] == "rm":
    if mode == "cleanup_failure":
        sys.exit(1)
    removed_name = args[-1]
    state["removed"].append(removed_name)
    state["containers"].pop(removed_name, None)
    state_path.write_text(json.dumps(state), encoding="utf-8")
elif args and args[0] == "ps":
    container_name = args[-1].split("=", 1)[1]
    if container_name in state["containers"]:
        print(state["containers"][container_name])
    elif mode == "cleanup_visible":
        print({CONTAINER_ID!r})
else:
    sys.exit(2)
"""
    script_path.write_text(script, encoding="utf-8")
    script_path.chmod(0o755)
    return script_path, state_path


def config(runtime: Path, **overrides) -> SandboxConfig:
    arguments = {
        "runtime_executable": str(runtime),
        "image_ref": IMAGE_REF,
        "enabled": True,
        "security_attested": True,
    }
    arguments.update(overrides)
    return SandboxConfig(**arguments)


def workspace(tmp_path: Path) -> Path:
    path = tmp_path / "disposable-snapshot"
    path.mkdir()
    (path / "src").mkdir()
    (path / "src" / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
    return path


def read_state(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_execution_is_disabled_by_default_and_never_falls_back_to_host(tmp_path):
    runtime, state = fake_runtime(tmp_path)
    runner = ProposalSandboxRunner(config(runtime, enabled=False))

    with pytest.raises(SandboxBlocked, match="sandbox_execution_disabled"):
        runner.run_profile(workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA)

    assert not state.exists()


def test_security_attestation_is_required_even_when_enabled(tmp_path):
    runtime, state = fake_runtime(tmp_path)
    runner = ProposalSandboxRunner(config(runtime, security_attested=False))

    with pytest.raises(SandboxBlocked, match="sandbox_security_not_attested"):
        runner.run_profile(workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA)

    assert not state.exists()


def test_image_reference_must_be_pinned_to_immutable_sha256(tmp_path):
    runtime, _state = fake_runtime(tmp_path)

    with pytest.raises(SandboxConfigurationError, match="immutable"):
        SandboxConfig(runtime_executable=str(runtime), image_ref="python:3.13", enabled=True)


def test_local_image_id_must_be_a_full_sha256_digest(tmp_path):
    runtime, _state = fake_runtime(tmp_path)
    SandboxConfig(runtime_executable=str(runtime), image_ref=LOCAL_IMAGE_ID, enabled=True)

    with pytest.raises(SandboxConfigurationError, match="immutable"):
        SandboxConfig(
            runtime_executable=str(runtime),
            image_ref="sha256:short",
            enabled=True,
        )


def test_runner_verifies_a_local_image_id_before_container_creation(tmp_path):
    runtime, state_path = fake_runtime(tmp_path)
    runner = ProposalSandboxRunner(config(runtime, image_ref=LOCAL_IMAGE_ID))

    result = runner.run_profile(
        workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA
    )

    assert result.success is True
    state = read_state(state_path)
    inspect = next(call for call in state["calls"] if call[:2] == ["image", "inspect"])
    assert inspect == ["image", "inspect", "--format={{.Id}}", LOCAL_IMAGE_ID]
    assert len([call for call in state["calls"] if call and call[0] == "create"]) == 4


def test_local_image_id_mismatch_fails_before_container_creation(tmp_path):
    runtime, state_path = fake_runtime(tmp_path, mode="local_image_id_mismatch")
    runner = ProposalSandboxRunner(config(runtime, image_ref=LOCAL_IMAGE_ID))

    with pytest.raises(SandboxLaunchError, match="sandbox_image_digest_mismatch"):
        runner.run_profile(workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA)

    state = read_state(state_path)
    assert not any(call and call[0] == "create" for call in state["calls"])


def test_resource_limits_reject_unbounded_or_invalid_values():
    with pytest.raises(SandboxConfigurationError, match="memory_bytes"):
        SandboxLimits(memory_bytes=0)
    with pytest.raises(SandboxConfigurationError, match="pids_limit"):
        SandboxLimits(pids_limit=100_000)
    with pytest.raises(SandboxConfigurationError, match="step_timeout_seconds"):
        SandboxLimits(step_timeout_seconds=3600)


def test_fixed_validator_profile_contains_only_repository_owned_commands():
    assert [command.command_id for command in VALIDATOR_PROFILE] == [
        "compile",
        "lint",
        "format",
        "tests",
    ]
    assert all(isinstance(command.argv, tuple) for command in VALIDATOR_PROFILE)
    assert all(command.argv[0] == "python" for command in VALIDATOR_PROFILE)
    assert all("shell" not in command.argv for command in VALIDATOR_PROFILE)


def test_runner_executes_the_repository_owned_acceptance_profile(tmp_path):
    runtime, state_path = fake_runtime(tmp_path)
    runner = ProposalSandboxRunner(config(runtime))

    result = runner.run_profile(
        workspace(tmp_path),
        source_sha=SOURCE_SHA,
        manifest_sha256=MANIFEST_SHA,
        profile=SANDBOX_ACCEPTANCE_PROFILE,
    )

    assert result.success is True
    assert [step.command_id for step in result.steps] == [
        command.command_id for command in SANDBOX_ACCEPTANCE_PROFILE
    ]
    assert all(step.cleanup_verified for step in result.steps)
    assert len(read_state(state_path)["removed"]) == len(SANDBOX_ACCEPTANCE_PROFILE)


def test_runner_rejects_non_repository_validator_profiles_before_runtime_call(tmp_path):
    runtime, state_path = fake_runtime(tmp_path)
    runner = ProposalSandboxRunner(config(runtime))
    injected_profile = (ValidatorCommand("untrusted", ("python", "-c", "print('not allowed')")),)

    with pytest.raises(SandboxConfigurationError, match="repository-allowlisted"):
        runner.run_profile(
            workspace(tmp_path),
            source_sha=SOURCE_SHA,
            manifest_sha256=MANIFEST_SHA,
            profile=injected_profile,
        )

    assert not state_path.exists()


def test_runner_builds_restricted_create_arguments_and_cleans_each_container(tmp_path):
    runtime, state_path = fake_runtime(tmp_path)
    snapshot = workspace(tmp_path)
    runner = ProposalSandboxRunner(config(runtime))

    result = runner.run_profile(snapshot, source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA)

    assert result.success is True
    assert result.failure_code is None
    assert len(result.steps) == len(VALIDATOR_PROFILE)
    assert all(step.exit_code == 0 and step.cleanup_verified for step in result.steps)
    state = read_state(state_path)
    create_calls = [call for call in state["calls"] if call and call[0] == "create"]
    assert len(create_calls) == 4
    assert len({call[call.index("--name") + 1] for call in create_calls}) == 4
    args = create_calls[0]
    required_flags = {
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        "--pids-limit",
        "--memory",
        "--memory-swap",
        "--cpus",
        "--ulimit",
        "--mount",
        "--tmpfs",
        "--user",
        "--entrypoint",
    }
    assert required_flags.issubset(set(args))
    mount = args[args.index("--mount") + 1]
    assert str(snapshot.resolve()) in mount
    assert mount.endswith("readonly")
    assert "--network=host" not in args
    assert "--privileged" not in args
    assert "--network=host" not in args
    assert "PYTHONPYCACHEPREFIX=/tmp/pycache" in args
    assert "DATABASE_PATH=/tmp/ai-ecosystem-validation.sqlite3" in args
    assert "DOCKER_HOST" not in " ".join(args)
    assert "PYTHONPYCACHEPREFIX=/tmp/pycache" in args
    assert "OPENAI_API_KEY" not in state["runtime_environment"]
    assert "DOCKER_HOST" not in state["runtime_environment"]
    assert len(state["removed"]) == 4


def test_digest_mismatch_fails_before_any_container_is_created(tmp_path):
    runtime, state_path = fake_runtime(tmp_path, mode="image_mismatch")
    runner = ProposalSandboxRunner(config(runtime))

    with pytest.raises(SandboxLaunchError, match="sandbox_image_digest_mismatch"):
        runner.run_profile(workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA)

    state = read_state(state_path)
    assert not any(call and call[0] == "create" for call in state["calls"])


def test_first_validator_failure_stops_later_commands_and_still_cleans_up(tmp_path):
    runtime, state_path = fake_runtime(tmp_path, mode="command_failure")
    runner = ProposalSandboxRunner(config(runtime))

    result = runner.run_profile(
        workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA
    )

    assert result.success is False
    assert result.failure_code == "validator_command_failed"
    assert len(result.steps) == 1
    assert result.steps[0].exit_code == 7
    assert result.steps[0].cleanup_verified is True
    state = read_state(state_path)
    assert len([call for call in state["calls"] if call and call[0] == "create"]) == 1


def test_output_overflow_fails_closed_and_still_cleans_up(tmp_path):
    runtime, state_path = fake_runtime(tmp_path, mode="output_overflow")
    limits = SandboxLimits(output_bytes_per_step=1024)
    runner = ProposalSandboxRunner(config(runtime, limits=limits))

    result = runner.run_profile(
        workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA
    )

    assert result.success is False
    assert result.failure_code == "sandbox_output_limit_exceeded"
    assert result.steps[0].output_truncated is True
    assert len(result.steps[0].output.encode("utf-8")) <= 1024
    assert result.steps[0].cleanup_verified is True
    assert len(read_state(state_path)["removed"]) == 1


def test_step_timeout_fails_closed_and_cleans_container(tmp_path):
    runtime, state_path = fake_runtime(tmp_path, mode="timeout")
    limits = SandboxLimits(step_timeout_seconds=1)
    runner = ProposalSandboxRunner(config(runtime, limits=limits))

    result = runner.run_profile(
        workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA
    )

    assert result.success is False
    assert result.failure_code == "sandbox_step_timeout"
    assert result.steps[0].timed_out is True
    assert result.steps[0].cleanup_verified is True
    assert len(read_state(state_path)["removed"]) == 1


def test_uncertain_cleanup_overrides_success_or_command_result(tmp_path):
    runtime, _state_path = fake_runtime(tmp_path, mode="cleanup_failure")
    runner = ProposalSandboxRunner(config(runtime))

    result = runner.run_profile(
        workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA
    )

    assert result.success is False
    assert result.failure_code == "sandbox_cleanup_unverified"
    assert result.steps[0].cleanup_verified is False


def test_container_still_visible_after_remove_is_cleanup_failure(tmp_path):
    runtime, _state_path = fake_runtime(tmp_path, mode="cleanup_visible")
    runner = ProposalSandboxRunner(config(runtime))

    result = runner.run_profile(
        workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA
    )

    assert result.success is False
    assert result.failure_code == "sandbox_cleanup_unverified"


def test_snapshot_sha_and_manifest_must_be_full_hashes(tmp_path):
    runtime, _state_path = fake_runtime(tmp_path)
    runner = ProposalSandboxRunner(config(runtime))
    snapshot = workspace(tmp_path)

    with pytest.raises(SandboxConfigurationError, match="full lowercase Git commit SHA"):
        runner.run_profile(snapshot, source_sha="short", manifest_sha256=MANIFEST_SHA)
    with pytest.raises(SandboxConfigurationError, match="lowercase SHA-256"):
        runner.run_profile(snapshot, source_sha=SOURCE_SHA, manifest_sha256="bad")


def test_snapshot_must_be_absolute_non_symlink_directory(tmp_path):
    runtime, _state_path = fake_runtime(tmp_path)
    runner = ProposalSandboxRunner(config(runtime))
    target = workspace(tmp_path)
    alias = tmp_path / "snapshot-link"
    alias.symlink_to(target, target_is_directory=True)

    with pytest.raises(SandboxConfigurationError, match="non-symlink"):
        runner.run_profile(alias, source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA)


def test_runtime_must_be_an_executable_absolute_path(tmp_path):
    with pytest.raises(SandboxConfigurationError, match="absolute executable path"):
        SandboxConfig(runtime_executable="docker", image_ref=IMAGE_REF)


def test_workspace_path_mount_syntax_rejects_commas(tmp_path):
    runtime, _state_path = fake_runtime(tmp_path)
    special_parent = tmp_path / "has,comma"
    special_parent.mkdir()
    snapshot = special_parent / "snapshot"
    snapshot.mkdir()
    runner = ProposalSandboxRunner(config(runtime))

    with pytest.raises(SandboxConfigurationError, match="commas"):
        runner.run_profile(snapshot, source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA)


def test_create_failure_confirms_no_orphan_without_host_fallback(tmp_path):
    runtime, state_path = fake_runtime(tmp_path, mode="create_failure")
    runner = ProposalSandboxRunner(config(runtime))

    result = runner.run_profile(
        workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA
    )

    assert result.success is False
    assert result.failure_code == "sandbox_runtime_control_failed"
    assert result.steps[0].cleanup_verified is True
    state = read_state(state_path)
    assert state["containers"] == {}
    assert not any(call and call[0] == "start" for call in state["calls"])


def test_malformed_container_id_is_removed_by_generated_name(tmp_path):
    runtime, state_path = fake_runtime(tmp_path, mode="malformed_container_id")
    runner = ProposalSandboxRunner(config(runtime))

    result = runner.run_profile(
        workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA
    )

    assert result.failure_code == "sandbox_container_id_invalid"
    assert result.steps[0].cleanup_verified is True
    assert read_state(state_path)["containers"] == {}


def test_runtime_control_output_is_bounded_before_image_can_be_used(tmp_path):
    runtime, state_path = fake_runtime(tmp_path, mode="control_output_overflow")
    runner = ProposalSandboxRunner(config(runtime))

    with pytest.raises(SandboxLaunchError, match="control_output_exceeded"):
        runner.run_profile(workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA)

    assert not any(call and call[0] == "create" for call in read_state(state_path)["calls"])


def test_runtime_control_timeout_fails_before_container_creation(tmp_path):
    runtime, state_path = fake_runtime(tmp_path, mode="control_timeout")
    limits = SandboxLimits(control_timeout_seconds=1)
    runner = ProposalSandboxRunner(config(runtime, limits=limits))

    with pytest.raises(SandboxLaunchError, match="control_timeout"):
        runner.run_profile(workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA)

    assert not any(call and call[0] == "create" for call in read_state(state_path)["calls"])


def test_runtime_seccomp_unconfined_is_rejected_before_image_or_container_use(tmp_path):
    runtime, state_path = fake_runtime(tmp_path, mode="runtime_seccomp_unconfined")
    runner = ProposalSandboxRunner(config(runtime))

    with pytest.raises(SandboxLaunchError, match="sandbox_runtime_seccomp_unavailable"):
        runner.run_profile(workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA)

    calls = read_state(state_path)["calls"]
    assert calls == [["info", "--format={{json .SecurityOptions}}"]]
    assert not any(call and call[0] == "create" for call in calls)


def test_runtime_without_mandatory_access_control_is_rejected(tmp_path):
    runtime, state_path = fake_runtime(tmp_path, mode="runtime_mac_missing")
    runner = ProposalSandboxRunner(config(runtime))

    with pytest.raises(
        SandboxLaunchError,
        match="sandbox_runtime_mandatory_access_control_unavailable",
    ):
        runner.run_profile(workspace(tmp_path), source_sha=SOURCE_SHA, manifest_sha256=MANIFEST_SHA)

    calls = read_state(state_path)["calls"]
    assert calls == [["info", "--format={{json .SecurityOptions}}"]]


def test_created_container_policy_is_inspected_before_any_validator_process_starts(tmp_path):
    runtime, state_path = fake_runtime(tmp_path, mode="container_config_mismatch")
    runner = ProposalSandboxRunner(config(runtime))

    result = runner.run_profile(
        workspace(tmp_path),
        source_sha=SOURCE_SHA,
        manifest_sha256=MANIFEST_SHA,
    )

    assert result.success is False
    assert result.failure_code == "sandbox_container_configuration_mismatch_host_networkmode"
    assert len(result.steps) == 1
    assert result.steps[0].cleanup_verified is True
    state = read_state(state_path)
    assert any(call and call[0] == "inspect" for call in state["calls"])
    assert not any(call[:2] == ["start", "--attach"] for call in state["calls"])
    assert len(state["removed"]) == 1


def test_effective_container_configuration_is_inspected_before_start(tmp_path):
    runtime, state_path = fake_runtime(tmp_path)
    runner = ProposalSandboxRunner(config(runtime))

    result = runner.run_profile(
        workspace(tmp_path),
        source_sha=SOURCE_SHA,
        manifest_sha256=MANIFEST_SHA,
    )

    assert result.success is True
    state = read_state(state_path)
    inspect_positions = [
        i for i, call in enumerate(state["calls"]) if call and call[0] == "inspect"
    ]
    start_positions = [
        i for i, call in enumerate(state["calls"]) if call[:2] == ["start", "--attach"]
    ]
    assert len(inspect_positions) == len(VALIDATOR_PROFILE)
    assert len(start_positions) == len(VALIDATOR_PROFILE)
    assert all(inspect < start for inspect, start in zip(inspect_positions, start_positions))

