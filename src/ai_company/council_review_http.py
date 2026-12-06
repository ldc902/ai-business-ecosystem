from __future__ import annotations

import hashlib
import inspect
import json
import re
from collections.abc import Callable, Mapping
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from .council_review_envelope import canonical_json_bytes
from .council_review_http_idempotency import (
    CouncilReviewHTTPIdempotencyStore,
    CouncilReviewIdempotencyConflict,
    CouncilReviewIdempotencyDecision,
    CouncilReviewIdempotencyError,
)
from .council_review_ledger import (
    CouncilReviewConflict,
    CouncilReviewLedger,
    CouncilReviewLedgerError,
    CouncilReviewNotFound,
)
from .council_review_round_registration import (
    CouncilReviewRoundRegistrationBlocked,
    CouncilReviewRoundRegistrationService,
    CouncilReviewRoundRegistrationUnavailable,
)
from .council_reviewer_admission import (
    CouncilReviewerAdmissionBlocked,
    CouncilReviewerAdmissionService,
    CouncilReviewerAdmissionUnavailable,
)
from .council_review_votes import CouncilReviewVoteSubmissionError

_MAX_OWNER_BODY_BYTES = 4096
_MAX_ADMISSION_TOKEN_BYTES = 32_768
_MAX_VOTE_BODY_BYTES = 98_304
_MAX_REVIEW_OUTPUT_BYTES = 65_536
_CONTENT_LENGTH_RE = re.compile(r"^[0-9]{1,10}$")
_NO_STORE_HEADERS = {
    "Cache-Control": "no-store, private, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
}


class CouncilReviewHTTPError(RuntimeError):
    """A trusted council HTTP adapter could not be configured safely."""


class _CreateRoundRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    pull_request_number: int = Field(gt=0, le=2_147_483_647)


class _VoteSubmissionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    signed_receipt: dict[str, Any]
    review_output: str = Field(min_length=1, max_length=_MAX_REVIEW_OUTPUT_BYTES)


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON number: {value}")


async def _read_json_object(request: Request, *, maximum: int) -> Mapping[str, Any]:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise HTTPException(status_code=415, detail="Content-Type must be application/json.")

    content_length = request.headers.get("content-length")
    if content_length is not None:
        if not _CONTENT_LENGTH_RE.fullmatch(content_length):
            raise HTTPException(status_code=400, detail="Content-Length is malformed.")
        if int(content_length) > maximum:
            raise HTTPException(status_code=413, detail="Request body exceeds the configured limit.")

    chunks: list[bytes] = []
    received = 0
    async for chunk in request.stream():
        received += len(chunk)
        if received > maximum:
            raise HTTPException(status_code=413, detail="Request body exceeds the configured limit.")
        if chunk:
            chunks.append(chunk)
    raw = b"".join(chunks)
    if not raw:
        raise HTTPException(status_code=400, detail="Request body is empty or exceeds the configured limit.")
    try:
        value = json.loads(
            raw.decode("utf-8", "strict"),
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, RecursionError):
        raise HTTPException(status_code=400, detail="Request body is not strict UTF-8 JSON.") from None
    if not isinstance(value, Mapping):
        raise HTTPException(status_code=422, detail="Request body must be one JSON object.")
    return value


def _request_fingerprint(payload: _CreateRoundRequest) -> str:
    return hashlib.sha256(
        canonical_json_bytes({"pull_request_number": payload.pull_request_number})
    ).hexdigest()


def _canonical_round_id(value: str) -> str:
    try:
        parsed = UUID(value)
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(status_code=404, detail="Council review round was not found.") from None
    if str(parsed) != value:
        raise HTTPException(status_code=404, detail="Council review round was not found.")
    return value


def _recovered_registration(round_record: Mapping[str, Any]) -> dict[str, Any]:
    """Rebuild a minimal success response if persistence preceded a process interruption."""
    return {
        "schema_version": 1,
        "status": "registered",
        "round_id": round_record.get("round_id"),
        "envelope_sha256": round_record.get("envelope_sha256"),
        "policy_version": round_record.get("policy_version"),
        "registration_recovered_from_ledger": True,
        "assignments_created": False,
        "votes_created": False,
        "model_execution_proven": False,
        "merge_authorized": False,
        "deployment_authorized": False,
    }


