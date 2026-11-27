from __future__ import annotations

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
        idea = prompt[:260].replace("\n", " ")
        samples = {
            "research": (
                "DEMO ANALYSIS — NOT LIVE MARKET RESEARCH.\n"
                f"Research question: {idea}\n"
                "Validate demand using customer interviews, competitor pricing, search trends, "
                "and evidence of existing spending. Do not treat this demonstration as evidence."
            ),
            "research_secondary": (
                "DEMO SECOND OPINION — NOT LIVE RESEARCH.\\n"
                "This independent-review slot is simulated in demo mode. Challenge the primary analysis, "
                "identify contrary explanations, and require customer behavior before making demand claims."
            ),
            "strategy": (
                "DEMO STRATEGY — HYPOTHESIS ONLY.\\n"
                "Start with one narrow customer segment and one painful recurring workflow. "
                "Offer a paid pilot before building a broad platform. Measure conversion, "
                "retention, delivery cost, and gross margin."
            ),
            "critic": (
                "DEMO CRITIQUE — NOT A VERIFIED REVIEW.\n"
                "Main risks: vague target customer, no demonstrated willingness to pay, "
                "hidden support costs, unreliable integrations, and over-automation. "
                "Require external evidence and a small paid pilot before scaling."
            ),
            "executive": (
                "DEMO EXECUTIVE OUTPUT — NO REAL MODELS WERE CALLED.\n"
                "Decision: do not spend materially yet. Run a low-cost validation experiment, "
                "record evidence, and proceed only if a defined customer segment demonstrates "
                "willingness to pay. This is a workflow demonstration, not a market verdict."
            ),
        }
        return samples.get(role, "DEMO MODE: no external AI provider was called.")

    async def close(self) -> None:
        for client in self._clients.values():
            await client.close()
