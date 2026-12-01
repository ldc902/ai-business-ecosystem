from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Callable
from urllib.parse import urlsplit

from .config import ProviderConfig
from .llm.contracts import (
    GenerationRequest,
    GenerationResponse,
    ModelProvider,
    ProviderError,
)
from .llm.spend import (
    ProviderDataSharingGate,
    ProviderSpendGate,
    SpendGuardedProvider,
)
from .llm.usage_normalizers import UsageNormalizationError, normalize_chat_completion_usage


def _optional_provider_request_id(response: Any, provider_name: str) -> str | None:
    """Prefer vendor request-log identifiers; fall back to the SDK's HTTP request ID."""
    if provider_name == "groq":
        groq_metadata = getattr(response, "x_groq", None)
        if groq_metadata is None:
            extra = getattr(response, "model_extra", None)
            if isinstance(extra, dict):
                groq_metadata = extra.get("x_groq")
        if isinstance(groq_metadata, dict):
            candidate = groq_metadata.get("id")
        else:
            candidate = getattr(groq_metadata, "id", None)
        if isinstance(candidate, str) and candidate:
            return candidate

    # The OpenAI SDK exposes the server's x-request-id as _request_id on responses.
    candidate = getattr(response, "_request_id", None)
    if isinstance(candidate, str) and candidate:
        return candidate
    candidate = getattr(response, "id", None)
    return candidate if isinstance(candidate, str) and candidate else None


@dataclass
class ModelResult:
    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    demo: bool = False
    structured_output: dict[str, Any] | None = None
    citation_validation: dict[str, Any] | None = None


class OpenAICompatibleChatProvider:
    """One exact-provider/model Chat Completions adapter with strict endpoint and usage checks."""

    _ENDPOINTS = {
        "openai": ("api.openai.com", "/v1"),
        "deepseek": ("api.deepseek.com", ""),
        "groq": ("api.groq.com", "/openai/v1"),
    }

    def __init__(
        self,
        config: ProviderConfig,
        timeout_seconds: int = 45,
        *,
        client: Any | None = None,
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
        expected_endpoint = self._ENDPOINTS.get(config.name)
        if expected_endpoint is None:
            raise ValueError("OpenAI-compatible adapter does not support this provider.")
        self._validate_base_url(config.base_url, expected_endpoint)
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int):
            raise ValueError("timeout_seconds must be an integer")
        if not 5 <= timeout_seconds <= 120:
            raise ValueError("timeout_seconds must be between 5 and 120")
        self.provider_name = config.name
        self.configured_model = config.model
        self._config = config
        self._timeout_seconds = timeout_seconds
        self._client = client
        self._client_factory = client_factory

    @staticmethod
    def _validate_base_url(base_url: str, expected_endpoint: tuple[str, str]) -> None:
        if not isinstance(base_url, str):
            raise ValueError("Provider base_url must be an HTTPS URL on its official endpoint.")
        try:
            parsed = urlsplit(base_url)
            port = parsed.port
        except ValueError:
            raise ValueError("Provider base_url contains an invalid port.") from None
        expected_host, expected_path = expected_endpoint
        if (
            parsed.scheme != "https"
            or parsed.hostname != expected_host
            or parsed.path.rstrip("/") != expected_path
            or port not in (None, 443)
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "Provider base_url must match the provider's approved HTTPS endpoint."
            )

    async def generate(self, request: GenerationRequest) -> GenerationResponse:
        if request.model is not None and request.model != self.configured_model:
            raise ProviderError(self.provider_name, "model_not_allowlisted")
        if not self._config.configured:
            raise ProviderError(self.provider_name, "provider_not_configured")
        if request.reasoning_effort is not None and self.provider_name != "openai":
            raise ProviderError(self.provider_name, "reasoning_effort_not_supported")
        try:
            client = self._get_client()
            token_limit_field = (
                "max_tokens" if self.provider_name == "deepseek" else "max_completion_tokens"
            )
            request_arguments = {
                "model": self.configured_model,
                "messages": [
                    {"role": "system", "content": request.system_prompt},
                    {"role": "user", "content": request.user_prompt},
                ],
                token_limit_field: request.max_output_tokens,
            }
            if self.provider_name == "openai":
                # Do not inherit a Project-level auto tier: that can change billing.
                # The spend ledger's OpenAI card is for standard/default processing.
                request_arguments["service_tier"] = "default"
                if request.reasoning_effort is not None:
                    request_arguments["reasoning_effort"] = request.reasoning_effort
                if request.client_request_id is not None:
                    request_arguments["extra_headers"] = {
                        "X-Client-Request-Id": request.client_request_id
                    }
            response = await client.chat.completions.create(**request_arguments)
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError(
                self.provider_name,
                "request_failed",
                error_type=type(exc).__name__,
            ) from None

        try:
            actual_model = getattr(response, "model", None)
            if actual_model != self.configured_model:
                raise ProviderError(self.provider_name, "response_model_mismatch")
            if (
                self.provider_name == "openai"
                and getattr(response, "service_tier", None) != "default"
            ):
                raise ProviderError(self.provider_name, "service_tier_mismatch")
            choices = response.choices
            if not choices:
                raise ProviderError(self.provider_name, "empty_provider_response")
            text = choices[0].message.content
            if not isinstance(text, str) or not text.strip():
                raise ProviderError(self.provider_name, "empty_provider_message")
            usage = normalize_chat_completion_usage(self.provider_name, response.usage)
        except UsageNormalizationError as exc:
            raise ProviderError(
                self.provider_name,
                "usage_unrecognized",
                error_type=type(exc).__name__,
            ) from None
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError(
                self.provider_name,
                "response_invalid",
                error_type=type(exc).__name__,
            ) from None

        request_id = _optional_provider_request_id(response, self.provider_name)
        return GenerationResponse(
            provider=self.provider_name,
            model=self.configured_model,
            text=text,
            usage=usage,
            request_id=request_id,
        )

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if self._client_factory is not None:
            self._client = self._client_factory(
                api_key=self._config.api_key,
                base_url=self._config.base_url,
                timeout=self._timeout_seconds,
                max_retries=0,
            )
            return self._client
        try:
            from openai import AsyncOpenAI
        except ImportError:
            raise ProviderError(self.provider_name, "openai_sdk_not_installed") from None
        self._client = AsyncOpenAI(
            api_key=self._config.api_key,
            base_url=self._config.base_url,
            timeout=self._timeout_seconds,
            max_retries=0,
        )
        return self._client

    async def close(self) -> None:
        if self._client is None:
            return
        close = getattr(self._client, "close", None)
        try:
            if callable(close):
                await close()
        except Exception as exc:
            raise ProviderError(
                self.provider_name,
                "client_close_failed",
                error_type=type(exc).__name__,
            ) from None
        finally:
            self._client = None