def _safe_round_summary(round_record: Mapping[str, Any], *, status: str,
                        assignments: list[dict[str, Any]], votes: list[dict[str, Any]],
                        decision: dict[str, Any] | None) -> dict[str, Any]:
    envelope = round_record.get("envelope")
    assignment_fields = (
        "assignment_id", "role", "agent_id", "run_id", "registry_version",
        "provider_id", "model_id", "adapter_version", "task_contract_sha256",
        "task_input_sha256", "read_only_scopes", "assigned_at", "expires_at",
    )
    vote_fields = (
        "vote_id", "role", "agent_id", "run_id", "outcome", "findings",
        "artifact_sha256s", "created_at",
    )
    safe_assignments = [
        {key: item[key] for key in assignment_fields if key in item}
        for item in assignments
    ]
    safe_votes = [
        {key: item[key] for key in vote_fields if key in item}
        for item in votes
    ]
    return {
        "schema_version": 1,
        "round": {
            "round_id": round_record.get("round_id"),
            "envelope": envelope,
            "envelope_sha256": round_record.get("envelope_sha256"),
            "policy_version": round_record.get("policy_version"),
            "created_at": round_record.get("created_at"),
            "expires_at": round_record.get("expires_at"),
            "status": status,
        },
        "assignments": safe_assignments,
        "votes": safe_votes,
        "decision": decision,
        "merge_authorized": False,
        "deployment_authorized": False,
    }


class _NoStoreRoute(APIRoute):
    """Ensure route-generated success and error responses are never cached."""

    def get_route_handler(self):
        original = super().get_route_handler()

        async def no_store_handler(request: Request) -> Response:
            try:
                response = await original(request)
            except HTTPException as exc:
                response = JSONResponse(
                    status_code=exc.status_code,
                    content={"detail": "Request denied by council access policy."},
                    headers=exc.headers,
                )
            except Exception:
                response = JSONResponse(
                    status_code=500,
                    content={"detail": "The council HTTP service could not complete the request."},
                )
            response.headers.update(_NO_STORE_HEADERS)
            return response

        return no_store_handler


