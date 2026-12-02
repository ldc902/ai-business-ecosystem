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
    assert set(result["agents"]) == {
        "research", "research_secondary", "strategy", "critic", "executive"
    }
    assert all(agent["demo"] is True for agent in result["agents"].values())
    assert result["collaboration"]["demo_mode"] is True
    assert result["collaboration"]["distinct_provider_researcher_used"] is False
    assert result["collaboration"]["secondary_research_status"] == "completed"
    assert result["collaboration"]["agreement_is_evidence"] is False
    assert result["structured_output_evaluation"]["status"] == "structurally_complete"
    assert result["executive_decision"] == "validate"
    assert result["agents"]["executive"]["structured_output"]["decision"] == "validate"
    assert result["structured_output_evaluation"]["external_actions_authorized"] is False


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


def test_demo_mode_never_calls_provider_even_when_credentials_exist(monkeypatch):
    import sys
    from types import SimpleNamespace

    from ai_company.config import ProviderConfig

    def unexpected_client(*_args, **_kwargs):
        raise AssertionError("Demo mode must never initialize a live provider client")

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(AsyncOpenAI=unexpected_client))
    provider = ProviderConfig(
        name="deepseek",
        base_url="https://api.deepseek.com",
        api_key="configured-test-key",
        model="configured-test-model",
    )
    gateway = LLMGateway({"deepseek": provider}, demo_mode=True)

    result = asyncio.run(
        gateway.complete(
            provider_name="deepseek",
            role="research",
            system_prompt="System",
            user_prompt="Do not call the network in demo mode.",
            max_output_tokens=100,
        )
    )

    assert result.demo is True
    assert result.model == "demo-mode"


def test_provider_timeout_configuration_is_bounded(monkeypatch):
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "121")
    from ai_company.config import get_settings

    try:
        get_settings()
    except ValueError as exc:
        assert "between 5 and 120" in str(exc)
    else:
        raise AssertionError("Out-of-range provider timeout should be rejected")


def test_invalid_demo_mode_fails_closed(monkeypatch):
    from ai_company.config import get_settings

    monkeypatch.setenv("DEMO_MODE", "treu")
    try:
        get_settings()
    except ValueError as exc:
        assert "DEMO_MODE" in str(exc)
    else:
        raise AssertionError("Invalid demo mode must not silently enable live provider calls")


def test_concurrent_review_limit_is_bounded(monkeypatch):
    from ai_company.config import get_settings

    monkeypatch.setenv("MAX_CONCURRENT_REVIEWS", "5")
    try:
        get_settings()
    except ValueError as exc:
        assert "must not exceed 4" in str(exc)
    else:
        raise AssertionError("Concurrent model usage must have a hard maximum")



def test_legacy_gateway_refuses_live_calls_even_with_configured_provider_credentials(
    monkeypatch,
):
    import sys
    from types import SimpleNamespace

    from ai_company.config import ProviderConfig

    def unexpected_client(*_args, **_kwargs):
        raise AssertionError("The legacy gateway must not instantiate an SDK client.")

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(AsyncOpenAI=unexpected_client))
    provider = ProviderConfig(
        name="openai",
        base_url="https://api.openai.com/v1",
        api_key="configured-test-key-" + "x" * 32,
        model="configured-live-model",
    )
    gateway = LLMGateway({"openai": provider}, demo_mode=False)

    try:
        asyncio.run(
            gateway.complete(
                provider_name="openai",
                role="research",
                system_prompt="System",
                user_prompt="No provider request should be sent.",
                max_output_tokens=100,
            )
        )
    except RuntimeError as exc:
        assert "source-bound reserved provider executor" in str(exc)
    else:
        raise AssertionError("The legacy gateway must fail closed for live provider calls.")
