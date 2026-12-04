from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import logging
import sqlite3
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from hmac import compare_digest
from uuid import UUID
from typing import Annotated, Any, Literal
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from . import __version__

from .agents import BusinessOrchestrator
from .autonomy import AutonomyController, AutonomyError
from .council_queue import enqueue_council_review
from .claim_ledger import ClaimLedger
from .claim_review import ClaimReviewError, ClaimReviewLedger
from .evidence_context import EvidenceContextError
from .approvals import ApprovalAdmin, ApprovalError, ApprovalExecutor, ApprovalLedger, request_fingerprint
from .credential_store import CredentialStoreError, KeyringSecretStore
from .provider_dispatch_executor import (
    ProviderCredentialBrokerError,
    ReservedProviderCredentialBroker,
)
from .openai_responses_adapter import (
    OpenAIResponsesAdapter,
    ProviderAdapterError,
    ProviderDispatchExecutionService,
)
from .openai_compatible_chat_adapter import OpenAICompatibleChatCompletionsAdapter
from .config import (
    get_settings,
    validate_live_mode_readiness,
    validate_production_authentication,
)
from .governance import ActionClass, ApprovalRequired, authorize_action, classify_action
from .research_report import render_research_report
from .privacy import (
    ProviderDataPolicyError,
    require_provider_safe_texts,
    validate_review_data_policy,
)
from .providers import LLMGateway
from .agent_catalog import AGENT_IDS
from .agent_artifact_verifier import LocalAgentArtifactVerifier
from .agent_proposal_ledger import (
    AgentProposalConflict,
    AgentProposalError,
    AgentProposalKeyUnavailable,
    AgentProposalLedger,
    AgentProposalNotFound,
)
from .agent_proposal_validator import (
    AgentProposalValidationError,
    AgentProposalValidator,
)
from .owner_adjudication import (
    OwnerAdjudicationConflict,
    OwnerAdjudicationError,
    OwnerAdjudicationLedger,
    OwnerAdjudicationNotFound,
)
from .owner_adjudication_transition import (
    OwnerAdjudicationTransitionConflict,
    OwnerAdjudicationTransitionError,
    OwnerAdjudicationTransitionLedger,
    OwnerAdjudicationTransitionNotFound,
)
from .artifact_evidence import ReadOnlyArtifactEvidenceReader
from .owner_completion import (
    OwnerCompletionConflict,
    OwnerCompletionError,
    OwnerCompletionNotFound,
    OwnerAttestedWorkItemCompletionLedger,
)
from .github_actions_provenance import (
    GitHubActionsRunVerifier,
    GitHubActionsUnavailable,
)
from .agent_message_ledger import (
    AgentMessageConflict,
    AgentMessageError,
    AgentMessageLedger,
    AgentMessageNotFound,
)
from .agent_credentials import (
    AgentCredentialAgentDisabled,
    AgentCredentialError,
    AgentCredentialLedger,
    AgentCredentialNotFound,
)
from .agent_registry import AgentRegistry, AgentRegistryError, AgentRegistryNotFound
from .portfolio_registry import (
    PortfolioConflict,
    PortfolioError,
    PortfolioNotFound,
    PortfolioOwnerAdjudicationRequired,
    PortfolioRegistry,
)
from .owner_goal_ledger import (
    OwnerGoalConflict,
    OwnerGoalError,
    OwnerGoalLedger,
    OwnerGoalNotFound,
)
from .agent_run_worker import NoProviderAgentRunHandler
from .goal_run_planner import (
    GoalRunAssignmentConflict,
    GoalRunPlanner,
    GoalRunPlannerError,
)
from .agent_run_ledger import (
    AgentRunConflict,
    AgentRunError,
    AgentRunLedger,
    AgentRunNotFound,
)
from .provider_dispatch import (
    PROVIDER_IDS,
    ProviderDispatchPolicyError,
    ProviderDispatchPolicyLedger,
)
from .provider_dispatch_intent import (
    ProviderDispatchCoordinator,
    ProviderDispatchIntentError,
)
from .provider_pricing import ProviderModelPricingLedger, ProviderPricingError
from .storage import Store
from .work_queue import IdempotencyConflict, QueueCapacityExceeded, WorkQueue
from .worker_service import WorkerService

logger = logging.getLogger(__name__)

settings = get_settings()
store = Store(settings.database_path)
work_queue = WorkQueue(settings.database_path)
claim_ledger = ClaimLedger(settings.database_path)
claim_review_ledger = ClaimReviewLedger(settings.database_path)
gateway = LLMGateway(
    settings.providers,
    settings.demo_mode,
    timeout_seconds=settings.llm_timeout_seconds,
)
orchestrator = BusinessOrchestrator(settings, gateway, store)
review_semaphore = asyncio.Semaphore(settings.max_concurrent_reviews)

# Privileged owner capability stays in this API module; worker handlers never receive it.
approval_ledger = ApprovalLedger(settings.database_path)
approval_admin = ApprovalAdmin(approval_ledger)
# Narrow worker-side reservation facade; it cannot create/revoke owner grants or configure budgets.
approval_executor = ApprovalExecutor(approval_ledger)
autonomy_controller = AutonomyController(settings.database_path)
agent_registry = AgentRegistry(settings.database_path)
agent_credential_ledger = AgentCredentialLedger(settings.database_path)
agent_message_ledger = AgentMessageLedger(settings.database_path)
portfolio_registry = PortfolioRegistry(settings.database_path)
owner_goal_ledger = OwnerGoalLedger(settings.database_path)
agent_run_ledger = AgentRunLedger(
    settings.database_path,
    portfolio=portfolio_registry,
    goals=owner_goal_ledger,
    agents=agent_registry,
    messages=agent_message_ledger,
)
# Proposal storage is initialized lazily so API import does not probe an OS keyring.
# The proposal ledger itself still fails closed unless a supported native vault is available.
MAX_AGENT_PROPOSALS_PER_RUN = 4
agent_proposal_ledger: AgentProposalLedger | None = None
agent_proposal_validator: AgentProposalValidator | None = None


def _get_agent_proposal_services() -> tuple[AgentProposalLedger, AgentProposalValidator]:
    global agent_proposal_ledger, agent_proposal_validator
    if (
        agent_proposal_ledger is None
        or agent_proposal_ledger.run_ledger is not agent_run_ledger
    ):
        agent_proposal_ledger = AgentProposalLedger(agent_run_ledger)
        agent_proposal_validator = None
    if (
        agent_proposal_validator is None
        or agent_proposal_validator.proposal_ledger is not agent_proposal_ledger
        or agent_proposal_validator.run_ledger is not agent_run_ledger
    ):
        agent_proposal_validator = AgentProposalValidator(
            agent_proposal_ledger,
            agent_run_ledger,
        )
    return agent_proposal_ledger, agent_proposal_validator


def _count_agent_run_proposal_records(run_id: str) -> int:
    """Count encrypted proposal rows without constructing a keyring-backed ledger."""
    connection = sqlite3.connect(agent_run_ledger.database_path, timeout=5.0)
    try:
        table = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_proposals'"
        ).fetchone()
        if table is None:
            return 0
        row = connection.execute(
            "SELECT COUNT(*) FROM agent_proposals WHERE run_id=?",
            (run_id,),
        ).fetchone()
        if row is None:
            raise sqlite3.DatabaseError("Proposal count query returned no aggregate row.")
        return int(row[0])
    finally:
        connection.close()


def _count_agent_run_patch_bundle_records(run_id: str) -> int:
    """Count encrypted patch bundles without initializing the OS credential vault."""
    connection = sqlite3.connect(agent_run_ledger.database_path, timeout=5.0)
    try:
        table = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_patch_bundles'"
        ).fetchone()
        if table is None:
            return 0
        row = connection.execute(
            "SELECT COUNT(*) FROM agent_patch_bundles WHERE run_id=?",
            (run_id,),
        ).fetchone()
        if row is None:
            raise sqlite3.DatabaseError("Patch-bundle count query returned no aggregate row.")
        return int(row[0])
    finally:
        connection.close()


owner_adjudication_ledger = OwnerAdjudicationLedger(
    settings.database_path,
    runs=agent_run_ledger,
    artifact_verifier=LocalAgentArtifactVerifier(Path.cwd()),
)
owner_adjudication_transition_ledger = OwnerAdjudicationTransitionLedger(
    settings.database_path,
)
artifact_evidence_reader = (
    ReadOnlyArtifactEvidenceReader(settings.agent_artifact_root)
    if settings.agent_artifact_root
    else None
)
owner_attested_work_item_completion_ledger = OwnerAttestedWorkItemCompletionLedger(
    settings.database_path,
)
github_actions_run_verifier = GitHubActionsRunVerifier()
provider_dispatch_policy_ledger = ProviderDispatchPolicyLedger(settings.database_path)
provider_dispatch_coordinator = ProviderDispatchCoordinator(
    runs=agent_run_ledger,
    policies=provider_dispatch_policy_ledger,
)
provider_model_pricing_ledger = ProviderModelPricingLedger(settings.database_path)
no_provider_agent_run_handler = NoProviderAgentRunHandler(
    work_queue,
    agent_run_ledger,
    agent_message_ledger,
    agent_registry,
)
goal_run_planner = GoalRunPlanner(
    settings.database_path,
    goals=owner_goal_ledger,
    portfolio=portfolio_registry,
    agents=agent_registry,
    runs=agent_run_ledger,
    messages=agent_message_ledger,
    no_provider_handler=no_provider_agent_run_handler,
)


@asynccontextmanager
async def lifespan(application: FastAPI):
    worker_service: WorkerService | None = None
    worker_stop_event: asyncio.Event | None = None
    worker_task: asyncio.Task[None] | None = None
    application.state.embedded_worker_service = None
    application.state.embedded_worker_task = None

    try:
        validate_production_authentication(settings)
        validate_live_mode_readiness(settings)
        if settings.embedded_worker_enabled:
            # Keep API and queue worker in one process while SQLite is the shared store.
            # The worker starts only after an explicit operator opt-in.
            worker_service = WorkerService(settings.database_path, worker_count=1)
            worker_stop_event = asyncio.Event()
            worker_task = asyncio.create_task(
                worker_service.run_forever(worker_stop_event),
                name="ai-ecosystem-embedded-worker",
            )
            application.state.embedded_worker_service = worker_service
            application.state.embedded_worker_task = worker_task

            # Fail API startup if the worker cannot pass its synchronous readiness checks.
            await asyncio.sleep(0)
            if worker_task.done():
                await worker_task
        yield
    finally:
        if worker_stop_event is not None:
            worker_stop_event.set()
        try:
            if worker_task is not None:
                try:
                    await asyncio.wait_for(worker_task, timeout=15.0)
                except asyncio.TimeoutError:
                    worker_task.cancel()
                    await asyncio.gather(worker_task, return_exceptions=True)
                except Exception as exc:
                    # Do not leak provider or task payload details into shutdown logs.
                    logger.error(
                        "embedded_worker_shutdown_failed; error_type=%s",
                        type(exc).__name__,
                    )
            if worker_service is not None:
                await worker_service.close()
        finally:
            try:
                await gateway.close()
            finally:
                store.close()


bearer_scheme = HTTPBearer(auto_error=False)
owner_admin_bearer_scheme = HTTPBearer(auto_error=False, scheme_name="OwnerAdminBearer")
agent_bearer_scheme = HTTPBearer(auto_error=False, scheme_name="AgentBearer")


async def require_api_key(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> None:
    """Require a bearer API key when configured; fail closed in production."""
    expected_key = settings.app_api_key
    if not expected_key:
        if settings.app_env.lower() == "production":
            raise HTTPException(
                status_code=503,
                detail="API authentication is not configured by the operator.",
            )
        return

    supplied_key = credentials.credentials if credentials is not None else ""
    if not supplied_key or not compare_digest(supplied_key, expected_key):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid API key.",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def require_owner_admin(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(owner_admin_bearer_scheme),
) -> None:
    """Authenticate the separate owner-control-plane key; fail closed when unset."""
    expected_key = settings.owner_admin_api_key
    if not expected_key:
        raise HTTPException(
            status_code=503,
            detail="Owner approval control plane is not configured by the operator.",
        )

    supplied_key = credentials.credentials if credentials is not None else ""
    if not supplied_key or not compare_digest(supplied_key, expected_key):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid owner-admin key.",
            headers={"WWW-Authenticate": "Bearer realm=owner-admin"},
        )

    peer_host = request.client.host if request.client is not None else ""
    try:
        loopback = bool(peer_host) and ipaddress.ip_address(peer_host).is_loopback
    except ValueError:
        # TestClient uses a synthetic host; permit it only outside production.
        loopback = settings.app_env.lower() != "production" and peer_host == "testclient"
    if request.url.scheme.lower() != "https" and not loopback:
        raise HTTPException(
            status_code=403,
            detail="Owner-admin requests require HTTPS or a loopback connection.",
        )


async def require_agent_identity(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(agent_bearer_scheme),
) -> dict[str, Any]:
    """Authenticate one enabled agent identity and require a loopback peer."""
    peer_host = request.client.host if request.client is not None else ""
    try:
        loopback = bool(peer_host) and ipaddress.ip_address(peer_host).is_loopback
    except ValueError:
        # Starlette TestClient's synthetic peer is only accepted outside production.
        loopback = settings.app_env.lower() != "production" and peer_host == "testclient"
    if not loopback:
        raise HTTPException(
            status_code=403,
            detail="Agent requests are restricted to loopback connections.",
        )

    supplied_token = credentials.credentials if credentials is not None else ""
    try:
        identity = agent_credential_ledger.authenticate(
            supplied_token,
            require_enabled_agent=True,
        )
    except (OSError, sqlite3.Error):
        raise HTTPException(
            status_code=503,
            detail="Agent credential verification is unavailable.",
        ) from None
    if identity is None:
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid agent credential.",
            headers={"WWW-Authenticate": "Bearer realm=agent"},
        )
    return identity


app = FastAPI(
    title="AI Business Ecosystem API",
    version=__version__,
    description="A governed multi-agent starter. Demo mode is enabled by default.",
    lifespan=lifespan,
)

# The static operator console is packaged with the application and served from this origin.
CONSOLE_STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount(
    "/console/assets",
    StaticFiles(directory=str(CONSOLE_STATIC_DIR)),
    name="console-assets",
)
_CONSOLE_SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'none'; base-uri 'none'; object-src 'none'; "
        "script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "font-src 'self'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


@app.get("/console", include_in_schema=False)
@app.get("/console/", include_in_schema=False)
async def interactive_console() -> FileResponse:
    """Serve the static owner console; protected API data still requires a bearer key."""
    return FileResponse(
        CONSOLE_STATIC_DIR / "console.html",
        media_type="text/html",
        headers=_CONSOLE_SECURITY_HEADERS,
    )


