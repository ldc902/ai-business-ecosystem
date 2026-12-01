from __future__ import annotations

import sqlite3

import pytest

from ai_company.agent_message_ledger import AGENT_IDS
from ai_company.agent_registry import (
    AgentRegistry,
    AgentRegistryError,
)


def configured(registry: AgentRegistry, agent_id: str = "research"):
    return registry.configure_agent(
        agent_id,
        display_name="Research Specialist",
        role="research",
        provider="groq",
        model="llama-3.3-70b-versatile",
        adapter_version="openai-compatible-chat-v1",
        modalities=["text"],
        capabilities=["evidence_research", "source_synthesis"],
        declared_scopes=["research:read", "web:search"],
        actor="local-human-owner",
        reason="Configure the first research agent profile.",
    )


def test_registry_seeds_all_builtin_identities_without_enabling_dispatch(tmp_path):
    database = str(tmp_path / "agents.sqlite3")
    registry = AgentRegistry(database)

    profiles = registry.list_agents()
    assert {item["agent_id"] for item in profiles} == set(AGENT_IDS)
    assert all(item["status"] == "registered" for item in profiles)
    assert all(item["provider"] is None for item in profiles)
    assert all(item["model"] is None for item in profiles)
    assert all(item["runtime_routing_enabled"] is False for item in profiles)
    assert all(item["effective_permissions_managed_elsewhere"] is True for item in profiles)

    reopened = AgentRegistry(database)
    assert len(reopened.list_agents()) == len(AGENT_IDS)
    assert len(reopened.list_events("research")) == 1
    assert reopened.list_events("research")[0]["event_type"] == "agent_registered"


def test_profile_configuration_records_provider_model_capabilities_and_scopes(tmp_path):
    registry = AgentRegistry(str(tmp_path / "agents.sqlite3"))

    profile = configured(registry)

    assert profile["agent_id"] == "research"
    assert profile["display_name"] == "Research Specialist"
    assert profile["provider"] == "groq"
    assert profile["model"] == "llama-3.3-70b-versatile"
    assert profile["adapter_version"] == "openai-compatible-chat-v1"
    assert profile["modalities"] == ["text"]
    assert profile["capabilities"] == ["evidence_research", "source_synthesis"]
    assert profile["declared_scopes"] == ["research:read", "web:search"]
    assert profile["status"] == "registered"
    assert profile["version"] == 2
    assert profile["runtime_routing_enabled"] is False
    assert profile["effective_permissions_managed_elsewhere"] is True


def test_profile_events_are_append_only_and_bind_version_metadata(tmp_path):
    registry = AgentRegistry(str(tmp_path / "agents.sqlite3"))
    configured(registry)

    events = registry.list_events("research")
    assert [event["event_type"] for event in events] == [
        "agent_registered",
        "agent_configured",
    ]
    assert [event["sequence"] for event in events] == [1, 2]
    assert events[1]["actor"] == "local-human-owner"
    assert events[1]["details"]["version"] == 2
    assert len(events[1]["payload_sha256"]) == 64

    with sqlite3.connect(registry.database_path) as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "UPDATE agent_registry_events SET reason='rewritten' "
                "WHERE agent_id='research' AND sequence=2"
            )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "DELETE FROM agent_registry_events "
                "WHERE agent_id='research' AND sequence=2"
            )

        with pytest.raises(sqlite3.IntegrityError, match="cannot be deleted"):
            connection.execute(
                "DELETE FROM agent_registry WHERE agent_id='research'"
            )


def test_provider_model_and_adapter_must_be_configured_together(tmp_path):
    registry = AgentRegistry(str(tmp_path / "agents.sqlite3"))
    base = {
        "display_name": "Research Specialist",
        "role": "research",
        "provider": "groq",
        "model": "llama-3.3-70b-versatile",
        "adapter_version": "openai-compatible-chat-v1",
        "modalities": ["text"],
        "capabilities": [],
        "declared_scopes": [],
        "actor": "local-human-owner",
        "reason": "Reject incomplete provider metadata.",
    }

    for overrides in (
        {"provider": None},
        {"model": None},
        {"adapter_version": None},
    ):
        with pytest.raises(AgentRegistryError, match="supplied together"):
            registry.configure_agent("research", **(base | overrides))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("provider", "unknown_vendor"),
        ("model", "bad model id"),
        ("adapter_version", "bad adapter version"),
        ("role", "Research Role"),
        ("display_name", "x"),
        ("modalities", ["text", "text"]),
        ("modalities", ["telepathy"]),
        ("capabilities", ["research", "research"]),
        ("capabilities", ["Not A Slug"]),
        ("declared_scopes", ["web search"]),
        ("declared_scopes", ["web:search", "web:search"]),
    ],
)
def test_invalid_profile_metadata_is_rejected(tmp_path, field, value):
    registry = AgentRegistry(str(tmp_path / "agents.sqlite3"))
    values = {
        "display_name": "Research Specialist",
        "role": "research",
        "provider": "groq",
        "model": "llama-3.3-70b-versatile",
        "adapter_version": "openai-compatible-chat-v1",
        "modalities": ["text"],
        "capabilities": [],
        "declared_scopes": [],
        "actor": "local-human-owner",
        "reason": "Reject invalid profile metadata.",
    }
    values[field] = value

    with pytest.raises(AgentRegistryError):
        registry.configure_agent("research", **values)


