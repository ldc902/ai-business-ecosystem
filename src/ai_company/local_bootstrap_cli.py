from __future__ import annotations

import argparse
import re
import subprocess
import sys
import uuid
from pathlib import Path

from .agent_credentials import AgentCredentialLedger
from .agent_message_ledger import AgentMessageLedger
from .agent_registry import AgentRegistry
from .agent_run_ledger import AgentRunLedger
from .agent_run_worker import NoProviderAgentRunHandler
from .config import get_settings
from .goal_run_planner import GoalRunPlanner
from .owner_goal_ledger import OwnerGoalLedger
from .portfolio_registry import PortfolioRegistry
from .bounded_git import isolated_git_environment
from .work_queue import WorkQueue
from .workspace_reader import GitWorkspaceReader, WorkspaceReaderError


_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_ACTOR = "local-bootstrap"
_DEFAULT_CRITERIA = [
    "Bind the result to the exact source branch and full commit SHA.",
    "Address every acceptance criterion and identify missing evidence.",
    "Do not claim files were changed, tests were run, or external actions occurred.",
]


def _git_value(*args: str) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
            shell=False,
            env=isolated_git_environment(),
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip()


def _repository_root() -> Path:
    value = _git_value("rev-parse", "--show-toplevel")
    if not value:
        raise WorkspaceReaderError("Run local bootstrap from a Git repository checkout.")
    try:
        root = Path(value).expanduser().resolve(strict=True)
    except (OSError, RuntimeError):
        raise WorkspaceReaderError("The local Git repository root is unavailable.") from None
    if not root.is_dir():
        raise WorkspaceReaderError("The local Git repository root is not a directory.")
    return root


def _preflight_source_scope(
    root: Path,
    branch: str,
    source_sha: str,
    paths: list[str],
) -> list[dict[str, str | int]]:
    if not isinstance(paths, list) or not 1 <= len(paths) <= 10:
        raise WorkspaceReaderError("Supply between 1 and 10 source path selectors.")
    for selector in paths:
        if not isinstance(selector, str) or len(selector) > 240:
            raise WorkspaceReaderError("A source path selector exceeds the CLI safety limit.")
        GitWorkspaceReader.parse_source_selector(selector)
    return GitWorkspaceReader(root).read(
        source_branch=branch,
        source_sha=source_sha,
        path_allowlist=paths,
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-ecosystem-local-bootstrap",
        description=(
            "Create one source-bound local Ollama task and issue one-time implementer "
            "and reviewer credentials. Tokens are printed once and are never saved by this command."
        ),
    )
    parser.add_argument("--source-sha", help="Full 40-character commit SHA (defaults to the current Git HEAD).")
    parser.add_argument("--branch", help="Source branch (defaults to the current Git branch).")
    parser.add_argument(
        "--repository-url",
        default="https://github.com/ldc902/ai-business-ecosystem",
        help="Registered public HTTPS repository URL.",
    )
    parser.add_argument("--model", required=True, help="Exact Ollama model tag already installed locally.")
    parser.add_argument(
        "--objective",
        default=(
            "Assess the operational readiness of this source revision and produce a concise, "
            "evidence-aware plan for the smallest safe next implementation step."
        ),
    )
    parser.add_argument(
        "--criterion",
        action="append",
        dest="criteria",
        help="Acceptance criterion; repeat this option to add more criteria.",
    )
    parser.add_argument(
        "--path",
        action="append",
        dest="paths",
        help="Declared source path or bounded line selector path#Lfirst-Llast; repeat to add paths (default: README.md).",
    )
    return parser