class ReviewRequest(BaseModel):
    objective: Annotated[str, StringConstraints(min_length=10, max_length=5000, strip_whitespace=True)]
    constraints: list[Annotated[str, StringConstraints(min_length=1, max_length=500, strip_whitespace=True)]] = Field(
        default_factory=list, max_length=20
    )
    data_scope: Literal[
        "unclassified",
        "public_business_information",
        "confidential",
        "personal_or_sensitive",
    ] = "unclassified"
    provider_sharing_consent: bool = Field(default=False, strict=True)
    evidence_claim_ids: list[
        Annotated[
            str,
            StringConstraints(
                min_length=36,
                max_length=36,
                pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
            ),
        ]
    ] = Field(default_factory=list, max_length=10)

    @field_validator("evidence_claim_ids")
    @classmethod
    def require_unique_claim_ids(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("evidence_claim_ids must not contain duplicates.")
        if any(str(UUID(item)) != item for item in value):
            raise ValueError("evidence_claim_ids must use canonical UUID strings.")
        return value


class ActionCheckRequest(BaseModel):
    action: str = Field(min_length=1, max_length=100)


class ClaimSemanticReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: Literal[
        "supports_claim",
        "contradicts_claim",
        "insufficient_evidence",
        "requires_domain_expert",
    ]
    evidence_ids: list[
        Annotated[
            str,
            StringConstraints(
                min_length=36,
                max_length=36,
                pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
            ),
        ]
    ] = Field(min_length=1, max_length=20)
    rationale: Annotated[str, StringConstraints(min_length=20, max_length=1500, strip_whitespace=True)]

    @field_validator("evidence_ids")
    @classmethod
    def require_unique_evidence_ids(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("evidence_ids must not contain duplicates.")
        if any(str(UUID(item)) != item for item in value):
            raise ValueError("evidence_ids must use canonical UUID strings.")
        return value


class OwnerApprovalGrantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str = Field(min_length=1, max_length=64, pattern=r"^[a-z][a-z0-9_]{0,63}$")
    action_class: Literal["external_read", "external_write", "financial"]
    target: str = Field(min_length=1, max_length=512)
    request_payload: dict[str, Any] = Field(default_factory=dict)
    expires_at: datetime
    approval_reference: str = Field(min_length=1, max_length=256)
    max_uses: int = Field(default=1, ge=1, le=10, strict=True)
    max_amount_minor: int | None = Field(default=None, gt=0, strict=True)
    currency: Literal["VND"] | None = None

    @field_validator("expires_at")
    @classmethod
    def require_timezone_aware_expiry(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("expires_at must include a timezone offset.")
        return value


class OwnerBudgetLimitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period: Literal["daily", "monthly"]
    currency: Literal["VND"] = "VND"
    limit_minor: int = Field(ge=0, strict=True)



class OwnerProviderDispatchIntentPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(
        min_length=36, max_length=36,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    )
    agent_id: Literal[
        "research", "strategy", "critic", "executive", "secondary_researcher",
        "architect", "implementer", "test_engineer", "reviewer",
    ]
    data_classification: Literal["public_business_information"]
    provider_sharing_consent: bool = Field(strict=True)
    requested_input_tokens: int = Field(ge=1, le=1_000_000, strict=True)
    requested_output_tokens: int = Field(ge=1, le=16_384, strict=True)
    estimated_cost_vnd_minor: int = Field(gt=0, le=1_000_000_000_000_000, strict=True)


class OwnerProviderDispatchReserveRequest(BaseModel):
    """Exact owner-approved request to reserve a single provider call; never executes it."""

    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(
        min_length=36, max_length=36,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    )
    data_classification: Literal["public_business_information"]
    provider_sharing_consent: bool = Field(strict=True)
    requested_input_tokens: int = Field(ge=1, le=1_000_000, strict=True)
    requested_output_tokens: int = Field(ge=1, le=16_384, strict=True)
    estimated_cost_vnd_minor: int = Field(gt=0, le=1_000_000_000_000_000, strict=True)
    approval_id: str = Field(
        min_length=36, max_length=36,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    )
    idempotency_key: str = Field(
        min_length=1, max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$",
    )


class OwnerProviderPriceScheduleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_name: Literal["openai", "anthropic", "google_gemini", "deepseek", "groq", "meta"]
    model_name: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    input_usd_per_million: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    cached_input_usd_per_million: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    cache_write_30m_usd_per_million: Annotated[str | None, StringConstraints(min_length=1, max_length=40)] = None
    cache_write_12h_usd_per_million: Annotated[str | None, StringConstraints(min_length=1, max_length=40)] = None
    output_usd_per_million: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    usd_vnd_rate: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    source_url: Annotated[str, StringConstraints(min_length=12, max_length=2048)]
    fx_source_url: Annotated[str, StringConstraints(min_length=12, max_length=2048)]
    owner_confirmed: bool = Field(strict=True)
    reason: Annotated[str, StringConstraints(min_length=8, max_length=500, strip_whitespace=True)]


class OwnerProviderPriceQuoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pricing_schedule_id: str = Field(
        min_length=36, max_length=36,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    )
    input_tokens: int = Field(ge=0, le=1_000_000, strict=True)
    output_tokens: int = Field(ge=0, le=16_384, strict=True)


class OwnerProviderPriceBindRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pricing_schedule_id: str = Field(
        min_length=36, max_length=36,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    )


class OwnerProviderUsageReconciliationRequest(BaseModel):
    """Require an explicit owner acknowledgement before settling a persisted provider receipt."""

    model_config = ConfigDict(extra="forbid")

    confirm_recorded_usage_settlement: Literal[True]


class OwnerProviderDispatchPolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(strict=True)
    allowed_models: list[
        Annotated[str, StringConstraints(min_length=1, max_length=128)]
    ] = Field(default_factory=list, max_length=30)
    allowed_agent_ids: list[Literal[
        "research", "strategy", "critic", "executive", "secondary_researcher",
        "architect", "implementer", "test_engineer", "reviewer",
    ]] = Field(default_factory=list, max_length=9)
    allowed_data_classes: list[Literal["public_business_information"]] = Field(
        default_factory=list, max_length=1
    )
    max_input_tokens_per_call: int = Field(ge=0, le=1_000_000, strict=True)
    max_output_tokens_per_call: int = Field(ge=0, le=16_384, strict=True)
    billing_limits_confirmed: bool = Field(strict=True)
    data_sharing_review_confirmed: bool = Field(strict=True)
    reason: Annotated[str, StringConstraints(min_length=5, max_length=500, strip_whitespace=True)]


class OwnerAgentRunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    work_item_id: str = Field(
        min_length=36, max_length=36,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    )
    goal_id: str | None = Field(
        default=None, min_length=36, max_length=36,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    )
    agent_id: Literal[
        "research", "strategy", "critic", "executive", "secondary_researcher",
        "architect", "implementer", "test_engineer", "reviewer",
    ]
    source_branch: str = Field(
        min_length=1, max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$",
    )
    source_sha: str = Field(min_length=40, max_length=40, pattern=r"^[0-9a-f]{40}$")
    idempotency_key: str = Field(
        min_length=1, max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$",
    )


class OwnerAgentRunTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_status: Literal["blocked", "cancelled"]
    reason: Annotated[str, StringConstraints(min_length=5, max_length=500, strip_whitespace=True)]


class OwnerAdjudicationCriterionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    criterion_index: int = Field(ge=1, le=20, strict=True)
    assessment: Literal[
        "supports", "contradicts", "insufficient_evidence", "requires_domain_expert",
    ]
    evidence_quotes: list[
        Annotated[str, StringConstraints(min_length=5, max_length=300)]
    ] = Field(default_factory=list, max_length=5)
    rationale: Annotated[str, StringConstraints(min_length=10, max_length=500, strip_whitespace=True)]


class OwnerAdjudicationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_contract_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    review_message_id: str = Field(
        min_length=36, max_length=36,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    )
    verdict: Literal[
        "supports_all_criteria", "changes_requested", "insufficient_evidence",
        "requires_domain_expert", "rejected",
    ]
    criterion_decisions: list[OwnerAdjudicationCriterionRequest] = Field(min_length=1, max_length=20)
    rationale: Annotated[str, StringConstraints(min_length=20, max_length=1500, strip_whitespace=True)]
    idempotency_key: str = Field(
        min_length=1, max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$",
    )


class OwnerAdjudicationApplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    adjudication_id: str = Field(
        min_length=36,
        max_length=36,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    )
    reason: Annotated[
        str, StringConstraints(min_length=20, max_length=500, strip_whitespace=True)
    ]
    idempotency_key: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$",
    )


class OwnerWorkItemCompletionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    adjudication_id: str = Field(
        min_length=36,
        max_length=36,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    )
    github_actions_run_id: int = Field(gt=0, strict=True)
    build_evidence_ref: str = Field(min_length=1, max_length=240)
    build_evidence_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    test_evidence_ref: str = Field(min_length=1, max_length=240)
    test_evidence_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    reason: Annotated[
        str, StringConstraints(min_length=20, max_length=500, strip_whitespace=True)
    ]
    idempotency_key: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$",
    )


class OwnerGoalCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    objective: Annotated[
        str, StringConstraints(min_length=10, max_length=5000, strip_whitespace=True)
    ]
    constraints: list[
        Annotated[str, StringConstraints(min_length=1, max_length=500, strip_whitespace=True)]
    ] = Field(default_factory=list, max_length=20)
    priority: int = Field(default=50, ge=1, le=100, strict=True)
    idempotency_key: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$",
    )


class OwnerGoalPlanTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_-]{1,63}$")
    title: Annotated[str, StringConstraints(min_length=3, max_length=120, strip_whitespace=True)]
    objective: Annotated[str, StringConstraints(min_length=10, max_length=1000, strip_whitespace=True)]
    assigned_role: Literal["architect", "implementer", "test_engineer", "reviewer"]
    depends_on: list[str] = Field(default_factory=list, max_length=20)
    acceptance_criteria: list[
        Annotated[str, StringConstraints(min_length=3, max_length=300, strip_whitespace=True)]
    ] = Field(min_length=1, max_length=10)


class OwnerGoalPlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rationale: Annotated[str, StringConstraints(min_length=5, max_length=500, strip_whitespace=True)]
    tasks: list[OwnerGoalPlanTask] = Field(min_length=1, max_length=20)


class OwnerGoalTaskAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, StringConstraints(min_length=5, max_length=500, strip_whitespace=True)]


class OwnerGoalTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_status: Literal[
        "planning", "planned", "queued", "in_progress", "owner_review",
        "accepted", "rejected", "blocked", "done", "cancelled", "received",
    ]
    reason: Annotated[str, StringConstraints(min_length=5, max_length=500, strip_whitespace=True)]


class PortfolioProductCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_-]{1,63}$")
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=2000)
    repository_url: str = Field(min_length=1, max_length=500)
    branch: str = Field(min_length=1, max_length=128)
    lifecycle_status: Literal["discovery", "development"]
    platforms: list[Annotated[str, StringConstraints(min_length=1, max_length=40)]] = Field(
        default_factory=list, max_length=12,
    )
    release_blockers: list[Annotated[str, StringConstraints(min_length=1, max_length=300)]] = Field(
        default_factory=list, max_length=30,
    )
    pull_request_number: int | None = Field(default=None, ge=1, strict=True)
    base_sha: str | None = Field(
        default=None, min_length=7, max_length=64,
        pattern=r"^[0-9a-f]{7,64}$",
    )
    head_sha: str | None = Field(
        default=None, min_length=7, max_length=64,
        pattern=r"^[0-9a-f]{7,64}$",
    )


class PortfolioReleaseBlockersRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    release_blockers: list[
        Annotated[str, StringConstraints(min_length=1, max_length=300, strip_whitespace=True)]
    ] = Field(default_factory=list, max_length=30)
    reason: Annotated[str, StringConstraints(min_length=5, max_length=500, strip_whitespace=True)]


class PortfolioProductTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_status: Literal[
        "discovery", "development", "validation", "pilot_ready", "live", "paused", "retired",
    ]
    reason: Annotated[str, StringConstraints(min_length=5, max_length=500, strip_whitespace=True)]


class PortfolioWorkItemCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_-]{1,63}$")
    objective: Annotated[str, StringConstraints(min_length=10, max_length=2000, strip_whitespace=True)]
    acceptance_criteria: list[
        Annotated[str, StringConstraints(min_length=1, max_length=500, strip_whitespace=True)]
    ] = Field(min_length=1, max_length=20)
    path_allowlist: list[
        Annotated[str, StringConstraints(min_length=1, max_length=240, strip_whitespace=True)]
    ] = Field(default_factory=list, max_length=100)
    dependencies: list[
        Annotated[str, StringConstraints(min_length=1, max_length=64, strip_whitespace=True)]
    ] = Field(default_factory=list, max_length=30)
    priority: int = Field(default=50, ge=1, le=100, strict=True)
    idempotency_key: str = Field(
        min_length=1, max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$",
    )


class PortfolioWorkItemTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_status: Literal[
        "backlog", "queued", "planning", "proposal_ready", "validation_running",
        "validation_passed", "validation_failed", "owner_review", "accepted",
        "rejected", "blocked", "done", "cancelled",
    ]
    reason: Annotated[str, StringConstraints(min_length=5, max_length=500, strip_whitespace=True)]


class OwnerAgentConfigureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: Annotated[str, StringConstraints(min_length=2, max_length=100, strip_whitespace=True)]
    role: str = Field(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_:-]{1,63}$")
    provider: Literal[
        "openai", "deepseek", "groq", "ollama_local", "anthropic", "google_gemini", "meta",
    ] | None = None
    model: str | None = Field(
        default=None, min_length=1, max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$",
    )
    adapter_version: str | None = Field(
        default=None, min_length=1, max_length=64,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$",
    )
    modalities: list[Literal["text", "image", "audio", "video", "code"]] = Field(
        default_factory=lambda: ["text"], min_length=1, max_length=5,
    )
    capabilities: list[str] = Field(default_factory=list, max_length=20)
    declared_scopes: list[str] = Field(default_factory=list, max_length=30)
    reason: Annotated[str, StringConstraints(min_length=5, max_length=500, strip_whitespace=True)]


class OwnerAgentTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_status: Literal["enabled", "paused", "retired"]
    reason: Annotated[str, StringConstraints(min_length=5, max_length=500, strip_whitespace=True)]



class AgentCredentialIssueRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: Literal[
        "research", "strategy", "critic", "executive", "secondary_researcher",
        "architect", "implementer", "test_engineer", "reviewer",
    ]


class AgentCredentialRevokeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Annotated[str, StringConstraints(min_length=5, max_length=500, strip_whitespace=True)]


class AgentMessageCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sender_agent_id: Literal[
        "research", "strategy", "critic", "executive", "secondary_researcher",
        "architect", "implementer", "test_engineer", "reviewer",
    ]
    recipient_agent_id: Literal[
        "research", "strategy", "critic", "executive", "secondary_researcher",
        "architect", "implementer", "test_engineer", "reviewer",
    ]
    message_type: Literal[
        "task_context", "task_result", "review_request", "review_result",
        "status_update", "artifact_reference", "coordination_note",
    ]
    correlation_id: str = Field(
        min_length=36, max_length=36,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    )
    task_id: str | None = Field(
        default=None, min_length=2, max_length=64,
        pattern=r"^[a-z][a-z0-9_-]{1,63}$",
    )
    payload: dict[str, Any]
    idempotency_key: str = Field(
        min_length=1, max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$",
    )


class AgentMessageSubmitRequest(BaseModel):
    """Agent submission body; sender identity is derived from its credential."""
    model_config = ConfigDict(extra="forbid")
    recipient_agent_id: Literal[
        "research", "strategy", "critic", "executive", "secondary_researcher",
        "architect", "implementer", "test_engineer", "reviewer",
    ]
    message_type: Literal[
        "task_context", "task_result", "review_request", "review_result",
        "status_update", "artifact_reference", "coordination_note",
    ]
    correlation_id: str = Field(
        min_length=36, max_length=36,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    )
    task_id: str | None = Field(
        default=None, min_length=2, max_length=64,
        pattern=r"^[a-z][a-z0-9_-]{1,63}$",
    )
    payload: dict[str, Any]
    idempotency_key: str = Field(
        min_length=1, max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$",
    )


class AgentInboxReceiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(default=50, ge=1, le=100)
    run_id: str | None = Field(
        default=None,
        min_length=36,
        max_length=36,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    )


class AgentProposalSubmitRequest(BaseModel):
    """A bounded proposal submitted by the credential-authenticated assigned agent."""

    model_config = ConfigDict(extra="forbid")
    proposal_type: Literal[
        "implementation_plan", "patch_manifest", "test_report", "review_findings",
    ]
    proposal: dict[str, Any]
    idempotency_key: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$",
    )


class PatchBundleFileChangeRequest(BaseModel):
    """One UTF-8 text file payload; source path and content are checked against its manifest."""

    model_config = ConfigDict(extra="forbid", strict=True)
    path: str = Field(min_length=1, max_length=512)
    operation: Literal["create", "modify"]
    content: str = Field(max_length=1_000_000)


class AgentPatchBundleSubmitRequest(BaseModel):
    """A single bounded encrypted content bundle linked to an existing patch manifest."""

    model_config = ConfigDict(extra="forbid", strict=True)
    manifest_proposal_id: str = Field(
        min_length=36,
        max_length=36,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    )
    changes: list[PatchBundleFileChangeRequest] = Field(min_length=1, max_length=50)
    idempotency_key: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$",
    )


class AgentMessageTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    new_status: Literal["acknowledged", "rejected"]
    reason: Annotated[str, StringConstraints(min_length=5, max_length=500, strip_whitespace=True)]



@app.get("/health")
async def health() -> dict[str, str]:
    """Public liveness endpoint; reports only basic process availability."""
    return {"status": "ok", "environment": settings.app_env}


@app.get("/ready")
async def readiness(request: Request) -> dict[str, str]:
    """Public readiness endpoint; fail when an enabled embedded worker is unhealthy."""
    if not settings.embedded_worker_enabled:
        return {"status": "ready", "worker": "disabled"}

    worker_service = getattr(request.app.state, "embedded_worker_service", None)
    worker_task = getattr(request.app.state, "embedded_worker_task", None)
    if (
        worker_service is None
        or worker_task is None
        or worker_task.done()
        or worker_service.health.state != "ready"
    ):
        raise HTTPException(status_code=503, detail="The embedded worker is not ready.")

    return {"status": "ready", "worker": "ready"}


@app.get("/v1/runtime/status", dependencies=[Depends(require_api_key)])
async def runtime_status(request: Request) -> dict[str, Any]:
    """Expose safe runtime readiness metadata without secrets or job payloads."""
    worker_service = getattr(request.app.state, "embedded_worker_service", None)
    worker_task = getattr(request.app.state, "embedded_worker_task", None)
    if not settings.embedded_worker_enabled:
        worker_state = "disabled"
        worker_running = False
    elif worker_service is None or worker_task is None:
        worker_state = "not_started"
        worker_running = False
    elif worker_task.done():
        worker_state = "failed" if not worker_task.cancelled() else "stopped"
        worker_running = False
    else:
        worker_state = worker_service.health.state
        worker_running = True

    worker_health = getattr(worker_service, "health", None)
    worker_observability = {
        "worker_count": getattr(worker_service, "worker_count", 0) if worker_service is not None else 0,
        "started_at": getattr(worker_health, "started_at", None),
        "last_heartbeat_at": getattr(worker_health, "last_heartbeat_at", None),
        "last_poll_at": getattr(worker_health, "last_poll_at", None),
        "last_task_completed_at": getattr(worker_health, "last_task_completed_at", None),
        "last_scheduler_tick_at": getattr(worker_health, "last_scheduler_tick_at", None),
        "scheduled_occurrences_enqueued": getattr(
            worker_health, "scheduled_occurrences_enqueued", 0
        ),
        "scheduler_error_count": getattr(worker_health, "scheduler_error_count", 0),
        "worker_error_count": getattr(worker_health, "worker_error_count", 0),
        "worker_backoff_seconds": getattr(worker_health, "worker_backoff_seconds", 0.0),
        "scheduler_backoff_seconds": getattr(worker_health, "scheduler_backoff_seconds", 0.0),
        "last_error_type": getattr(worker_health, "last_error_type", None),
    }

    return {
        "environment": settings.app_env,
        "demo_mode": settings.demo_mode,
        "live_mode_readiness": validate_live_mode_readiness(settings),
        "embedded_worker": {
            "enabled": settings.embedded_worker_enabled,
            "state": worker_state,
            "running": worker_running,
            "registered_task_types": (
                list(worker_service.registry.task_types) if worker_service is not None else []
            ),
        },
        "worker_observability": worker_observability,
        "autonomy": autonomy_controller.status(),
        "queue": work_queue.status_counts(),
        "provider_routes": {
            role: {
                "provider": provider_name,
                "credentials_configured": settings.providers[provider_name].configured,
                "mode": "demo_only" if settings.demo_mode else (
                    "ready_to_connect" if settings.providers[provider_name].configured
                    else "missing_credentials_or_model"
                ),
            }
            for role, provider_name in settings.role_provider.items()
        },
        "capabilities": {
            "external_writes_enabled": False,
            "financial_actions_enabled": False,
            "automatic_provider_retries": False,
        },
    }


def _provider_route_status(provider_name: str) -> str:
    if settings.demo_mode:
        return "demo_only"
    provider = settings.providers[provider_name]
    return "ready_to_connect" if provider.configured else "missing_credentials_or_model"


