from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from ai_company.council_review_candidate_builder import CouncilReviewCandidateBuildUnavailable
from ai_company.council_review_ledger import CouncilReviewLedger
from ai_company.council_review_round_registration import (
    CouncilReviewRoundRegistrationBlocked,
    CouncilReviewRoundRegistrationService,
    CouncilReviewRoundRegistrationUnavailable,
)
from council_review_evidence_fixtures import build_inputs


READ_TOKEN = "temporary-github-read-token"


def stamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


class StubSourceVerifier:
    def __init__(self, result):
        self.result = result
        self.calls = []
        self.tokens = []

    def verify(self, envelope, *, authorization_token=None):
        self.calls.append(envelope)
        self.tokens.append(authorization_token)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class StubCheckVerifier:
    def __init__(self, result):
        self.result = result
        self.calls = []
        self.tokens = []

    def verify(self, envelope, *, authorization_token=None):
        self.calls.append(envelope)
        self.tokens.append(authorization_token)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class StubPolicyVerifier:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def verify(self, envelope):
        self.calls.append(envelope)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class StubCandidateBuilder:
    def __init__(self, result):
        self.result = result
        self.calls = []
        self.authorization_tokens = []

    def build(self, pull_request_number, *, round_id=None, authorization_token=None):
        self.calls.append(pull_request_number)
        self.authorization_tokens.append(authorization_token)
        self.round_ids = getattr(self, "round_ids", []) + [round_id]
        if isinstance(self.result, Exception):
            raise self.result
        if round_id is not None:
            return replace(self.result, round_id=round_id)
        return self.result


class StubPolicyFactory:
    def __init__(self, result):
        self.result = result
        self.tokens = []
        self.verifiers = []

    def __call__(self, token):
        self.tokens.append(token)
        verifier = StubPolicyVerifier(self.result)
        self.verifiers.append(verifier)
        return verifier


def make_service(tmp_path, *, envelope=None, source=None, checks=None, policy=None, candidate_builder=None):
    if envelope is None or source is None or checks is None or policy is None:
        built_envelope, built_source, built_checks, built_policy = build_inputs()
        envelope = envelope or built_envelope
        source = source or built_source
        checks = checks or built_checks
        policy = policy or built_policy

    ledger = CouncilReviewLedger(str(tmp_path / "round-registration.sqlite3"))
    source_verifier = StubSourceVerifier(source)
    check_verifier = StubCheckVerifier(checks)
    policy_factory = StubPolicyFactory(policy)
    service = CouncilReviewRoundRegistrationService(
        ledger=ledger,
        source_verifier=source_verifier,
        check_verifier=check_verifier,
        policy_verifier_factory=policy_factory,
        candidate_builder=candidate_builder,
    )
    return service, ledger, envelope, source_verifier, check_verifier, policy_factory


def round_count(ledger: CouncilReviewLedger) -> int:
    with sqlite3.connect(ledger.database_path) as connection:
        row = connection.execute("SELECT COUNT(*) FROM council_review_rounds").fetchone()
    return int(row[0])


def test_register_persists_round_only_after_all_three_verifiers_accept(tmp_path):
    service, ledger, envelope, source, checks, policy_factory = make_service(tmp_path)

    result = service.register(envelope, read_token=READ_TOKEN)

    assert result["status"] == "registered"
    assert result["round_id"] == envelope.round_id
    assert result["envelope_sha256"] == envelope.sha256
    assert result["admission_evidence_sha256"]
    assert result["source_evidence_sha256"] == source.result.evidence_sha256
    assert result["check_inventory_sha256"] == checks.result.sha256
    assert result["policy_evidence_sha256"] == policy_factory.verifiers[0].result.sha256
    assert result["ci_run_id"] == envelope.required_ci_run_ids[0]
    assert result["codeql_run_id"] == envelope.required_codeql_run_ids[0]
    assert result["deployment_inventory_complete"] is True
    assert result["assignments_created"] is False
    assert result["votes_created"] is False
    assert result["model_execution_proven"] is False
    assert result["merge_authorized"] is False
    assert result["deployment_authorized"] is False
    assert len(source.calls) == len(checks.calls) == 1
    assert source.tokens == [READ_TOKEN]
    assert checks.tokens == [READ_TOKEN]
    assert policy_factory.tokens == [READ_TOKEN]
    assert round_count(ledger) == 1
    stored = ledger.get_round(envelope.round_id)
    assert stored["envelope_sha256"] == envelope.sha256
    assert stored["policy_version"] == "stage98/1"
    assert ledger.list_assignments(envelope.round_id) == []
    assert ledger.list_votes(envelope.round_id) == []
    assert READ_TOKEN not in str(result)
    assert READ_TOKEN not in str(ledger.list_events(envelope.round_id))


def test_invalid_or_stale_envelope_is_rejected_before_verifier_or_token_use(tmp_path):
    old = datetime.now(timezone.utc) - timedelta(minutes=10)
    envelope, source_result, checks_result, policy_result = build_inputs(now=stamp(old))
    service, ledger, envelope, source, checks, policy_factory = make_service(
        tmp_path,
        envelope=envelope,
        source=source_result,
        checks=checks_result,
        policy=policy_result,
    )

    with pytest.raises(CouncilReviewRoundRegistrationBlocked, match="five-minute freshness"):
        service.register(envelope, read_token=READ_TOKEN)

    assert source.calls == []
    assert checks.calls == []
    assert policy_factory.tokens == []
    assert round_count(ledger) == 0


