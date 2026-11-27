import asyncio
import json
from dataclasses import replace

import pytest

from ai_company.agents import BusinessOrchestrator
from ai_company.config import ProviderConfig, get_settings
from ai_company.providers import ModelResult
from ai_company.storage import Store


class FakeCouncilGateway:
    def __init__(self, *, fail_roles=(), response_overrides=None):
        self.calls = []
        self.fail_roles = set(fail_roles)
        self.response_overrides = dict(response_overrides or {})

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
            "research": {
                "customer_pain_hypotheses": ["Primary view: customer demand is unproven; interview sellers."],
                "alternative_solutions": ["Existing spreadsheets", "Current accounting software"],
                "buying_trigger_hypotheses": ["A reconciliation backlog may trigger evaluation."],
                "pricing_hypotheses": ["Test a small fixed monthly price; willingness to pay is unknown."],
                "risks": ["The pain may be infrequent."],
                "evidence_gaps": ["No customer interviews or paid-pilot evidence."],
                "falsification_tests": ["Interview sellers about their current reconciliation workflow."],
            },
            "research_secondary": {
                "counterhypotheses": ["Independent view: existing alternatives may already solve this pain."],
                "missing_segments": ["Seller size and order volume may change the workflow."],
                "distribution_risks": ["Acquiring merchants may be expensive."],
                "failure_modes": ["Data integrations may be fragile."],
                "evidence_gaps": ["No independent customer behavior evidence."],
                "falsification_tests": ["Ask sellers what existing tool they would replace."],
            },
            "strategy": {
                "target_customer_hypothesis": "Small online sellers using manual settlement workflows.",
                "job_to_be_done": "Explain how payouts relate to orders, fees and refunds.",
                "value_proposition": "Reduce reconciliation time.",
                "initial_offer": "A supervised review of one sanitized example.",
                "pricing_hypothesis": "Test willingness to pay after measuring time saved.",
                "acquisition_channel": "Seller communities and referrals.",
                "validation_experiment": "Run interviews before a paid pilot.",
                "estimated_test_budget_vnd": 0,
                "success_metrics": ["Paid-pilot conversion", "Measured time saved"],
                "kill_criteria": ["Stop if sellers do not show repeated pain."],
            },
            "critic": {
                "agreements": ["A narrow validation experiment is reversible."],
                "disagreements": ["Demand and pricing remain unproven."],
                "unsupported_assumptions": ["Sellers will share usable exports."],
                "risks": ["Privacy and format drift may increase costs."],
                "falsifiable_tests": ["Observe the current workflow and time it."],
                "kill_criteria": ["Stop if current tools already solve the problem."],
            },
            "executive": {
                "decision": "validate",
                "rationale": "Only a low-cost validation experiment is justified.",
                "agreements": ["Start with one narrow customer segment."],
                "disagreements": ["Urgency and willingness to pay are unresolved."],
                "assumptions": ["Some sellers may have recurring reconciliation friction."],
                "evidence_gaps": ["No interview or paid-pilot evidence."],
                "next_actions": ["Interview sellers", "Test a paid pilot"],
                "success_metrics": ["Paid-pilot conversion", "Gross margin"],
                "kill_criteria": ["Stop if the problem is not frequent or costly."],
                "estimated_test_budget_vnd": 0,
            },
        }
        return ModelResult(
            text=self.response_overrides.get(
                role,
                json.dumps(samples[role], ensure_ascii=False, sort_keys=True),
            ),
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
            data_scope="public_business_information",
            provider_sharing_consent=True,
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
    assert result["decision_code"] in {"validate", "revise", "stop"}
    assert result["decision_rationale"] == result["structured_decision"]["rationale"]
    assert result["structured_decision"]["estimated_test_budget_vnd"] <= 10_000_000
    assert result["output_quality"]["status"] == "structurally_validated"
    assert result["output_quality"]["factual_accuracy_assessed"] is False
    assert result["output_quality"]["market_demand_verified"] is False
    for role, agent in result["agents"].items():
        assert isinstance(agent["structured_output"], dict)
        assert agent["structured_output"]
        assert agent["quality_assessment"]["status"] == "structurally_validated"
        assert agent["quality_assessment"]["factual_accuracy_assessed"] is False
        call = next(item for item in gateway.calls if item["role"] == role)
        assert "OUTPUT CONTRACT — REQUIRED" in call["system_prompt"]
        assert "Return exactly one valid JSON object" in call["system_prompt"]

    saved = store.get_task(result["task_id"])
    assert saved is not None
    assert saved["status"] == "completed"
    assert saved["result"]["collaboration"] == collaboration



def test_invalid_required_research_json_stops_review_before_later_roles(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway(response_overrides={"research": "not valid JSON"})
    orchestrator = BusinessOrchestrator(settings, gateway, store)

    from ai_company.structured_outputs import StructuredOutputError

    with pytest.raises(StructuredOutputError) as caught:
        asyncio.run(
            orchestrator.review_opportunity(
                "Validate demand for a narrow seller accounting workflow.",
                [],
                data_scope="public_business_information",
                provider_sharing_consent=True,
            )
        )

    assert caught.value.code == "invalid_json"
    roles = {call["role"] for call in gateway.calls}
    assert "research" in roles
    assert "critic" not in roles
    assert "executive" not in roles
    with store._connect() as conn:
        row = conn.execute(
            "SELECT status, error_text, result_json FROM tasks ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    assert row["status"] == "failed"
    assert row["error_text"] == "StructuredOutputError"
    assert row["result_json"] is None
    assert "not valid JSON" not in str(dict(row))


def test_invalid_optional_secondary_json_isolated_and_audited(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway(
        response_overrides={"research_secondary": "not valid JSON"}
    )
    orchestrator = BusinessOrchestrator(settings, gateway, store)

    result = asyncio.run(
        orchestrator.review_opportunity(
            "Validate a narrow seller reconciliation service.",
            [],
            data_scope="public_business_information",
            provider_sharing_consent=True,
        )
    )

    assert result["collaboration"]["secondary_research_status"] == "invalid_structured_output"
    assert "research_secondary" not in result["agents"]
    assert any(call["role"] == "critic" for call in gateway.calls)
    assert any(call["role"] == "executive" for call in gateway.calls)
    saved = store.get_task(result["task_id"])
    assert saved is not None and saved["status"] == "completed"
    assert "not valid JSON" not in str(saved)
    with store._connect() as conn:
        rows = conn.execute(
            "SELECT event_type, actor, details_json FROM audit_events WHERE task_id=?",
            (result["task_id"],),
        ).fetchall()
    invalid = [row for row in rows if row["event_type"] == "agent_output_invalid"]
    assert len(invalid) == 1
    assert invalid[0]["actor"] == "research_secondary"
    assert "invalid_json" in invalid[0]["details_json"]
    assert "not valid JSON" not in invalid[0]["details_json"]


def test_demo_gateway_outputs_structured_payloads_and_executive_decision(tmp_path):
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
            "Explore a narrow business validation opportunity.",
            [],
            data_scope="public_business_information",
            provider_sharing_consent=True,
        )
    )

    assert result["decision_code"] == "validate"
    assert result["output_quality"]["status"] == "structurally_validated"
    assert result["collaboration"]["live_model_calls"] == 0
    assert all(
        item["quality_assessment"]["status"] == "structurally_validated"
        for item in result["agents"].values()
    )


def test_secondary_provider_failure_is_isolated_and_audited(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway(fail_roles={"research_secondary"})
    orchestrator = BusinessOrchestrator(settings, gateway, store)

    result = asyncio.run(
        orchestrator.review_opportunity(
            "Test demand for a small accounting automation service.",
            [],
            data_scope="public_business_information",
            provider_sharing_consent=True,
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
            data_scope="public_business_information",
            provider_sharing_consent=True,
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
            data_scope="public_business_information",
            provider_sharing_consent=True,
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
            data_scope="public_business_information",
            provider_sharing_consent=True,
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
            "Explore one low-cost software business idea.",
            [],
            data_scope="public_business_information",
            provider_sharing_consent=True,
        )
    )

    assert result["collaboration"]["demo_mode"] is True
    assert result["collaboration"]["live_model_calls"] == 0
    assert result["collaboration"]["distinct_provider_researcher_used"] is False
    assert all(item["demo"] is True for item in result["agents"].values())
    assert result["agents"]["research_secondary"]["provider"] == "groq"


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
                data_scope="public_business_information",
                provider_sharing_consent=True,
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



def test_orchestrator_rejects_live_review_without_attestation_before_creating_task(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway()
    orchestrator = BusinessOrchestrator(settings, gateway, store)

    from ai_company.privacy import ProviderDataPolicyError

    with pytest.raises(ProviderDataPolicyError, match="public_data_attestation_required"):
        asyncio.run(
            orchestrator.review_opportunity(
                "Research public pricing for seller accounting products.",
                [],
            )
        )

    assert gateway.calls == []
    with store._connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    assert count == 0


def test_orchestrator_blocks_detected_input_pii_before_task_persistence(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway()
    orchestrator = BusinessOrchestrator(settings, gateway, store)

    from ai_company.privacy import ProviderDataPolicyError

    with pytest.raises(ProviderDataPolicyError, match="email_address"):
        asyncio.run(
            orchestrator.review_opportunity(
                "Research workflow demand for seller@example.com.",
                [],
                data_scope="public_business_information",
                provider_sharing_consent=True,
            )
        )

    assert gateway.calls == []
    with store._connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    assert count == 0


def test_secondary_provider_output_with_detected_pii_is_not_forwarded(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway(
        response_overrides={
            "research_secondary": "An alleged customer email is seller@example.com; do not forward it."
        }
    )
    orchestrator = BusinessOrchestrator(settings, gateway, store)

    result = asyncio.run(
        orchestrator.review_opportunity(
            "Research public pricing for seller accounting products.",
            [],
            data_scope="public_business_information",
            provider_sharing_consent=True,
        )
    )

    assert result["collaboration"]["secondary_research_status"] == "provider_output_blocked_sensitive_data"
    assert "research_secondary" not in result["agents"]
    critic = next(call for call in gateway.calls if call["role"] == "critic")
    executive = next(call for call in gateway.calls if call["role"] == "executive")
    assert "seller@example.com" not in critic["user_prompt"]
    assert "seller@example.com" not in executive["user_prompt"]
    saved = store.get_task(result["task_id"])
    assert saved is not None
    assert "seller@example.com" not in str(saved["result"])
    with store._connect() as conn:
        events = conn.execute(
            "SELECT event_type, details_json FROM audit_events WHERE task_id=?",
            (result["task_id"],),
        ).fetchall()
    blocked = [row for row in events if row["event_type"] == "agent_call_output_blocked"]
    assert len(blocked) == 1
    assert "email_address" in blocked[0]["details_json"]
    assert "seller@example.com" not in blocked[0]["details_json"]


def test_required_research_output_with_detected_pii_stops_cross_provider_flow(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway(
        response_overrides={
            "research": "The customer contact address is person@example.com."
        }
    )
    orchestrator = BusinessOrchestrator(settings, gateway, store)

    from ai_company.privacy import ProviderDataPolicyError

    with pytest.raises(ProviderDataPolicyError, match="email_address"):
        asyncio.run(
            orchestrator.review_opportunity(
                "Research public pricing for seller accounting products.",
                [],
                data_scope="public_business_information",
                provider_sharing_consent=True,
            )
        )

    roles = {call["role"] for call in gateway.calls}
    assert "critic" not in roles
    assert "executive" not in roles
    with store._connect() as conn:
        row = conn.execute(
            "SELECT status, error_text FROM tasks ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    assert row["status"] == "failed"
    assert row["error_text"] == "ProviderDataPolicyError"
