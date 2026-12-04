from __future__ import annotations

import re
import subprocess
from types import SimpleNamespace

from ai_company.agent_credentials import AgentCredentialLedger
from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import AgentRunLedger
from ai_company import local_bootstrap_cli
from ai_company.local_bootstrap_cli import main
from ai_company.owner_goal_ledger import OwnerGoalLedger
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.work_queue import WorkQueue


def _git(root, *args):
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def _make_source_repo(tmp_path, name="source-repo"):
    root = tmp_path / name
    root.mkdir()
    initialized = subprocess.run(
        ["git", "init", "-b", "feature/local-test", str(root)],
        capture_output=True,
        text=True,
    )
    assert initialized.returncode == 0, initialized.stderr
    _git(root, "config", "user.email", "test@example.invalid")
    _git(root, "config", "user.name", "Test")
    (root / "README.md").write_text("# Local source fixture\n", encoding="utf-8")
    source_dir = root / "src"
    source_dir.mkdir()
    large_source = "".join(
        f"VALUE_{index} = {index}\n" for index in range(1, 1200)
    )
    (source_dir / "large.py").write_text(large_source, encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-m", "create local bootstrap source fixture")
    return root, _git(root, "rev-parse", "HEAD")


def test_local_bootstrap_creates_source_bound_run_and_one_time_credentials(tmp_path, monkeypatch, capsys):
    database_path = tmp_path / "local-ecosystem.sqlite3"
    source_root, source_sha = _make_source_repo(tmp_path)
    monkeypatch.setattr(
        "ai_company.local_bootstrap_cli.get_settings",
        lambda: SimpleNamespace(database_path=str(database_path)),
    )
    monkeypatch.setattr(
        "ai_company.local_bootstrap_cli._repository_root",
        lambda: source_root,
    )

    exit_code = main(
        [
            "--source-sha",
            source_sha,
            "--branch",
            "feature/local-test",
            "--model",
            "test-model:latest",
            "--path",
            "src/large.py#L10-L12",
        ]
    )
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "Source-scope preflight: passed (1 files," in output
    assert "Local AI ecosystem bootstrap completed." in output
    implementer_token = re.search(r"IMPLEMENTER_CREDENTIAL=(\S+)", output).group(1)
    reviewer_token = re.search(r"REVIEWER_CREDENTIAL=(\S+)", output).group(1)
    assert implementer_token != reviewer_token

    agents = AgentRegistry(str(database_path))
    credentials = AgentCredentialLedger(str(database_path))
    portfolio = PortfolioRegistry(str(database_path))
    goals = OwnerGoalLedger(str(database_path))
    messages = AgentMessageLedger(str(database_path))
    runs = AgentRunLedger(
        str(database_path),
        portfolio=portfolio,
        goals=goals,
        agents=agents,
        messages=messages,
    )

    implementer_profile = agents.get_agent("implementer")
    executive_profile = agents.get_agent("executive")
    reviewer_profile = agents.get_agent("reviewer")
    assert implementer_profile["status"] == "enabled"
    assert implementer_profile["provider"] == "ollama_local"
    assert implementer_profile["model"] == "test-model:latest"
    assert implementer_profile["adapter_version"] == "ollama-http-v1"
    assert {
        "task:read", "message:receive", "message:send", "artifact:propose"
    }.issubset(set(implementer_profile["declared_scopes"]))
    assert executive_profile["status"] == "enabled"
    assert executive_profile["role"] == "executive"
    assert "task_planning" in executive_profile["capabilities"]
    assert {"task:assign", "message:send"}.issubset(set(executive_profile["declared_scopes"]))
    assert reviewer_profile["status"] == "enabled"

    assert credentials.authenticate(implementer_token, require_enabled_agent=True)["agent_id"] == "implementer"
    assert credentials.authenticate(reviewer_token, require_enabled_agent=True)["agent_id"] == "reviewer"

    goal_id = re.search(r"Owner goal: ([0-9a-f-]+)", output).group(1)
    queue_id = re.search(r"Durable queue item: ([0-9a-f-]+)", output).group(1)
    goal = goals.get_goal(goal_id)
    assert goal["status"] == "queued"
    assert goal["dependency_plan"][0]["task_id"] == "local_bounded_task"
    assert goal["dependency_plan"][0]["assigned_role"] == "implementer"

    queue = WorkQueue(str(database_path))
    queued = queue.get(queue_id)
    assert queued is not None
    assert queued.status == "pending"
    assert queued.task_type == "agent_run_no_provider"

    run_id = re.search(r"Agent run: ([0-9a-f-]+)", output).group(1)
    run = runs.get_run(run_id)
    assert run["status"] == "planned"
    assert run["source_branch"] == "feature/local-test"
    assert run["source_sha"] == source_sha
    assert run["provider_snapshot"] == "ollama_local"
    assert run["adapter_version_snapshot"] == "ollama-http-v1"
    assert run["task_contract"]["source_sha"] == source_sha

    work = portfolio.get_work_item(run["work_item_id"])
    assert work["status"] == "queued"
    assert work["path_allowlist"] == ["src/large.py#L10-L12"]

    raw_database = database_path.read_bytes()
    assert implementer_token.encode("ascii") not in raw_database
    assert reviewer_token.encode("ascii") not in raw_database


def test_local_bootstrap_requires_full_source_sha_before_initializing_database(tmp_path, monkeypatch, capsys):
    database_path = tmp_path / "should-not-exist.sqlite3"
    monkeypatch.setattr(
        "ai_company.local_bootstrap_cli.get_settings",
        lambda: SimpleNamespace(database_path=str(database_path)),
    )
    result = main(["--source-sha", "abc", "--branch", "main", "--model", "test-model"])
    output = capsys.readouterr()

    assert result == 2
    assert "full lowercase 40-character" in output.err
    assert not database_path.exists()


def test_local_bootstrap_binds_its_exact_work_item_when_duplicate_tasks_exist(
    tmp_path, monkeypatch, capsys
):
    database_path = tmp_path / "local-ecosystem.sqlite3"
    source_root, source_sha = _make_source_repo(tmp_path)
    monkeypatch.setattr(
        "ai_company.local_bootstrap_cli.get_settings",
        lambda: SimpleNamespace(database_path=str(database_path)),
    )
    monkeypatch.setattr(
        "ai_company.local_bootstrap_cli._repository_root",
        lambda: source_root,
    )
    portfolio = PortfolioRegistry(str(database_path))
    product = portfolio.register_product(
        product_id=f"local_ecosystem_{source_sha[:12]}",
        name="Local AI Ecosystem",
        description=(
            "Local-first multi-agent runtime using loopback Ollama inference "
            "and source-bound task evidence."
        ),
        repository_url="https://github.com/ldc902/ai-business-ecosystem",
        branch="feature/local-test",
        lifecycle_status="development",
        platforms=["windows", "macos", "linux"],
        release_blockers=[],
        head_sha=source_sha,
        actor="local-bootstrap",
    )
    criteria = [
        "Bind the result to the exact source branch and full commit SHA.",
        "Address every acceptance criterion and identify missing evidence.",
        "Do not claim files were changed, tests were run, or external actions occurred.",
    ]
    duplicate = portfolio.create_work_item(
        product_id=product["product_id"],
        objective=(
            "Assess the operational readiness of this source revision and produce a concise, "
            "evidence-aware plan for the smallest safe next implementation step."
        ),
        acceptance_criteria=criteria,
        path_allowlist=["README.md"],
        dependencies=[],
        priority=80,
        idempotency_key="pre-existing-identical-local-task",
        actor="local-bootstrap",
    )
    portfolio.transition_work_item(
        duplicate["work_item_id"],
        new_status="queued",
        actor="local-bootstrap",
        reason="Create a duplicate matching task for exact-identity regression coverage.",
    )

    result = main(
        [
            "--source-sha",
            source_sha,
            "--branch",
            "feature/local-test",
            "--model",
            "test-model:latest",
        ]
    )
    captured = capsys.readouterr()

    assert result == 0, captured.err
    assert "Local AI ecosystem bootstrap completed." in captured.out
    selected_work_id = re.search(
        r"Work item: ([0-9a-f-]{36})", captured.out
    ).group(1)
    run_id = re.search(r"Agent run: ([0-9a-f-]{36})", captured.out).group(1)
    assert selected_work_id != duplicate["work_item_id"]

    goals = OwnerGoalLedger(str(database_path))
    agents = AgentRegistry(str(database_path))
    messages = AgentMessageLedger(str(database_path))
    runs = AgentRunLedger(
        str(database_path),
        portfolio=portfolio,
        goals=goals,
        agents=agents,
        messages=messages,
    )
    run = runs.get_run(run_id)
    assert run is not None
    assert run["work_item_id"] == selected_work_id
    assert portfolio.get_work_item(duplicate["work_item_id"])["status"] == "queued"



def test_local_bootstrap_rejects_source_mismatch_before_database_or_work_creation(
    tmp_path, monkeypatch, capsys
):
    database_path = tmp_path / "must-not-be-created.sqlite3"
    source_root, source_sha = _make_source_repo(tmp_path)
    monkeypatch.setattr(
        "ai_company.local_bootstrap_cli.get_settings",
        lambda: SimpleNamespace(database_path=str(database_path)),
    )
    monkeypatch.setattr(
        "ai_company.local_bootstrap_cli._repository_root",
        lambda: source_root,
    )

    wrong_branch_result = main([
        "--source-sha", source_sha,
        "--branch", "different-branch",
        "--model", "test-model:latest",
    ])
    wrong_branch_output = capsys.readouterr()

    assert wrong_branch_result == 2
    assert "source-scope preflight failed safely" in wrong_branch_output.err.lower()
    assert not database_path.exists()
    assert "IMPLEMENTER_CREDENTIAL=" not in wrong_branch_output.out
    assert "REVIEWER_CREDENTIAL=" not in wrong_branch_output.out

    missing_path_result = main([
        "--source-sha", source_sha,
        "--branch", "feature/local-test",
        "--model", "test-model:latest",
        "--path", "src/not-tracked.py#L1-L2",
    ])
    missing_path_output = capsys.readouterr()

    assert missing_path_result == 2
    assert "source-scope preflight failed safely" in missing_path_output.err.lower()
    assert not database_path.exists()
    assert "IMPLEMENTER_CREDENTIAL=" not in missing_path_output.out
    assert "REVIEWER_CREDENTIAL=" not in missing_path_output.out



def test_bootstrap_git_discovery_ignores_git_environment_redirection(
    tmp_path, monkeypatch
):
    checkout_root, checkout_sha = _make_source_repo(tmp_path, "actual-checkout")
    redirected_root, _ = _make_source_repo(tmp_path, "redirected-checkout")
    (redirected_root / "README.md").write_text(
        "# Redirected source fixture\\n", encoding="utf-8"
    )
    _git(redirected_root, "add", "README.md")
    _git(redirected_root, "commit", "-m", "make redirected checkout distinct")
    redirected_sha = _git(redirected_root, "rev-parse", "HEAD")
    assert checkout_sha != redirected_sha

    monkeypatch.chdir(checkout_root)
    monkeypatch.setenv("GIT_DIR", str(redirected_root / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(redirected_root))

    assert local_bootstrap_cli._repository_root() == checkout_root
    assert local_bootstrap_cli._git_value("branch", "--show-current") == "feature/local-test"
    assert local_bootstrap_cli._git_value("rev-parse", "HEAD") == checkout_sha