def test_future_dated_envelope_is_rejected_before_verifier_or_token_use(tmp_path):
    service, ledger, envelope, source, checks, policy_factory = make_service(tmp_path)
    future = stamp(datetime.now(timezone.utc) + timedelta(minutes=1))
    envelope = replace(envelope, created_at=future, verified_at=future)

    with pytest.raises(CouncilReviewRoundRegistrationBlocked, match="future timestamps"):
        service.register(envelope, read_token=READ_TOKEN)

    assert source.calls == []
    assert checks.calls == []
    assert policy_factory.tokens == []
    assert round_count(ledger) == 0


@pytest.mark.parametrize(
    "token",
    ["", "contains whitespace", "x" * 4097, "bad\ttoken"],
)
def test_malformed_read_token_is_rejected_before_verifiers(tmp_path, token):
    service, ledger, envelope, source, checks, policy_factory = make_service(tmp_path)

    with pytest.raises(CouncilReviewRoundRegistrationBlocked, match="short-lived GitHub read token"):
        service.register(envelope, read_token=token)

    assert source.calls == []
    assert checks.calls == []
    assert policy_factory.tokens == []
    assert round_count(ledger) == 0


def test_mismatched_source_evidence_blocks_registration_without_persisting_round(tmp_path):
    service, ledger, envelope, source, checks, policy_factory = make_service(tmp_path)
    source.result = replace(source.result, head_sha="f" * 40)

    with pytest.raises(CouncilReviewRoundRegistrationBlocked, match="exact fresh snapshot"):
        service.register(envelope, read_token=READ_TOKEN)

    assert source.calls
    assert checks.calls
    assert policy_factory.tokens == [READ_TOKEN]
    assert round_count(ledger) == 0


def test_policy_retrieval_failure_does_not_persist_a_partial_round(tmp_path):
    service, ledger, envelope, source, checks, policy_factory = make_service(tmp_path)
    policy_factory.result = RuntimeError("private provider response must not leak")

    with pytest.raises(CouncilReviewRoundRegistrationUnavailable, match="RuntimeError") as error:
        service.register(envelope, read_token=READ_TOKEN)

    assert READ_TOKEN not in str(error.value)
    assert source.calls
    assert checks.calls
    assert policy_factory.tokens == [READ_TOKEN]
    assert round_count(ledger) == 0


def test_duplicate_immutable_round_id_is_rejected(tmp_path):
    service, ledger, envelope, source, checks, policy_factory = make_service(tmp_path)

    service.register(envelope, read_token=READ_TOKEN)
    with pytest.raises(CouncilReviewRoundRegistrationBlocked, match="already been registered"):
        service.register(envelope, read_token=READ_TOKEN)

    assert round_count(ledger) == 1
    assert len(ledger.list_events(envelope.round_id)) == 1
    assert ledger.list_assignments(envelope.round_id) == []
    assert ledger.list_votes(envelope.round_id) == []



def test_register_current_pull_request_builds_envelope_then_reverifies_all_evidence(tmp_path):
    built_envelope, built_source, built_checks, built_policy = build_inputs()
    candidate_builder = StubCandidateBuilder(built_envelope)
    service, ledger, envelope, source, checks, policy_factory = make_service(
        tmp_path,
        envelope=built_envelope,
        source=built_source,
        checks=built_checks,
        policy=built_policy,
        candidate_builder=candidate_builder,
    )

    result = service.register_current_pull_request(208, read_token=READ_TOKEN)

    assert candidate_builder.calls == [208]
    assert candidate_builder.authorization_tokens == [READ_TOKEN]
    assert result["status"] == "registered"
    assert result["round_id"] == envelope.round_id
    assert len(source.calls) == len(checks.calls) == 1
    assert policy_factory.tokens == [READ_TOKEN]
    assert round_count(ledger) == 1
    assert ledger.list_assignments(envelope.round_id) == []
    assert ledger.list_votes(envelope.round_id) == []


def test_candidate_preparation_failure_does_not_call_verifiers_or_persist(tmp_path):
    built_envelope, built_source, built_checks, built_policy = build_inputs()
    candidate_builder = StubCandidateBuilder(
        CouncilReviewCandidateBuildUnavailable("unavailable details must not leak")
    )
    service, ledger, _envelope, source, checks, policy_factory = make_service(
        tmp_path,
        envelope=built_envelope,
        source=built_source,
        checks=built_checks,
        policy=built_policy,
        candidate_builder=candidate_builder,
    )

    with pytest.raises(CouncilReviewRoundRegistrationUnavailable, match="candidate preparation"):
        service.register_current_pull_request(208, read_token=READ_TOKEN)

    assert candidate_builder.calls == [208]
    assert source.calls == []
    assert checks.calls == []
    assert policy_factory.tokens == []
    assert round_count(ledger) == 0


def test_invalid_token_is_rejected_before_candidate_preparation(tmp_path):
    built_envelope, built_source, built_checks, built_policy = build_inputs()
    candidate_builder = StubCandidateBuilder(built_envelope)
    service, ledger, _envelope, source, checks, policy_factory = make_service(
        tmp_path,
        envelope=built_envelope,
        source=built_source,
        checks=built_checks,
        policy=built_policy,
        candidate_builder=candidate_builder,
    )

    with pytest.raises(CouncilReviewRoundRegistrationBlocked, match="short-lived GitHub read token"):
        service.register_current_pull_request(208, read_token="bad token")

    assert candidate_builder.calls == []
    assert source.calls == []
    assert checks.calls == []
    assert policy_factory.tokens == []
    assert round_count(ledger) == 0
