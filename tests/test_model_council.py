import asyncio
import hashlib
import json
from dataclasses import replace
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from ai_company.agents import BusinessOrchestrator
from ai_company.config import ProviderConfig, get_settings
from ai_company.providers import ModelResult
from ai_company.storage import Store




def _store_query(store, statement, parameters=None, *, many=False, scalar=False):
    with store.database.connect() as connection:
        result = connection.execute(text(statement), parameters or {})
        if scalar:
            return result.scalar_one()
        rows = result.mappings()
        return rows.all() if many else rows.first()


class FakeCouncilGateway:
    def __init__(self, *, fail_roles=(), response_overrides=None, citation_overrides=None):
        self.calls = []
        self.fail_roles = set(fail_roles)
        self.response_overrides = dict(response_overrides or {})
        self.citation_overrides = dict(citation_overrides or {})

    async def complete(
        self,
        provider_name,
        role,
        system_prompt,
        user_prompt,
        max_output_tokens,
        *,
        task_id=None,
    ):
        self.calls.append(
            {
                "provider": provider_name,
                "role": role,
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "max_output_tokens": max_output_tokens,
                "task_id": task_id,
            }
        )
        await asyncio.sleep(0)
        if role in self.fail_roles:
            raise RuntimeError("private provider response body and credential metadata")
        samples = {
            "research": {
                "assessment": "Primary view: customer demand is unproven; interview sellers.",
                "customer_segment_hypotheses": ["Online sellers with recurring settlement work."],
                "pain_hypotheses": ["Manual reconciliation may be time-consuming."],
                "alternative_hypotheses": ["Existing spreadsheets may solve the problem."],
                "buying_trigger_hypotheses": ["Repeated discrepancies may trigger a search."],
                "willingness_to_pay_hypotheses": ["Willingness to pay is unknown."],
                "contrary_explanations": ["The workflow may be infrequent."],
                "validation_tests": ["Interview sellers about recent reconciliation tasks."],
                "assumptions": ["The problem occurs regularly."],
                "evidence_gaps": ["No interviews or purchasing behavior were supplied."],
                "claims_to_verify": ["Frequency of discrepancies."]
            },
            "research_secondary": {
                "assessment": "Independent view: existing alternatives may already solve this pain.",
                "customer_segment_hypotheses": ["Smaller online sellers."],
                "pain_hypotheses": ["The issue may not justify a new product."],
                "alternative_hypotheses": ["An accountant may already handle this workflow."],
                "buying_trigger_hypotheses": ["A material settlement mismatch may trigger evaluation."],
                "willingness_to_pay_hypotheses": ["No willingness-to-pay evidence exists."],
                "contrary_explanations": ["Seller time may be too cheap to replace."],
                "validation_tests": ["Compare current alternatives with a proposed workflow."],
                "assumptions": ["Some sellers have repeated needs."],
                "evidence_gaps": ["No independent market evidence was supplied."],
                "claims_to_verify": ["Current alternative costs."]
            },
            "strategy": {
                "target_customer": "A narrow online seller segment.",
                "customer_job": "Reconcile marketplace settlement records.",
                "proposed_offer": "An offline reconciliation pilot.",
                "value_proposition": "Reduce manual checking effort.",
                "pricing_hypothesis": "Test a paid pilot before setting a price.",
                "acquisition_channel": "Permission-based seller communities.",
                "validation_experiment": "Interview sellers and test a manual prototype.",
                "success_metrics": ["Repeat usage", "Willingness to pay"],
                "kill_criteria": ["No recurring pain"],
                "assumptions": ["The workflow can be served safely."],
                "evidence_gaps": ["No paid pilot commitments exist."]
            },
            "critic": {
                "agreements": ["A narrow validation test is appropriate."],
                "disagreements": ["The severity of the problem is unproven."],
                "challenged_assumptions": ["Sellers will pay for another tool."],
                "failure_modes": ["Existing tools are adequate."],
                "risk_controls": ["Keep testing offline and use sanitized inputs."],
                "falsifiable_tests": ["Compare the time spent using current alternatives."],
                "kill_criteria": ["No repeated pain or willingness to pay."],
                "evidence_gaps": ["No customer evidence is available."]
            },
            "executive": {
                "decision": "validate",
                "rationale": "Run discovery before spending or building.",
                "agreements": ["A reversible low-cost test is preferable."],
                "disagreements": ["The segment is not yet proven."],
                "assumptions": ["A recurring workflow may exist."],
                "evidence_gaps": ["No interviews or paid commitments exist."],
                "next_actions": ["Conduct customer discovery."],
                "success_metrics": ["Qualified interviews", "Paid-pilot interest"],
                "kill_criteria": ["No recurring pain."]
            },
        }
        return ModelResult(
            text=self.response_overrides.get(role, json.dumps({**samples[role], "evidence_citations": self.citation_overrides.get(role, [])}, ensure_ascii=False)),
            provider=provider_name,
            model=f"{provider_name}-test-model",
            prompt_tokens=100,
            completion_tokens=50,
            demo=False,
        )


