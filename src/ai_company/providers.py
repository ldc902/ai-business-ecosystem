from __future__ import annotations

import json
from dataclasses import dataclass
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
    quality_assessment: dict[str, Any] | None = None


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
        """Return schema-valid demonstration data; never imply live market research."""
        samples: dict[str, dict[str, Any]] = {
            "research": {
                "customer_pain_hypotheses": [
                    "Sellers may spend time reconciling payout statements with order and fee records."
                ],
                "alternative_solutions": [
                    "Manual spreadsheet reconciliation",
                    "Existing bookkeeping or seller analytics software"
                ],
                "buying_trigger_hypotheses": [
                    "A recurring payout discrepancy or a month-end reconciliation backlog could trigger evaluation."
                ],
                "pricing_hypotheses": [
                    "A small fixed monthly price could be tested, but willingness to pay is unknown."
                ],
                "risks": [
                    "The workflow may be infrequent or already handled adequately by current tools."
                ],
                "evidence_gaps": [
                    "No seller interviews or paid-pilot evidence were collected by demo mode.",
                    "No seller settlement export or account-specific result was inspected."
                ],
                "falsification_tests": [
                    "Interview a small group of sellers and ask them to describe their current reconciliation workflow.",
                    "Ask consenting sellers to walk through a sanitized example before building software."
                ]
            },
            "research_secondary": {
                "counterhypotheses": [
                    "The perceived reconciliation pain may be an occasional inconvenience rather than a budgeted problem."
                ],
                "missing_segments": [
                    "Seller size, category, order volume and accounting maturity may produce different needs."
                ],
                "distribution_risks": [
                    "A narrow merchant audience may be expensive to reach without trusted community or software partners."
                ],
                "failure_modes": [
                    "Merchants may prefer spreadsheets or existing accounting tools.",
                    "Seller data access and format changes may make integrations costly to maintain."
                ],
                "evidence_gaps": [
                    "No independent demand measurement or competitor win/loss data is available in demo mode."
                ],
                "falsification_tests": [
                    "Compare the workflow across sellers with different order volumes.",
                    "Ask what existing tool they would stop paying for to adopt the proposed service."
                ]
            },
            "strategy": {
                "target_customer_hypothesis": "Small online merchants who reconcile marketplace settlements manually.",
                "job_to_be_done": "Explain how each payout amount relates to orders, fees, refunds and adjustments.",
                "value_proposition": "Reduce manual reconciliation effort and make unexplained differences easier to investigate.",
                "initial_offer": "A supervised reconciliation review using a sanitized, user-provided sample.",
                "pricing_hypothesis": "Test a low fixed monthly price only after measuring the time saved.",
                "acquisition_channel": "Small seller communities and referrals, subject to consent and policy review.",
                "validation_experiment": "Run problem interviews, then offer a limited paid pilot before building automated integrations.",
                "estimated_test_budget_vnd": 0,
                "success_metrics": [
                    "Number of qualified sellers willing to share a sanitized example.",
                    "Paid-pilot conversion and measured time saved."
                ],
                "kill_criteria": [
                    "Stop if the problem is rare, already solved, or customers will not pay for the proposed outcome."
                ]
            },
            "critic": {
                "agreements": [
                    "A narrow validation experiment is more reversible than building a broad platform."
                ],
                "disagreements": [
                    "The commercial value and urgency of reconciliation pain remain unproven."
                ],
                "unsupported_assumptions": [
                    "That sellers can provide stable, usable exports.",
                    "That savings are large enough to justify recurring payment."
                ],
                "risks": [
                    "Data access, privacy obligations, format drift and support burden may dominate development cost."
                ],
                "falsifiable_tests": [
                    "Observe a seller completing the workflow with existing tools and time the task."
                ],
                "kill_criteria": [
                    "Stop if existing tools solve the workflow adequately or no pilot customer commits to pay."
                ]
            },
            "executive": {
                "decision": "validate",
                "rationale": "Only a low-cost problem-validation experiment is justified; demo output is not market evidence.",
                "agreements": [
                    "Start with a narrow customer segment and a reversible test."
                ],
                "disagreements": [
                    "Demand, urgency, distribution cost and willingness to pay are unresolved."
                ],
                "assumptions": [
                    "Some sellers may experience recurring reconciliation friction."
                ],
                "evidence_gaps": [
                    "No interviews, sanitized seller examples, paid pilots or observed usage are available."
                ],
                "next_actions": [
                    "Collect customer evidence with consent.",
                    "Document current alternatives and measurable time cost.",
                    "Require a paid-pilot commitment before product expansion."
                ],
                "success_metrics": [
                    "Qualified interview completion and observed workflow pain.",
                    "Paid-pilot conversion and gross contribution margin."
                ],
                "kill_criteria": [
                    "Stop if the pain is not frequent, costly or sufficiently underserved."
                ],
                "estimated_test_budget_vnd": 0
            }
        }
        if role not in samples:
            return "{}"
        return json.dumps(samples[role], ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    async def close(self) -> None:
        for client in self._clients.values():
            await client.close()
