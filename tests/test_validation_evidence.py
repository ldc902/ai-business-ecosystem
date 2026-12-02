from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from ai_company.validation_evidence import (
    LocalValidationEvidenceRunner,
    ValidationEvidenceError,
)
from ai_company.validation_evidence_cli import main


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
    _git(repository, "config", "user.name", "Validation Test")
    _git(repository, "config", "user.email", "validation@example.invalid")
    _git(repository, "checkout", "-b", "validation-fixture")

    (repository / ".gitignore").write_text(".agent-validation/\n", encoding="utf-8")
    (repository / "README.md").write_text("Base snapshot.\n", encoding="utf-8")
    _git(repository, "add", ".")
    _git(repository, "commit", "-m", "test fixture base")

    tests_directory = repository / "tests"
    tests_directory.mkdir()
    (tests_directory / "test_sample.py").write_text(test_source, encoding="utf-8")
    _git(repository, "add", ".")
    _git(repository, "commit", "-m", "add fixed test suite")
    return repository, _git(repository, "rev-parse", "HEAD")


def test_runner_records_exact_source_diff_junit_counts_and_process_log(tmp_path):
    repository, head = _make_repository(
        tmp_path,
        "def test_one():\n    assert 2 + 2 == 4\n\ndef test_two():\n    assert 'a'.upper() == 'A'\n",
    )

    result = LocalValidationEvidenceRunner(repository).run(
        expected_branch="validation-fixture",
        expected_sha=head,
        timeout_seconds=30,
    )

    run_directory = repository / result.evidence_directory
    manifest = json.loads((repository / result.manifest_path).read_text(encoding="utf-8"))
    assert result.status == "passed"
    assert result.pytest_exit_code == 0
    assert (result.tests, result.passed, result.failures, result.errors, result.skipped) == (2, 2, 0, 0, 0)
    assert manifest["evidence_schema"] == "operator-validation-evidence-v1"
    assert manifest["evidence_status"] == "passed"
    assert manifest["source"]["commit_sha"] == head
    assert len(manifest["source"]["first_parent_sha"]) == 40
    assert manifest["source"]["diff_sha256"]
    assert b"test_sample.py" in (run_directory / "source-diff.patch").read_bytes()
    assert manifest["junit"]["sha256"]
    assert "2 passed" in (run_directory / "stdout.log").read_text(encoding="utf-8")
    assert manifest["checkout_after_test"] == {
        "branch_unchanged": True,
        "head_unchanged": True,
        "working_tree_clean": True,
    }
    assert _git(repository, "status", "--porcelain=v1") == ""


def test_runner_rejects_dirty_checkout_before_creating_evidence(tmp_path):
    repository, head = _make_repository(
        tmp_path,
        "def test_one():\n    assert True\n",
    )
    (repository / "uncommitted.txt").write_text("not pinned\n", encoding="utf-8")

    with pytest.raises(ValidationEvidenceError, match="not clean"):
        LocalValidationEvidenceRunner(repository).run(
            expected_branch="validation-fixture",
            expected_sha=head,
        )

    assert not (repository / ".agent-validation").exists()


@pytest.mark.parametrize(
    ("expected_branch", "expected_sha", "message"),
    [
        ("other-branch", "a" * 40, "branch and full commit SHA"),
        ("validation-fixture", "a" * 40, "branch and full commit SHA"),
        ("bad branch", "a" * 40, "valid Git branch"),
        ("validation-fixture", "not-a-sha", "full lowercase 40-character"),
    ],
)
def test_runner_rejects_wrong_or_malformed_source_pin(tmp_path, expected_branch, expected_sha, message):
    repository, _ = _make_repository(
        tmp_path,
        "def test_one():\n    assert True\n",
    )

    with pytest.raises(ValidationEvidenceError, match=message):
        LocalValidationEvidenceRunner(repository).run(
            expected_branch=expected_branch,
            expected_sha=expected_sha,
        )

    assert not (repository / ".agent-validation").exists()


def test_runner_records_failed_pytest_result_without_calling_it_a_pass(tmp_path):
    repository, head = _make_repository(
        tmp_path,
        "def test_fails():\n    assert 1 == 2\n",
    )

    result = LocalValidationEvidenceRunner(repository).run(
        expected_branch="validation-fixture",
        expected_sha=head,
        timeout_seconds=30,
    )
    manifest = json.loads((repository / result.manifest_path).read_text(encoding="utf-8"))

    assert result.status == "failed"
    assert result.pytest_exit_code == 1
    assert result.tests == 1
    assert result.failures == 1
    assert manifest["evidence_status"] == "failed"


def test_runner_does_not_pass_when_every_test_is_skipped(tmp_path):
    repository, head = _make_repository(
        tmp_path,
        "import pytest\n@pytest.mark.skip(reason='fixture')\ndef test_skipped():\n    assert True\n",
    )

    result = LocalValidationEvidenceRunner(repository).run(
        expected_branch="validation-fixture",
        expected_sha=head,
        timeout_seconds=30,
    )
    manifest = json.loads((repository / result.manifest_path).read_text(encoding="utf-8"))

    assert result.pytest_exit_code == 0
    assert result.tests == 1
    assert result.passed == 0
    assert result.skipped == 1
    assert result.status == "failed"
    assert manifest["evidence_status"] == "failed"


def test_runner_marks_timeout_as_incomplete(tmp_path):
    repository, head = _make_repository(
        tmp_path,
        "import time\ndef test_slow():\n    time.sleep(3)\n",
    )

    result = LocalValidationEvidenceRunner(repository).run(
        expected_branch="validation-fixture",
        expected_sha=head,
        timeout_seconds=1,
    )
    manifest = json.loads((repository / result.manifest_path).read_text(encoding="utf-8"))

    assert result.status == "incomplete"
    assert manifest["execution"]["timed_out"] is True
    assert manifest["evidence_status"] == "incomplete"


def test_runner_detects_tests_that_modify_the_checkout(tmp_path):
    repository, head = _make_repository(
        tmp_path,
        "from pathlib import Path\ndef test_writes_to_checkout():\n    Path('unexpected.txt').write_text('changed')\n",
    )

    result = LocalValidationEvidenceRunner(repository).run(
        expected_branch="validation-fixture",
        expected_sha=head,
        timeout_seconds=30,
    )
    manifest = json.loads((repository / result.manifest_path).read_text(encoding="utf-8"))

    assert result.tests == 1
    assert result.failures == 0
    assert result.status == "failed"
    assert manifest["checkout_after_test"]["working_tree_clean"] is False
    assert (repository / "unexpected.txt").read_text(encoding="utf-8") == "changed"


def test_runner_rejects_symlinked_evidence_root(tmp_path):
    repository, _ = _make_repository(
        tmp_path,
        "def test_one():\n    assert True\n",
    )
    external = tmp_path / "external"
    external.mkdir()
    (repository / ".agent-validation").symlink_to(external, target_is_directory=True)

    with pytest.raises(ValueError, match="symbolic link"):
        LocalValidationEvidenceRunner(repository)

    assert list(external.iterdir()) == []


def test_cli_requires_explicit_source_pin_and_has_no_arbitrary_command_option(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])
    output = capsys.readouterr().out

    assert exit_info.value.code == 0
    assert "--expected-branch" in output
    assert "--expected-sha" in output
    assert "--timeout-seconds" in output
    assert "--command" not in output
    assert "--shell" not in output