def _ensure_agent(
    registry: AgentRegistry,
    credentials: AgentCredentialLedger,
    *,
    agent_id: str,
    display_name: str,
    role: str,
    model: str,
    adapter_version: str,
    capabilities: list[str],
    scopes: list[str],
) -> None:
    current = registry.get_agent(agent_id)
    if current is None:
        raise RuntimeError(f"Built-in agent identity '{agent_id}' is unavailable.")
    if current["status"] == "retired":
        raise RuntimeError(f"Built-in agent identity '{agent_id}' is retired.")
    expected = {
        "display_name": display_name,
        "role": role,
        "provider": "ollama_local",
        "model": model,
        "adapter_version": adapter_version,
        "modalities": ["text"],
        "capabilities": capabilities,
        "declared_scopes": scopes,
    }
    matches = all(current.get(key) == value for key, value in expected.items())
    if current["status"] == "enabled" and matches:
        return
    if current["status"] == "enabled" or not matches:
        credentials.revoke_active_for_agent(
            agent_id,
            actor=_ACTOR,
            reason="Rotate prior credentials before changing local runtime profile.",
        )
    if current["status"] == "enabled":
        registry.transition_agent(
            agent_id,
            new_status="paused",
            actor=_ACTOR,
            reason="Pause before reconfiguring local runtime profile.",
        )
    registry.configure_agent(
        agent_id,
        **expected,
        actor=_ACTOR,
        reason="Configure loopback-only local ecosystem runtime profile.",
    )
    if registry.get_agent(agent_id)["status"] != "enabled":
        registry.transition_agent(
            agent_id,
            new_status="enabled",
            actor=_ACTOR,
            reason="Enable local-only runtime profile after configuration.",
        )


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    source_sha = (args.source_sha or _git_value("rev-parse", "HEAD")).lower()
    branch = args.branch or _git_value("branch", "--show-current") or "main"
    if not _SHA_RE.fullmatch(source_sha):
        print(
            "A full lowercase 40-character source SHA is required. Run this command from the repository checkout or pass --source-sha.",
            file=sys.stderr,
        )
        return 2
    if not isinstance(branch, str) or not branch or len(branch) > 128:
        print("A valid source branch is required.", file=sys.stderr)
        return 2
    criteria = args.criteria or list(_DEFAULT_CRITERIA)
    paths = args.paths or ["README.md"]

    # This CLI is independently executable, so it must enforce source provenance itself.
    # The outer local-run command performs an earlier preflight before model/database setup;
    # this second check protects callers that invoke bootstrap directly.
    try:
        repository_root = _repository_root()
        source_snapshot = _preflight_source_scope(
            repository_root,
            branch,
            source_sha,
            paths,
        )
    except (OSError, RuntimeError, ValueError, WorkspaceReaderError) as exc:
        print(
            f"Source-scope preflight failed safely ({type(exc).__name__}).",
            file=sys.stderr,
        )
        print(
            f"Local bootstrap failed safely ({type(exc).__name__}). "
            "No credential values were printed.",
            file=sys.stderr,
        )
        return 2

    selected_source_bytes = sum(int(item["size_bytes"]) for item in source_snapshot)
    print(
        "Source-scope preflight: passed "
        f"({len(source_snapshot)} files, {selected_source_bytes} excerpt bytes)."
    )

    settings = get_settings()
    database_path = settings.database_path
    try:
        agents = AgentRegistry(database_path)
        credentials = AgentCredentialLedger(database_path)
        messages = AgentMessageLedger(database_path)
        portfolio = PortfolioRegistry(database_path)
        goals = OwnerGoalLedger(database_path)
        runs = AgentRunLedger(
            database_path,
            portfolio=portfolio,
            goals=goals,
            agents=agents,
            messages=messages,
        )

        _ensure_agent(
            agents,
            credentials,
            agent_id="implementer",
            display_name="Local Ollama Implementer",
            role="implementer",
            model=args.model,
            adapter_version="ollama-http-v1",
            capabilities=["bounded_task_work", "local_model_inference"],
            scopes=["task:read", "message:receive", "message:send", "artifact:propose"],
        )
        _ensure_agent(
            agents,
            credentials,
            agent_id="executive",
            display_name="Local Goal Planner",
            role="executive",
            model=args.model,
            adapter_version="local-goal-planner-v1",
            capabilities=["task_planning"],
            scopes=["task:assign", "message:send"],
        )
        # The reviewer uses a deterministic independent evidence gate, not an LLM.
        _ensure_agent(
            agents,
            credentials,
            agent_id="reviewer",
            display_name="Independent Evidence Reviewer",
            role="reviewer",
            model=args.model,
            adapter_version="reviewer-block-v1",
            capabilities=["independent_evidence_review"],
            scopes=["review:read", "review:result:write"],
        )

        product_id = f"local_ecosystem_{source_sha[:12]}"
        portfolio.register_product(
            product_id=product_id,
            name="Local AI Ecosystem",
            description="Local-first multi-agent runtime using loopback Ollama inference and source-bound task evidence.",
            repository_url=args.repository_url,
            branch=branch,
            lifecycle_status="development",
            platforms=["windows", "macos", "linux"],
            release_blockers=[],
            head_sha=source_sha,
            actor=_ACTOR,
        )
        work = portfolio.create_work_item(
            product_id=product_id,
            objective=args.objective,
            acceptance_criteria=criteria,
            path_allowlist=paths,
            dependencies=[],
            priority=80,
            idempotency_key=f"local-task-{uuid.uuid4().hex}",
            actor=_ACTOR,
        )
        portfolio.transition_work_item(
            work["work_item_id"],
            new_status="queued",
            actor=_ACTOR,
            reason="Queue one bounded local goal-plan task.",
        )

        goal, _ = goals.create_goal(
            objective=args.objective,
            constraints=[
                "Use only the pinned local repository revision and declared path allowlist.",
                "Do not execute generated code, write to GitHub, use paid providers, or publish.",
                "Require independent evidence review and a separate owner decision.",
            ],
            priority=80,
            idempotency_key=f"local-goal-{uuid.uuid4().hex}",
            actor=_ACTOR,
        )
        goals.transition_goal(
            goal["goal_id"],
            new_status="planning",
            actor=_ACTOR,
            reason="Prepare one bounded local source-bound implementation task.",
        )
        goals.record_plan(
            goal["goal_id"],
            tasks=[
                {
                    "task_id": "local_bounded_task",
                    "title": "Complete one bounded local task",
                    "objective": args.objective,
                    "assigned_role": "implementer",
                    "depends_on": [],
                    "acceptance_criteria": criteria,
                }
            ],
            actor=_ACTOR,
            rationale="Bind the local task to the exact portfolio item, source SHA, and path allowlist.",
        )
        queue = WorkQueue(database_path)
        no_provider_handler = NoProviderAgentRunHandler(queue, runs, messages, agents)
        planner = GoalRunPlanner(
            database_path,
            goals=goals,
            portfolio=portfolio,
            agents=agents,
            runs=runs,
            messages=messages,
            no_provider_handler=no_provider_handler,
        )
        assignment_result = planner.assign_task(
            goal["goal_id"],
            "local_bounded_task",
            actor=_ACTOR,
            reason="Create one source-bound local goal-plan assignment.",
            work_item_id=work["work_item_id"],
        )
        run = assignment_result["run"]
        queue_item = assignment_result["queue_item"]
        if (
            run is None
            or queue_item is None
            or queue_item["task_type"] != "agent_run_no_provider"
            or queue_item["status"] != "pending"
        ):
            raise RuntimeError("Local goal planner did not create the expected durable queue handoff.")
        credentials.revoke_active_for_agent(
            "implementer",
            actor=_ACTOR,
            reason="Rotate local implementer credential during bootstrap.",
        )
        credentials.revoke_active_for_agent(
            "reviewer",
            actor=_ACTOR,
            reason="Rotate local reviewer credential during bootstrap.",
        )
        implementer = credentials.issue_credential(agent_id="implementer", actor=_ACTOR, require_enabled_agent=True)
        reviewer = credentials.issue_credential(agent_id="reviewer", actor=_ACTOR, require_enabled_agent=True)
    except Exception as exc:
        print(
            f"Local bootstrap failed safely ({type(exc).__name__}). No credential values were printed.",
            file=sys.stderr,
        )
        return 1

    print("Local AI ecosystem bootstrap completed.")
    print(f"Database: {Path(database_path).resolve()}")
    print(f"Product: {product_id}")
    print(f"Owner goal: {goal['goal_id']}")
    print(f"Work item: {work['work_item_id']}")
    print(f"Durable queue item: {queue_item['id']}")
    print(f"Agent run: {run['run_id']}")
    print(f"Source: {branch}@{source_sha}")
    print(f"Ollama model: {args.model}")
    print()
    print("ONE-TIME CREDENTIALS — copy these directly into the matching local CLI prompts.")
    print(f"IMPLEMENTER_CREDENTIAL={implementer['credential']}")
    print(f"REVIEWER_CREDENTIAL={reviewer['credential']}")
    print()
    print("This command does not save token plaintext. Store both values in a secure password manager.")
    print("The task is assigned through the persisted owner goal plan and durable no-provider queue.")
    print("Inference is local-only. Cloud dispatch, code execution, GitHub writes and publication remain disabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
