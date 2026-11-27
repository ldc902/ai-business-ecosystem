import asyncio
from dataclasses import replace

import pytest

from ai_company.agents import BusinessOrchestrator
from ai_company.config import ProviderConfig, get_settings
from ai_company.providers import ModelResult
from ai_company.storage import Store


class FakeCouncilGateway:
    def __init__(self, *, fail_roles=()):
        self.calls = []
        self.fail_roles = set(fail_roles)

    async def complete(
        self,
        provider_name,
        role,
        system_prompt,
        user_prompt,
        max_output_tokens,
    ):
        self.calls.append(
            {
                "provider": provider_name,
                "role": role,
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "max_output_tokens": max_output_tokens,
            }
        )
        await asyncio.sleep(0)
        if role in self.fail_roles:
            raise RuntimeError("private provider response body and credential metadata")
        samples = {
            "research": "Primary view: customer demand is unproven; interview sellers.",
            "research_secondary": "Independent view: existing alternatives may already solve this pain.",
            "strategy": "Test one narrow paid pilot before building a platform.",
            "critic": "The evidence gap and acquisition cost could invalidate the proposal.",
            "executive": "Decision: run a capped validation experiment; do not scale yet.",
        }
        return ModelResult(
            text=samples[role],
            provider=provider_name,
            model=f"{provider_name}-test-model",
            prompt_tokens=100,
            completion_tokens=50,
            demo=False,
        )


def _live_settings(tmp_path, **overrides):
    settings = get_settings()
    providers = {
        name: ProviderConfig(
            name=name,
            base_url=config.base_url,
            api_key=f"{name}-test-api-key",
            model=f"{name}-test-model",
        )
        for name, config in settings.providers.items()
    }
    values = {
        "database_path": str(tmp_path / "council.sqlite3"),
        "demo_mode": False,
        "allow_live_model_data_sharing": True,
        "max_agent_calls_per_review": 5,
        "max_output_tokens_per_agent": 900,
        "role_provider": {
            "research": "deepseek",
            "strategy": "deepseek",
            "critic": "groq",
            "executive": "openai",
        },
        "secondary_research_provider": "groq",
        "providers": providers,
    }
    values.update(overrides)
    return replace(settings, **values)


