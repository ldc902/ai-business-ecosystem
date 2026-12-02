from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from ai_company.validation_evidence import LocalValidationEvidenceRunner
from ai_company.validation_evidence_verifier import (
    LocalValidationEvidenceVerifier,
    ValidationEvidenceVerificationError,
)


def _git(repository: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repository), *args],
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
        shell=False,
    )
    return result.stdout.strip()


def _make_repository(tmp_path: Path, test_source: str) -> tuple[Path, str]:
    repository = tmp_path / "repository"
    repository.mkdir()
    _git(repository, "init")
    _git(repository, "config", "user.name", "Evidence Verifier Test")
    _git(repository, "config", "user.email", "evidence-verifier@example.invalid")
    _git(repository, "checkout", "-b", "evidence-fixture")
    (repository / ".gitignore").write_text(".agent-validation/\n", encoding="utf-8")
    (repository / "README.md").write_text("Pinned source fixture.\n", encoding="utf-8")
    _git(repository, "add", ".")
    _git(repository, "commit", "-m", "fixture base")
    tests_dir = repository / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_fixture.py").write_text(test_source, encoding="utf-8")
    _git(repository, "add", ".")
    _git(repository, "commit", "-m", "fixture tests")
    return repository, _git(repository, "rev-parse", "HEAD")


def _create_evidence(repository: Path, head: str, test_source: str | None = None):
    if test_source is not None:
        tests_dir = repository / "tests"
        for item in tests_dir.iterdir():
            item.unlink()
        (tests_dir / "test_fixture.py").write_text(test_source, encoding="utf-8")
        _git(repository, "add", "tests")
        _git(repository, "commit", "-m", "change test outcome")
        head = _git(repository, "rev-parse", "HEAD")
    result = LocalValidationEvidenceRunner(repository).run(
        expected_branch="evidence-fixture",
        expected_sha=head,
        timeout_seconds=30,
    )
    return result, head


def _manifest_path(repository: Path, result) -> Path:
    return repository / result.manifest_path