class LLMGateway:
    """Fail-closed OpenAI-compatible gateway for the business-council roles."""

    def __init__(
        self,
        providers: dict[str, ProviderConfig],
        demo_mode: bool,
        timeout_seconds: int = 45,
        *,
        spend_gate: ProviderSpendGate | None = None,
        data_sharing_gate: ProviderDataSharingGate | None = None,
        spend_project_id: str = "ai-business-ecosystem",
    ) -> None:
        self.providers = providers
        self.demo_mode = demo_mode
        self.timeout_seconds = timeout_seconds
        self._guarded_providers: dict[str, SpendGuardedProvider] = {}
        if not demo_mode:
            for provider_name, config in providers.items():
                if provider_name != config.name:
                    raise ValueError("Provider route keys must match their configured provider names.")
                adapter: ModelProvider = OpenAICompatibleChatProvider(
                    config, timeout_seconds=timeout_seconds
                )
                self._guarded_providers[provider_name] = SpendGuardedProvider(
                    adapter,
                    spend_gate,
                    data_sharing_gate,
                    default_project_id=spend_project_id,
                )

    async def complete(
        self,
        provider_name: str,
        role: str,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int,
        *,
        task_id: str | None = None,
    ) -> ModelResult:
        config = self.providers.get(provider_name)
        if config is None:
            raise ProviderError(provider_name, "provider_route_not_configured")
        # Demo mode is an absolute no-network/no-billing switch, even if valid keys exist.
        if self.demo_mode:
            return ModelResult(
                text=self._demo_answer(role, user_prompt),
                provider=provider_name,
                model="demo-mode",
                demo=True,
            )
        if not config.configured:
            raise ProviderError(provider_name, "provider_not_configured")
        if not isinstance(task_id, str) or not task_id:
            raise ProviderError(provider_name, "review_task_id_required")
        guarded = self._guarded_providers.get(provider_name)
        if guarded is None:
            raise ProviderError(provider_name, "guarded_provider_not_configured")
        request = GenerationRequest(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_output_tokens=max_output_tokens,
            model=config.model,
        )
        response = await guarded.generate(
            request,
            task_id=task_id,
            idempotency_key=f"{task_id}:{role}",
            role=role,
        )
        return ModelResult(
            text=response.text,
            provider=response.provider,
            model=response.model,
            prompt_tokens=response.usage.input_tokens,
            completion_tokens=response.usage.output_tokens,
            demo=False,
        )

    async def close(self) -> None:
        for provider in self._guarded_providers.values():
            await provider.close()

    @staticmethod
    def _demo_answer(role: str, prompt: str) -> str:
        # These fixed payloads exercise the exact same output contracts as live roles.
        samples = {
            "research": {
                "assessment": "DEMO ONLY — no live research or external evidence was consulted.",
                "customer_segment_hypotheses": ["A narrow group of online sellers with recurring settlement reconciliation work."],
                "pain_hypotheses": ["Manual reconciliation may consume time and create avoidable errors."],
                "alternative_hypotheses": ["Spreadsheets, platform reports, accountants, or existing bookkeeping tools may already solve the problem."],
                "buying_trigger_hypotheses": ["A repeated discrepancy or month-end workload could trigger evaluation."],
                "willingness_to_pay_hypotheses": ["Willingness to pay is unknown and must be tested with real buyers."],
                "contrary_explanations": ["The problem may be infrequent, tolerable, or already handled at low cost."],
                "validation_tests": ["Interview target sellers and inspect voluntarily supplied, sanitized sample reports offline."],
                "assumptions": ["The workflow occurs often enough to matter."],
                "evidence_gaps": ["No interviews, exports, purchasing behavior, or competitor verification were supplied."],
                "claims_to_verify": ["Frequency of reconciliation errors and current time spent per settlement period."]
            },
            "research_secondary": {
                "assessment": "DEMO ONLY — simulated second-opinion slot, not an independent live provider analysis.",
                "customer_segment_hypotheses": ["Small sellers who reconcile multiple settlement statements."],
                "pain_hypotheses": ["The perceived problem may be a reporting inconvenience rather than a paid pain."],
                "alternative_hypotheses": ["A bookkeeper or spreadsheet template may be a sufficient substitute."],
                "buying_trigger_hypotheses": ["A costly unresolved mismatch may prompt a search for help."],
                "willingness_to_pay_hypotheses": ["No willingness-to-pay evidence is available."],
                "contrary_explanations": ["Sellers may prefer existing manual processes to another subscription."],
                "validation_tests": ["Ask sellers to rank alternatives and demonstrate their current workflow."],
                "assumptions": ["A sufficiently narrow segment has repeated high-cost problems."],
                "evidence_gaps": ["No customer behavior or independent market data was provided."],
                "claims_to_verify": ["Whether existing alternatives meet sellers' needs at an acceptable cost."]
            },
            "strategy": {
                "target_customer": "A narrowly defined online-seller segment selected after interviews.",
                "customer_job": "Reconcile settlement records and identify discrepancies.",
                "proposed_offer": "A small offline reconciliation service or tool using sanitized exports.",
                "value_proposition": "Reduce reconciliation effort while keeping seller data local.",
                "pricing_hypothesis": "Pricing is unknown; test a paid pilot before setting a subscription.",
                "acquisition_channel": "Permission-based seller communities and direct referrals.",
                "validation_experiment": "Run a small concierge pilot only after customer interviews and owner approval.",
                "success_metrics": ["Qualified interview rate", "Repeat usage", "Willingness to pay", "Delivery cost per report"],
                "kill_criteria": ["No recurring pain", "No paid-pilot interest", "Unacceptable data-handling risk"],
                "assumptions": ["A repeatable workflow can be served without collecting buyer personal data."],
                "evidence_gaps": ["No interviews, paid commitments, or real export validation exist."]
            },
            "critic": {
                "agreements": ["The next step should be low-cost validation rather than broad product development."],
                "disagreements": ["The target segment and severity of the problem remain unproven."],
                "challenged_assumptions": ["Sellers experience the problem frequently enough to pay for a dedicated solution."],
                "failure_modes": ["Existing tools are adequate", "Acquisition costs exceed achievable revenue"],
                "risk_controls": ["Use sanitized files", "Keep initial analysis offline", "Require explicit approval before any paid pilot"],
                "falsifiable_tests": ["Compare current workflow time with a manually assisted alternative across real interviews."],
                "kill_criteria": ["No repeated pain or no willingness-to-pay signal after the defined discovery batch."],
                "evidence_gaps": ["No real customer evidence or validated unit economics."]
            },
            "executive": {
                "decision": "validate",
                "rationale": "DEMO ONLY. The council has no real evidence; pursue discovery before spending or building.",
                "agreements": ["A narrow, reversible validation test is preferable to a broad launch."],
                "disagreements": ["The customer segment and paid value remain uncertain."],
                "assumptions": ["A repeated seller workflow may exist."],
                "evidence_gaps": ["No interviews, validated exports, or paid pilot commitments."],
                "next_actions": ["Conduct consent-based customer discovery", "Validate sanitized exports offline", "Review findings before any pilot decision"],
                "success_metrics": ["Completed qualified interviews", "Repeated pain observed", "Paid-pilot intent"],
                "kill_criteria": ["No recurring pain", "No willingness to pay", "Material unresolved privacy or legal risks"]
            }
        }
        payload = samples.get(role)
        if payload is None:
            return json.dumps({"message": "DEMO MODE: no external AI provider was called."})
        payload = dict(payload)
        payload["evidence_citations"] = []
        return json.dumps(payload, ensure_ascii=False)

