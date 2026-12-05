from __future__ import annotations

import base64
import hashlib
import json
import time

import httpx
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from ai_company.github_actions_oidc import (
    GitHubActionsOIDCError,
    GitHubActionsOIDCUnavailable,
    GitHubActionsOIDCVerifier,
    ReviewerWorkflowBinding,
)


REPOSITORY = "ldc902/ai-business-ecosystem"
REPOSITORY_ID = "1474456259"
OWNER_ID = "296272906"
PR_NUMBER = 208
HEAD_REF = "feat/stage-98-council-bootstrap-2026-12-06"
BASE_REF = "main"
PULL_REF = f"refs/pull/{PR_NUMBER}/merge"
CALLER_PATH = ".github/workflows/council-review-dispatch.yml"
CALLER_REF = f"{REPOSITORY}/{CALLER_PATH}@{PULL_REF}"
CALLER_SHA = "c" * 40
WORKFLOW_SHA = "b" * 40
NOW = 1_797_000_000
KID = "github-actions-test-key"


def b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def bindings():
    return tuple(
        ReviewerWorkflowBinding(
            role=role,
            agent_id=role,
            workflow_path=f".github/workflows/council-review-{role}.yml",
            workflow_sha=WORKFLOW_SHA,
        )
        for role in ("architect", "reviewer", "test_engineer")
    )