def _load_manifest(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_canonical_manifest(path: Path, manifest: dict) -> None:
    raw = (
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    )
    path.write_text(raw, encoding="utf-8")


def test_verifier_checks_all_files_junit_counts_source_diff_and_fixed_command(tmp_path):
    repository, head = _make_repository(
        tmp_path,
        "def test_one():\n    assert 2 + 2 == 4\n\ndef test_two():\n    assert 'x'.upper() == 'X'\n",
    )
    execution, head = _create_evidence(repository, head)

    verified = LocalValidationEvidenceVerifier(repository).verify(execution.run_id)

    assert verified.verification_status == "locally_consistent"
    assert verified.evidence_status == "passed"
    assert verified.source_branch == "evidence-fixture"
    assert verified.source_sha == head
    assert (verified.test_count, verified.passed_count) == (2, 2)
    assert verified.verified_files == (
        "manifest.json",
        "source-diff.patch",
        "stdout.log",
        "junit.xml",
    )
    assert _git(repository, "status", "--porcelain=v1") == ""


def test_verifier_rejects_tampered_stdout_log(tmp_path):
    repository, head = _make_repository(tmp_path, "def test_one():\n    assert True\n")
    execution, _ = _create_evidence(repository, head)
    log_path = repository / execution.evidence_directory / "stdout.log"
    log_path.write_bytes(log_path.read_bytes() + b"tampered")

    with pytest.raises(ValidationEvidenceVerificationError, match="Process log digest"):
        LocalValidationEvidenceVerifier(repository).verify(execution.run_id)


def test_verifier_rejects_tampered_junit_even_when_manifest_hash_is_updated(tmp_path):
    repository, head = _make_repository(tmp_path, "def test_one():\n    assert True\n")
    execution, _ = _create_evidence(repository, head)
    run_directory = repository / execution.evidence_directory
    junit_path = run_directory / "junit.xml"
    junit_path.write_bytes(junit_path.read_bytes().replace(b'tests="1"', b'tests="2"'))

    manifest_path = run_directory / "manifest.json"
    manifest = _load_manifest(manifest_path)
    changed = junit_path.read_bytes()
    manifest["junit"]["sha256"] = hashlib.sha256(changed).hexdigest()
    manifest["junit"]["size_bytes"] = len(changed)
    _write_canonical_manifest(manifest_path, manifest)

    with pytest.raises(ValidationEvidenceVerificationError, match="JUnit counts"):
        LocalValidationEvidenceVerifier(repository).verify(execution.run_id)


def test_verifier_rejects_modified_source_diff_even_if_its_manifest_digest_is_rewritten(tmp_path):
    repository, head = _make_repository(tmp_path, "def test_one():\n    assert True\n")
    execution, _ = _create_evidence(repository, head)
    run_directory = repository / execution.evidence_directory
    diff_path = run_directory / "source-diff.patch"
    diff_path.write_bytes(diff_path.read_bytes() + b"\nforged diff data\n")

    manifest_path = run_directory / "manifest.json"
    manifest = _load_manifest(manifest_path)
    changed = diff_path.read_bytes()
    manifest["source"]["diff_sha256"] = hashlib.sha256(changed).hexdigest()
    manifest["source"]["diff_size_bytes"] = len(changed)
    _write_canonical_manifest(manifest_path, manifest)

    with pytest.raises(ValidationEvidenceVerificationError, match="exact Git commit diff"):
        LocalValidationEvidenceVerifier(repository).verify(execution.run_id)


def test_verifier_rejects_noncanonical_manifest_json(tmp_path):
    repository, head = _make_repository(tmp_path, "def test_one():\n    assert True\n")
    execution, _ = _create_evidence(repository, head)
    path = _manifest_path(repository, execution)
    manifest = _load_manifest(path)
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    with pytest.raises(ValidationEvidenceVerificationError, match="canonical JSON"):
        LocalValidationEvidenceVerifier(repository).verify(execution.run_id)


def test_verifier_rejects_a_manifest_that_claims_an_arbitrary_command(tmp_path):
    repository, head = _make_repository(tmp_path, "def test_one():\n    assert True\n")
    execution, _ = _create_evidence(repository, head)
    path = _manifest_path(repository, execution)
    manifest = _load_manifest(path)
    manifest["execution"]["command"] = [
        manifest["execution"]["command"][0],
        "-c",
        "import os; os.remove('README.md')",
        "-q",
        "-p",
        "no:cacheprovider",
        "--junitxml",
        manifest["junit"]["path"],
        "tests",
    ]
    _write_canonical_manifest(path, manifest)

    with pytest.raises(ValidationEvidenceVerificationError, match="fixed pytest policy"):
        LocalValidationEvidenceVerifier(repository).verify(execution.run_id)


def test_verifier_preserves_a_valid_failed_test_status_without_promoting_it(tmp_path):
    repository, head = _make_repository(tmp_path, "def test_one():\n    assert 1 == 1\n")
    execution, _ = _create_evidence(repository, head, "def test_one():\n    assert 1 == 2\n")

    verified = LocalValidationEvidenceVerifier(repository).verify(execution.run_id)

    assert verified.verification_status == "locally_consistent"
    assert verified.evidence_status == "failed"
    assert verified.test_count == 1
    assert verified.failure_count == 1
    assert verified.passed_count == 0


def test_verifier_rejects_symlinked_run_artifact(tmp_path):
    repository, head = _make_repository(tmp_path, "def test_one():\n    assert True\n")
    execution, _ = _create_evidence(repository, head)
    run_directory = repository / execution.evidence_directory
    original = run_directory / "stdout.log"
    external = tmp_path / "outside.log"
    external.write_bytes(original.read_bytes())
    original.unlink()
    original.symlink_to(external)

    with pytest.raises(ValidationEvidenceVerificationError, match="symbolic link"):
        LocalValidationEvidenceVerifier(repository).verify(execution.run_id)


def test_verifier_rejects_wrong_run_id_and_missing_directory(tmp_path):
    repository, _ = _make_repository(tmp_path, "def test_one():\n    assert True\n")
    verifier = LocalValidationEvidenceVerifier(repository)

    with pytest.raises(ValidationEvidenceVerificationError, match="canonical UUID"):
        verifier.verify("../outside")
    (repository / ".agent-validation").mkdir()
    with pytest.raises(ValidationEvidenceVerificationError, match="run directory"):
        verifier.verify("00000000-0000-4000-8000-000000000099")

from ai_company.validation_evidence_verify_cli import main as verify_main


def test_verifier_preserves_incomplete_timeout_evidence(tmp_path):
    repository, head = _make_repository(
        tmp_path,
        "import time\ndef test_slow():\n    time.sleep(3)\n",
    )
    execution = LocalValidationEvidenceRunner(repository).run(
        expected_branch="evidence-fixture",
        expected_sha=head,
        timeout_seconds=1,
    )

    verified = LocalValidationEvidenceVerifier(repository).verify(execution.run_id)

    assert verified.verification_status == "locally_consistent"
    assert verified.evidence_status == "incomplete"
    assert verified.test_count is None


def test_verifier_cli_requires_run_uuid_and_reports_local_consistency(tmp_path, capsys, monkeypatch):
    repository, head = _make_repository(tmp_path, "def test_one():\n    assert True\n")
    execution = LocalValidationEvidenceRunner(repository).run(
        expected_branch="evidence-fixture",
        expected_sha=head,
        timeout_seconds=30,
    )
    monkeypatch.chdir(repository)

    assert verify_main(["--run-id", execution.run_id]) == 0
    output = capsys.readouterr().out
    assert "Verification: locally_consistent" in output
    assert "Recorded test status: passed" in output
    assert "not a signed execution attestation" in output


def test_verifier_cli_help_explains_read_only_boundary(capsys):
    with pytest.raises(SystemExit) as exit_info:
        verify_main(["--help"])
    output = capsys.readouterr().out

    assert exit_info.value.code == 0
    assert "--run-id" in output
    assert "read-only" in output.lower()
