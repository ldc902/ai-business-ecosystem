from ai_company.config import get_settings


def test_proposal_validator_configuration_defaults_fail_closed(monkeypatch):
    for name in (
        "PROPOSAL_SNAPSHOT_WORKSPACE_ROOT",
        "PROPOSAL_SANDBOX_RUNTIME_EXECUTABLE",
        "PROPOSAL_SANDBOX_IMAGE_REF",
        "PROPOSAL_SANDBOX_ENABLED",
        "PROPOSAL_SANDBOX_SECURITY_ATTESTED",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = get_settings()
    assert settings.proposal_snapshot_workspace_root == ""
    assert settings.proposal_sandbox_runtime_executable == ""
    assert settings.proposal_sandbox_image_ref == ""
    assert settings.proposal_sandbox_enabled is False
    assert settings.proposal_sandbox_security_attested is False


def test_proposal_validator_configuration_reads_explicit_owner_settings(monkeypatch):
    monkeypatch.setenv(
        "PROPOSAL_SNAPSHOT_WORKSPACE_ROOT",
        "/var/lib/ai-ecosystem/proposal-snapshots",
    )
    monkeypatch.setenv("PROPOSAL_SANDBOX_RUNTIME_EXECUTABLE", "/usr/bin/podman")
    image_ref = "registry.example/validator@sha256:" + "a" * 64
    monkeypatch.setenv("PROPOSAL_SANDBOX_IMAGE_REF", image_ref)
    monkeypatch.setenv("PROPOSAL_SANDBOX_ENABLED", "yes")
    monkeypatch.setenv("PROPOSAL_SANDBOX_SECURITY_ATTESTED", "1")

    settings = get_settings()
    assert settings.proposal_snapshot_workspace_root == "/var/lib/ai-ecosystem/proposal-snapshots"
    assert settings.proposal_sandbox_runtime_executable == "/usr/bin/podman"
    assert settings.proposal_sandbox_image_ref == image_ref
    assert settings.proposal_sandbox_enabled is True
    assert settings.proposal_sandbox_security_attested is True


def test_invalid_proposal_validator_boolean_setting_is_rejected(monkeypatch):
    monkeypatch.setenv("PROPOSAL_SANDBOX_ENABLED", "sometimes")
    try:
        get_settings()
    except ValueError as exc:
        assert "PROPOSAL_SANDBOX_ENABLED" in str(exc)
    else:
        raise AssertionError("invalid boolean configuration must be rejected")