def test_two_distinct_research_providers_run_and_are_cross_examined(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway()
    orchestrator = BusinessOrchestrator(settings, gateway, store)

    result = asyncio.run(
        orchestrator.review_opportunity(
            "Validate whether Vietnam online sellers will pay for settlement reconciliation.",
            ["Do not access seller accounts", "Do not spend money"],
        )
    )

    roles = {call["role"] for call in gateway.calls}
    assert roles == {"research", "research_secondary", "strategy", "critic", "executive"}
    primary = next(call for call in gateway.calls if call["role"] == "research")
    secondary = next(call for call in gateway.calls if call["role"] == "research_secondary")
    critic = next(call for call in gateway.calls if call["role"] == "critic")
    executive = next(call for call in gateway.calls if call["role"] == "executive")

    assert primary["provider"] == "deepseek"
    assert secondary["provider"] == "groq"
    assert "Primary view" in critic["user_prompt"]
    assert "Independent view" in critic["user_prompt"]
    assert "Primary view" in executive["user_prompt"]
    assert "Independent view" in executive["user_prompt"]
    assert "preserve disagreements" in critic["user_prompt"].lower()

    collaboration = result["collaboration"]
    assert collaboration["protocol"] == "independent_research_then_cross_critique"
    assert collaboration["secondary_research_status"] == "completed"
    assert collaboration["distinct_provider_researcher_used"] is True
    assert collaboration["research_model_ids_differ"] is True
    assert collaboration["provider_model_lineage_independently_verified"] is False
    assert collaboration["distinct_live_provider_count"] == 3
    assert collaboration["distinct_live_providers"] == ["deepseek", "groq", "openai"]
    assert collaboration["live_model_calls"] == 5
    assert collaboration["agreement_is_evidence"] is False
    assert "research_secondary" in result["agents"]

    saved = store.get_task(result["task_id"])
    assert saved is not None
    assert saved["status"] == "completed"
    assert saved["result"]["collaboration"] == collaboration


def test_secondary_provider_failure_is_isolated_and_audited(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway(fail_roles={"research_secondary"})
    orchestrator = BusinessOrchestrator(settings, gateway, store)

    result = asyncio.run(
        orchestrator.review_opportunity(
            "Test demand for a small accounting automation service.",
            [],
        )
    )

    assert result["collaboration"]["secondary_research_status"] == "provider_call_failed"
    assert result["collaboration"]["distinct_provider_researcher_used"] is False
    assert set(result["agents"]) == {"research", "strategy", "critic", "executive"}
    saved = store.get_task(result["task_id"])
    assert saved is not None and saved["status"] == "completed"
    assert "private provider response body" not in str(saved)
    with store._connect() as conn:
        events = conn.execute(
            "SELECT event_type, actor, details_json FROM audit_events WHERE task_id=?",
            (result["task_id"],),
        ).fetchall()
    failed = [row for row in events if row["event_type"] == "agent_call_failed"]
    assert len(failed) == 1
    assert failed[0]["actor"] == "research_secondary"
    assert "RuntimeError" in failed[0]["details_json"]
    assert "private provider response body" not in failed[0]["details_json"]


def test_secondary_research_is_skipped_when_same_provider_would_be_reused(tmp_path):
    settings = _live_settings(
        tmp_path,
        secondary_research_provider="deepseek",
    )
    gateway = FakeCouncilGateway()
    orchestrator = BusinessOrchestrator(settings, gateway, Store(settings.database_path))

    result = asyncio.run(
        orchestrator.review_opportunity(
            "Validate a narrow seller accounting workflow.",
            [],
        )
    )

    assert "research_secondary" not in {call["role"] for call in gateway.calls}
    assert result["collaboration"]["secondary_research_status"] == "same_provider_not_independent"
    assert result["collaboration"]["distinct_provider_researcher_used"] is False
    assert len(gateway.calls) == 4


def test_secondary_research_is_skipped_when_provider_credentials_are_missing(tmp_path):
    settings = _live_settings(tmp_path)
    providers = dict(settings.providers)
    providers["groq"] = ProviderConfig(
        name="groq",
        base_url=providers["groq"].base_url,
        api_key="",
        model="",
    )
    settings = replace(settings, providers=providers)
    gateway = FakeCouncilGateway()
    orchestrator = BusinessOrchestrator(settings, gateway, Store(settings.database_path))

    result = asyncio.run(
        orchestrator.review_opportunity(
            "Validate a customer-support software idea.",
            [],
        )
    )

    assert "research_secondary" not in {call["role"] for call in gateway.calls}
    assert result["collaboration"]["secondary_research_status"] == "provider_not_configured"
    assert len(gateway.calls) == 4


def test_secondary_research_respects_four_call_budget_cap(tmp_path):
    settings = _live_settings(tmp_path, max_agent_calls_per_review=4)
    gateway = FakeCouncilGateway()
    orchestrator = BusinessOrchestrator(settings, gateway, Store(settings.database_path))

    result = asyncio.run(
        orchestrator.review_opportunity(
            "Validate a narrow online seller reconciliation product.",
            [],
        )
    )

    assert len(gateway.calls) == 4
    assert result["collaboration"]["secondary_research_status"] == "skipped_call_cap"


def test_demo_mode_simulates_council_without_network_and_marks_it_as_demo(tmp_path):
    settings = _live_settings(
        tmp_path,
        demo_mode=True,
        providers={
            name: replace(config, api_key="", model="")
            for name, config in _live_settings(tmp_path).providers.items()
        },
    )
    store = Store(settings.database_path)
    from ai_company.providers import LLMGateway

    gateway = LLMGateway(settings.providers, demo_mode=True)
    orchestrator = BusinessOrchestrator(settings, gateway, store)

    result = asyncio.run(
        orchestrator.review_opportunity(
            "Explore one low-cost software business idea for seller@example.com.",
            [],
        )
    )

    assert result["collaboration"]["demo_mode"] is True
    assert result["collaboration"]["live_model_calls"] == 0
    assert result["collaboration"]["distinct_provider_researcher_used"] is False
    assert all(item["demo"] is True for item in result["agents"].values())
    assert result["agents"]["research_secondary"]["provider"] == "groq"
    assert result["data_safety"]["demo_mode"] is True
    assert "personal_data" in result["data_safety"]["categories"]
    assert "seller@example.com" not in str(result)
    saved = store.get_task(result["task_id"])
    assert saved is not None
    assert "seller@example.com" not in str(saved["input"])
    assert "[REDACTED_EMAIL]" in saved["input"]["objective"]


def test_live_model_sharing_disabled_refuses_before_creating_a_task(tmp_path):
    from ai_company.data_safety import LiveModelDataSharingDisabled

    settings = _live_settings(
        tmp_path,
        allow_live_model_data_sharing=False,
    )
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway()
    orchestrator = BusinessOrchestrator(settings, gateway, store)

    with pytest.raises(LiveModelDataSharingDisabled):
        asyncio.run(
            orchestrator.review_opportunity(
                "Validate a narrow software product without sharing task data externally.",
                [],
            )
        )

    with store._connect() as conn:
        task_count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    assert task_count == 0
    assert gateway.calls == []


def test_live_sensitive_input_is_blocked_before_task_persistence_or_provider_calls(tmp_path):
    from ai_company.data_safety import SensitiveDataDetected

    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway()
    orchestrator = BusinessOrchestrator(settings, gateway, store)
    email = "private-seller@example.com"

    with pytest.raises(SensitiveDataDetected) as caught:
        asyncio.run(
            orchestrator.review_opportunity(
                f"Validate a seller workflow. Contact: {email}",
                [],
            )
        )

    assert "personal_data" in caught.value.categories
    assert email not in str(caught.value)
    with store._connect() as conn:
        task_count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    assert task_count == 0
    assert gateway.calls == []


def test_sensitive_primary_model_output_is_not_forwarded_or_persisted(tmp_path):
    from ai_company.data_safety import SensitiveDataDetected

    class SensitiveOutputGateway(FakeCouncilGateway):
        async def complete(self, provider_name, role, system_prompt, user_prompt, max_output_tokens):
            if role == "research":
                self.calls.append({"provider": provider_name, "role": role, "user_prompt": user_prompt})
                return ModelResult(
                    text="The seller contact is generated-contact@example.com.",
                    provider=provider_name,
                    model=f"{provider_name}-test-model",
                    demo=False,
                )
            return await super().complete(
                provider_name,
                role,
                system_prompt,
                user_prompt,
                max_output_tokens,
            )

    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = SensitiveOutputGateway()
    orchestrator = BusinessOrchestrator(settings, gateway, store)

    with pytest.raises(SensitiveDataDetected) as caught:
        asyncio.run(
            orchestrator.review_opportunity(
                "Validate a narrow accounting workflow for online merchants.",
                [],
            )
        )

    assert "personal_data" in caught.value.categories
    assert not any(call["role"] == "critic" for call in gateway.calls)
    with store._connect() as conn:
        row = conn.execute(
            "SELECT status, input_json, result_json, error_text FROM tasks ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    assert row["status"] == "failed"
    assert row["error_text"] == "SensitiveDataDetected"
    assert "generated-contact@example.com" not in str(dict(row))
    assert row["result_json"] is None


def test_sensitive_secondary_model_output_is_not_forwarded_or_persisted(tmp_path):
    class SensitiveSecondaryGateway(FakeCouncilGateway):
        async def complete(self, provider_name, role, system_prompt, user_prompt, max_output_tokens):
            if role == "research_secondary":
                self.calls.append(
                    {
                        "provider": provider_name,
                        "role": role,
                        "user_prompt": user_prompt,
                    }
                )
                return ModelResult(
                    text="The seller contact is generated-contact@example.com.",
                    provider=provider_name,
                    model=f"{provider_name}-test-model",
                    demo=False,
                )
            return await super().complete(
                provider_name,
                role,
                system_prompt,
                user_prompt,
                max_output_tokens,
            )

    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = SensitiveSecondaryGateway()
    orchestrator = BusinessOrchestrator(settings, gateway, store)

    result = asyncio.run(
        orchestrator.review_opportunity(
            "Validate a narrow accounting workflow for online merchants.",
            [],
        )
    )

    assert result["collaboration"]["secondary_research_status"] == "provider_call_failed"
    assert "research_secondary" not in result["agents"]
    assert "generated-contact@example.com" not in str(result)
    critic_call = next(call for call in gateway.calls if call["role"] == "critic")
    executive_call = next(call for call in gateway.calls if call["role"] == "executive")
    assert "generated-contact@example.com" not in critic_call["user_prompt"]
    assert "generated-contact@example.com" not in executive_call["user_prompt"]
    saved = store.get_task(result["task_id"])
    assert saved is not None
    assert "generated-contact@example.com" not in str(saved)
    with store._connect() as conn:
        events = conn.execute(
            "SELECT event_type, actor, details_json FROM audit_events WHERE task_id=?",
            (result["task_id"],),
        ).fetchall()
    blocked = [event for event in events if event["event_type"] == "agent_call_failed"]
    assert len(blocked) == 1
    assert blocked[0]["actor"] == "research_secondary"
    assert "SensitiveDataDetected" in blocked[0]["details_json"]
    assert "generated-contact@example.com" not in blocked[0]["details_json"]



def test_required_provider_failure_fails_the_review_without_leaking_error_text(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway(fail_roles={"research"})
    orchestrator = BusinessOrchestrator(settings, gateway, store)

    try:
        asyncio.run(
            orchestrator.review_opportunity(
                "Validate demand for a bookkeeping automation service.",
                [],
            )
        )
    except RuntimeError as exc:
        assert "private provider response body" in str(exc)
    else:
        raise AssertionError("A missing primary research result must fail the review.")

    with store._connect() as conn:
        rows = conn.execute(
            "SELECT status, error_text FROM tasks ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    assert rows["status"] == "failed"
    assert rows["error_text"] == "RuntimeError"



def test_secondary_research_provider_can_be_disabled(monkeypatch):
    from ai_company.config import get_settings

    monkeypatch.setenv("SECONDARY_RESEARCH_PROVIDER", "")
    settings = get_settings()
    assert settings.secondary_research_provider == ""


def test_unknown_secondary_provider_is_rejected(monkeypatch):
    from ai_company.config import get_settings

    monkeypatch.setenv("SECONDARY_RESEARCH_PROVIDER", "untrusted-provider")
    with pytest.raises(ValueError, match="SECONDARY_RESEARCH_PROVIDER"):
        get_settings()


@pytest.mark.parametrize("call_limit", ["3", "6"])
def test_council_call_limit_is_hard_bounded(monkeypatch, call_limit):
    from ai_company.config import get_settings

    monkeypatch.setenv("MAX_AGENT_CALLS_PER_REVIEW", call_limit)
    with pytest.raises(ValueError, match="between 4 and 5"):
        get_settings()


def test_default_council_has_a_second_provider_and_five_call_ceiling(monkeypatch):
    from ai_company.config import get_settings

    monkeypatch.delenv("SECONDARY_RESEARCH_PROVIDER", raising=False)
    monkeypatch.delenv("MAX_AGENT_CALLS_PER_REVIEW", raising=False)
    settings = get_settings()
    assert settings.secondary_research_provider == "groq"
    assert settings.max_agent_calls_per_review == 5