@pytest.fixture
def signing_material():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = private_key.public_key().public_numbers()
    jwk = {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": KID,
        "n": b64url(numbers.n.to_bytes((numbers.n.bit_length() + 7) // 8, "big")),
        "e": b64url(numbers.e.to_bytes((numbers.e.bit_length() + 7) // 8, "big")),
    }
    return private_key, {"keys": [jwk]}


def verifier_for(jwks, **kwargs):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url != httpx.URL(
            "https://token.actions.githubusercontent.com/.well-known/jwks"
        ):
            return httpx.Response(404)
        return httpx.Response(200, json=jwks)

    transport = httpx.MockTransport(handler)
    return GitHubActionsOIDCVerifier(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        repository_owner_id=OWNER_ID,
        bindings=bindings(),
        transport=transport,
        **kwargs,
    )


def claims_for(role="architect", **overrides):
    workflow = next(item for item in bindings() if item.role == role)
    claims = {
        "iss": "https://token.actions.githubusercontent.com",
        "aud": "ai-business-ecosystem-council",
        "sub": "repo:ldc902/ai-business-ecosystem:pull_request",
        "repository": REPOSITORY,
        "repository_id": REPOSITORY_ID,
        "repository_owner_id": OWNER_ID,
        "event_name": "pull_request",
        "ref": PULL_REF,
        "base_ref": BASE_REF,
        "head_ref": HEAD_REF,
        "sha": CALLER_SHA,
        "workflow_sha": "d" * 40,
        "workflow_ref": CALLER_REF,
        "job_workflow_ref": workflow.job_workflow_ref(REPOSITORY),
        "job_workflow_sha": WORKFLOW_SHA,
        "run_id": 123456789,
        "run_attempt": 2,
        "jti": "c0a80123-4567-489a-9abc-def012345678",
        "iat": NOW - 30,
        "nbf": NOW - 30,
        "exp": NOW + 300,
    }
    claims.update(overrides)
    return claims


def encode_token(private_key, claims, *, header=None):
    jwt_header = {"alg": "RS256", "typ": "JWT", "kid": KID}
    jwt_header.update(header or {})
    encoded_header = b64url(
        json.dumps(jwt_header, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    encoded_claims = b64url(
        json.dumps(claims, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    signing_input = f"{encoded_header}.{encoded_claims}".encode("ascii")
    signature = private_key.sign(
        signing_input,
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return f"{encoded_header}.{encoded_claims}.{b64url(signature)}"


def verify(verifier, token, **kwargs):
    return verifier.verify(
        token,
        expected_pull_request_number=PR_NUMBER,
        expected_head_ref=HEAD_REF,
        expected_base_ref=BASE_REF,
        expected_run_id=123456789,
        expected_run_attempt=2,
        now_unix=NOW,
        **kwargs,
    )


def test_valid_oidc_token_maps_to_one_server_defined_reviewer_identity(signing_material):
    private_key, jwks = signing_material
    verifier = verifier_for(jwks)
    identity = verify(
        verifier,
        encode_token(private_key, claims_for("architect")),
    )
    assert identity.role == "architect"
    assert identity.agent_id == "architect"
    assert identity.repository_full_name == REPOSITORY
    assert identity.repository_id == REPOSITORY_ID
    assert identity.workflow_run_id == 123456789
    assert identity.workflow_run_attempt == 2
    assert identity.pull_request_number == PR_NUMBER
    assert identity.head_ref == HEAD_REF
    assert identity.base_ref == BASE_REF
    assert identity.ref == PULL_REF
    assert identity.caller_sha == CALLER_SHA
    assert identity.workflow_sha == "d" * 40
    assert identity.credential_id.startswith("gha-")
    assert len(identity.token_jti_sha256) == 64
    assert identity.run_id != identity.correlation_id


@pytest.mark.parametrize("role", ["architect", "reviewer", "test_engineer"])
def test_each_mandatory_role_has_a_distinct_pinned_workflow(signing_material, role):
    private_key, jwks = signing_material
    identity = verify(
        verifier_for(jwks),
        encode_token(private_key, claims_for(role)),
    )
    assert identity.role == role
    assert identity.agent_id == role


def test_jti_is_independent_of_preassignable_workflow_identity(signing_material):
    private_key, jwks = signing_material
    claims = claims_for("reviewer")
    first = verify(verifier_for(jwks), encode_token(private_key, claims))
    changed_jti = dict(claims)
    changed_jti["jti"] = "a-different-token-id-for-the-same-run"
    second = verify(verifier_for(jwks), encode_token(private_key, changed_jti))
    assert first.credential_id == second.credential_id
    assert first.run_id == second.run_id
    assert first.correlation_id == second.correlation_id
    assert first.token_jti_sha256 != second.token_jti_sha256


def test_same_token_produces_stable_redacted_identity_hashes(signing_material):
    private_key, jwks = signing_material
    verifier = verifier_for(jwks)
    token = encode_token(private_key, claims_for("reviewer"))
    first = verify(verifier, token)
    second = verify(verifier, token)
    assert first.credential_id == second.credential_id
    assert first.run_id == second.run_id
    assert first.correlation_id == second.correlation_id
    assert first.claims_sha256 == second.claims_sha256


def test_role_is_derived_from_the_server_side_workflow_binding_not_a_payload(signing_material):
    private_key, jwks = signing_material
    token_claims = claims_for("test_engineer")
    token_claims["role"] = "architect"
    token_claims["agent_id"] = "architect"
    identity = verify(
        verifier_for(jwks),
        encode_token(private_key, token_claims),
    )
    assert identity.role == "test_engineer"
    assert identity.agent_id == "test_engineer"


@pytest.mark.parametrize(
    "claim,value",
    [
        ("iss", "https://evil.example"),
        ("aud", "another-audience"),
        ("repository", "attacker/fork"),
        ("repository_id", "1474456258"),
        ("repository_owner_id", "296272907"),
        ("event_name", "pull_request_target"),
        ("event_name", "push"),
        ("ref", "refs/heads/main"),
        ("ref", "refs/pull/209/merge"),
        ("base_ref", "release"),
        ("head_ref", "attacker-branch"),
        ("sha", "not-a-full-sha"),
        ("workflow_sha", "also-not-a-sha"),
        ("workflow_ref", "attacker/repo/.github/workflows/dispatch.yml@refs/pull/208/merge"),
        ("job_workflow_ref", "attacker/repo/.github/workflows/attacker.yml@" + WORKFLOW_SHA),
        ("job_workflow_sha", "c" * 40),
        ("run_id", 123456788),
        ("run_attempt", 1),
    ],
)
def test_signed_but_untrusted_claims_are_rejected(signing_material, claim, value):
    private_key, jwks = signing_material
    claims = claims_for()
    claims[claim] = value
    with pytest.raises(GitHubActionsOIDCError):
        verify(verifier_for(jwks), encode_token(private_key, claims))


@pytest.mark.parametrize(
    "claim,value",
    [
        ("iat", NOW + 600),
        ("nbf", NOW + 600),
        ("exp", NOW - 601),
        ("exp", NOW + 10_000),
        ("exp", NOW - 100),
        ("iat", True),
        ("exp", float("nan")),
    ],
)
def test_expired_future_or_excessively_long_tokens_are_rejected(
    signing_material, claim, value
):
    private_key, jwks = signing_material
    claims = claims_for()
    claims[claim] = value
    with pytest.raises(GitHubActionsOIDCError):
        verify(verifier_for(jwks), encode_token(private_key, claims))


def test_signature_tampering_is_rejected(signing_material):
    private_key, jwks = signing_material
    token = encode_token(private_key, claims_for())
    parts = token.split(".")
    parts[1] = b64url(b'{"aud":"attacker"}')
    with pytest.raises(GitHubActionsOIDCError):
        verify(verifier_for(jwks), ".".join(parts))


def test_token_signed_by_another_rsa_key_is_rejected(signing_material):
    _private_key, jwks = signing_material
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = encode_token(other_key, claims_for())
    with pytest.raises(GitHubActionsOIDCError):
        verify(verifier_for(jwks), token)


@pytest.mark.parametrize(
    "header",
    [
        {"alg": "none"},
        {"alg": "HS256"},
        {"typ": "NOTJWT"},
        {"kid": "../unexpected"},
    ],
)
def test_unsupported_jwt_headers_are_rejected(signing_material, header):
    private_key, jwks = signing_material
    with pytest.raises(GitHubActionsOIDCError):
        verify(
            verifier_for(jwks),
            encode_token(private_key, claims_for(), header=header),
        )


def test_unknown_or_duplicated_signing_key_id_is_rejected(signing_material):
    private_key, jwks = signing_material
    unknown = encode_token(private_key, claims_for(), header={"kid": "unknown"})
    with pytest.raises(GitHubActionsOIDCError):
        verify(verifier_for(jwks), unknown)

    duplicated = {"keys": jwks["keys"] + jwks["keys"]}
    with pytest.raises(GitHubActionsOIDCError):
        verify(verifier_for(duplicated), encode_token(private_key, claims_for()))


def test_jwks_network_failure_fails_closed(signing_material):
    private_key, _jwks = signing_material

    def unavailable(_request):
        raise httpx.ConnectError("network unavailable")

    verifier = GitHubActionsOIDCVerifier(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        repository_owner_id=OWNER_ID,
        bindings=bindings(),
        transport=httpx.MockTransport(unavailable),
    )
    with pytest.raises(GitHubActionsOIDCUnavailable):
        verify(verifier, encode_token(private_key, claims_for()))


def test_malformed_tokens_and_oversized_inputs_are_rejected(signing_material):
    private_key, jwks = signing_material
    verifier = verifier_for(jwks)
    for token in ("", "one.two", "a.b.c.d", "%%% .a.b", "a..b"):
        with pytest.raises(GitHubActionsOIDCError):
            verify(verifier, token)
    with pytest.raises(GitHubActionsOIDCError):
        verify(verifier, "a" * 20_000)


def test_verifier_rejects_incomplete_or_duplicate_role_bindings():
    with pytest.raises(ValueError):
        GitHubActionsOIDCVerifier(
            repository_full_name=REPOSITORY,
            repository_id=REPOSITORY_ID,
            repository_owner_id=OWNER_ID,
            bindings=bindings()[:2],
        )
    repeated = bindings()
    with pytest.raises(ValueError):
        GitHubActionsOIDCVerifier(
            repository_full_name=REPOSITORY,
            repository_id=REPOSITORY_ID,
            repository_owner_id=OWNER_ID,
            bindings=(repeated[0], repeated[0], repeated[2]),
        )


def test_expected_pull_request_identity_and_run_are_mandatory(signing_material):
    private_key, jwks = signing_material
    verifier = verifier_for(jwks)
    token = encode_token(private_key, claims_for())
    with pytest.raises(GitHubActionsOIDCError):
        verifier.verify(
            token,
            expected_pull_request_number=209,
            expected_head_ref=HEAD_REF,
            expected_base_ref=BASE_REF,
            expected_run_id=123456789,
            expected_run_attempt=2,
            now_unix=NOW,
        )
    with pytest.raises(GitHubActionsOIDCError):
        verifier.verify(
            token,
            expected_pull_request_number=PR_NUMBER,
            expected_head_ref=HEAD_REF,
            expected_base_ref=BASE_REF,
            expected_run_id=99,
            expected_run_attempt=2,
            now_unix=NOW,
        )