@app.get("/v1/agents", dependencies=[Depends(require_api_key)])
async def list_agents() -> list[dict[str, str]]:
    secondary = settings.secondary_research_provider
    secondary_status = _provider_route_status(secondary) if secondary else "disabled"
    if secondary and secondary == settings.role_provider["research"]:
        secondary_status = "same_provider_not_independent"
    return [
        {
            "id": "research",
            "role": "Primary Market Research",
            "provider": settings.role_provider["research"],
            "status": _provider_route_status(settings.role_provider["research"]),
        },
        {
            "id": "research_secondary",
            "role": "Secondary Market Research",
            "provider": secondary or "disabled",
            "status": secondary_status,
        },
        {
            "id": "strategy",
            "role": "Business Strategy",
            "provider": settings.role_provider["strategy"],
            "status": _provider_route_status(settings.role_provider["strategy"]),
        },
        {
            "id": "critic",
            "role": "Red-Team Critic",
            "provider": settings.role_provider["critic"],
            "status": _provider_route_status(settings.role_provider["critic"]),
        },
        {
            "id": "executive",
            "role": "Executive Director",
            "provider": settings.role_provider["executive"],
            "status": _provider_route_status(settings.role_provider["executive"]),
        },
    ]


@app.get("/v1/data-policy", dependencies=[Depends(require_api_key)])
async def get_provider_data_policy() -> dict[str, Any]:
    """Return the request-level provider data policy without inspecting user content."""
    return {
        "demo_mode": settings.demo_mode,
        "live_review_requirements": {
            "data_scope": "public_business_information",
            "provider_sharing_consent": True,
            "consent_type": "strict_boolean",
        },
        "screened_categories": [
            "email_address",
            "vietnamese_phone_number",
            "credential_assignment",
            "bearer_credential",
            "known_secret_prefix",
            "identity_document_number",
            "bank_account_number",
            "payment_card_number",
        ],
        "screening": "common_pattern_checks",
        "full_dlp_protection": False,
        "provider_network_calls_made": False,
        "note": (
            "The public-business-information scope is a caller attestation, not an independent "
            "verification. Pattern screening is incomplete and does not make arbitrary text safe. "
            "Never submit seller exports, buyer records, account screenshots, credentials, OTPs, "
            "banking information, or confidential data."
        ),
    }


@app.get("/v1/providers", dependencies=[Depends(require_api_key)])
async def list_provider_configuration() -> dict[str, Any]:
    """Show provider configuration status without revealing keys or making network calls."""
    return {
        "demo_mode": settings.demo_mode,
        "connection_tested": False,
        "providers": [
            {
                "id": name,
                "base_url": config.base_url,
                "model": config.model or None,
                "credentials_configured": config.configured,
                "mode": "demo_only" if settings.demo_mode else (
                    "ready_to_connect" if config.configured else "missing_credentials_or_model"
                ),
            }
            for name, config in sorted(settings.providers.items())
        ],
        "role_routes": {
            **settings.role_provider,
            "research_secondary": settings.secondary_research_provider or None,
        },
        "note": (
            "Configuration presence is not a connectivity test. No provider is contacted by this endpoint. "
            "DEMO_MODE prevents all provider calls even when credentials are configured."
        ),
    }


@app.get("/v1/research/claims", dependencies=[Depends(require_api_key)])
async def list_research_claims(
    limit: int = Query(default=20, ge=1, le=20),
) -> dict[str, Any]:
    """List claim-ledger summaries and bounded excerpts; never returns full source documents."""
    assessments = claim_ledger.list_recent(limit=limit)
    claims: list[dict[str, Any]] = []
    for assessment in assessments:
        try:
            require_provider_safe_texts([assessment.claim_text])
            safe_claim_text: str | None = assessment.claim_text
            claim_text_omitted = False
            claim_text_categories: list[str] = []
        except ProviderDataPolicyError as exc:
            safe_claim_text = None
            claim_text_omitted = True
            claim_text_categories = list(exc.categories)
        references = list(assessment.evidence[:5])
        safe_references: list[dict[str, Any]] = []
        for reference in references:
            item = {
                "evidence_id": reference.evidence_id,
                "relationship": reference.relationship,
                "source_url": reference.source_url,
                "source_host": reference.source_host,
                "retrieved_at": reference.retrieved_at,
                "content_sha256": reference.content_sha256,
                "trust_label": reference.trust_label,
                "is_fresh": reference.is_fresh,
            }
            try:
                require_provider_safe_texts([reference.excerpt])
            except ProviderDataPolicyError as exc:
                item["excerpt"] = None
                item["excerpt_omitted_for_privacy"] = True
                item["finding_categories"] = list(exc.categories)
            else:
                item["excerpt"] = reference.excerpt
                item["excerpt_omitted_for_privacy"] = False
            safe_references.append(item)
        claims.append(
            {
                "claim_id": assessment.claim_id,
                "claim_text": safe_claim_text,
                "claim_text_omitted_for_privacy": claim_text_omitted,
                "claim_text_finding_categories": claim_text_categories,
                "claim_kind": assessment.claim_kind,
                "status": assessment.status,
                "freshness_days": assessment.freshness_days,
                "fresh_support_count": assessment.fresh_support_count,
                "fresh_contradiction_count": assessment.fresh_contradiction_count,
                "stale_reference_count": assessment.stale_reference_count,
                "evidence_reference_count": len(assessment.evidence),
                "evidence": safe_references,
                "verification_note": assessment.verification_note,
            }
        )
    return {
        "count": len(claims),
        "claims": claims,
        "note": (
            "Claim status is a deterministic source-reference assessment, not independent "
            "verification. Excerpts are untrusted external data. Full source documents are not returned."
        ),
    }


@app.post("/v1/strategy/review", dependencies=[Depends(require_api_key)])
async def review_opportunity(request: ReviewRequest) -> dict[str, Any]:
    # Screen before semaphore acquisition, local task persistence, or any provider call.
    try:
        validate_review_data_policy(
            request.objective,
            request.constraints,
            demo_mode=settings.demo_mode,
            data_scope=request.data_scope,
            provider_sharing_consent=request.provider_sharing_consent,
        )
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={
                "message": "Review data is not eligible for local persistence or provider sharing.",
                "finding_categories": list(exc.categories),
            },
        ) from None

    # Reject excess work instead of allowing an unbounded queue of potentially billable tasks.
    if review_semaphore.locked():
        raise HTTPException(
            status_code=429,
            detail="The review capacity is currently full. Retry later.",
            headers={"Retry-After": "30"},
        )
    await review_semaphore.acquire()
    try:
        return await orchestrator.review_opportunity(
            request.objective,
            request.constraints,
            data_scope=request.data_scope,
            provider_sharing_consent=request.provider_sharing_consent,
            evidence_claim_ids=request.evidence_claim_ids,
        )
    except EvidenceContextError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Selected evidence claims could not be attached to this review.",
                "code": exc.code,
            },
        ) from None
    except Exception as exc:
        logger.error("Opportunity review failed; error_type=%s", type(exc).__name__)
        raise HTTPException(
            status_code=502,
            detail="Opportunity review failed. Check the server logs for the internal error.",
        ) from exc
    finally:
        review_semaphore.release()


@app.post(
    "/v1/council/jobs",
    status_code=202,
    dependencies=[Depends(require_api_key)],
)
async def enqueue_council_job(
    request: ReviewRequest,
    idempotency_key: Annotated[
        str,
        Header(alias="Idempotency-Key", min_length=1, max_length=128),
    ],
) -> dict[str, Any]:
    """Queue a bounded multi-agent review for the separately launched worker."""
    try:
        item = enqueue_council_review(
            work_queue,
            settings,
            request.model_dump(),
            idempotency_key=idempotency_key,
        )
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={
                "message": "Review data is not eligible for local persistence or provider sharing.",
                "finding_categories": list(exc.categories),
            },
        ) from None
    except QueueCapacityExceeded:
        raise HTTPException(
            status_code=429,
            detail="The outstanding council-job limit has been reached. Retry after a job completes.",
            headers={"Retry-After": "30"},
        ) from None
    except IdempotencyConflict:
        raise HTTPException(
            status_code=409,
            detail="This idempotency key already belongs to a different council job.",
        ) from None
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=422,
            detail="Council job payload or idempotency key failed validation.",
        ) from None

    return {
        "job_id": item.id,
        "status": item.status,
        "attempts": item.attempts,
        "max_attempts": item.max_attempts,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
        "worker_required": True,
        "demo_mode": settings.demo_mode,
    }


@app.get(
    "/v1/council/jobs/{job_id}",
    dependencies=[Depends(require_api_key)],
)
async def get_council_job(job_id: str) -> dict[str, Any]:
    """Return job state and final result without exposing the persisted input payload."""
    try:
        canonical_id = str(UUID(job_id))
    except (ValueError, TypeError):
        raise HTTPException(status_code=404, detail="Council job was not found.") from None
    if canonical_id != job_id:
        raise HTTPException(status_code=404, detail="Council job was not found.")
    item = work_queue.get(canonical_id)
    if item is None or item.task_type != "business_opportunity_review":
        raise HTTPException(status_code=404, detail="Council job was not found.")
    return {
        "job_id": item.id,
        "status": item.status,
        "attempts": item.attempts,
        "max_attempts": item.max_attempts,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
        "result": item.result if item.status == "succeeded" else None,
        "error_code": item.error_code if item.status == "failed" else None,
    }


@app.get("/v1/tasks/{task_id}", dependencies=[Depends(require_api_key)])
async def get_task(task_id: str) -> dict[str, Any]:
    task = store.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.get(
    "/v1/owner/autonomy/status",
    dependencies=[Depends(require_owner_admin)],
)
async def owner_autonomy_status() -> dict[str, Any]:
    """Return the durable autopilot state and latest internal operating cycle."""
    return autonomy_controller.status()


