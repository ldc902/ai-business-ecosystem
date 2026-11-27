from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any

from .config import ProviderConfig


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


class LLMGateway:
    """Small OpenAI-compatible gateway for OpenAI, DeepSeek, and Groq APIs."""

    def __init__(
        self,
        providers: dict[str, ProviderConfig],
        demo_mode: bool,
        timeout_seconds: int = 45,
    ) -> None:
        self.providers = providers
        self.demo_mode = demo_mode
        self.timeout_seconds = timeout_seconds
        self._clients: dict[str, Any] = {}

    async def complete(
        self,
        provider_name: str,
        role: str,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int,
    ) -> ModelResult:
        config = self.providers[provider_name]
        # Demo mode is an absolute no-network/no-billing switch, even if valid keys exist.
        if self.demo_mode:
            return ModelResult(
                text=self._demo_answer(role, user_prompt),
                provider=provider_name,
                model="demo-mode",
                demo=True,
            )
        if not config.configured:
            raise RuntimeError(
                f"Provider '{provider_name}' is missing its API key or model ID. "
                "Set them in your local .env file."
            )

        # Import lazily so demo mode can be exercised without installing provider SDKs.
        from openai import AsyncOpenAI

        client = self._clients.get(provider_name)
        if client is None:
            client = AsyncOpenAI(
                api_key=config.api_key,
                base_url=config.base_url,
                timeout=self.timeout_seconds,
                max_retries=0,
            )
            self._clients[provider_name] = client

        response = await client.chat.completions.create(
            model=config.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=max_output_tokens,
        )
        message = response.choices[0].message.content or ""
        usage: Any = response.usage
        return ModelResult(
            text=message,
            provider=provider_name,
            model=config.model,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
        )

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

    async def close(self) -> None:
        for client in self._clients.values():
            await client.close()
