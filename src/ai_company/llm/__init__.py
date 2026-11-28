"""Provider-independent model integration contracts and adapters."""

from .contracts import (
    GenerationRequest,
    GenerationResponse,
    ModelProvider,
    ProviderError,
    TokenUsage,
)
from .openai_responses import OpenAIResponsesProvider
from .spend import DenyAllProviderSpendGate, SpendGuardedProvider, SpendReservation

__all__ = [
    "DenyAllProviderSpendGate",
    "GenerationRequest",
    "GenerationResponse",
    "ModelProvider",
    "OpenAIResponsesProvider",
    "ProviderError",
    "SpendGuardedProvider",
    "SpendReservation",
    "TokenUsage",
]
