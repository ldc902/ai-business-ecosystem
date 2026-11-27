import asyncio
from dataclasses import replace

from ai_company.agents import BusinessOrchestrator
from ai_company.config import get_settings
from ai_company.providers import LLMGateway
from ai_company.storage import Store


def test_demo_workflow_persists_a_completed_task(tmp_path):
    settings = replace(get_settings(), database_path=str(tmp_path / "test.sqlite3"), demo_mode=True)
    store = Store(settings.database_path)
    gateway = LLMGateway(settings.providers, demo_mode=True)
    orchestrator = BusinessOrchestrator(settings, gateway, store)

    result = asyncio.run(
        orchestrator.review_opportunity(
            "Validate a narrow B2B software service before making a large investment.",
            ["Keep initial cash exposure low", "Do not take external actions"],
        )
    )

    saved = store.get_task(result["task_id"])
    assert saved is not None
    assert saved["status"] == "completed"
    assert saved["result"]["task_id"] == result["task_id"]
    assert set(result["agents"]) == {"research", "strategy", "critic", "executive"}
    assert all(agent["demo"] is True for agent in result["agents"].values())


def test_demo_mode_does_not_require_provider_credentials(tmp_path):
    settings = replace(get_settings(), database_path=str(tmp_path / "test.sqlite3"), demo_mode=True)
    gateway = LLMGateway(settings.providers, demo_mode=True)

    result = asyncio.run(
        gateway.complete(
            provider_name="deepseek",
            role="research",
            system_prompt="You are a research agent.",
            user_prompt="Test prompt.",
            max_output_tokens=100,
        )
    )

    assert result.demo is True
    assert result.provider == "deepseek"