@app.get(
    "/v1/owner/autonomy/cycles",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_autonomy_cycles(
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    """Return recent deterministic cycle records without source document bodies."""
    cycles = autonomy_controller.list_recent_cycles(limit=limit)
    return {"count": len(cycles), "cycles": cycles}


@app.get(
    "/v1/owner/autonomy/events",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_autonomy_control_events(
    limit: int = Query(default=50, ge=1, le=100),
) -> dict[str, Any]:
    """Return append-only pause/resume control history."""
    events = autonomy_controller.list_control_events(limit=limit)
    return {"count": len(events), "events": events}


@app.post(
    "/v1/owner/autonomy/pause",
    dependencies=[Depends(require_owner_admin)],
)
async def pause_owner_autonomy() -> dict[str, Any]:
    """Pause scheduled internal cycles; this does not stop unrelated queue maintenance."""
    try:
        return autonomy_controller.pause(
            actor=settings.owner_approver_id,
            reason="owner_requested",
        )
    except AutonomyError:
        raise HTTPException(status_code=422, detail="Autonomy pause request failed validation.") from None


@app.post(
    "/v1/owner/autonomy/resume",
    dependencies=[Depends(require_owner_admin)],
)
async def resume_owner_autonomy() -> dict[str, Any]:
    """Resume scheduled internal cycles under the existing read-only policy."""
    try:
        return autonomy_controller.resume(actor=settings.owner_approver_id)
    except AutonomyError:
        raise HTTPException(status_code=422, detail="Autonomy resume request failed validation.") from None


@app.post(
    "/v1/owner/research/claims/{claim_id}/reviews",
    status_code=201,
    dependencies=[Depends(require_owner_admin)],
)
async def record_owner_claim_review(
    claim_id: str,
    request: ClaimSemanticReviewRequest,
) -> dict[str, Any]:
    """Record an owner-authenticated human semantic review without changing claim status."""
    try:
        review = claim_review_ledger.record_review(
            claim_id,
            reviewer_id=settings.owner_approver_id,
            verdict=request.verdict,
            evidence_ids=request.evidence_ids,
            rationale=request.rationale,
        )
    except ClaimReviewError as exc:
        if exc.code == "unknown_claim_id":
            raise HTTPException(status_code=404, detail={"code": exc.code}) from None
        detail: dict[str, Any] = {"code": exc.code}
        if exc.categories:
            detail["finding_categories"] = list(exc.categories)
        raise HTTPException(status_code=422, detail=detail) from None
    return {
        "review_id": review.review_id,
        "claim_id": review.claim_id,
        "reviewer_id": review.reviewer_id,
        "verdict": review.verdict,
        "evidence_ids": list(review.evidence_ids),
        "rationale": review.rationale,
        "created_at": review.created_at,
        "note": (
            "This is a human interpretation record, not proof of source truth, "
            "customer demand, legal correctness, or authorization for an external action."
        ),
    }


@app.get(
    "/v1/owner/research/claims/{claim_id}/reviews",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_claim_reviews(
    claim_id: str,
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    try:
        reviews = claim_review_ledger.list_reviews(claim_id, limit=limit)
    except ClaimReviewError as exc:
        if exc.code == "invalid_claim_id":
            raise HTTPException(status_code=422, detail={"code": exc.code}) from None
        raise HTTPException(status_code=422, detail={"code": exc.code}) from None
    return {
        "claim_id": claim_id,
        "count": len(reviews),
        "reviews": [
            {
                "review_id": review.review_id,
                "reviewer_id": review.reviewer_id,
                "verdict": review.verdict,
                "evidence_ids": list(review.evidence_ids),
                "rationale": review.rationale,
                "created_at": review.created_at,
            }
            for review in reviews
        ],
        "note": "Review history is append-only; a newer review does not delete earlier judgements.",
    }


@app.get(
    "/v1/owner/research/reports/latest",
    dependencies=[Depends(require_owner_admin)],
)
async def preview_latest_research_report(
    response: Response,
    title: str = Query(default="Latest research report", min_length=1, max_length=120),
    limit: int = Query(default=100, ge=1, le=100),
) -> dict[str, Any]:
    """Return an authenticated, read-only preview; never save or deliver the report."""
    try:
        report = render_research_report(
            claim_ledger,
            title=title,
            now=datetime.now(timezone.utc),
            limit=limit,
            review_ledger=claim_review_ledger,
        )
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=422,
            detail="Research report preview parameters failed validation.",
        ) from None

    # Reports can contain internal research notes; prevent intermediary/browser caching.
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    return {
        "title": report.title,
        "generated_at": report.generated_at,
        "claim_count": report.claim_count,
        "source_reference_count": report.source_reference_count,
        "human_review_count": report.human_review_count,
        "markdown": report.markdown,
        "delivery": "local_api_response_only",
        "note": (
            "Read-only preview from the local claim and review ledgers. "
            "It is not saved, published, emailed, uploaded, or sent to an external service. "
            "Human review remains separate from automatic source-reference status."
        ),
    }


@app.post(
    "/v1/owner/approvals",
    status_code=201,
    dependencies=[Depends(require_owner_admin)],
)
async def create_owner_approval(request: OwnerApprovalGrantRequest) -> dict[str, Any]:
    """Record an exact-scope owner approval; this endpoint never executes the action."""
    try:
        grant = approval_admin.grant(
            action=request.action,
            action_class=request.action_class,
            target=request.target,
            request_hash=request_fingerprint(request.request_payload),
            expires_at=request.expires_at,
            approved_by=settings.owner_approver_id,
            approval_reference=request.approval_reference,
            max_uses=request.max_uses,
            max_amount_minor=request.max_amount_minor,
            currency=request.currency,
        )
    except (ApprovalError, ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=422,
            detail="Approval grant failed validation or does not match the governance policy.",
        ) from exc
    except Exception as exc:
        logger.error("Owner approval grant failed; error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Unable to persist owner approval.") from exc

    return {
        "approval_id": grant.approval_id,
        "action": grant.action,
        "action_class": grant.action_class,
        "target": grant.target,
        "expires_at": grant.expires_at,
        "max_uses": grant.max_uses,
        "max_amount_minor": grant.max_amount_minor,
        "currency": grant.currency,
        "status": grant.status,
        "approved_by": grant.approved_by,
    }


@app.get(
    "/v1/owner/approvals/{approval_id}",
    dependencies=[Depends(require_owner_admin)],
)
async def get_owner_approval(approval_id: str) -> dict[str, Any]:
    grant = approval_ledger.get_approval(approval_id)
    if grant is None:
        raise HTTPException(status_code=404, detail="Approval not found.")
    return {
        "approval_id": grant.approval_id,
        "action": grant.action,
        "action_class": grant.action_class,
        "target": grant.target,
        "expires_at": grant.expires_at,
        "max_uses": grant.max_uses,
        "use_count": grant.use_count,
        "max_amount_minor": grant.max_amount_minor,
        "currency": grant.currency,
        "status": grant.status,
        "approved_by": grant.approved_by,
        "approval_reference": grant.approval_reference,
    }


@app.post(
    "/v1/owner/approvals/{approval_id}/revoke",
    dependencies=[Depends(require_owner_admin)],
)
async def revoke_owner_approval(approval_id: str) -> dict[str, Any]:
    try:
        revoked = approval_admin.revoke(
            approval_id,
            revoked_by=settings.owner_approver_id,
        )
    except (ApprovalError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail="Approval revocation request is invalid.") from exc
    return {"approval_id": approval_id, "revoked": revoked}


@app.put(
    "/v1/owner/budget-limits/{scope}",
    dependencies=[Depends(require_owner_admin)],
)
async def set_owner_budget_limit(
    scope: str,
    request: OwnerBudgetLimitRequest,
) -> dict[str, Any]:
    try:
        approval_admin.set_budget_limit(
            scope=scope,
            period=request.period,
            currency=request.currency,
            limit_minor=request.limit_minor,
            configured_by=settings.owner_approver_id,
        )
    except (ApprovalError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail="Budget limit failed validation.") from exc
    return {
        "scope": scope,
        "period": request.period,
        "currency": request.currency,
        "limit_minor": request.limit_minor,
        "configured_by": settings.owner_approver_id,
    }


@app.get(
    "/v1/owner/governance/events",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_governance_events(limit: int = 100) -> list[dict[str, Any]]:
    if not 1 <= limit <= 500:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 500.")
    return approval_ledger.list_events(limit=limit)



@app.post(
    "/v1/owner/provider-dispatch/intents/preview",
    dependencies=[Depends(require_owner_admin)],
)
async def preview_owner_provider_dispatch_intent(
    request: OwnerProviderDispatchIntentPreviewRequest,
    response: Response,
) -> dict[str, Any]:
    """Prepare the exact one-shot approval payload without reserving money or calling a provider."""
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        intent = provider_dispatch_coordinator.prepare(
            run_id=request.run_id,
            authenticated_agent_id=request.agent_id,
            data_classification=request.data_classification,
            provider_sharing_consent=request.provider_sharing_consent,
            requested_input_tokens=request.requested_input_tokens,
            requested_output_tokens=request.requested_output_tokens,
            estimated_cost_vnd_minor=request.estimated_cost_vnd_minor,
        )
        return {
            "run_id": intent.run_id,
            "provider_name": intent.provider_name,
            "model_name": intent.model_name,
            "agent_id": intent.agent_id,
            "approval_target": intent.approval_target,
            "approval_action": "call_ai_provider",
            "approval_action_class": "financial",
            "approval_max_uses": 1,
            "approval_request_payload": intent.approval_request_payload,
            "approval_request_hash": intent.approval_request_hash,
            "task_contract_sha256": intent.task_contract_sha256,
            "model_input_sha256": intent.model_input_sha256,
            "policy_version": intent.policy_version,
            "one_shot_owner_approval_required": True,
            "vnd_budget_reservation_required": True,
            "provider_dispatch_enabled": False,
            "execution_enabled": False,
            "note": (
                "Preview only. Create an exact one-shot owner approval and configure daily/monthly "
                "VND budgets before an internal worker may reserve this request. No provider call was sent."
            ),
        }
    except ProviderDispatchIntentError:
        raise HTTPException(
            status_code=422,
            detail="Provider dispatch intent failed source, agent, privacy, consent or policy validation.",
        ) from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider dispatch intent storage is unavailable.") from None


@app.post(
    "/v1/owner/provider-dispatch/reservations",
    dependencies=[Depends(require_owner_admin)],
)
async def reserve_owner_provider_dispatch(
    request: OwnerProviderDispatchReserveRequest,
    response: Response,
) -> dict[str, Any]:
    """Create the exact approved VND reservation; this route never fetches a key or sends a request."""
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    owner_id = settings.owner_approver_id
    if not isinstance(owner_id, str) or not owner_id.strip():
        raise HTTPException(status_code=503, detail="Owner audit identity is not configured.")

    try:
        run = agent_run_ledger.get_run(request.run_id)
    except AgentRunError:
        raise HTTPException(status_code=422, detail="Source-bound agent run identifier was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Source-bound agent run storage is unavailable.") from None
    if run is None:
        raise HTTPException(status_code=404, detail="Source-bound agent run was not found.")

    try:
        reservation = provider_dispatch_coordinator.reserve(
            approval_executor=approval_executor,
            approval_id=request.approval_id,
            run_id=request.run_id,
            # Derive the agent identity from the immutable assigned run; never accept it from the request.
            authenticated_agent_id=run["agent_id"],
            data_classification=request.data_classification,
            provider_sharing_consent=request.provider_sharing_consent,
            requested_input_tokens=request.requested_input_tokens,
            requested_output_tokens=request.requested_output_tokens,
            estimated_cost_vnd_minor=request.estimated_cost_vnd_minor,
            idempotency_key=request.idempotency_key,
            actor=owner_id,
        )
        return {
            **reservation,
            "credential_handoff_enabled": False,
            "provider_request_sent": False,
            "provider_dispatch_enabled": False,
            "execution_enabled": False,
            "note": (
                "The exact one-shot owner approval and VND budget reservation were validated. "
                "This endpoint does not retrieve provider credentials or send a provider request. "
                "The owner must bind an immutable confirmed price schedule before any future execution."
            ),
        }
    except ProviderDispatchIntentError:
        raise HTTPException(
            status_code=422,
            detail="Provider reservation failed the source, agent, privacy, consent, policy, approval or budget gate.",
        ) from None
    except ProviderDispatchPolicyError:
        raise HTTPException(
            status_code=422,
            detail="Provider reservation failed the exact owner-approval or VND budget check.",
        ) from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider reservation storage is unavailable.") from None


def _provider_dispatch_switch(provider_name: str) -> bool:
    return {
        "openai": settings.openai_agent_dispatch_enabled,
        "deepseek": settings.deepseek_agent_dispatch_enabled,
        "groq": settings.groq_agent_dispatch_enabled,
    }.get(provider_name, False)


def _build_openai_provider_execution_service() -> ProviderDispatchExecutionService:
    """Construct the shared one-attempt executor with only explicitly enabled adapters."""
    credential_store = KeyringSecretStore()
    broker = ReservedProviderCredentialBroker(
        coordinator=provider_dispatch_coordinator,
        approval_executor=approval_executor,
        credential_store=credential_store,
    )
    additional_adapters: dict[str, Any] = {}
    for provider_name in ("deepseek", "groq"):
        if _provider_dispatch_switch(provider_name):
            additional_adapters[provider_name] = OpenAICompatibleChatCompletionsAdapter(
                provider_name=provider_name,
                network_enabled=not settings.demo_mode,
                timeout_seconds=settings.llm_timeout_seconds,
            )
    adapter = OpenAIResponsesAdapter(
        network_enabled=(
            not settings.demo_mode and _provider_dispatch_switch("openai")
        ),
        timeout_seconds=settings.llm_timeout_seconds,
    )
    return ProviderDispatchExecutionService(
        policies=provider_dispatch_policy_ledger,
        broker=broker,
        openai_adapter=adapter,
        pricing_ledger=provider_model_pricing_ledger,
        approval_executor=approval_executor,
        additional_adapters=additional_adapters,
    )


@app.get("/v1/agent/provider-dispatch/reservations")
async def get_own_provider_dispatch_reservation(
    response: Response,
    run_id: str = Query(min_length=36, max_length=36),
    identity: dict[str, Any] = Depends(require_agent_identity),
) -> dict[str, Any]:
    """Expose only the authenticated agent's reservation for its exact running source-bound task."""
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    agent_id = identity.get("agent_id")
    if not isinstance(agent_id, str) or not agent_id:
        raise HTTPException(status_code=401, detail="Authenticated agent identity is invalid.")

    try:
        run = agent_run_ledger.get_run(run_id)
    except AgentRunError:
        raise HTTPException(status_code=422, detail="Assigned run identifier was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Assigned run storage is unavailable.") from None
    if run is None or run.get("agent_id") != agent_id:
        raise HTTPException(status_code=404, detail="Assigned agent run was not found.")
    if run.get("status") != "running":
        raise HTTPException(status_code=409, detail="The source-bound agent run is not running.")

    provider_name = run.get("provider_snapshot")
    expected_adapters = {
        "openai": "openai-adapter-v1",
        "deepseek": "deepseek-chat-v1",
        "groq": "groq-chat-v1",
    }
    if (
        provider_name not in expected_adapters
        or run.get("adapter_version_snapshot") != expected_adapters.get(provider_name)
    ):
        raise HTTPException(
            status_code=422,
            detail="This source-bound run has no supported governed provider adapter.",
        )
    try:
        reservations = provider_dispatch_policy_ledger.list_reservations(
            provider_name=provider_name,
            run_id=run_id,
            limit=5,
        )
    except ProviderDispatchPolicyError:
        raise HTTPException(status_code=422, detail="Provider reservation lookup was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider reservation storage is unavailable.") from None

    if not reservations:
        raise HTTPException(status_code=404, detail="No provider reservation exists for this run.")
    if len(reservations) != 1:
        raise HTTPException(
            status_code=409,
            detail="Multiple provider reservations exist for this run; owner reconciliation is required.",
        )
    reservation = reservations[0]
    if (
        reservation.get("agent_id") != agent_id
        or reservation.get("run_id") != run_id
        or reservation.get("provider_name") != provider_name
    ):
        raise HTTPException(status_code=404, detail="Assigned provider reservation was not found.")
    if reservation.get("status") != "reserved":
        raise HTTPException(status_code=409, detail="The provider reservation is not active.")
    if reservation.get("credential_issued") or reservation.get("provider_attempt_started"):
        raise HTTPException(status_code=409, detail="The provider reservation has already been consumed.")

    try:
        price_confirmed = provider_dispatch_policy_ledger.has_valid_pricing_binding(
            reservation["reservation_id"]
        )
    except ProviderDispatchPolicyError:
        raise HTTPException(status_code=409, detail="The provider price binding could not be validated.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider pricing storage is unavailable.") from None
    if not price_confirmed:
        raise HTTPException(
            status_code=409,
            detail="An owner-confirmed immutable price schedule must be bound before execution.",
        )

    provider_call_allowed = bool(
        not settings.demo_mode
        and _provider_dispatch_switch(provider_name)
        and settings.live_provider_billing_limits_confirmed
        and settings.live_data_sharing_review_confirmed
    )
    return {
        "reservation": {
            "reservation_id": reservation["reservation_id"],
            "run_id": reservation["run_id"],
            "agent_id": reservation["agent_id"],
            "provider_name": reservation["provider_name"],
            "model_name": reservation["model_name"],
            "requested_input_tokens": reservation["requested_input_tokens"],
            "requested_output_tokens": reservation["requested_output_tokens"],
            "status": reservation["status"],
            "pricing_binding_confirmed": True,
            "credential_issued": False,
            "provider_attempt_started": False,
        },
        "provider_call_allowed": provider_call_allowed,
        "provider_dispatch_enabled": provider_call_allowed,
        "execution_enabled": False,
        "automatic_retry_enabled": False,
    }


@app.post("/v1/agent/provider-dispatch/reservations/{reservation_id}/execute")
async def execute_reserved_provider_call(
    reservation_id: str,
    response: Response,
    identity: dict[str, Any] = Depends(require_agent_identity),
) -> dict[str, Any]:
    """Execute exactly one owner-approved reservation through its reviewed provider adapter."""
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"

    # Demo mode is an absolute network barrier, even if stale configuration accidentally
    # enables a provider-specific switch and both live attestations.
    if settings.demo_mode:
        raise HTTPException(
            status_code=503,
            detail="Provider network execution is forbidden while DEMO_MODE=true.",
        )
    if not any(
        (
            settings.openai_agent_dispatch_enabled,
            settings.deepseek_agent_dispatch_enabled,
            settings.groq_agent_dispatch_enabled,
        )
    ):
        raise HTTPException(
            status_code=503,
            detail="All agent-driven provider dispatch switches are disabled by local operator configuration.",
        )
    if (
        not settings.live_provider_billing_limits_confirmed
        or not settings.live_data_sharing_review_confirmed
    ):
        raise HTTPException(
            status_code=409,
            detail="Live provider billing and data-sharing attestations are required.",
        )

    authenticated_agent_id = identity.get("agent_id")
    if not isinstance(authenticated_agent_id, str) or not authenticated_agent_id:
        raise HTTPException(status_code=401, detail="Authenticated agent identity is invalid.")

    try:
        reservation = provider_dispatch_policy_ledger.get_reservation(reservation_id)
    except ProviderDispatchPolicyError:
        raise HTTPException(status_code=422, detail="Provider reservation identifier was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider reservation storage is unavailable.") from None

    if reservation is None:
        raise HTTPException(status_code=404, detail="Provider reservation was not found.")
    if reservation.get("agent_id") != authenticated_agent_id:
        raise HTTPException(status_code=403, detail="This provider reservation belongs to another agent.")

    provider_name = reservation.get("provider_name")
    if provider_name not in {"openai", "deepseek", "groq"}:
        raise HTTPException(status_code=422, detail="This provider has no governed execution adapter.")
    if not _provider_dispatch_switch(provider_name):
        raise HTTPException(
            status_code=503,
            detail=f"Agent-driven {provider_name} execution is disabled by local operator configuration.",
        )
    if reservation.get("status") != "reserved":
        raise HTTPException(
            status_code=409,
            detail="This provider reservation is no longer eligible for its single execution attempt.",
        )
    if reservation.get("credential_issued") or reservation.get("provider_attempt_started"):
        raise HTTPException(
            status_code=409,
            detail="This provider reservation has already consumed its one-time execution capability.",
        )

    try:
        if not provider_dispatch_policy_ledger.has_valid_pricing_binding(reservation_id):
            raise HTTPException(
                status_code=409,
                detail="An owner-confirmed immutable price schedule must be bound before execution.",
            )
    except HTTPException:
        raise
    except ProviderDispatchPolicyError:
        raise HTTPException(
            status_code=409,
            detail="The immutable pricing binding could not be validated.",
        ) from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider pricing storage is unavailable.") from None

    try:
        execution_service = _build_openai_provider_execution_service()
        if provider_name == "openai":
            receipt = await execution_service.execute_openai(
                reservation_id,
                authenticated_agent_id=authenticated_agent_id,
            )
        else:
            receipt = await execution_service.execute_provider(
                reservation_id,
                authenticated_agent_id=authenticated_agent_id,
            )
    except CredentialStoreError:
        raise HTTPException(
            status_code=503,
            detail=f"The approved local operating-system keyring is unavailable or has no usable {provider_name} credential.",
        ) from None
    except ProviderCredentialBrokerError:
        raise HTTPException(
            status_code=409,
            detail="The source-bound approval, agent assignment, policy, budget or one-time credential gate rejected execution.",
        ) from None
    except ProviderAdapterError:
        # The provider may have received a request. Keep the reservation held/uncertain;
        # callers must inspect the immutable reservation and must never retry automatically.
        raise HTTPException(
            status_code=503,
            detail=f"The {provider_name} attempt failed or has an uncertain outcome. Do not retry this reservation.",
        ) from None
    except ProviderDispatchPolicyError:
        raise HTTPException(
            status_code=409,
            detail="The provider reservation changed state and can no longer be executed.",
        ) from None
    except (OSError, sqlite3.Error):
        raise HTTPException(
            status_code=503,
            detail="Provider execution evidence could not be persisted. Inspect the reservation before any further action.",
        ) from None

    return {
        "reservation_id": receipt.reservation_id,
        "provider_name": receipt.provider_name,
        "model_name": receipt.model_name,
        "response_id": receipt.response_id,
        "output_text": receipt.output_text,
        "input_tokens": receipt.input_tokens,
        "output_tokens": receipt.output_tokens,
        "cached_input_tokens": receipt.cached_input_tokens,
        "actual_cost_vnd_minor": receipt.actual_cost_vnd_minor,
        "budget_status": receipt.budget_status,
        "metering_pending": receipt.metering_pending,
        "provider_request_sent": True,
        "provider_dispatch_enabled": True,
        "execution_enabled": False,
        "automatic_retry_enabled": False,
    }


@app.get(
    "/v1/owner/provider-pricing/schedules",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_provider_price_schedules(
    response: Response,
    provider_name: str | None = None,
    model_name: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        schedules = provider_model_pricing_ledger.list_schedules(
            provider_name=provider_name,
            model_name=model_name,
            limit=limit,
        )
        return {"count": len(schedules), "schedules": schedules}
    except ProviderPricingError:
        raise HTTPException(status_code=422, detail="Provider price schedule filters were rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider pricing storage is unavailable.") from None


@app.post(
    "/v1/owner/provider-pricing/schedules",
    dependencies=[Depends(require_owner_admin)],
)
async def create_owner_provider_price_schedule(
    request: OwnerProviderPriceScheduleRequest,
    response: Response,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        require_provider_safe_texts([request.reason])
        schedule = provider_model_pricing_ledger.create_schedule(
            provider_name=request.provider_name,
            model_name=request.model_name,
            input_usd_per_million=request.input_usd_per_million,
            cached_input_usd_per_million=request.cached_input_usd_per_million,
            cache_write_30m_usd_per_million=request.cache_write_30m_usd_per_million,
            cache_write_12h_usd_per_million=request.cache_write_12h_usd_per_million,
            output_usd_per_million=request.output_usd_per_million,
            usd_vnd_rate=request.usd_vnd_rate,
            source_url=request.source_url,
            fx_source_url=request.fx_source_url,
            owner_confirmed=request.owner_confirmed,
            actor=settings.owner_approver_id,
            reason=request.reason,
        )
        return schedule
    except ProviderDataPolicyError:
        raise HTTPException(status_code=403, detail="Price schedule reason was blocked by the data policy.") from None
    except ProviderPricingError:
        raise HTTPException(status_code=422, detail="Provider price schedule was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider pricing storage is unavailable.") from None


@app.post(
    "/v1/owner/provider-pricing/quote",
    dependencies=[Depends(require_owner_admin)],
)
async def quote_owner_provider_price_schedule(
    request: OwnerProviderPriceQuoteRequest,
    response: Response,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        quote = provider_model_pricing_ledger.quote_reservation_ceiling(
            request.pricing_schedule_id,
            input_tokens=request.input_tokens,
            output_tokens=request.output_tokens,
        )
        return {
            "quote": {
                "pricing_schedule_id": quote.pricing_schedule_id,
                "provider_name": quote.provider_name,
                "model_name": quote.model_name,
                "price_version": quote.price_version,
                "input_tokens": quote.input_tokens,
                "output_tokens": quote.output_tokens,
                "usd_cost": quote.usd_cost,
                "usd_vnd_rate": quote.usd_vnd_rate,
                "estimated_cost_vnd_minor": quote.estimated_cost_vnd_minor,
                "rounding_policy": quote.rounding_policy,
            },
            "note": "Worst-case input pricing, rounded upward to whole VND; this is a quote, not a spend.",
        }
    except ProviderPricingError:
        raise HTTPException(status_code=422, detail="Provider price quote was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider pricing storage is unavailable.") from None


@app.post(
    "/v1/owner/provider-pricing/reservations/{reservation_id}/bind",
    dependencies=[Depends(require_owner_admin)],
)
async def bind_owner_provider_price_schedule(
    reservation_id: str,
    request: OwnerProviderPriceBindRequest,
    response: Response,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        binding = provider_model_pricing_ledger.bind_schedule_to_reservation(
            reservation_id,
            pricing_schedule_id=request.pricing_schedule_id,
            dispatch_ledger=provider_dispatch_policy_ledger,
            actor=settings.owner_approver_id,
        )
        return {
            **binding,
            "credential_handoff_enabled": False,
            "provider_dispatch_enabled": False,
            "note": "The immutable price snapshot is bound; this does not fetch credentials or call a provider.",
        }
    except ProviderPricingError:
        raise HTTPException(status_code=422, detail="Provider price schedule could not be bound to this reservation.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider pricing storage is unavailable.") from None


@app.get(
    "/v1/owner/provider-dispatch/reservations",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_provider_dispatch_reservations(
    response: Response,
    provider_name: str | None = None,
    status: Literal[
        "pending_approval", "reserved", "settled", "released", "uncertain", "rejected",
    ] | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        reservations = provider_dispatch_policy_ledger.list_reservations(
            provider_name=provider_name,
            status=status,
            limit=limit,
        )
        return {
            "count": len(reservations),
            "reservations": reservations,
            "provider_dispatch_enabled": False,
            "execution_enabled": False,
        }
    except ProviderDispatchPolicyError:
        raise HTTPException(status_code=422, detail="Provider reservation filters were rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider reservation storage is unavailable.") from None


@app.get(
    "/v1/owner/provider-dispatch/reservations/{reservation_id}",
    dependencies=[Depends(require_owner_admin)],
)
async def get_owner_provider_dispatch_reservation(
    reservation_id: str,
    response: Response,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        reservation = provider_dispatch_policy_ledger.get_reservation(reservation_id)
    except ProviderDispatchPolicyError:
        raise HTTPException(status_code=422, detail="Provider reservation identifier was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider reservation storage is unavailable.") from None
    if reservation is None:
        raise HTTPException(status_code=404, detail="Provider reservation was not found.")
    return {
        **reservation,
        "provider_dispatch_enabled": False,
        "execution_enabled": False,
    }


@app.post(
    "/v1/owner/provider-dispatch/reservations/{reservation_id}/reconcile",
    dependencies=[Depends(require_owner_admin)],
)
async def reconcile_owner_provider_dispatch_usage(
    reservation_id: str,
    request: OwnerProviderUsageReconciliationRequest,
    response: Response,
) -> dict[str, Any]:
    """Settle only an already-persisted provider usage receipt; never redispatch a provider."""
    del request  # The required Literal[True] body is the explicit owner confirmation.
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"

    owner_id = settings.owner_approver_id
    if not isinstance(owner_id, str) or not owner_id.strip():
        raise HTTPException(status_code=503, detail="Owner audit identity is not configured.")

    try:
        reservation = provider_dispatch_policy_ledger.get_reservation(reservation_id)
    except ProviderDispatchPolicyError:
        raise HTTPException(status_code=422, detail="Provider reservation identifier was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider reservation storage is unavailable.") from None
    if reservation is None:
        raise HTTPException(status_code=404, detail="Provider reservation was not found.")

    original_status = reservation.get("status")
    if original_status not in {"reserved", "uncertain", "settled"}:
        raise HTTPException(
            status_code=409,
            detail="Only a reserved, uncertain or already-settled provider dispatch can be reconciled.",
        )
    response_id = reservation.get("provider_response_id")
    if not isinstance(response_id, str) or not response_id:
        raise HTTPException(
            status_code=409,
            detail="No immutable provider response receipt is available; settlement was not attempted.",
        )
    usage_fields = (
        "provider_usage_input_tokens",
        "provider_usage_output_tokens",
        "provider_usage_cached_input_tokens",
        "provider_usage_cache_write_30m_tokens",
        "provider_usage_cache_write_12h_tokens",
    )
    for field_name in usage_fields:
        value = reservation.get(field_name)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise HTTPException(
                status_code=409,
                detail="The persisted provider usage receipt is incomplete or invalid; settlement was not attempted.",
            )

    try:
        settled = provider_model_pricing_ledger.settle_provider_response(
            reservation_id,
            dispatch_ledger=provider_dispatch_policy_ledger,
            approval_executor=approval_executor,
            actor=owner_id,
        )
    except (ProviderPricingError, ProviderDispatchPolicyError, ApprovalError):
        raise HTTPException(
            status_code=409,
            detail="The persisted receipt, immutable price binding or linked VND reservation is not settleable.",
        ) from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider usage reconciliation storage is unavailable.") from None

    return {
        "settlement": {
            "reservation_id": settled["reservation_id"],
            "provider_name": settled["provider_name"],
            "model_name": settled["model_name"],
            "provider_response_id": settled["provider_response_id"],
            "status": settled["status"],
            "actual_input_tokens": settled["actual_input_tokens"],
            "actual_output_tokens": settled["actual_output_tokens"],
            "actual_cost_usd": settled["actual_cost_usd"],
            "actual_cost_vnd_minor": settled["actual_cost_vnd_minor"],
            "pricing_schedule_id": settled["pricing_schedule_id"],
            "price_version": settled["price_version"],
        },
        "idempotent_replay": original_status == "settled",
        "settlement_source": "persisted_provider_response_receipt_and_immutable_price_snapshot",
        "new_provider_request_sent": False,
        "new_credential_retrieval": False,
        "provider_dispatch_enabled": False,
        "execution_enabled": False,
    }


@app.get(
    "/v1/owner/provider-dispatch/policies",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_provider_dispatch_policies(
    response: Response,
    enabled: bool | None = None,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        policies = provider_dispatch_policy_ledger.list_policies(enabled=enabled)
        return {
            "count": len(policies),
            "policies": policies,
            "effective_provider_dispatch_enabled": False,
            "note": (
                "These owner policies are a prerequisite only. They do not activate provider "
                "calls; exact one-shot approvals and VND budget reservations remain mandatory."
            ),
        }
    except ProviderDispatchPolicyError:
        raise HTTPException(status_code=422, detail="Provider policy filters were rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider policy storage is unavailable.") from None


@app.get(
    "/v1/owner/provider-dispatch/policies/{provider_name}",
    dependencies=[Depends(require_owner_admin)],
)
async def get_owner_provider_dispatch_policy(
    provider_name: str,
    response: Response,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        policy = provider_dispatch_policy_ledger.get_policy(provider_name)
    except ProviderDispatchPolicyError:
        raise HTTPException(status_code=422, detail="Provider policy identifier was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider policy storage is unavailable.") from None
    if policy is None:
        raise HTTPException(status_code=404, detail="Provider policy was not found.")
    return {
        **policy,
        "effective_provider_dispatch_enabled": False,
    }


@app.put(
    "/v1/owner/provider-dispatch/policies/{provider_name}",
    dependencies=[Depends(require_owner_admin)],
)
async def configure_owner_provider_dispatch_policy(
    provider_name: str,
    request: OwnerProviderDispatchPolicyRequest,
    response: Response,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        require_provider_safe_texts([request.reason])
        policy = provider_dispatch_policy_ledger.configure_policy(
            provider_name,
            enabled=request.enabled,
            allowed_models=request.allowed_models,
            allowed_agent_ids=request.allowed_agent_ids,
            allowed_data_classes=request.allowed_data_classes,
            max_input_tokens_per_call=request.max_input_tokens_per_call,
            max_output_tokens_per_call=request.max_output_tokens_per_call,
            billing_limits_confirmed=request.billing_limits_confirmed,
            data_sharing_review_confirmed=request.data_sharing_review_confirmed,
            actor=settings.owner_approver_id,
            reason=request.reason,
        )
        return {
            **policy,
            "effective_provider_dispatch_enabled": False,
            "note": "Policy configuration does not perform or authorize a provider call.",
        }
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={"message": "Policy reason was blocked.", "finding_categories": list(exc.categories)},
        ) from None
    except ProviderDispatchPolicyError:
        raise HTTPException(status_code=422, detail="Provider policy configuration was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider policy storage is unavailable.") from None


@app.get(
    "/v1/owner/provider-dispatch/policies/{provider_name}/events",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_provider_dispatch_policy_events(
    provider_name: str,
    response: Response,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        events = provider_dispatch_policy_ledger.list_events(provider_name, limit=limit)
        return {"count": len(events), "events": events}
    except ProviderDispatchPolicyError:
        raise HTTPException(status_code=422, detail="Provider policy event query was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Provider policy audit storage is unavailable.") from None


@app.get("/v1/owner/agents", dependencies=[Depends(require_owner_admin)])
async def list_owner_agents(
    response: Response,
    status: Literal["registered", "enabled", "paused", "retired"] | None = None,
    limit: int = Query(default=100, ge=1, le=100),
) -> dict[str, Any]:
    """List owner-managed identity/capability metadata; this route never enables dispatch."""
    response.headers["Cache-Control"] = "no-store"
    try:
        agents = agent_registry.list_agents(status=status, limit=limit)
    except AgentRegistryError:
        raise HTTPException(status_code=422, detail="Agent registry filters were rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent registry is unavailable.") from None
    return {
        "count": len(agents),
        "agents": agents,
        "provider_dispatch_enabled": False,
        "note": "Registry metadata is descriptive; effective permissions and provider dispatch remain controlled by separate gates.",
    }


@app.get("/v1/owner/agents/{agent_id}", dependencies=[Depends(require_owner_admin)])
async def get_owner_agent(agent_id: str, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        agent = agent_registry.get_agent(agent_id)
    except AgentRegistryError:
        raise HTTPException(status_code=422, detail="Agent identifier was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent registry is unavailable.") from None
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent was not found.")
    return agent


@app.put("/v1/owner/agents/{agent_id}", dependencies=[Depends(require_owner_admin)])
async def configure_owner_agent(
    agent_id: str,
    request: OwnerAgentConfigureRequest,
    response: Response,
) -> dict[str, Any]:
    """Configure descriptive identity/capability metadata; no permission or dispatch is granted."""
    response.headers["Cache-Control"] = "no-store"
    try:
        require_provider_safe_texts([request.display_name, request.reason])
        return agent_registry.configure_agent(
            agent_id,
            display_name=request.display_name,
            role=request.role,
            provider=request.provider,
            model=request.model,
            adapter_version=request.adapter_version,
            modalities=request.modalities,
            capabilities=request.capabilities,
            declared_scopes=request.declared_scopes,
            actor="owner-admin-api",
            reason=request.reason,
        )
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={"message": "Agent profile text was blocked by data-safety screening.", "finding_categories": list(exc.categories)},
        ) from None
    except AgentRegistryNotFound:
        raise HTTPException(status_code=404, detail="Agent was not found.") from None
    except AgentRegistryError:
        raise HTTPException(status_code=422, detail="Agent profile configuration was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent registry is unavailable.") from None


@app.post("/v1/owner/agents/{agent_id}/transition", dependencies=[Depends(require_owner_admin)])
async def transition_owner_agent(
    agent_id: str,
    request: OwnerAgentTransitionRequest,
    response: Response,
) -> dict[str, Any]:
    """Record a roster lifecycle change; registry state is not an effective permission."""
    response.headers["Cache-Control"] = "no-store"
    try:
        require_provider_safe_texts([request.reason])
        profile, changed = agent_registry.transition_agent(
            agent_id,
            new_status=request.new_status,
            actor="owner-admin-api",
            reason=request.reason,
        )
        revoked_credentials = 0
        if request.new_status in {"paused", "retired"}:
            revoked_credentials = agent_credential_ledger.revoke_active_for_agent(
                agent_id,
                actor="owner-admin-api",
                reason="Agent identity paused or retired; credential rotation is required.",
            )
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={"message": "Agent transition reason was blocked.", "finding_categories": list(exc.categories)},
        ) from None
    except AgentRegistryNotFound:
        raise HTTPException(status_code=404, detail="Agent was not found.") from None
    except AgentRegistryError:
        raise HTTPException(status_code=422, detail="Agent transition was rejected.") from None
    except AgentCredentialError:
        # The registry state has already denied agent authentication; report credential
        # storage trouble without implying the paused/retired identity is still usable.
        raise HTTPException(status_code=503, detail="Agent credential revocation is unavailable.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent registry is unavailable.") from None
    return {
        **profile,
        "changed": changed,
        "revoked_credential_count": revoked_credentials,
        "provider_dispatch_enabled": False,
    }


@app.get("/v1/owner/agents/{agent_id}/events", dependencies=[Depends(require_owner_admin)])
async def list_owner_agent_events(
    agent_id: str,
    response: Response,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        events = agent_registry.list_events(agent_id, limit=limit)
    except AgentRegistryNotFound:
        raise HTTPException(status_code=404, detail="Agent was not found.") from None
    except AgentRegistryError:
        raise HTTPException(status_code=422, detail="Agent event query was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent registry audit is unavailable.") from None
    return {"count": len(events), "events": events}




def _require_run_message_participant(
    correlation_id: str,
    *,
    sender_agent_id: str,
    recipient_agent_id: str,
) -> dict[str, Any] | None:
    """Reject unrelated participants before persisting a message under a run correlation."""
    run = agent_run_ledger.get_run_by_correlation(correlation_id)
    if run is not None and run["agent_id"] not in {sender_agent_id, recipient_agent_id}:
        raise AgentRunConflict(
            "Message sender or recipient must be the assigned agent for this run correlation."
        )
    return run


def _link_correlated_agent_run_message(
    message: dict[str, Any],
    *,
    actor: str,
    run: dict[str, Any] | None,
) -> str | None:
    if run is None:
        return None
    agent_run_ledger.link_message(run["run_id"], message["message_id"], actor=actor)
    return run["run_id"]


@app.post(
    "/v1/owner/agent-credentials",
    status_code=201,
    dependencies=[Depends(require_owner_admin)],
)
async def issue_owner_agent_credential(
    request: AgentCredentialIssueRequest,
    response: Response,
) -> dict[str, Any]:
    """Issue one local agent bearer token; return plaintext once and never persist it."""
    try:
        issued = agent_credential_ledger.issue_credential(
            agent_id=request.agent_id,
            actor="owner-admin-api",
            require_enabled_agent=True,
        )
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return {**issued["metadata"], "credential": issued["credential"]}
    except AgentCredentialAgentDisabled:
        raise HTTPException(
            status_code=409,
            detail="Configure and enable the agent before issuing a credential.",
        ) from None
    except AgentCredentialError:
        raise HTTPException(status_code=422, detail="Agent credential request was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent credential storage is unavailable.") from None


@app.get(
    "/v1/owner/agent-credentials",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_agent_credentials(
    agent_id: Literal[
        "research", "strategy", "critic", "executive", "secondary_researcher",
        "architect", "implementer", "test_engineer", "reviewer",
    ] | None = None,
    include_revoked: bool = True,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    try:
        credentials = agent_credential_ledger.list_credentials(
            agent_id=agent_id, include_revoked=include_revoked, limit=limit
        )
    except AgentCredentialError:
        raise HTTPException(status_code=422, detail="Agent credential filters were rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent credential storage is unavailable.") from None
    return {"count": len(credentials), "credentials": credentials}


@app.get(
    "/v1/owner/agent-credentials/{credential_id}/events",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_agent_credential_events(
    credential_id: str,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    try:
        events = agent_credential_ledger.list_events(credential_id, limit=limit)
    except AgentCredentialError:
        raise HTTPException(status_code=422, detail="Agent credential identifier is invalid.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent credential audit is unavailable.") from None
    if not events:
        raise HTTPException(status_code=404, detail="Agent credential was not found.")
    return {"count": len(events), "events": events}


@app.post(
    "/v1/owner/agent-credentials/{credential_id}/revoke",
    dependencies=[Depends(require_owner_admin)],
)
async def revoke_owner_agent_credential(
    credential_id: str,
    request: AgentCredentialRevokeRequest,
) -> dict[str, Any]:
    try:
        require_provider_safe_texts([request.reason])
        credential, changed = agent_credential_ledger.revoke_credential(
            credential_id, actor="owner-admin-api", reason=request.reason
        )
        return {**credential, "revoked_now": changed}
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={"message": "Credential revocation reason was blocked.", "finding_categories": list(exc.categories)},
        ) from None
    except AgentCredentialNotFound:
        raise HTTPException(status_code=404, detail="Agent credential was not found.") from None
    except AgentCredentialError:
        raise HTTPException(status_code=422, detail="Agent credential revocation was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent credential storage is unavailable.") from None


@app.post(
    "/v1/owner/agent-messages",
    status_code=201,
    dependencies=[Depends(require_owner_admin)],
)
async def create_owner_agent_message(
    request: AgentMessageCreateRequest,
    response: Response,
) -> dict[str, Any]:
    """Record an owner-controlled typed message; no delivery or execution is implied."""
    try:
        encoded_payload = json.dumps(
            request.payload, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        )
        require_provider_safe_texts([encoded_payload])
        correlated_run = _require_run_message_participant(
            request.correlation_id,
            sender_agent_id=request.sender_agent_id,
            recipient_agent_id=request.recipient_agent_id,
        )
        message, created = agent_message_ledger.record_message(
            sender_agent_id=request.sender_agent_id,
            recipient_agent_id=request.recipient_agent_id,
            message_type=request.message_type,
            correlation_id=request.correlation_id,
            task_id=request.task_id,
            payload=request.payload,
            idempotency_key=request.idempotency_key,
            actor="owner-admin-api",
        )
        linked_run_id = _link_correlated_agent_run_message(
            message, actor="owner-admin-api", run=correlated_run
        )
        if not created:
            response.status_code = 200
        response.headers["Cache-Control"] = "no-store"
        return {
            **message,
            "linked_run_id": linked_run_id,
            "delivery_enabled": False,
            "execution_enabled": False,
        }
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={"message": "Message payload was blocked before local persistence.", "finding_categories": list(exc.categories)},
        ) from None
    except AgentRunConflict:
        raise HTTPException(status_code=409, detail="Message does not belong to the assigned agent for this run.") from None
    except AgentMessageConflict:
        raise HTTPException(status_code=409, detail="Message idempotency key conflicts with an existing envelope.") from None
    except AgentMessageError:
        raise HTTPException(status_code=422, detail="Agent message envelope failed validation.") from None
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="Agent message payload must be bounded JSON.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent message storage is unavailable.") from None


@app.post("/v1/agent/messages", status_code=201)
async def submit_agent_message(
    request: AgentMessageSubmitRequest,
    response: Response,
    identity: dict[str, Any] = Depends(require_agent_identity),
) -> dict[str, Any]:
    """Persist a typed message as the credential-authenticated sender."""
    sender_agent_id = identity["agent_id"]
    if request.recipient_agent_id == sender_agent_id:
        raise HTTPException(status_code=422, detail="An agent cannot send a message to itself.")
    try:
        encoded_payload = json.dumps(
            request.payload, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        )
        require_provider_safe_texts([encoded_payload])
        correlated_run = _require_run_message_participant(
            request.correlation_id,
            sender_agent_id=sender_agent_id,
            recipient_agent_id=request.recipient_agent_id,
        )
        # Namespace the client key by the authenticated sender so identities cannot collide.
        digest = hashlib.sha256(
            f"{sender_agent_id}\0{request.idempotency_key}".encode("utf-8")
        ).hexdigest()
        scoped_idempotency_key = f"ag1-{digest}"
        message, created = agent_message_ledger.record_message(
            sender_agent_id=sender_agent_id,
            recipient_agent_id=request.recipient_agent_id,
            message_type=request.message_type,
            correlation_id=request.correlation_id,
            task_id=request.task_id,
            payload=request.payload,
            idempotency_key=scoped_idempotency_key,
            actor=sender_agent_id,
            require_enabled_agents=True,
        )
        linked_run_id = _link_correlated_agent_run_message(
            message, actor=sender_agent_id, run=correlated_run
        )
        if not created:
            response.status_code = 200
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return {
            **message,
            "idempotency_key": request.idempotency_key,
            "linked_run_id": linked_run_id,
            "delivery_enabled": False,
            "execution_enabled": False,
        }
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={"message": "Message payload was blocked before local persistence.", "finding_categories": list(exc.categories)},
        ) from None
    except AgentRunConflict:
        raise HTTPException(status_code=409, detail="Message does not belong to the assigned agent for this run.") from None
    except AgentMessageConflict:
        raise HTTPException(status_code=409, detail="Message idempotency key conflicts with an existing envelope.") from None
    except AgentMessageError:
        raise HTTPException(status_code=422, detail="Agent message envelope failed validation.") from None
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="Agent message payload must be bounded JSON.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent message storage is unavailable.") from None


@app.post("/v1/agent/inbox/receive")
async def receive_agent_inbox(
    request: AgentInboxReceiveRequest,
    response: Response,
    identity: dict[str, Any] = Depends(require_agent_identity),
) -> dict[str, Any]:
    """Pull only messages addressed to the credential-authenticated agent."""
    agent_id = identity["agent_id"]
    try:
        messages = agent_message_ledger.receive_inbox(
            recipient_agent_id=agent_id, limit=request.limit, require_enabled_agent=True
        )
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return {
            "agent_id": agent_id,
            "count": len(messages),
            "messages": messages,
            "delivery_enabled": True,
            "execution_enabled": False,
        }
    except AgentMessageError:
        raise HTTPException(status_code=422, detail="Agent inbox request failed validation.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent inbox storage is unavailable.") from None


@app.post("/v1/agent/runs/{run_id}/proposals", status_code=201)
async def submit_assigned_agent_proposal(
    run_id: str,
    request: AgentProposalSubmitRequest,
    response: Response,
    identity: dict[str, Any] = Depends(require_agent_identity),
) -> dict[str, Any]:
    """Store one encrypted proposal for the run assigned to the authenticated agent."""
    try:
        run = agent_run_ledger.get_run(run_id)
        if run is None or run.get("agent_id") != identity.get("agent_id"):
            raise HTTPException(status_code=404, detail="Assigned agent run was not found.")

        encoded_proposal = json.dumps(
            request.proposal,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        require_provider_safe_texts([encoded_proposal])
        proposal_ledger, _proposal_validator = _get_agent_proposal_services()
        metadata, created = proposal_ledger.store_proposal(
            run_id,
            proposal_type=request.proposal_type,
            proposal=request.proposal,
            idempotency_key=request.idempotency_key,
            actor=identity["agent_id"],
            max_proposals_per_run=MAX_AGENT_PROPOSALS_PER_RUN,
            require_running_for_new=True,
        )
        if not created:
            response.status_code = 200
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return {
            "proposal": metadata,
            "created": created,
            "content_stored_encrypted": True,
            "owner_approval_required": True,
            "execution_enabled": False,
            "patch_application_enabled": False,
        }
    except HTTPException:
        raise
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={
                "message": "Proposal content was blocked before encrypted persistence.",
                "finding_categories": list(exc.categories),
            },
        ) from None
    except AgentProposalConflict:
        raise HTTPException(status_code=409, detail="Proposal idempotency conflicts with immutable history.") from None
    except AgentProposalNotFound:
        raise HTTPException(status_code=404, detail="Assigned agent run was not found.") from None
    except AgentProposalKeyUnavailable:
        raise HTTPException(status_code=503, detail="The approved OS credential vault is unavailable.") from None
    except AgentProposalError:
        raise HTTPException(status_code=422, detail="Agent proposal failed source or schema validation.") from None
    except AgentRunError:
        raise HTTPException(status_code=404, detail="Assigned agent run was not found.") from None
    except (TypeError, ValueError, RecursionError):
        raise HTTPException(status_code=422, detail="Agent proposal must be bounded canonical JSON.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Encrypted proposal storage is unavailable.") from None


@app.post("/v1/agent/runs/{run_id}/patch-bundles", status_code=201)
async def submit_assigned_agent_patch_bundle(
    run_id: str,
    request: AgentPatchBundleSubmitRequest,
    response: Response,
    identity: dict[str, Any] = Depends(require_agent_identity),
) -> dict[str, Any]:
    """Store one encrypted patch bundle for the authenticated assigned agent."""
    try:
        run = agent_run_ledger.get_run(run_id)
        if run is None or run.get("agent_id") != identity.get("agent_id"):
            raise HTTPException(status_code=404, detail="Assigned agent run was not found.")

        patch_bundle = {
            "manifest_proposal_id": request.manifest_proposal_id,
            "changes": [item.model_dump() for item in request.changes],
        }
        encoded_bundle = json.dumps(
            patch_bundle,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        require_provider_safe_texts([encoded_bundle])
        proposal_ledger, _proposal_validator = _get_agent_proposal_services()
        metadata, created = proposal_ledger.store_patch_bundle(
            run_id,
            manifest_proposal_id=request.manifest_proposal_id,
            patch_bundle=patch_bundle,
            idempotency_key=request.idempotency_key,
            actor=identity["agent_id"],
            max_bundles_per_run=MAX_AGENT_PROPOSALS_PER_RUN,
            require_running_for_new=True,
        )
        if not created:
            response.status_code = 200
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return {
            "patch_bundle": metadata,
            "created": created,
            "content_stored_encrypted": True,
            "owner_approval_required": True,
            "execution_enabled": False,
            "patch_application_enabled": False,
        }
    except HTTPException:
        raise
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={
                "message": "Patch-bundle content was blocked before encrypted persistence.",
                "finding_categories": list(exc.categories),
            },
        ) from None
    except AgentProposalConflict:
        raise HTTPException(status_code=409, detail="Patch bundle conflicts with immutable history.") from None
    except AgentProposalNotFound:
        raise HTTPException(status_code=404, detail="Assigned run or patch manifest was not found.") from None
    except AgentProposalKeyUnavailable:
        raise HTTPException(status_code=503, detail="The approved OS credential vault is unavailable.") from None
    except AgentProposalError:
        raise HTTPException(status_code=422, detail="Patch bundle failed bounded source or schema validation.") from None
    except (TypeError, ValueError, RecursionError, UnicodeEncodeError):
        raise HTTPException(status_code=422, detail="Patch bundle must be bounded canonical UTF-8 JSON.") from None
    except AgentRunError:
        raise HTTPException(status_code=404, detail="Assigned agent run was not found.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Encrypted patch-bundle storage is unavailable.") from None


@app.post("/v1/agent/reviews/inbox")
async def receive_independent_review_inbox(
    request: AgentInboxReceiveRequest,
    response: Response,
    identity: dict[str, Any] = Depends(require_agent_identity),
) -> dict[str, Any]:
    """Return source-bound task results only to the dedicated independent reviewer."""
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    if identity.get("agent_id") != "reviewer":
        raise HTTPException(status_code=403, detail="Only the dedicated reviewer identity may inspect review packets.")

    reviewer_profile = agent_registry.get_agent("reviewer")
    if (
        reviewer_profile is None
        or reviewer_profile.get("status") != "enabled"
        or reviewer_profile.get("role") != "reviewer"
    ):
        raise HTTPException(status_code=403, detail="The independent reviewer profile is not enabled.")

    try:
        correlation_id = None
        if request.run_id is not None:
            try:
                target_run = agent_run_ledger.get_run(request.run_id)
            except AgentRunError:
                raise HTTPException(status_code=422, detail="Review run filter was rejected.") from None
            if target_run is None or target_run["status"] != "awaiting_review":
                return {
                    "agent_id": "reviewer",
                    "count": 0,
                    "reviews": [],
                    "approval_enabled": False,
                    "execution_enabled": False,
                }
            correlation_id = target_run["correlation_id"]

        messages = agent_message_ledger.receive_inbox(
            recipient_agent_id="reviewer",
            limit=request.limit,
            require_enabled_agent=True,
            correlation_id=correlation_id,
            message_types=("task_result",),
        )
        reviews: list[dict[str, Any]] = []
        for message in messages:
            run = agent_run_ledger.get_run_by_correlation(message["correlation_id"])
            if (
                run is None
                or run["status"] != "awaiting_review"
                or run["agent_id"] != message["sender_agent_id"]
                or message["recipient_agent_id"] != "reviewer"
                or message["correlation_id"] != run["correlation_id"]
            ):
                continue
            linked_messages = agent_run_ledger.list_messages(run["run_id"])
            if not any(
                linked.get("message_id") == message["message_id"]
                and linked.get("message_type") == "task_result"
                for linked in linked_messages
            ):
                continue
            run_events = agent_run_ledger.list_events(run["run_id"], limit=500)
            # list_events returns the oldest events and truncates at the requested limit.
            # Exactly 500 rows is therefore ambiguous and must not be treated as complete.
            if len(run_events) == 500:
                raise AgentProposalValidationError(
                    "Run event history exceeds the bounded reviewer audit scan."
                )
            proposal_events = [
                event for event in run_events if event.get("event_type") == "proposal_stored"
            ]
            proposal_record_count = _count_agent_run_proposal_records(run["run_id"])
            if proposal_record_count != len(proposal_events):
                raise AgentProposalValidationError(
                    "Encrypted proposal rows do not match their immutable storage audit events."
                )
            if proposal_record_count > MAX_AGENT_PROPOSALS_PER_RUN:
                raise AgentProposalValidationError(
                    "The run exceeds the bounded reviewer proposal capacity."
                )
            proposal_validations = []
            if proposal_events:
                if len(proposal_events) > MAX_AGENT_PROPOSALS_PER_RUN:
                    raise AgentProposalValidationError(
                        "The run exceeds the bounded reviewer proposal capacity."
                    )
                event_by_proposal_id: dict[str, dict[str, Any]] = {}
                for event in proposal_events:
                    details = event.get("details")
                    proposal_id = details.get("proposal_id") if isinstance(details, dict) else None
                    if (
                        event.get("run_id") != run["run_id"]
                        or not isinstance(proposal_id, str)
                        or proposal_id in event_by_proposal_id
                    ):
                        raise AgentProposalValidationError(
                            "Proposal audit events contain a missing, duplicate or foreign proposal identity."
                        )
                    event_by_proposal_id[proposal_id] = event

                proposal_ledger, proposal_validator = _get_agent_proposal_services()
                stored_proposals = proposal_ledger.list_proposals(
                    run["run_id"],
                    limit=MAX_AGENT_PROPOSALS_PER_RUN + 1,
                )
                stored_by_proposal_id = {
                    item.get("proposal_id"): item for item in stored_proposals
                }
                if (
                    len(stored_proposals) > MAX_AGENT_PROPOSALS_PER_RUN
                    or len(stored_by_proposal_id) != len(stored_proposals)
                    or event_by_proposal_id.keys() != stored_by_proposal_id.keys()
                ):
                    raise AgentProposalValidationError(
                        "Proposal records do not match their immutable run audit events."
                    )

                for proposal_id, proposal_metadata in stored_by_proposal_id.items():
                    event = event_by_proposal_id[proposal_id]
                    details = event["details"]
                    if (
                        event.get("actor") != proposal_metadata.get("created_by")
                        or details.get("proposal_type") != proposal_metadata.get("proposal_type")
                        or details.get("key_version") != proposal_metadata.get("key_version")
                        or details.get("encrypted_size_bytes") != proposal_metadata.get("encrypted_size_bytes")
                        or details.get("content_stored_encrypted") is not True
                    ):
                        raise AgentProposalValidationError(
                            "Proposal metadata does not match its immutable encrypted-storage audit event."
                        )
                    validation = proposal_validator.validate(proposal_id)
                    proposal_validations.append(
                        {
                            "proposal": proposal_metadata,
                            "validation": validation.to_dict(),
                        }
                    )

            patch_bundle_events = [
                event for event in run_events
                if event.get("event_type") == "patch_bundle_stored"
            ]
            patch_bundle_record_count = _count_agent_run_patch_bundle_records(run["run_id"])
            if patch_bundle_record_count != len(patch_bundle_events):
                raise AgentProposalValidationError(
                    "Encrypted patch-bundle rows do not match their immutable audit events."
                )
            if patch_bundle_record_count > MAX_AGENT_PROPOSALS_PER_RUN:
                raise AgentProposalValidationError(
                    "The run exceeds the bounded reviewer patch-bundle capacity."
                )
            patch_bundle_validations = []
            if patch_bundle_events:
                event_by_bundle_id: dict[str, dict[str, Any]] = {}
                for event in patch_bundle_events:
                    details = event.get("details")
                    bundle_id = (
                        details.get("patch_bundle_id") if isinstance(details, dict) else None
                    )
                    if (
                        event.get("run_id") != run["run_id"]
                        or not isinstance(bundle_id, str)
                        or bundle_id in event_by_bundle_id
                    ):
                        raise AgentProposalValidationError(
                            "Patch-bundle audit events contain a missing, duplicate or foreign identity."
                        )
                    event_by_bundle_id[bundle_id] = event

                proposal_ledger, proposal_validator = _get_agent_proposal_services()
                stored_bundles = proposal_ledger.list_patch_bundles(
                    run["run_id"],
                    limit=MAX_AGENT_PROPOSALS_PER_RUN + 1,
                )
                stored_by_bundle_id = {
                    item.get("patch_bundle_id"): item for item in stored_bundles
                }
                if (
                    len(stored_bundles) > MAX_AGENT_PROPOSALS_PER_RUN
                    or len(stored_by_bundle_id) != len(stored_bundles)
                    or event_by_bundle_id.keys() != stored_by_bundle_id.keys()
                ):
                    raise AgentProposalValidationError(
                        "Patch-bundle records do not match their immutable audit events."
                    )

                for bundle_id, bundle_metadata in stored_by_bundle_id.items():
                    event = event_by_bundle_id[bundle_id]
                    details = event["details"]
                    if (
                        event.get("actor") != bundle_metadata.get("created_by")
                        or details.get("manifest_proposal_id")
                        != bundle_metadata.get("manifest_proposal_id")
                        or details.get("key_version") != bundle_metadata.get("key_version")
                        or details.get("encrypted_size_bytes")
                        != bundle_metadata.get("encrypted_size_bytes")
                        or details.get("content_stored_encrypted") is not True
                    ):
                        raise AgentProposalValidationError(
                            "Patch-bundle metadata does not match its immutable storage audit event."
                        )
                    validation = proposal_validator.validate_patch_bundle(bundle_id)
                    patch_bundle_validations.append(
                        {
                            "patch_bundle": bundle_metadata,
                            "validation": validation.to_dict(),
                        }
                    )

            reviews.append(
                {
                    "run": {
                        "run_id": run["run_id"],
                        "correlation_id": run["correlation_id"],
                        "agent_id": run["agent_id"],
                        "status": run["status"],
                        # Artifact verification requires the immutable provider/model snapshot
                        # recorded with the run. Do not reconstruct these values from current
                        # agent registry configuration, which may have changed since assignment.
                        "provider_snapshot": run["provider_snapshot"],
                        "model_snapshot": run["model_snapshot"],
                        "source_branch": run["source_branch"],
                        "source_sha": run["source_sha"],
                        "task_contract": run["task_contract"],
                        "task_contract_sha256": run["task_contract_sha256"],
                    },
                    "task_result": message,
                    # Only metadata and deterministic validation reports cross the reviewer
                    # inbox; decrypted proposal bodies remain inside the encrypted ledger.
                    "proposal_validations": proposal_validations,
                    "patch_bundle_validations": patch_bundle_validations,
                }
            )

        return {
            "agent_id": "reviewer",
            "count": len(reviews),
            "reviews": reviews,
            "approval_enabled": False,
            "execution_enabled": False,
        }
    except AgentProposalKeyUnavailable:
        raise HTTPException(
            status_code=503,
            detail="Encrypted proposal verification is unavailable; no review packet was issued.",
        ) from None
    except (AgentProposalError, AgentProposalValidationError):
        raise HTTPException(
            status_code=503,
            detail="Source-bound proposal validation is unavailable; no review packet was issued.",
        ) from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Independent review inbox is unavailable.") from None


@app.post("/v1/agent/messages/{message_id}/acknowledge")
async def acknowledge_agent_message(
    message_id: str,
    response: Response,
    identity: dict[str, Any] = Depends(require_agent_identity),
) -> dict[str, Any]:
    """Acknowledge one delivered message as its authenticated recipient."""
    try:
        message, changed = agent_message_ledger.acknowledge_message(
            message_id, recipient_agent_id=identity["agent_id"]
        )
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        return {
            **message,
            "acknowledged_now": changed,
            "delivery_enabled": True,
            "execution_enabled": False,
        }
    except AgentMessageNotFound:
        raise HTTPException(status_code=404, detail="Agent message was not found.") from None
    except AgentMessageError:
        raise HTTPException(status_code=409, detail="Agent message cannot be acknowledged in its current state.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent message storage is unavailable.") from None


@app.get("/v1/owner/agent-messages", dependencies=[Depends(require_owner_admin)])
async def list_owner_agent_messages(
    recipient_agent_id: Literal[
        "research", "strategy", "critic", "executive", "secondary_researcher",
        "architect", "implementer", "test_engineer", "reviewer",
    ] | None = None,
    correlation_id: str | None = Query(default=None, min_length=36, max_length=36),
    status: Literal["recorded", "acknowledged", "rejected"] | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    try:
        messages = agent_message_ledger.list_messages(
            recipient_agent_id=recipient_agent_id,
            correlation_id=correlation_id,
            status=status,
            limit=limit,
        )
        return {"count": len(messages), "messages": messages, "delivery_enabled": False}
    except AgentMessageError:
        raise HTTPException(status_code=422, detail="Agent message filters failed validation.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent message storage is unavailable.") from None


@app.get("/v1/owner/agent-messages/{message_id}", dependencies=[Depends(require_owner_admin)])
async def get_owner_agent_message(message_id: str) -> dict[str, Any]:
    try:
        message = agent_message_ledger.get_message(message_id)
    except AgentMessageError:
        raise HTTPException(status_code=422, detail="Agent message identifier is invalid.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent message storage is unavailable.") from None
    if message is None:
        raise HTTPException(status_code=404, detail="Agent message was not found.")
    return {**message, "delivery_enabled": False, "execution_enabled": False}


@app.get("/v1/owner/agent-messages/{message_id}/events", dependencies=[Depends(require_owner_admin)])
async def list_owner_agent_message_events(
    message_id: str,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    try:
        message = agent_message_ledger.get_message(message_id)
        if message is None:
            raise HTTPException(status_code=404, detail="Agent message was not found.")
        events = agent_message_ledger.list_events(message_id, limit=limit)
        return {"count": len(events), "events": events}
    except AgentMessageError:
        raise HTTPException(status_code=422, detail="Agent message identifier is invalid.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent message audit is unavailable.") from None


@app.post("/v1/owner/agent-messages/{message_id}/transition", dependencies=[Depends(require_owner_admin)])
async def transition_owner_agent_message(
    message_id: str,
    request: AgentMessageTransitionRequest,
) -> dict[str, Any]:
    try:
        require_provider_safe_texts([request.reason])
        message = agent_message_ledger.transition_message(
            message_id,
            new_status=request.new_status,
            actor="owner-admin-api",
            reason=request.reason,
        )
        return {**message, "delivery_enabled": False, "execution_enabled": False}
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={"message": "Message transition reason was blocked.", "finding_categories": list(exc.categories)},
        ) from None
    except AgentMessageNotFound:
        raise HTTPException(status_code=404, detail="Agent message was not found.") from None
    except AgentMessageError:
        raise HTTPException(status_code=422, detail="Agent message transition was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent message storage is unavailable.") from None









@app.post(
    "/v1/owner/agent-runs",
    status_code=201,
    dependencies=[Depends(require_owner_admin)],
)
async def create_owner_agent_run(
    request: OwnerAgentRunCreateRequest,
    response: Response,
) -> dict[str, Any]:
    """Create a source-bound run record; this route does not enqueue or execute it."""
    response.headers["Cache-Control"] = "no-store"
    try:
        run, created = agent_run_ledger.create_run(
            work_item_id=request.work_item_id,
            goal_id=request.goal_id,
            agent_id=request.agent_id,
            source_branch=request.source_branch,
            source_sha=request.source_sha,
            idempotency_key=request.idempotency_key,
            actor="owner-admin-api",
        )
        if not created:
            response.status_code = 200
        return {
            **run,
            "created": created,
            "provider_dispatch_enabled": False,
            "execution_enabled": False,
        }
    except AgentRunConflict:
        raise HTTPException(status_code=409, detail="Source-bound run or idempotency key conflicts with registered work.") from None
    except AgentRunNotFound:
        raise HTTPException(status_code=404, detail="Referenced goal or work item was not found.") from None
    except AgentRunError:
        raise HTTPException(status_code=422, detail="Source-bound run failed validation.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent-run storage is unavailable.") from None


@app.get(
    "/v1/owner/agent-runs",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_agent_runs(
    response: Response,
    status: Literal[
        "planned", "running", "awaiting_review", "blocked", "failed", "cancelled",
    ] | None = None,
    agent_id: Literal[
        "research", "strategy", "critic", "executive", "secondary_researcher",
        "architect", "implementer", "test_engineer", "reviewer",
    ] | None = None,
    goal_id: str | None = Query(default=None, min_length=36, max_length=36),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        runs = agent_run_ledger.list_runs(status=status, agent_id=agent_id, goal_id=goal_id, limit=limit)
        return {
            "count": len(runs),
            "runs": runs,
            "provider_dispatch_enabled": False,
            "execution_enabled": False,
        }
    except AgentRunError:
        raise HTTPException(status_code=422, detail="Agent-run filters were rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent-run storage is unavailable.") from None


@app.get(
    "/v1/owner/agent-runs/{run_id}",
    dependencies=[Depends(require_owner_admin)],
)
async def get_owner_agent_run(run_id: str, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        run = agent_run_ledger.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Agent run was not found.")
        return {
            "run": run,
            "messages": agent_run_ledger.list_messages(run_id),
            "events": agent_run_ledger.list_events(run_id),
            "provider_dispatch_enabled": False,
            "execution_enabled": False,
        }
    except HTTPException:
        raise
    except AgentRunError:
        raise HTTPException(status_code=404, detail="Agent run was not found.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent-run storage is unavailable.") from None


@app.post(
    "/v1/owner/agent-runs/{run_id}/adjudications",
    status_code=201,
    dependencies=[Depends(require_owner_admin)],
)
async def record_owner_agent_run_adjudication(
    run_id: str,
    request: OwnerAdjudicationRequest,
    response: Response,
) -> dict[str, Any]:
    """Record an append-only owner decision without changing run or portfolio state."""
    response.headers["Cache-Control"] = "no-store"
    owner_id = settings.owner_approver_id
    if not isinstance(owner_id, str) or not owner_id.strip():
        raise HTTPException(status_code=503, detail="Owner audit identity is not configured.")
    try:
        record, created = owner_adjudication_ledger.record_adjudication(
            run_id,
            task_contract_sha256=request.task_contract_sha256,
            review_message_id=request.review_message_id,
            owner_id=owner_id,
            verdict=request.verdict,
            criterion_decisions=[
                item.model_dump(mode="json") for item in request.criterion_decisions
            ],
            rationale=request.rationale,
            idempotency_key=request.idempotency_key,
        )
        if not created:
            response.status_code = 200
        return {
            **asdict(record),
            "created": created,
            "run_status_changed": False,
            "work_item_status_changed": False,
            "completion_enabled": False,
            "execution_enabled": False,
        }
    except OwnerAdjudicationConflict:
        raise HTTPException(status_code=409, detail="Owner adjudication conflicts with immutable history.") from None
    except OwnerAdjudicationNotFound:
        raise HTTPException(status_code=404, detail="The source-bound run or linked reviewer message was not found.") from None
    except OwnerAdjudicationError:
        raise HTTPException(status_code=422, detail="Owner adjudication failed source/evidence validation.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Owner adjudication storage is unavailable.") from None


@app.get(
    "/v1/owner/agent-runs/{run_id}/adjudications",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_agent_run_adjudications(
    run_id: str,
    response: Response,
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        records = owner_adjudication_ledger.list_adjudications(run_id, limit=limit)
        return {
            "count": len(records),
            "adjudications": [asdict(record) for record in records],
            "run_status_changed": False,
            "work_item_status_changed": False,
            "completion_enabled": False,
            "execution_enabled": False,
        }
    except OwnerAdjudicationNotFound:
        raise HTTPException(status_code=404, detail="Source-bound agent run was not found.") from None
    except OwnerAdjudicationError:
        raise HTTPException(status_code=422, detail="Owner adjudication query was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Owner adjudication storage is unavailable.") from None


@app.post(
    "/v1/owner/agent-runs/{run_id}/apply-adjudication",
    status_code=201,
    dependencies=[Depends(require_owner_admin)],
)
async def apply_owner_agent_run_adjudication(
    run_id: str,
    request: OwnerAdjudicationApplyRequest,
    response: Response,
) -> dict[str, Any]:
    """Apply the exact latest owner adjudication to its work item only."""
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    owner_id = settings.owner_approver_id
    if not isinstance(owner_id, str) or not owner_id.strip():
        raise HTTPException(status_code=503, detail="Owner audit identity is not configured.")
    try:
        transition, created, work_item_status, run_status = (
            owner_adjudication_transition_ledger.apply(
                run_id,
                adjudication_id=request.adjudication_id,
                actor=owner_id,
                reason=request.reason,
                idempotency_key=request.idempotency_key,
            )
        )
        if not created:
            response.status_code = 200
        return {
            "transition": asdict(transition),
            "created": created,
            "work_item_status": work_item_status,
            "agent_run_status": run_status,
            "agent_run_status_changed": False,
            "completion_enabled": False,
            "release_enabled": False,
            "publication_enabled": False,
            "financial_actions_enabled": False,
        }
    except OwnerAdjudicationTransitionConflict:
        raise HTTPException(
            status_code=409,
            detail="Owner adjudication transition conflicts with immutable history.",
        ) from None
    except OwnerAdjudicationTransitionNotFound:
        raise HTTPException(
            status_code=404,
            detail="Source-bound run, adjudication, or linked work item was not found.",
        ) from None
    except OwnerAdjudicationTransitionError:
        raise HTTPException(
            status_code=422,
            detail="Owner adjudication transition failed source/state validation.",
        ) from None
    except (OSError, sqlite3.Error):
        raise HTTPException(
            status_code=503,
            detail="Owner adjudication transition storage is unavailable.",
        ) from None


@app.post(
    "/v1/owner/agent-runs/{run_id}/complete-work-item",
    status_code=201,
    dependencies=[Depends(require_owner_admin)],
)
async def complete_owner_agent_run_work_item(
    run_id: str,
    request: OwnerWorkItemCompletionRequest,
    response: Response,
) -> dict[str, Any]:
    """Complete accepted work after an owner attests to exact source-bound evidence bytes."""
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    owner_id = settings.owner_approver_id
    if not isinstance(owner_id, str) or not owner_id.strip():
        raise HTTPException(status_code=503, detail="Configured owner audit identity is unavailable.")
    if artifact_evidence_reader is None:
        raise HTTPException(status_code=503, detail="Read-only completion evidence workspace is not configured.")
    try:
        completion, created, work_item_status = owner_attested_work_item_completion_ledger.complete(
            run_id,
            adjudication_id=request.adjudication_id,
            workflow_run_id=request.github_actions_run_id,
            build_evidence_ref=request.build_evidence_ref,
            build_evidence_sha256=request.build_evidence_sha256,
            test_evidence_ref=request.test_evidence_ref,
            test_evidence_sha256=request.test_evidence_sha256,
            actor=owner_id,
            reason=request.reason,
            idempotency_key=request.idempotency_key,
            artifact_reader=artifact_evidence_reader,
            github_verifier=github_actions_run_verifier,
        )
        if not created:
            response.status_code = 200
        return {
            "completion": asdict(completion),
            "created": created,
            "work_item_status": work_item_status,
            "agent_run_status": "awaiting_review",
            "agent_run_status_changed": False,
            "completion_semantics": completion.completion_semantics,
            "github_actions_metadata_verified": True,
            "automated_ci_attestation_verified": False,
            "artifact_signature_verified": False,
            "release_enabled": False,
            "publication_enabled": False,
            "financial_actions_enabled": False,
        }
    except OwnerCompletionConflict:
        raise HTTPException(status_code=409, detail="Owner completion idempotency or decision state conflicts.") from None
    except OwnerCompletionNotFound:
        raise HTTPException(status_code=404, detail="Source-bound run, adjudication, or linked work item was not found.") from None
    except GitHubActionsUnavailable:
        raise HTTPException(status_code=503, detail="GitHub Actions metadata is unavailable or rate-limited.") from None
    except OwnerCompletionError:
        raise HTTPException(status_code=422, detail="Owner-attested completion evidence failed validation.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Owner completion storage is unavailable.") from None


@app.get(
    "/v1/owner/agent-runs/{run_id}/completion-receipts",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_agent_run_completion_receipts(
    run_id: str,
    response: Response,
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    """Read immutable owner-attested completion receipts for one source-bound run."""
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        records = owner_attested_work_item_completion_ledger.list_for_run(run_id, limit=limit)
        return {
            "count": len(records),
            "completions": [asdict(item) for item in records],
            "completion_semantics": (
                records[0].completion_semantics if records else "owner_attested"
            ),
            "github_actions_metadata_verified": bool(records) and all(
                record.workflow_run_id is not None for record in records
            ),
            "automated_ci_attestation_verified": False,
            "artifact_signature_verified": False,
            "release_enabled": False,
            "publication_enabled": False,
            "financial_actions_enabled": False,
        }
    except OwnerCompletionNotFound:
        raise HTTPException(status_code=404, detail="Source-bound agent run was not found.") from None
    except OwnerCompletionError:
        raise HTTPException(status_code=422, detail="Owner completion receipt query failed validation.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Owner completion storage is unavailable.") from None


@app.get(
    "/v1/owner/agent-runs/{run_id}/adjudication-transitions",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_agent_run_adjudication_transitions(
    run_id: str,
    response: Response,
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    """Read append-only work-item transitions linked to the exact source-bound run."""
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        transitions = owner_adjudication_transition_ledger.list_for_run(
            run_id,
            limit=limit,
        )
        return {
            "count": len(transitions),
            "transitions": [asdict(item) for item in transitions],
            "completion_enabled": False,
            "release_enabled": False,
            "publication_enabled": False,
        }
    except OwnerAdjudicationTransitionNotFound:
        raise HTTPException(status_code=404, detail="Source-bound agent run was not found.") from None
    except OwnerAdjudicationTransitionError:
        raise HTTPException(status_code=422, detail="Adjudication transition query was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Adjudication transition storage is unavailable.") from None


@app.post(
    "/v1/owner/agent-runs/{run_id}/transition",
    dependencies=[Depends(require_owner_admin)],
)
async def transition_owner_agent_run(
    run_id: str,
    request: OwnerAgentRunTransitionRequest,
    response: Response,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        require_provider_safe_texts([request.reason])
        run = agent_run_ledger.transition(
            run_id,
            new_status=request.new_status,
            actor="owner-admin-api",
            reason=request.reason,
        )
        return {**run, "provider_dispatch_enabled": False, "execution_enabled": False}
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={"message": "Run transition reason was blocked.", "finding_categories": list(exc.categories)},
        ) from None
    except AgentRunNotFound:
        raise HTTPException(status_code=404, detail="Agent run was not found.") from None
    except AgentRunError:
        raise HTTPException(status_code=422, detail="Agent-run transition was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent-run storage is unavailable.") from None


@app.post("/v1/agent/runs/{run_id}/start")
async def start_assigned_agent_run(
    run_id: str,
    response: Response,
    identity: dict[str, Any] = Depends(require_agent_identity),
) -> dict[str, Any]:
    """Allow only the credential-authenticated assigned agent to start its run."""
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        run = agent_run_ledger.start_assigned_run(run_id, agent_id=identity["agent_id"])
        return {
            **run,
            "provider_dispatch_enabled": False,
            "execution_enabled": False,
            "note": "The start is a durable state transition only; no model or code was executed.",
        }
    except AgentRunNotFound:
        raise HTTPException(status_code=404, detail="Assigned agent run was not found.") from None
    except AgentRunError:
        raise HTTPException(status_code=409, detail="Assigned agent run cannot be started.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent-run storage is unavailable.") from None


@app.post("/v1/agent/runs/{run_id}/fail")
async def fail_assigned_agent_run(
    run_id: str,
    response: Response,
    identity: dict[str, Any] = Depends(require_agent_identity),
) -> dict[str, Any]:
    """Let only the assigned agent fail its own run and close the linked queued work item."""
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    agent_id = identity["agent_id"]
    try:
        run = agent_run_ledger.get_run(run_id)
        if run is None or run["agent_id"] != agent_id:
            raise HTTPException(status_code=404, detail="Assigned agent run was not found.")
        work = portfolio_registry.get_work_item(run["work_item_id"])
        if work is None:
            raise HTTPException(status_code=404, detail="Assigned run work item was not found.")
        if run["status"] not in {"running", "failed"}:
            raise HTTPException(status_code=409, detail="Only a running or already failed run can use this failure transition.")
        if work["status"] not in {"queued", "planning", "cancelled"}:
            raise HTTPException(status_code=409, detail="The assigned work item is not eligible for failure closure.")
        if work["status"] != "cancelled":
            work = portfolio_registry.transition_work_item(
                run["work_item_id"],
                new_status="cancelled",
                actor=agent_id,
                reason="Assigned local agent stopped after a bounded model inference failure.",
            )
        if run["status"] != "failed":
            run = agent_run_ledger.transition(
                run_id,
                new_status="failed",
                actor=agent_id,
                reason="Assigned agent stopped after local model inference or result validation failed.",
                expected_agent_id=agent_id,
            )
        return {
            **run,
            "work_item_status": work["status"],
            "provider_dispatch_enabled": False,
            "execution_enabled": False,
            "note": "The failed run and its portfolio work item are closed; no retry or external action was performed.",
        }
    except HTTPException:
        raise
    except AgentRunNotFound:
        raise HTTPException(status_code=404, detail="Assigned agent run was not found.") from None
    except (AgentRunError, PortfolioError):
        raise HTTPException(status_code=409, detail="Assigned agent failure transition was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Assigned agent run storage is unavailable.") from None


@app.get("/v1/agent/runs/inbox")
async def get_assigned_agent_run_inbox(
    response: Response,
    status: Literal["planned", "running"] = "planned",
    limit: int = Query(default=25, ge=1, le=100),
    run_id: str | None = Query(default=None, min_length=36, max_length=36),
    identity: dict[str, Any] = Depends(require_agent_identity),
) -> dict[str, Any]:
    """Return only this credential's planned assignments or recoverable running runs."""
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        agent_id = identity["agent_id"]
        if run_id is not None:
            try:
                targeted = agent_run_ledger.get_run(run_id)
            except AgentRunError:
                raise HTTPException(status_code=422, detail="Assigned agent run filter was rejected.") from None
            runs = (
                [targeted]
                if targeted is not None
                and targeted["agent_id"] == agent_id
                and targeted["status"] == status
                else []
            )
        else:
            runs = agent_run_ledger.list_runs(
                status=status,
                agent_id=agent_id,
                limit=limit,
            )
        return {
            "agent_id": agent_id,
            "count": len(runs),
            "runs": runs,
            "provider_dispatch_enabled": False,
            "execution_enabled": False,
        }
    except AgentRunError:
        raise HTTPException(status_code=422, detail="Assigned agent inbox query was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent-run storage is unavailable.") from None


@app.get("/v1/agent/runs/{run_id}")
async def get_assigned_agent_run(
    run_id: str,
    response: Response,
    identity: dict[str, Any] = Depends(require_agent_identity),
) -> dict[str, Any]:
    """Let only the assigned agent inspect its own run and linked result messages."""
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        run = agent_run_ledger.get_run(run_id)
        if run is None or run["agent_id"] != identity["agent_id"]:
            raise HTTPException(status_code=404, detail="Assigned agent run was not found.")
        return {
            "run": run,
            "messages": agent_run_ledger.list_messages(run_id),
            "provider_dispatch_enabled": False,
            "execution_enabled": False,
        }
    except HTTPException:
        raise
    except AgentRunError:
        raise HTTPException(status_code=404, detail="Assigned agent run was not found.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent-run storage is unavailable.") from None


@app.post("/v1/agent/runs/{run_id}/request-review")
async def request_review_for_assigned_agent_run(
    run_id: str,
    response: Response,
    identity: dict[str, Any] = Depends(require_agent_identity),
) -> dict[str, Any]:
    """Move an assigned run to awaiting_review only after its task_result is linked."""
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    agent_id = identity["agent_id"]
    try:
        run = agent_run_ledger.get_run(run_id)
        if run is None or run["agent_id"] != agent_id:
            raise HTTPException(status_code=404, detail="Assigned agent run was not found.")
        linked_messages = agent_run_ledger.list_messages(run_id)
        has_result = any(
            message["message_type"] == "task_result"
            and message["sender_agent_id"] == agent_id
            and message["recipient_agent_id"] == "reviewer"
            and message["correlation_id"] == run["correlation_id"]
            for message in linked_messages
        )
        if not has_result:
            raise HTTPException(
                status_code=409,
                detail="A linked task_result message is required before requesting review.",
            )
        reviewed = agent_run_ledger.transition(
            run_id,
            new_status="awaiting_review",
            actor=agent_id,
            reason="Assigned agent submitted a linked task result for independent review.",
            expected_agent_id=agent_id,
        )
        return {
            **reviewed,
            "provider_dispatch_enabled": False,
            "execution_enabled": False,
            "note": "The run is awaiting independent review; the agent cannot self-approve it.",
        }
    except HTTPException:
        raise
    except AgentRunNotFound:
        raise HTTPException(status_code=404, detail="Assigned agent run was not found.") from None
    except AgentRunError:
        raise HTTPException(status_code=409, detail="Assigned agent run cannot request review.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Agent-run storage is unavailable.") from None


@app.post(
    "/v1/owner/goals",
    status_code=201,
    dependencies=[Depends(require_owner_admin)],
)
async def create_owner_goal(
    request: OwnerGoalCreateRequest,
    response: Response,
) -> dict[str, Any]:
    """Persist a bounded owner goal without invoking a provider or executing work."""
    response.headers["Cache-Control"] = "no-store"
    try:
        require_provider_safe_texts([request.objective, *request.constraints])
        goal, created = owner_goal_ledger.create_goal(
            objective=request.objective,
            constraints=request.constraints,
            priority=request.priority,
            idempotency_key=request.idempotency_key,
            actor="owner-admin-api",
        )
        if not created:
            response.status_code = 200
        return goal
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={
                "message": "Goal content was blocked before local persistence.",
                "finding_categories": list(exc.categories),
            },
        ) from None
    except OwnerGoalConflict:
        raise HTTPException(status_code=409, detail="Idempotency key conflicts with an existing owner goal.") from None
    except OwnerGoalError:
        raise HTTPException(status_code=422, detail="Owner goal failed validation.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Owner-goal storage is unavailable.") from None


@app.get(
    "/v1/owner/goals",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_goals(
    response: Response,
    status: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        goals = owner_goal_ledger.list_goals(status=status, limit=limit)
        return {"count": len(goals), "goals": goals}
    except OwnerGoalError:
        raise HTTPException(status_code=422, detail="Owner-goal filters failed validation.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Owner-goal storage is unavailable.") from None


@app.get(
    "/v1/owner/goals/{goal_id}",
    dependencies=[Depends(require_owner_admin)],
)
async def get_owner_goal(goal_id: str, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        goal = owner_goal_ledger.get_goal(goal_id)
    except OwnerGoalError:
        raise HTTPException(status_code=404, detail="Owner goal was not found.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Owner-goal storage is unavailable.") from None
    if goal is None:
        raise HTTPException(status_code=404, detail="Owner goal was not found.")
    return goal


@app.get(
    "/v1/owner/goals/{goal_id}/events",
    dependencies=[Depends(require_owner_admin)],
)
async def list_owner_goal_events(
    goal_id: str,
    response: Response,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        goal = owner_goal_ledger.get_goal(goal_id)
        if goal is None:
            raise HTTPException(status_code=404, detail="Owner goal was not found.")
        events = owner_goal_ledger.list_events(goal_id, limit=limit)
        return {"count": len(events), "events": events}
    except HTTPException:
        raise
    except OwnerGoalError:
        raise HTTPException(status_code=422, detail="Owner-goal audit query was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Owner-goal audit is unavailable.") from None


@app.post(
    "/v1/owner/goals/{goal_id}/plan",
    dependencies=[Depends(require_owner_admin)],
)
async def record_owner_goal_plan(
    goal_id: str,
    request: OwnerGoalPlanRequest,
    response: Response,
) -> dict[str, Any]:
    """Record an owner-authored dependency plan; it is not dispatch or execution."""
    response.headers["Cache-Control"] = "no-store"
    try:
        texts = [request.rationale]
        for task in request.tasks:
            texts.extend([task.title, task.objective, *task.acceptance_criteria])
        require_provider_safe_texts(texts)
        return owner_goal_ledger.record_plan(
            goal_id,
            tasks=[task.model_dump() for task in request.tasks],
            actor="owner-admin-api",
            rationale=request.rationale,
        )
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={
                "message": "Plan content was blocked before local persistence.",
                "finding_categories": list(exc.categories),
            },
        ) from None
    except OwnerGoalNotFound:
        raise HTTPException(status_code=404, detail="Owner goal was not found.") from None
    except OwnerGoalError:
        raise HTTPException(status_code=422, detail="Owner goal plan was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Owner-goal storage is unavailable.") from None



@app.post(
    "/v1/owner/goals/{goal_id}/tasks/{plan_task_id}/assign",
    status_code=201,
    dependencies=[Depends(require_owner_admin)],
)
async def assign_owner_goal_plan_task(
    goal_id: str,
    plan_task_id: str,
    request: OwnerGoalTaskAssignRequest,
    response: Response,
) -> dict[str, Any]:
    """Assign one persisted plan task to an enabled agent and enqueue a no-provider handoff."""
    response.headers["Cache-Control"] = "no-store"
    try:
        require_provider_safe_texts([request.reason])
        result = goal_run_planner.assign_task(
            goal_id,
            plan_task_id,
            actor="owner-admin-api",
            reason=request.reason,
        )
        if not result["created"]:
            response.status_code = 200
        return {
            **result,
            "provider_calls": 0,
            "provider_dispatch_enabled": False,
            "code_execution": False,
            "execution_enabled": False,
        }
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={
                "message": "Task-assignment reason was blocked before persistence.",
                "finding_categories": list(exc.categories),
            },
        ) from None
    except GoalRunAssignmentConflict:
        raise HTTPException(status_code=409, detail="Goal-task assignment conflicts with immutable assignment history.") from None
    except GoalRunPlannerError:
        raise HTTPException(status_code=422, detail="Goal task is not eligible for assignment.") from None
    except (AgentRunConflict, AgentRunError, AgentMessageError, AgentRegistryError, PortfolioError, OwnerGoalError):
        raise HTTPException(status_code=422, detail="Goal task failed source, capability, or dependency validation.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Goal-task assignment storage is unavailable.") from None


@app.post(
    "/v1/owner/goals/{goal_id}/transition",
    dependencies=[Depends(require_owner_admin)],
)
async def transition_owner_goal(
    goal_id: str,
    request: OwnerGoalTransitionRequest,
    response: Response,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        require_provider_safe_texts([request.reason])
        return owner_goal_ledger.transition_goal(
            goal_id,
            new_status=request.new_status,
            actor="owner-admin-api",
            reason=request.reason,
        )
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={
                "message": "Goal transition reason was blocked.",
                "finding_categories": list(exc.categories),
            },
        ) from None
    except OwnerGoalNotFound:
        raise HTTPException(status_code=404, detail="Owner goal was not found.") from None
    except OwnerGoalError:
        raise HTTPException(status_code=422, detail="Owner-goal transition was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Owner-goal storage is unavailable.") from None



@app.get("/v1/owner/portfolio/products", dependencies=[Depends(require_owner_admin)])
async def list_owner_portfolio_products(
    response: Response,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        products = portfolio_registry.list_products(limit=limit)
        return {"count": len(products), "products": products}
    except PortfolioError:
        raise HTTPException(status_code=422, detail="Product list query failed validation.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Portfolio storage is unavailable.") from None


@app.get("/v1/owner/portfolio/products/{product_id}", dependencies=[Depends(require_owner_admin)])
async def get_owner_portfolio_product(product_id: str, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        product = portfolio_registry.get_product(product_id)
    except PortfolioError:
        raise HTTPException(status_code=422, detail="Product identifier is invalid.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Portfolio storage is unavailable.") from None
    if product is None:
        raise HTTPException(status_code=404, detail="Product was not found.")
    return product


@app.post("/v1/owner/portfolio/products", status_code=201, dependencies=[Depends(require_owner_admin)])
async def create_owner_portfolio_product(
    request: PortfolioProductCreateRequest,
    response: Response,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        require_provider_safe_texts([
            request.name,
            request.description,
            *request.platforms,
            *request.release_blockers,
        ])
        product = portfolio_registry.register_product(
            product_id=request.product_id,
            name=request.name,
            description=request.description,
            repository_url=request.repository_url,
            branch=request.branch,
            lifecycle_status=request.lifecycle_status,
            platforms=request.platforms,
            release_blockers=request.release_blockers,
            pull_request_number=request.pull_request_number,
            base_sha=request.base_sha,
            head_sha=request.head_sha,
            actor="owner-admin-api",
        )
        return product
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={"message": "Product text was blocked by data-safety screening.", "finding_categories": list(exc.categories)},
        ) from None
    except PortfolioConflict:
        raise HTTPException(status_code=409, detail="Product identity already exists with different data.") from None
    except PortfolioError:
        raise HTTPException(status_code=422, detail="Product record failed validation.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Portfolio storage is unavailable.") from None


@app.post(
    "/v1/owner/portfolio/products/{product_id}/release-blockers",
    dependencies=[Depends(require_owner_admin)],
)
async def update_owner_portfolio_release_blockers(
    product_id: str,
    request: PortfolioReleaseBlockersRequest,
    response: Response,
) -> dict[str, Any]:
    """Record owner-attributed release-blocker changes; clearing is not independently verified."""
    response.headers["Cache-Control"] = "no-store"
    try:
        require_provider_safe_texts([request.reason, *request.release_blockers])
        return portfolio_registry.update_release_blockers(
            product_id,
            release_blockers=request.release_blockers,
            actor="owner-admin-api",
            reason=request.reason,
        )
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={"message": "Release-blocker text was blocked by data-safety screening.", "finding_categories": list(exc.categories)},
        ) from None
    except PortfolioNotFound:
        raise HTTPException(status_code=404, detail="Product was not found.") from None
    except PortfolioError:
        raise HTTPException(status_code=422, detail="Release-blocker update was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Portfolio storage is unavailable.") from None


@app.post("/v1/owner/portfolio/products/{product_id}/transition", dependencies=[Depends(require_owner_admin)])
async def transition_owner_portfolio_product(
    product_id: str,
    request: PortfolioProductTransitionRequest,
    response: Response,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        require_provider_safe_texts([request.reason])
        return portfolio_registry.transition_product(
            product_id,
            new_status=request.new_status,
            actor="owner-admin-api",
            reason=request.reason,
        )
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={"message": "Product transition reason was blocked.", "finding_categories": list(exc.categories)},
        ) from None
    except PortfolioNotFound:
        raise HTTPException(status_code=404, detail="Product was not found.") from None
    except PortfolioError:
        raise HTTPException(status_code=422, detail="Requested product transition was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Portfolio storage is unavailable.") from None


@app.get("/v1/owner/portfolio/work-items", dependencies=[Depends(require_owner_admin)])
async def list_owner_portfolio_work_items(
    response: Response,
    product_id: str | None = None,
    status: Literal[
        "backlog", "queued", "planning", "proposal_ready", "validation_running",
        "validation_passed", "validation_failed", "owner_review", "accepted",
        "rejected", "blocked", "done", "cancelled",
    ] | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        items = portfolio_registry.list_work_items(product_id=product_id, status=status, limit=limit)
        return {"count": len(items), "work_items": items}
    except PortfolioError:
        raise HTTPException(status_code=422, detail="Work-item filters failed validation.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Portfolio storage is unavailable.") from None


@app.get("/v1/owner/portfolio/work-items/{work_item_id}", dependencies=[Depends(require_owner_admin)])
async def get_owner_portfolio_work_item(work_item_id: str, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        item = portfolio_registry.get_work_item(work_item_id)
    except PortfolioError:
        raise HTTPException(status_code=422, detail="Work-item identifier is invalid.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Portfolio storage is unavailable.") from None
    if item is None:
        raise HTTPException(status_code=404, detail="Work item was not found.")
    return item


@app.post("/v1/owner/portfolio/work-items", status_code=201, dependencies=[Depends(require_owner_admin)])
async def create_owner_portfolio_work_item(
    request: PortfolioWorkItemCreateRequest,
    response: Response,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        require_provider_safe_texts([
            request.objective,
            *request.acceptance_criteria,
            *request.dependencies,
        ])
        return portfolio_registry.create_work_item(
            product_id=request.product_id,
            objective=request.objective,
            acceptance_criteria=request.acceptance_criteria,
            path_allowlist=request.path_allowlist,
            dependencies=request.dependencies,
            priority=request.priority,
            idempotency_key=request.idempotency_key,
            actor="owner-admin-api",
        )
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={"message": "Work-item text was blocked by data-safety screening.", "finding_categories": list(exc.categories)},
        ) from None
    except PortfolioNotFound:
        raise HTTPException(status_code=404, detail="Referenced product was not found.") from None
    except PortfolioConflict:
        raise HTTPException(status_code=409, detail="Work-item idempotency key conflicts with existing work.") from None
    except PortfolioError:
        raise HTTPException(status_code=422, detail="Work-item record failed validation.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Portfolio storage is unavailable.") from None


@app.post("/v1/owner/portfolio/work-items/{work_item_id}/transition", dependencies=[Depends(require_owner_admin)])
async def transition_owner_portfolio_work_item(
    work_item_id: str,
    request: PortfolioWorkItemTransitionRequest,
    response: Response,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    try:
        if request.new_status == "done":
            raise HTTPException(
                status_code=409,
                detail="Work-item completion requires a separate owner-attested completion gate.",
            )
        require_provider_safe_texts([request.reason])
        return portfolio_registry.transition_work_item(
            work_item_id,
            new_status=request.new_status,
            actor="owner-admin-api",
            reason=request.reason,
        )
    except HTTPException:
        raise
    except ProviderDataPolicyError as exc:
        raise HTTPException(
            status_code=403,
            detail={"message": "Work-item transition reason was blocked.", "finding_categories": list(exc.categories)},
        ) from None
    except PortfolioNotFound:
        raise HTTPException(status_code=404, detail="Work item was not found.") from None
    except PortfolioOwnerAdjudicationRequired:
        raise HTTPException(
            status_code=409,
            detail="Owner-review outcomes must use the exact source-bound owner adjudication.",
        ) from None
    except PortfolioError:
        raise HTTPException(status_code=422, detail="Requested work-item transition was rejected.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Portfolio storage is unavailable.") from None


@app.get("/v1/owner/portfolio/events/{entity_type}/{entity_id}", dependencies=[Depends(require_owner_admin)])
async def list_owner_portfolio_events(
    entity_type: Literal["product", "work_item"],
    entity_id: str,
    response: Response,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        events = portfolio_registry.list_events(
            entity_type=entity_type, entity_id=entity_id, limit=limit
        )
        return {"count": len(events), "events": events}
    except PortfolioError:
        raise HTTPException(status_code=422, detail="Portfolio event query failed validation.") from None
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail="Portfolio audit storage is unavailable.") from None



@app.post("/v1/governance/check", dependencies=[Depends(require_api_key)])
async def check_action(request: ActionCheckRequest) -> dict[str, str]:
    """Explain whether the action is autonomously allowed; never executes the action."""
    action_class: ActionClass = classify_action(request.action)
    try:
        authorize_action(action_class)
    except ApprovalRequired as exc:
        return {
            "action": request.action,
            "classification": action_class.value,
            "decision": "approval_required",
            "reason": str(exc),
        }
    return {"action": request.action, "classification": action_class.value, "decision": "allowed_in_starter"}