def test_unknown_agent_and_unsafe_actor_are_rejected(tmp_path):
    registry = AgentRegistry(str(tmp_path / "agents.sqlite3"))
    with pytest.raises(AgentRegistryError, match="built-in"):
        registry.get_agent("unregistered_agent")

    values = {
        "display_name": "Research Specialist",
        "role": "research",
        "provider": "groq",
        "model": "llama-3.3-70b-versatile",
        "adapter_version": "openai-compatible-chat-v1",
        "modalities": ["text"],
        "capabilities": [],
        "declared_scopes": [],
        "actor": "invalid actor",
        "reason": "Reject unsafe audit identity.",
    }
    with pytest.raises(AgentRegistryError, match="actor"):
        registry.configure_agent("research", **values)


def test_agent_cannot_be_enabled_until_provider_adapter_metadata_is_complete(tmp_path):
    registry = AgentRegistry(str(tmp_path / "agents.sqlite3"))

    with pytest.raises(AgentRegistryError, match="Configure provider"):
        registry.transition_agent(
            "research",
            new_status="enabled",
            actor="local-human-owner",
            reason="Attempt to enable an unconfigured agent.",
        )

    configured(registry)
    profile, changed = registry.transition_agent(
        "research",
        new_status="enabled",
        actor="local-human-owner",
        reason="Enable the configured registry identity.",
    )
    assert changed is True
    assert profile["status"] == "enabled"
    # Registry enablement is not proof of dispatch integration or permission grants.
    assert profile["runtime_routing_enabled"] is False
    assert profile["effective_permissions_managed_elsewhere"] is True


def test_enabled_agent_must_be_paused_before_profile_reconfiguration(tmp_path):
    registry = AgentRegistry(str(tmp_path / "agents.sqlite3"))
    configured(registry)
    registry.transition_agent(
        "research",
        new_status="enabled",
        actor="local-human-owner",
        reason="Enable the configured registry identity.",
    )

    with pytest.raises(AgentRegistryError, match="Pause the agent"):
        configured(registry)


def test_pause_reconfigure_and_reenable_are_audited_separately(tmp_path):
    registry = AgentRegistry(str(tmp_path / "agents.sqlite3"))
    configured(registry)
    registry.transition_agent(
        "research",
        new_status="enabled",
        actor="local-human-owner",
        reason="Enable the configured registry identity.",
    )
    paused, changed = registry.transition_agent(
        "research",
        new_status="paused",
        actor="local-human-owner",
        reason="Pause before changing the model assignment.",
    )
    assert changed is True and paused["status"] == "paused"

    profile = configured(registry)
    assert profile["version"] == 4

    enabled, _ = registry.transition_agent(
        "research",
        new_status="enabled",
        actor="local-human-owner",
        reason="Re-enable after reviewing the updated profile.",
    )
    assert enabled["status"] == "enabled"
    assert [event["event_type"] for event in registry.list_events("research")] == [
        "agent_registered",
        "agent_configured",
        "agent_enabled",
        "agent_paused",
        "agent_configured",
        "agent_enabled",
    ]


def test_retirement_is_terminal_and_idempotent_transition_does_not_duplicate_events(tmp_path):
    registry = AgentRegistry(str(tmp_path / "agents.sqlite3"))
    _, changed = registry.transition_agent(
        "research",
        new_status="paused",
        actor="local-human-owner",
        reason="Pause before an owner review.",
    )
    assert changed is True

    _, replay_changed = registry.transition_agent(
        "research",
        new_status="paused",
        actor="local-human-owner",
        reason="Repeat the already applied pause request.",
    )
    assert replay_changed is False
    registry.transition_agent(
        "research",
        new_status="retired",
        actor="local-human-owner",
        reason="Retire the identity from future assignment.",
    )
    assert registry.get_agent("research")["status"] == "retired"

    with pytest.raises(AgentRegistryError, match="not allowed"):
        registry.transition_agent(
            "research",
            new_status="paused",
            actor="local-human-owner",
            reason="Attempt a forbidden transition after retirement.",
        )
    with pytest.raises(AgentRegistryError, match="retired"):
        configured(registry)


def test_list_status_and_event_limits_are_bounded(tmp_path):
    registry = AgentRegistry(str(tmp_path / "agents.sqlite3"))

    assert len(registry.list_agents(status="registered")) == len(AGENT_IDS)
    assert registry.list_agents(status="enabled") == []
    with pytest.raises(AgentRegistryError, match="status"):
        registry.list_agents(status="unknown")
    with pytest.raises(AgentRegistryError, match="limit"):
        registry.list_agents(limit=101)
    with pytest.raises(AgentRegistryError, match="limit"):
        registry.list_events("research", limit=501)


def test_registry_does_not_create_or_issue_agent_credentials(tmp_path):
    from ai_company.agent_credentials import AgentCredentialLedger

    database = str(tmp_path / "shared.sqlite3")
    registry = AgentRegistry(database)
    credentials = AgentCredentialLedger(database)
    configured(registry)

    assert credentials.list_credentials(agent_id="research") == []
    assert registry.get_agent("research")["runtime_routing_enabled"] is False
