from __future__ import annotations

import base64
import hashlib
import json
import math
import re
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa


_GITHUB_OIDC_ISSUER = "https://token.actions.githubusercontent.com"
_GITHUB_OIDC_JWKS_URL = (
    "https://token.actions.githubusercontent.com/.well-known/jwks"
)
_GITHUB_OIDC_AUDIENCE_DEFAULT = "ai-business-ecosystem-council"
_CALLER_WORKFLOW_PATH = ".github/workflows/council-review-dispatch.yml"
_REVIEW_ROLES = frozenset({"architect", "reviewer", "test_engineer"})
_REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}$")
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_KID_RE = re.compile(r"^[A-Za-z0-9._-]{1,256}$")
_B64URL_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_JTI_RE = re.compile(r"^[A-Za-z0-9._:-]{1,256}$")
_MAX_TOKEN_BYTES = 16 * 1024
_MAX_JWKS_BYTES = 64 * 1024
_MAX_JWKS_KEYS = 32
_MAX_TOKEN_LIFETIME_SECONDS = 600
_CLOCK_SKEW_SECONDS = 60
_RUN_NAMESPACE = uuid.UUID("7b1d74d8-e1f8-4c3d-83b8-1b91fc4d9f18")
_CORRELATION_NAMESPACE = uuid.UUID("31b330a5-1e5e-4c0e-84dc-7c30a31e6b8d")


class GitHubActionsOIDCError(ValueError):
    """A GitHub Actions OIDC token or reviewer workflow identity failed policy."""


class GitHubActionsOIDCUnavailable(RuntimeError):
    """The GitHub OIDC signing-key service could not be verified safely."""


def _fail(message: str) -> None:
    raise GitHubActionsOIDCError(message)


def _strict_json(raw: bytes, *, field: str, maximum: int) -> Any:
    if not isinstance(raw, bytes) or not raw or len(raw) > maximum:
        _fail(f"{field} is empty or exceeds its configured size limit.")

    def reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                _fail(f"{field} contains a duplicate JSON key.")
            result[key] = value
        return result

    try:
        return json.loads(
            raw.decode("utf-8", "strict"),
            object_pairs_hook=reject_duplicates,
            parse_constant=lambda _value: _fail(f"{field} contains a non-finite JSON number."),
        )
    except GitHubActionsOIDCError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, RecursionError):
        raise GitHubActionsOIDCError(f"{field} is not valid UTF-8 JSON.") from None


def _b64url_decode(value: Any, *, field: str, maximum: int) -> bytes:
    if (
        not isinstance(value, str)
        or not value
        or len(value) > maximum
        or not _B64URL_RE.fullmatch(value)
    ):
        _fail(f"{field} is not valid unpadded base64url.")
    try:
        decoded = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (ValueError, TypeError):
        _fail(f"{field} is not valid base64url.")
    if not decoded or len(decoded) > maximum:
        _fail(f"{field} is empty or exceeds its decoded size limit.")
    return decoded