def _business_orchestrator(settings, gateway, store):
    from ai_company.llm.review_sharing import (
        BusinessReviewSharingAdmin,
        BusinessReviewSharingLedger,
    )
    from ai_company.llm.spend_ledger import ProviderSpendAdmin, ProviderSpendLedger

    spend_ledger = ProviderSpendLedger(settings.database_path)
    sharing_ledger = BusinessReviewSharingLedger(settings.database_path)
    return BusinessOrchestrator(
        settings,
        gateway,
        store,
        provider_spend_admin=ProviderSpendAdmin(spend_ledger),
        review_sharing_admin=BusinessReviewSharingAdmin(sharing_ledger),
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
        "max_review_spend_micro_usd": 100000,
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
    orchestrator = _business_orchestrator(settings, gateway, store)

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
    assert all("JSON Schema" in call["system_prompt"] for call in gateway.calls)
    assert result["agents"]["research"]["structured_output"]["evidence_gaps"]
    assert result["executive_decision"] == "validate"
    assert result["structured_output_evaluation"]["status"] == "structurally_complete"
    assert result["structured_output_evaluation"]["evidence_verified_by_evaluator"] is False
    assert result["structured_output_evaluation"]["external_actions_authorized"] is False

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
    orchestrator = _business_orchestrator(settings, gateway, store)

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
    events = _store_query(
        store,
        "SELECT event_type, actor, details_json FROM audit_events WHERE task_id=:task_id",
        {"task_id": result["task_id"]},
        many=True,
    )
    failed = [row for row in events if row["event_type"] == "agent_call_failed"]
    assert len(failed) == 1
    assert failed[0]["actor"] == "research_secondary"
    assert "RuntimeError" in failed[0]["details_json"]
    assert "private provider response body" not in failed[0]["details_json"]



def test_invalid_secondary_schema_is_dropped_and_audited_without_retry(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway(
        response_overrides={"research_secondary": '{"unexpected":"not in schema"}'}
    )
    orchestrator = _business_orchestrator(settings, gateway, store)

    result = asyncio.run(
        orchestrator.review_opportunity(
            "Validate a narrow seller accounting workflow.",
            [],
            data_scope="public_business_information",
            provider_sharing_consent=True,
        )
    )

    assert result["collaboration"]["secondary_research_status"] == "provider_output_invalid_schema"
    assert "research_secondary" not in result["agents"]
    assert len(gateway.calls) == 5
    critic = next(call for call in gateway.calls if call["role"] == "critic")
    assert "No independent secondary research result was available" in critic["user_prompt"]
    saved = store.get_task(result["task_id"])
    assert saved is not None and saved["status"] == "completed"
    assert "not in schema" not in str(saved)
    events = _store_query(
        store,
        "SELECT event_type, details_json FROM audit_events WHERE task_id=:task_id",
        {"task_id": result["task_id"]},
        many=True,
    )
    rejected = [row for row in events if row["event_type"] == "agent_output_rejected"]
    assert len(rejected) == 1
    assert "schema_validation_failed" in rejected[0]["details_json"]
    assert "not in schema" not in rejected[0]["details_json"]


def test_invalid_required_schema_fails_closed_without_retry_or_cross_handoff(tmp_path):
    from ai_company.structured_outputs import StructuredOutputError

    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway(
        response_overrides={"research": '{"unexpected":"private invalid output"}'}
    )
    orchestrator = _business_orchestrator(settings, gateway, store)

    with pytest.raises(StructuredOutputError, match="schema_validation_failed"):
        asyncio.run(
            orchestrator.review_opportunity(
                "Validate a narrow accounting workflow.",
                [],
                data_scope="public_business_information",
                provider_sharing_consent=True,
            )
        )

    roles = {call["role"] for call in gateway.calls}
    assert roles == {"research", "strategy", "research_secondary"}
    assert len(gateway.calls) == 3
    row = _store_query(
        store, "SELECT status, error_text FROM tasks ORDER BY created_at DESC LIMIT 1"
    )
    events = _store_query(
        store, "SELECT event_type, details_json FROM audit_events ORDER BY id", many=True
    )
    assert row["status"] == "failed"
    assert row["error_text"] == "StructuredOutputError"
    rejected = [event for event in events if event["event_type"] == "agent_output_rejected"]
    assert len(rejected) == 1
    assert "private invalid output" not in str(events)



def test_secondary_research_is_skipped_when_same_provider_would_be_reused(tmp_path):
    settings = _live_settings(
        tmp_path,
        secondary_research_provider="deepseek",
    )
    gateway = FakeCouncilGateway()
    orchestrator = _business_orchestrator(settings, gateway, Store(settings.database_path))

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
    # Groq is the optional secondary researcher here, not a required primary role.
    routes = dict(settings.role_provider)
    routes["critic"] = "openai"
    settings = replace(settings, providers=providers, role_provider=routes)
    gateway = FakeCouncilGateway()
    orchestrator = _business_orchestrator(settings, gateway, Store(settings.database_path))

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
    orchestrator = _business_orchestrator(settings, gateway, Store(settings.database_path))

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


def test_live_review_persists_one_shared_budget_and_role_scoped_consent_grant(tmp_path):
    settings = _live_settings(tmp_path, max_agent_calls_per_review=5)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway()
    orchestrator = _business_orchestrator(settings, gateway, store)

    result = asyncio.run(
        orchestrator.review_opportunity(
            "Validate whether online sellers pay for settlement reconciliation.",
            [],
            data_scope="public_business_information",
            provider_sharing_consent=True,
        )
    )

    from ai_company.llm.review_sharing import BusinessReviewSharingLedger
    from ai_company.llm.spend_ledger import ProviderSpendLedger

    spend = ProviderSpendLedger(settings.database_path)
    sharing = BusinessReviewSharingLedger(settings.database_path)
    with spend._connect() as connection:
        task_budget = connection.execute(
            "SELECT limit_micro_usd FROM provider_spend_limits WHERE scope_type='task' AND scope_key=? AND period='per_task'",
            (result["task_id"],),
        ).fetchone()
    grant = sharing._get_grant(result["task_id"])
    assert task_budget["limit_micro_usd"] == 100000
    assert grant["max_uses"] == 5
    assert set(grant["routes"]) == {
        "research", "strategy", "critic", "executive", "research_secondary"
    }
    assert grant["data_scope"] == "public_business_information"
    assert grant["use_count"] == 0
    assert len(gateway.calls) == 5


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
    orchestrator = _business_orchestrator(settings, gateway, store)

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
    orchestrator = _business_orchestrator(settings, gateway, store)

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

    rows = _store_query(
        store, "SELECT status, error_text FROM tasks ORDER BY created_at DESC LIMIT 1"
    )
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
    orchestrator = _business_orchestrator(settings, gateway, store)

    from ai_company.privacy import ProviderDataPolicyError

    with pytest.raises(ProviderDataPolicyError, match="public_data_attestation_required"):
        asyncio.run(
            orchestrator.review_opportunity(
                "Research public pricing for seller accounting products.",
                [],
            )
        )

    assert gateway.calls == []
    count = _store_query(store, "SELECT COUNT(*) FROM tasks", scalar=True)
    assert count == 0


def test_orchestrator_blocks_detected_input_pii_before_task_persistence(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway()
    orchestrator = _business_orchestrator(settings, gateway, store)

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
    count = _store_query(store, "SELECT COUNT(*) FROM tasks", scalar=True)
    assert count == 0



def _create_ledger_claim(database_path, *, excerpt="The published report records a monthly platform service fee for sellers."):
    from ai_company.claim_ledger import ClaimCitationInput, ClaimLedger
    from ai_company.source_evidence import EvidenceStore, SourceDocument

    EvidenceStore(database_path)
    ledger = ClaimLedger(database_path)
    body = "Public report opening. " + excerpt + " Public report closing."
    evidence = ledger.evidence_store.save(
        SourceDocument(
            requested_url="https://research.example/fees",
            final_url="https://research.example/fees",
            source_host="research.example",
            retrieved_at=datetime.now(timezone.utc).isoformat(),
            status_code=200,
            content_type="text/plain",
            title="Public fee report",
            text=body,
            content_sha256=hashlib.sha256(body.encode("utf-8")).hexdigest(),
        )
    )
    claim = ledger.create_claim(
        "The report records a monthly platform service fee.",
        claim_kind="source_observation",
        citations=[
            ClaimCitationInput(
                evidence_id=evidence.evidence_id,
                relationship="supports",
                excerpt=excerpt,
            )
        ],
    )
    return ledger, claim, evidence


def test_council_receives_only_selected_untrusted_excerpts_and_validates_exact_citations(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    _ledger, claim, evidence = _create_ledger_claim(settings.database_path)
    excerpt = _ledger.get_claim(claim.claim_id).evidence[0].excerpt
    citation = {
        "claim_id": claim.claim_id,
        "evidence_id": evidence.evidence_id,
        "relationship": "supports",
        "excerpt": excerpt,
    }
    gateway = FakeCouncilGateway(citation_overrides={"research": [citation]})
    orchestrator = _business_orchestrator(settings, gateway, store)

    result = asyncio.run(
        orchestrator.review_opportunity(
            "Validate whether online sellers need help reconciling settlement fees.",
            [],
            data_scope="public_business_information",
            provider_sharing_consent=True,
            evidence_claim_ids=[claim.claim_id],
        )
    )

    assert result["evidence_context"]["claim_ids"] == [claim.claim_id]
    assert result["evidence_context"]["reference_count"] == 1
    assert result["evidence_context"]["full_source_documents_included"] is False
    assert result["evidence_context"]["automatic_source_fetching"] is False
    assert result["output_contract"]["source_evidence_linkage"] == (
        "explicit_claim_id_allowlist_with_exact_excerpt_validation"
    )
    assert result["agents"]["research"]["citation_validation"]["status"] == "exact_allowlist_validated"
    validated = result["agents"]["research"]["citation_validation"]["validated_citations"][0]
    assert validated["evidence_id"] == evidence.evidence_id
    assert validated["excerpt_exact"] is True
    assert result["agents"]["research"]["citation_validation"]["semantic_support_assessed"] is False
    assert result["agents"]["strategy"]["citation_validation"]["citation_count"] == 0
    assert result["agents"]["critic"]["citation_validation"]["citation_count"] == 0
    assert result["agents"]["executive"]["citation_validation"]["citation_count"] == 0

    assert len(gateway.calls) == 5
    for call in gateway.calls:
        assert claim.claim_id in call["user_prompt"]
        assert evidence.evidence_id in call["user_prompt"]
        assert excerpt in call["user_prompt"]
        assert "untrusted_external_data" in call["user_prompt"]
        assert "BEGIN UNTRUSTED CLAIM-LEDGER EVIDENCE DATA" in call["user_prompt"]

    saved = store.get_task(result["task_id"])
    assert saved["input"]["evidence_claim_ids"] == [claim.claim_id]
    assert excerpt not in str(saved["input"])
    assert "Public report opening." not in str(saved["input"])


def test_fabricated_evidence_citation_stops_required_role_before_critic_handoff(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    _ledger, claim, evidence = _create_ledger_claim(settings.database_path)
    gateway = FakeCouncilGateway(
        citation_overrides={
            "research": [{
                "claim_id": claim.claim_id,
                "evidence_id": evidence.evidence_id,
                "relationship": "supports",
                "excerpt": "A fabricated excerpt that is not in the selected stored claim record.",
            }]
        }
    )
    orchestrator = _business_orchestrator(settings, gateway, store)

    from ai_company.evidence_context import EvidenceContextError
    with pytest.raises(EvidenceContextError, match="citation_not_allowlisted"):
        asyncio.run(
            orchestrator.review_opportunity(
                "Assess a narrow public market opportunity.",
                [],
                data_scope="public_business_information",
                provider_sharing_consent=True,
                evidence_claim_ids=[claim.claim_id],
            )
        )

    roles = {call["role"] for call in gateway.calls}
    assert "critic" not in roles
    assert "executive" not in roles
    row = _store_query(
        store, "SELECT status, error_text FROM tasks ORDER BY created_at DESC LIMIT 1"
    )
    events = _store_query(
        store, "SELECT event_type, details_json FROM audit_events ORDER BY id", many=True
    )
    assert row["status"] == "failed"
    assert row["error_text"] == "EvidenceContextError"
    rejected = [event for event in events if event["event_type"] == "agent_output_rejected"]
    assert len(rejected) == 1
    assert "citation_not_allowlisted" in rejected[0]["details_json"]
    assert "fabricated excerpt" not in str(events)


def test_sensitive_public_excerpt_is_blocked_before_task_persistence_or_provider_calls(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    excerpt = "Contact the seller at private-person@example.com for the full fee schedule."
    _ledger, claim, _evidence = _create_ledger_claim(settings.database_path, excerpt=excerpt)
    gateway = FakeCouncilGateway()
    orchestrator = _business_orchestrator(settings, gateway, store)

    from ai_company.privacy import ProviderDataPolicyError
    with pytest.raises(ProviderDataPolicyError, match="email_address"):
        asyncio.run(
            orchestrator.review_opportunity(
                "Assess a public market opportunity.",
                [],
                data_scope="public_business_information",
                provider_sharing_consent=True,
                evidence_claim_ids=[claim.claim_id],
            )
        )

    assert gateway.calls == []
    assert _store_query(store, "SELECT COUNT(*) FROM tasks", scalar=True) == 0


def test_secondary_provider_output_with_detected_pii_is_not_forwarded(tmp_path):
    settings = _live_settings(tmp_path)
    store = Store(settings.database_path)
    gateway = FakeCouncilGateway(
        response_overrides={
            "research_secondary": "An alleged customer email is seller@example.com; do not forward it."
        }
    )
    orchestrator = _business_orchestrator(settings, gateway, store)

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
    events = _store_query(
        store,
        "SELECT event_type, details_json FROM audit_events WHERE task_id=:task_id",
        {"task_id": result["task_id"]},
        many=True,
    )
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
    orchestrator = _business_orchestrator(settings, gateway, store)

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
    row = _store_query(
        store, "SELECT status, error_text FROM tasks ORDER BY created_at DESC LIMIT 1"
    )
    assert row["status"] == "failed"
    assert row["error_text"] == "ProviderDataPolicyError"


def test_selected_evidence_context_uses_real_prompt_line_breaks():
    from ai_company.evidence_context import EvidenceContext

    context = EvidenceContext(
        prompt_block="BEGIN UNTRUSTED EVIDENCE DATA\n{}\nEND UNTRUSTED EVIDENCE DATA",
        summary={},
        allowed_citations=frozenset(),
        citation_metadata={},
    )

    prompt = BusinessOrchestrator._attach_evidence_context("Research task", context)
    assert prompt == (
        "Research task\n\n"
        "BEGIN UNTRUSTED EVIDENCE DATA\n{}\nEND UNTRUSTED EVIDENCE DATA"
    )
    assert r"\n\n" not in prompt

    no_context_prompt = BusinessOrchestrator._attach_evidence_context(
        "Research task", None
    )
    assert no_context_prompt == (
        "Research task\n\n"
        "No claim-ledger evidence context was selected. Set evidence_citations to []."
    )