def create_council_review_router(
    *,
    registration_service: CouncilReviewRoundRegistrationService,
    admission_service: CouncilReviewerAdmissionService,
    ledger: CouncilReviewLedger,
    repository_full_name: str,
    idempotency_store: CouncilReviewHTTPIdempotencyStore,
    owner_auth_dependency: Callable[..., Any],
    rate_limit_dependency: Callable[..., Any],
    transport_security_dependency: Callable[..., Any],
    read_token_supplier: Callable[[], Any],
    vote_submission_service: Any | None = None,
) -> APIRouter:
    """Create the Stage 98 HTTP adapter without mounting it into the application.

    This factory is intentionally separate from api.py. It must not be mounted until
    the three role-specific reusable workflows have been merged and their immutable
    job_workflow_sha values are configured in the OIDC verifier. The injected owner,
    rate-limit, transport-security and read-token dependencies must be trusted server
    components. The append-only idempotency store must share the council SQLite DB.
    No credential or verifier configuration is accepted from HTTP input.
    """
    required = {
        "registration_service": (registration_service, "register_current_pull_request"),
        "admission_service": (admission_service, "admit"),
        "ledger": (ledger, "get_round"),
        "idempotency_store": (idempotency_store, "begin"),
        "owner_auth_dependency": (owner_auth_dependency, None),
        "rate_limit_dependency": (rate_limit_dependency, None),
        "transport_security_dependency": (transport_security_dependency, None),
        "read_token_supplier": (read_token_supplier, None),
    }
    for name, (value, method) in required.items():
        if method is not None:
            if not callable(getattr(value, method, None)):
                raise CouncilReviewHTTPError(f"{name} does not expose its required trusted method.")
        elif not callable(value):
            raise CouncilReviewHTTPError(f"{name} must be a trusted callable dependency.")
    if not isinstance(ledger, CouncilReviewLedger):
        raise CouncilReviewHTTPError("ledger must be the immutable CouncilReviewLedger.")
    if (
        not isinstance(repository_full_name, str)
        or not re.fullmatch(r"^[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}$", repository_full_name)
    ):
        raise CouncilReviewHTTPError("repository_full_name must be a trusted owner/repository slug.")
    if not isinstance(idempotency_store, CouncilReviewHTTPIdempotencyStore):
        raise CouncilReviewHTTPError("idempotency_store must be a durable CouncilReviewHTTPIdempotencyStore.")
    if idempotency_store.database_path != ledger.database_path:
        raise CouncilReviewHTTPError(
            "The HTTP idempotency store and council ledger must share the same SQLite database."
        )

    if vote_submission_service is not None and not callable(
        getattr(vote_submission_service, "submit", None)
    ):
        raise CouncilReviewHTTPError("vote_submission_service must expose its trusted submit method.")

    router = APIRouter(route_class=_NoStoreRoute)

    async def recover_existing_round(
        claim: CouncilReviewIdempotencyDecision,
    ) -> dict[str, Any] | None:
        try:
            record = await run_in_threadpool(ledger.get_round, claim.round_id)
        except CouncilReviewNotFound:
            return None
        except CouncilReviewLedgerError:
            raise HTTPException(
                status_code=503,
                detail="Council registration state is unavailable for idempotent recovery.",
            ) from None
        return _recovered_registration(record)

    async def complete_idempotency(
        claim: CouncilReviewIdempotencyDecision,
        result: Mapping[str, Any],
    ) -> JSONResponse:
        try:
            completed = await run_in_threadpool(
                idempotency_store.complete,
                claim,
                status_code=201,
                response=result,
            )
        except CouncilReviewIdempotencyConflict:
            # A concurrent retry may already have committed the canonical response.
            raise HTTPException(
                status_code=409,
                detail="The idempotent request was completed by another active attempt.",
            ) from None
        except CouncilReviewIdempotencyError:
            raise HTTPException(
                status_code=503,
                detail="The durable idempotency result could not be stored.",
            ) from None
        return JSONResponse(
            status_code=completed["status_code"],
            content=completed["response"],
        )

    @router.post("/v1/owner/council/review-rounds", status_code=201)
    async def create_review_round(
        request: Request,
        _owner: Any = Depends(owner_auth_dependency),
        _rate_limit: Any = Depends(rate_limit_dependency),
        _transport: Any = Depends(transport_security_dependency),
    ) -> JSONResponse:
        value = await _read_json_object(request, maximum=_MAX_OWNER_BODY_BYTES)
        try:
            payload = _CreateRoundRequest.model_validate(value)
        except ValidationError:
            raise HTTPException(
                status_code=422,
                detail="Request body must contain only a positive pull_request_number.",
            ) from None

        idempotency_headers = request.headers.getlist("idempotency-key")
        if len(idempotency_headers) != 1:
            raise HTTPException(status_code=400, detail="One Idempotency-Key header is required.")
        try:
            claim = await run_in_threadpool(
                idempotency_store.begin,
                idempotency_headers[0],
                _request_fingerprint(payload),
            )
        except CouncilReviewIdempotencyConflict:
            raise HTTPException(
                status_code=409,
                detail="Idempotency-Key is invalid or conflicts with different request content.",
            ) from None
        except CouncilReviewIdempotencyError:
            raise HTTPException(
                status_code=503,
                detail="The durable idempotency ledger is unavailable.",
            ) from None

        if claim.state == "replay":
            return JSONResponse(status_code=claim.status_code or 201, content=claim.response or {})
        if claim.state == "in_progress":
            recovered = await recover_existing_round(claim)
            if recovered is None:
                raise HTTPException(
                    status_code=409,
                    detail="An identical round-creation request is already in progress.",
                )
            return await complete_idempotency(claim, recovered)

        supplied: str | None = None
        try:
            supplied = await run_in_threadpool(read_token_supplier)
            if inspect.isawaitable(supplied):
                supplied = await supplied
            if not isinstance(supplied, str) or not supplied:
                raise ValueError("trusted read-token source returned no token")
            result = await run_in_threadpool(
                registration_service.register_current_pull_request,
                payload.pull_request_number,
                read_token=supplied,
                round_id=claim.round_id,
            )
            return await complete_idempotency(claim, result)
        except (CouncilReviewRoundRegistrationBlocked, CouncilReviewRoundRegistrationUnavailable) as exc:
            recovered = await recover_existing_round(claim)
            if recovered is not None:
                return await complete_idempotency(claim, recovered)
            await run_in_threadpool(idempotency_store.release, claim)
            if isinstance(exc, CouncilReviewRoundRegistrationBlocked):
                raise HTTPException(
                    status_code=409,
                    detail="The current pull request cannot be registered under the council review policy.",
                ) from None
            raise HTTPException(
                status_code=503,
                detail="Required GitHub or repository-policy evidence is unavailable.",
            ) from None
        except HTTPException:
            raise
        except Exception:
            recovered = await recover_existing_round(claim)
            if recovered is not None:
                return await complete_idempotency(claim, recovered)
            await run_in_threadpool(idempotency_store.release, claim)
            raise HTTPException(
                status_code=503,
                detail="The trusted round-registration service is unavailable.",
            ) from None
        finally:
            # The policy verifier owns one-use consumption and clearing of its token
            # reference; this adapter never places the token in a response or event.
            supplied = None

    @router.get("/v1/owner/council/review-rounds/{round_id}")
    async def get_review_round(
        round_id: str,
        _owner: Any = Depends(owner_auth_dependency),
        _rate_limit: Any = Depends(rate_limit_dependency),
        _transport: Any = Depends(transport_security_dependency),
    ) -> JSONResponse:
        round_id = _canonical_round_id(round_id)
        try:
            round_record = await run_in_threadpool(ledger.get_round, round_id)
            status = await run_in_threadpool(ledger.get_round_status, round_id)
            assignments = await run_in_threadpool(ledger.list_assignments, round_id)
            votes = await run_in_threadpool(ledger.list_votes, round_id)
            decision = await run_in_threadpool(ledger.get_decision, round_id, missing_ok=True)
        except CouncilReviewNotFound:
            raise HTTPException(status_code=404, detail="Council review round was not found.") from None
        except CouncilReviewLedgerError:
            raise HTTPException(status_code=503, detail="Council review state is unavailable.") from None
        return JSONResponse(
            content=_safe_round_summary(
                round_record,
                status=status,
                assignments=assignments,
                votes=votes,
                decision=decision,
            )
        )

    @router.get("/v1/owner/council/review-rounds/{round_id}/decision")
    async def get_review_decision(
        round_id: str,
        _owner: Any = Depends(owner_auth_dependency),
        _rate_limit: Any = Depends(rate_limit_dependency),
        _transport: Any = Depends(transport_security_dependency),
    ) -> JSONResponse:
        round_id = _canonical_round_id(round_id)
        try:
            status = await run_in_threadpool(ledger.get_round_status, round_id)
            decision = await run_in_threadpool(ledger.get_decision, round_id, missing_ok=True)
            await run_in_threadpool(ledger.get_round, round_id)
        except CouncilReviewNotFound:
            raise HTTPException(status_code=404, detail="Council review round was not found.") from None
        except CouncilReviewLedgerError:
            raise HTTPException(status_code=503, detail="Council review decision is unavailable.") from None
        return JSONResponse(
            content={
                "schema_version": 1,
                "round_id": round_id,
                "ledger_status": status,
                "decision": decision,
                "decision_is_advisory_only": True,
                "live_freshness_verified": False,
                "merge_authorized": False,
                "deployment_authorized": False,
            }
        )

    @router.get("/v1/owner/council/review-rounds/{round_id}/events")
    async def get_review_events(
        round_id: str,
        _owner: Any = Depends(owner_auth_dependency),
        _rate_limit: Any = Depends(rate_limit_dependency),
        _transport: Any = Depends(transport_security_dependency),
    ) -> JSONResponse:
        round_id = _canonical_round_id(round_id)
        try:
            await run_in_threadpool(ledger.get_round, round_id)
            events = await run_in_threadpool(ledger.list_events, round_id)
        except CouncilReviewNotFound:
            raise HTTPException(status_code=404, detail="Council review round was not found.") from None
        except CouncilReviewLedgerError:
            raise HTTPException(status_code=503, detail="Council review audit history is unavailable.") from None
        safe_events = [
            {
                key: event[key]
                for key in ("sequence", "event_type", "actor", "created_at", "payload_sha256")
                if key in event
            }
            for event in events
        ]
        return JSONResponse(
            content={
                "schema_version": 1,
                "round_id": round_id,
                "events": safe_events,
                "payloads_redacted": True,
            }
        )

    @router.post("/v1/agent/council/reviews/{round_id}/admission")
    async def admit_reviewer(
        round_id: str,
        request: Request,
        _rate_limit: Any = Depends(rate_limit_dependency),
        _transport: Any = Depends(transport_security_dependency),
    ) -> JSONResponse:
        round_id = _canonical_round_id(round_id)
        content_length = request.headers.get("content-length")
        if content_length is not None:
            if not _CONTENT_LENGTH_RE.fullmatch(content_length):
                raise HTTPException(status_code=400, detail="Content-Length is malformed.")
            if int(content_length) > 0:
                raise HTTPException(status_code=400, detail="Reviewer admission accepts no request body.")
        async for chunk in request.stream():
            if chunk:
                raise HTTPException(status_code=400, detail="Reviewer admission accepts no request body.")
        authorizations = request.headers.getlist("authorization")
        if len(authorizations) != 1:
            raise HTTPException(status_code=401, detail="One GitHub Actions bearer identity token is required.")
        parts = authorizations[0].split(" ", 1)
        if (
            len(parts) != 2
            or parts[0].lower() != "bearer"
            or not parts[1]
            or len(parts[1]) > _MAX_ADMISSION_TOKEN_BYTES
            or not parts[1].isascii()
            or any(char.isspace() for char in parts[1])
        ):
            raise HTTPException(status_code=401, detail="GitHub Actions bearer identity token is malformed.")
        token = parts[1]
        try:
            result = await run_in_threadpool(admission_service.admit, round_id, token)
        except CouncilReviewerAdmissionBlocked:
            raise HTTPException(
                status_code=403,
                detail="The GitHub Actions reviewer identity is not authorized for this review round.",
            ) from None
        except CouncilReviewerAdmissionUnavailable:
            raise HTTPException(
                status_code=503,
                detail="Required reviewer identity or current GitHub evidence is unavailable.",
            ) from None
        except Exception:
            raise HTTPException(
                status_code=503,
                detail="The trusted reviewer-admission service is unavailable.",
            ) from None
        finally:
            token = ""
        return JSONResponse(content=result)


    @router.post("/v1/agent/council/reviews/pull-requests/{pull_request_number}/admission")
    async def admit_reviewer_for_pull_request(
        pull_request_number: int,
        request: Request,
        _rate_limit: Any = Depends(rate_limit_dependency),
        _transport: Any = Depends(transport_security_dependency),
    ) -> JSONResponse:
        """Resolve the sole active round server-side; never accept a caller-supplied round ID."""
        if pull_request_number < 1:
            raise HTTPException(status_code=404, detail="Council review round was not found.")
        content_length = request.headers.get("content-length")
        if content_length is not None:
            if not _CONTENT_LENGTH_RE.fullmatch(content_length):
                raise HTTPException(status_code=400, detail="Content-Length is malformed.")
            if int(content_length) > 0:
                raise HTTPException(status_code=400, detail="Reviewer admission accepts no request body.")
        async for chunk in request.stream():
            if chunk:
                raise HTTPException(status_code=400, detail="Reviewer admission accepts no request body.")
        authorizations = request.headers.getlist("authorization")
        if len(authorizations) != 1:
            raise HTTPException(status_code=401, detail="One GitHub Actions bearer identity token is required.")
        parts = authorizations[0].split(" ", 1)
        if (
            len(parts) != 2
            or parts[0].lower() != "bearer"
            or not parts[1]
            or len(parts[1]) > _MAX_ADMISSION_TOKEN_BYTES
            or not parts[1].isascii()
            or any(char.isspace() for char in parts[1])
        ):
            raise HTTPException(status_code=401, detail="GitHub Actions bearer identity token is malformed.")

        token = parts[1]
        try:
            round_record = await run_in_threadpool(
                ledger.get_active_round_for_pull_request,
                repository_full_name,
                pull_request_number,
            )
        except CouncilReviewNotFound:
            raise HTTPException(status_code=404, detail="No active Council review round was found.") from None
        except CouncilReviewConflict:
            raise HTTPException(
                status_code=409,
                detail="Multiple active Council review rounds make this pull request ambiguous.",
            ) from None
        except CouncilReviewLedgerError:
            raise HTTPException(status_code=503, detail="Council review state is unavailable.") from None

        try:
            result = await run_in_threadpool(admission_service.admit, round_record["round_id"], token)
        except CouncilReviewerAdmissionBlocked:
            raise HTTPException(
                status_code=403,
                detail="The GitHub Actions reviewer identity is not authorized for this review round.",
            ) from None
        except CouncilReviewerAdmissionUnavailable:
            raise HTTPException(
                status_code=503,
                detail="Required reviewer identity or current GitHub evidence is unavailable.",
            ) from None
        except Exception:
            raise HTTPException(
                status_code=503,
                detail="The trusted reviewer-admission service is unavailable.",
            ) from None
        finally:
            token = ""
        return JSONResponse(content=result)

    if vote_submission_service is not None:
        @router.post("/v1/agent/council/reviews/{round_id}/votes", status_code=201)
        async def submit_reviewer_vote(
            round_id: str,
            request: Request,
            _rate_limit: Any = Depends(rate_limit_dependency),
            _transport: Any = Depends(transport_security_dependency),
        ) -> JSONResponse:
            round_id = _canonical_round_id(round_id)
            value = await _read_json_object(request, maximum=_MAX_VOTE_BODY_BYTES)
            try:
                payload = _VoteSubmissionRequest.model_validate(value)
            except ValidationError:
                raise HTTPException(
                    status_code=422,
                    detail="Vote body must contain only a signed_receipt and bounded review_output.",
                ) from None
            try:
                output_size = len(payload.review_output.encode("utf-8", "strict"))
            except UnicodeEncodeError:
                raise HTTPException(status_code=422, detail="Review output must be valid UTF-8 text.") from None
            if output_size > _MAX_REVIEW_OUTPUT_BYTES:
                raise HTTPException(status_code=413, detail="Review output exceeds the 64 KiB limit.")

            authorizations = request.headers.getlist("authorization")
            if len(authorizations) != 1:
                raise HTTPException(status_code=401, detail="One previously admitted GitHub Actions bearer token is required.")
            parts = authorizations[0].split(" ", 1)
            if (
                len(parts) != 2
                or parts[0].lower() != "bearer"
                or not parts[1]
                or len(parts[1]) > _MAX_ADMISSION_TOKEN_BYTES
                or not parts[1].isascii()
                or any(char.isspace() for char in parts[1])
            ):
                raise HTTPException(status_code=401, detail="GitHub Actions bearer identity token is malformed.")
            token = parts[1]
            try:
                result = await run_in_threadpool(
                    vote_submission_service.submit,
                    round_id,
                    token=token,
                    signed_receipt_document=payload.signed_receipt,
                    review_output=payload.review_output,
                )
            except CouncilReviewVoteSubmissionError:
                raise HTTPException(
                    status_code=409,
                    detail="The reviewer vote is no longer eligible or failed immutable evidence verification.",
                ) from None
            except Exception:
                raise HTTPException(
                    status_code=503,
                    detail="The trusted reviewer vote service is unavailable.",
                ) from None
            finally:
                token = ""
            return JSONResponse(status_code=201, content=result)

    return router