def _positive_integer(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        _fail(f"{field} must be a positive integer.")
    return value


def _numeric_date(value: Any, field: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
    ):
        _fail(f"{field} must be a finite JWT NumericDate.")
    return float(value)


def _required_text(value: Any, field: str, *, maximum: int = 512) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or len(value) > maximum
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        _fail(f"{field} must be bounded, non-empty text.")
    return value


def _repository_id(value: Any, field: str) -> str:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        _fail(f"{field} is malformed.")
    text = str(value)
    if not text.isascii() or not text.isdigit() or int(text) < 1:
        _fail(f"{field} is malformed.")
    return text


@dataclass(frozen=True, slots=True)
class ReviewerWorkflowBinding:
    """Server-trusted mapping to one immutable GitHub reusable-workflow identity."""

    role: str
    agent_id: str
    workflow_path: str
    workflow_sha: str
    caller_workflow_path: str = _CALLER_WORKFLOW_PATH

    def __post_init__(self) -> None:
        if not isinstance(self.role, str) or self.role not in _REVIEW_ROLES:
            _fail("Reviewer workflow role is not one of the three mandatory roles.")
        if self.agent_id != self.role:
            _fail("Reviewer workflow agent identity must equal its mandatory role.")
        expected_path = f".github/workflows/council-review-{self.role}.yml"
        if self.workflow_path != expected_path:
            _fail("Reviewer workflow path does not match the role-specific allowlist.")
        if not isinstance(self.workflow_sha, str) or not _SHA_RE.fullmatch(self.workflow_sha):
            _fail("Reviewer reusable-workflow SHA must be a full lowercase Git commit SHA.")
        if self.caller_workflow_path != _CALLER_WORKFLOW_PATH:
            _fail("Caller workflow path does not match the fixed dispatcher allowlist.")

    def job_workflow_ref(self, repository_full_name: str) -> str:
        return f"{repository_full_name}/{self.workflow_path}@{self.workflow_sha}"


@dataclass(frozen=True, slots=True)
class VerifiedReviewerWorkflowIdentity:
    """Safe identity metadata derived from a verified OIDC JWT, never the JWT itself."""

    role: str
    agent_id: str
    credential_id: str
    run_id: str
    correlation_id: str
    repository_full_name: str
    repository_id: str
    repository_owner_id: str
    workflow_run_id: int
    workflow_run_attempt: int
    pull_request_number: int
    head_ref: str
    base_ref: str
    ref: str
    caller_sha: str
    workflow_sha: str
    caller_workflow_ref: str
    job_workflow_ref: str
    token_jti_sha256: str
    claims_sha256: str
    verified_at: str


class GitHubActionsOIDCVerifier:
    """Verify short-lived GitHub Actions identity tokens for pinned reviewer workflows.

    This class proves only which trusted GitHub reusable workflow minted the token.
    It does not prove that a model ran, bind a pull-request head, verify a provider
    receipt, or authorize a vote. The caller must additionally verify the associated
    Actions run, exact PR/base/head/diff/check/deployment evidence and a genuine
    source-bound inference receipt before constructing an authenticated vote context.
    """

    def __init__(
        self,
        *,
        repository_full_name: str,
        repository_id: str | int,
        repository_owner_id: str | int,
        audience: str = _GITHUB_OIDC_AUDIENCE_DEFAULT,
        bindings: Sequence[ReviewerWorkflowBinding],
        timeout_seconds: float = 5.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not isinstance(repository_full_name, str) or not _REPOSITORY_RE.fullmatch(
            repository_full_name
        ):
            raise ValueError("repository_full_name must be a GitHub owner/repository slug.")
        self.repository_full_name = repository_full_name
        self.repository_id = _repository_id(repository_id, "repository_id")
        self.repository_owner_id = _repository_id(
            repository_owner_id, "repository_owner_id"
        )
        self.audience = _required_text(audience, "audience", maximum=256)
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 1.0 <= float(timeout_seconds) <= 20.0
        ):
            raise ValueError("timeout_seconds must be between 1 and 20 seconds.")
        self.timeout_seconds = float(timeout_seconds)
        self._transport = transport

        if isinstance(bindings, (str, bytes)) or not isinstance(bindings, Sequence):
            raise ValueError("bindings must contain exactly three ReviewerWorkflowBinding values.")
        if len(bindings) != 3 or any(
            not isinstance(binding, ReviewerWorkflowBinding) for binding in bindings
        ):
            raise ValueError("Exactly three validated ReviewerWorkflowBinding values are required.")
        by_role = {binding.role: binding for binding in bindings}
        if set(by_role) != _REVIEW_ROLES or len(by_role) != len(bindings):
            raise ValueError("Bindings must cover architect, reviewer and test_engineer exactly once.")
        refs = [binding.job_workflow_ref(repository_full_name) for binding in bindings]
        if len(set(refs)) != 3:
            raise ValueError("Each mandatory role must have a distinct immutable workflow ref.")
        self._bindings = by_role

    @staticmethod
    def _rsa_key_from_jwk(jwk: Mapping[str, Any]) -> rsa.RSAPublicKey:
        if (
            jwk.get("kty") != "RSA"
            or jwk.get("use") != "sig"
            or jwk.get("alg") != "RS256"
        ):
            _fail("GitHub OIDC signing key must be an RSA RS256 signature key.")
        modulus_bytes = _b64url_decode(jwk.get("n"), field="JWK modulus", maximum=1024)
        exponent_bytes = _b64url_decode(jwk.get("e"), field="JWK exponent", maximum=8)
        modulus = int.from_bytes(modulus_bytes, "big")
        exponent = int.from_bytes(exponent_bytes, "big")
        if modulus.bit_length() < 2048 or exponent < 3 or exponent % 2 == 0:
            _fail("GitHub OIDC signing key has unsafe RSA parameters.")
        try:
            return rsa.RSAPublicNumbers(exponent, modulus).public_key()
        except ValueError:
            _fail("GitHub OIDC JWK contains invalid RSA public numbers.")

    def _load_signing_key(self, kid: str) -> rsa.RSAPublicKey:
        try:
            with httpx.Client(
                timeout=self.timeout_seconds,
                follow_redirects=False,
                trust_env=False,
                transport=self._transport,
                headers={
                    "Accept": "application/json",
                    "User-Agent": "ai-business-ecosystem-oidc-verifier",
                },
            ) as client:
                response = client.get(_GITHUB_OIDC_JWKS_URL)
        except (httpx.HTTPError, OSError, ValueError):
            raise GitHubActionsOIDCUnavailable(
                "GitHub Actions signing keys could not be retrieved."
            ) from None
        if response.status_code != 200:
            raise GitHubActionsOIDCUnavailable(
                "GitHub Actions signing-key endpoint returned an unavailable status."
            )
        if len(response.content) > _MAX_JWKS_BYTES:
            raise GitHubActionsOIDCUnavailable(
                "GitHub Actions signing-key response exceeds its size limit."
            )
        try:
            payload = _strict_json(
                response.content,
                field="GitHub JWKS",
                maximum=_MAX_JWKS_BYTES,
            )
        except GitHubActionsOIDCError:
            raise GitHubActionsOIDCUnavailable(
                "GitHub Actions signing-key response is malformed."
            ) from None
        keys = payload.get("keys") if isinstance(payload, dict) else None
        if not isinstance(keys, list) or not 1 <= len(keys) <= _MAX_JWKS_KEYS:
            raise GitHubActionsOIDCUnavailable(
                "GitHub Actions signing-key set has an invalid shape."
            )
        matching = [
            item
            for item in keys
            if isinstance(item, dict) and item.get("kid") == kid
        ]
        if len(matching) != 1:
            raise GitHubActionsOIDCError(
                "OIDC token signing-key ID is unknown or duplicated."
            )
        return self._rsa_key_from_jwk(matching[0])

    @staticmethod
    def _decode_token(token: str) -> tuple[dict[str, Any], dict[str, Any], bytes, bytes]:
        if (
            not isinstance(token, str)
            or not token
            or len(token.encode("utf-8", "ignore")) > _MAX_TOKEN_BYTES
        ):
            _fail("OIDC token is missing or exceeds its size limit.")
        try:
            encoded_header, encoded_claims, encoded_signature = token.split(".")
        except ValueError:
            _fail("OIDC token must contain exactly three JWT segments.")
        header = _strict_json(
            _b64url_decode(encoded_header, field="JWT header", maximum=4096),
            field="JWT header",
            maximum=4096,
        )
        claims = _strict_json(
            _b64url_decode(encoded_claims, field="JWT claims", maximum=12 * 1024),
            field="JWT claims",
            maximum=12 * 1024,
        )
        signature = _b64url_decode(
            encoded_signature,
            field="JWT signature",
            maximum=1024,
        )
        if not isinstance(header, dict) or not isinstance(claims, dict):
            _fail("OIDC JWT header and claims must be JSON objects.")
        return header, claims, signature, (
            f"{encoded_header}.{encoded_claims}".encode("ascii", "strict")
        )

    @staticmethod
    def _verify_signature(
        public_key: rsa.RSAPublicKey,
        signing_input: bytes,
        signature: bytes,
    ) -> None:
        try:
            public_key.verify(
                signature,
                signing_input,
                padding.PKCS1v15(),
                hashes.SHA256(),
            )
        except InvalidSignature:
            _fail("OIDC JWT signature verification failed.")

    def verify(
        self,
        token: str,
        *,
        expected_pull_request_number: int,
        expected_head_ref: str,
        expected_base_ref: str,
        expected_run_id: int | None = None,
        expected_run_attempt: int | None = None,
        now_unix: int | float | None = None,
    ) -> VerifiedReviewerWorkflowIdentity:
        """Verify a role token against PR refs freshly retrieved by the server.

        This validates JWT signature and workflow claims only. A separate REST adapter
        must bind the run ID/attempt to GitHub's current PR and exact source SHAs.
        """
        pr_number = _positive_integer(expected_pull_request_number, "expected_pull_request_number")
        head_ref_expected = _required_text(expected_head_ref, "expected_head_ref", maximum=255)
        base_ref_expected = _required_text(expected_base_ref, "expected_base_ref", maximum=255)
        if expected_run_id is not None:
            _positive_integer(expected_run_id, "expected_run_id")
        if expected_run_attempt is not None:
            _positive_integer(expected_run_attempt, "expected_run_attempt")

        header, claims, signature, signing_input = self._decode_token(token)
        if header.get("alg") != "RS256" or header.get("typ") != "JWT":
            _fail("OIDC JWT must use the RS256 algorithm and JWT type.")
        kid = header.get("kid")
        if not isinstance(kid, str) or not _KID_RE.fullmatch(kid):
            _fail("OIDC JWT has an invalid signing-key ID.")
        public_key = self._load_signing_key(kid)
        self._verify_signature(public_key, signing_input, signature)

        if claims.get("iss") != _GITHUB_OIDC_ISSUER:
            _fail("OIDC token issuer does not match GitHub Actions.")
        if claims.get("aud") != self.audience:
            _fail("OIDC token audience does not match the council verifier.")
        repository = _required_text(claims.get("repository"), "repository", maximum=140)
        if repository.casefold() != self.repository_full_name.casefold():
            _fail("OIDC token repository does not match the registered repository.")
        if _repository_id(claims.get("repository_id"), "repository_id") != self.repository_id:
            _fail("OIDC token repository ID does not match the registered repository.")
        if (
            _repository_id(claims.get("repository_owner_id"), "repository_owner_id")
            != self.repository_owner_id
        ):
            _fail("OIDC token owner ID does not match the registered repository owner.")

        event_name = claims.get("event_name")
        if event_name != "pull_request":
            _fail("Only the unprivileged pull_request dispatcher may issue council identities.")
        expected_ref = f"refs/pull/{pr_number}/merge"
        if claims.get("ref") != expected_ref:
            _fail("OIDC token ref does not match the expected pull-request merge ref.")
        if claims.get("base_ref") != base_ref_expected:
            _fail("OIDC token base_ref does not match the freshly verified pull request.")
        if claims.get("head_ref") != head_ref_expected:
            _fail("OIDC token head_ref does not match the freshly verified pull request.")

        caller_ref = _required_text(claims.get("workflow_ref"), "workflow_ref", maximum=512)
        expected_caller_ref = (
            f"{self.repository_full_name}/{_CALLER_WORKFLOW_PATH}@{expected_ref}"
        )
        if caller_ref != expected_caller_ref:
            _fail("OIDC token caller workflow is not the exact pull-request dispatcher.")
        caller_sha = claims.get("sha")
        workflow_sha = claims.get("workflow_sha")
        if not isinstance(caller_sha, str) or not _SHA_RE.fullmatch(caller_sha):
            _fail("OIDC caller SHA must be a full lowercase commit SHA.")
        if not isinstance(workflow_sha, str) or not _SHA_RE.fullmatch(workflow_sha):
            _fail("OIDC workflow SHA must be a full lowercase commit SHA.")

        job_ref = _required_text(claims.get("job_workflow_ref"), "job_workflow_ref", maximum=512)
        job_sha = claims.get("job_workflow_sha")
        matches = [
            binding
            for binding in self._bindings.values()
            if binding.job_workflow_ref(self.repository_full_name) == job_ref
            and binding.workflow_sha == job_sha
        ]
        if len(matches) != 1:
            _fail("OIDC token does not match exactly one pinned mandatory reviewer workflow.")
        binding = matches[0]

        run_id = _positive_integer(claims.get("run_id"), "run_id")
        run_attempt = _positive_integer(claims.get("run_attempt"), "run_attempt")
        if expected_run_id is not None and run_id != expected_run_id:
            _fail("OIDC token run ID does not match the assigned workflow run.")
        if expected_run_attempt is not None and run_attempt != expected_run_attempt:
            _fail("OIDC token attempt does not match the assigned workflow run attempt.")

        jti = claims.get("jti")
        if not isinstance(jti, str) or not _JTI_RE.fullmatch(jti):
            _fail("OIDC token is missing a valid unique token ID.")
        issued_at = _numeric_date(claims.get("iat"), "iat")
        not_before = _numeric_date(claims.get("nbf"), "nbf")
        expires_at = _numeric_date(claims.get("exp"), "exp")
        now = float(time.time() if now_unix is None else now_unix)
        if not math.isfinite(now):
            _fail("Verifier clock is invalid.")
        if expires_at <= issued_at or expires_at - issued_at > _MAX_TOKEN_LIFETIME_SECONDS:
            _fail("OIDC token lifetime is invalid or exceeds the short-lived token policy.")
        if issued_at > now + _CLOCK_SKEW_SECONDS:
            _fail("OIDC token was issued too far in the future.")
        if not_before > now + _CLOCK_SKEW_SECONDS:
            _fail("OIDC token is not yet valid.")
        if expires_at <= now - _CLOCK_SKEW_SECONDS:
            _fail("OIDC token has expired.")

        token_jti_sha256 = hashlib.sha256(jti.encode("utf-8")).hexdigest()
        run_identity = str(
            uuid.uuid5(
                _RUN_NAMESPACE,
                f"{self.repository_id}:{run_id}:{run_attempt}:{binding.role}",
            )
        )
        # Assignment identifiers must be derivable once the GitHub run starts,
        # before its short-lived OIDC token/JTI is presented to the receiver.
        # The JTI remains a separate hash-only, globally single-use replay key.
        credential_id = f"gha-{run_identity}"
        correlation_id = str(
            uuid.uuid5(
                _CORRELATION_NAMESPACE,
                f"{self.repository_id}:{run_id}:{run_attempt}:{binding.role}",
            )
        )
        selected_claims = {
            "iss": _GITHUB_OIDC_ISSUER,
            "aud": self.audience,
            "repository": self.repository_full_name,
            "repository_id": self.repository_id,
            "repository_owner_id": self.repository_owner_id,
            "event_name": event_name,
            "pull_request_number": pr_number,
            "ref": expected_ref,
            "head_ref": head_ref_expected,
            "base_ref": base_ref_expected,
            "caller_sha": caller_sha,
            "workflow_sha": workflow_sha,
            "workflow_ref": caller_ref,
            "job_workflow_ref": job_ref,
            "job_workflow_sha": job_sha,
            "run_id": run_id,
            "run_attempt": run_attempt,
            "jti_sha256": token_jti_sha256,
            "role": binding.role,
            "agent_id": binding.agent_id,
        }
        claims_sha256 = hashlib.sha256(
            json.dumps(
                selected_claims,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
        ).hexdigest()
        verified_at = datetime.fromtimestamp(now, timezone.utc).isoformat(
            timespec="microseconds"
        ).replace("+00:00", "Z")
        return VerifiedReviewerWorkflowIdentity(
            role=binding.role,
            agent_id=binding.agent_id,
            credential_id=credential_id,
            run_id=run_identity,
            correlation_id=correlation_id,
            repository_full_name=self.repository_full_name,
            repository_id=self.repository_id,
            repository_owner_id=self.repository_owner_id,
            workflow_run_id=run_id,
            workflow_run_attempt=run_attempt,
            pull_request_number=pr_number,
            head_ref=head_ref_expected,
            base_ref=base_ref_expected,
            ref=expected_ref,
            caller_sha=caller_sha,
            workflow_sha=workflow_sha,
            caller_workflow_ref=caller_ref,
            job_workflow_ref=job_ref,
            token_jti_sha256=token_jti_sha256,
            claims_sha256=claims_sha256,
            verified_at=verified_at,
        )
