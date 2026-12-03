from __future__ import annotations

import re
from types import SimpleNamespace

from ai_company.agent_credentials import AgentCredentialLedger
from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import AgentRunLedger
from ai_company.local_bootstrap_cli import main
from ai_company.owner_goal_ledger import OwnerGoalLedger
from ai_company.portfolio_registry import PortfolioRegistry


def test_local_bootstrap_creates_source_bound_run_and_one_time_credentials(tmp_path, monkeypatch, capsys):
    database_path = tmp_path / "local-ecosystem.sqlite3"
    monkeypatch.setattr(
        "ai_company.local_bootstrap_cli.get_settings",
        lambda: SimpleNamespace(database_path=str(database_path)),
    )
    source_sha = "a" * 40

    exit_code = main(
        [
            "--source-sha",
            source_sha,
            "--branch",
            "feature/local-test",
            "--model",
            "test-model:latest",
        ]
    )
    output = capsys.readouterr().out

    assert exit_code == 0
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
    reviewer_profile = agents.get_agent("reviewer")
    assert implementer_profile["status"] == "enabled"
    assert implementer_profile["provider"] == "ollama_local"
    assert implementer_profile["model"] == "test-model:latest"
    assert implementer_profile["adapter_version"] == "ollama-http-v1"
    assert reviewer_profile["status"] == "enabled"

    assert credentials.authenticate(implementer_token, require_enabled_agent=True)["agent_id"] == "implementer"
    assert credentials.authenticate(reviewer_token, require_enabled_agent=True)["agent_id"] == "reviewer"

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
    assert work["path_allowlist"] == ["README.md"]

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
