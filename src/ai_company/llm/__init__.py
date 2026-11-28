"""Provider-independent model integration contracts and adapters."""

from .contracts import (
    GenerationRequest,
    GenerationResponse,
    ModelProvider,
    ProviderError,
    TokenUsage,
)
from .openai_responses import OpenAIResponsesProvider
from .data_sharing import (
    DataSharePermit,
    DenyAllProviderDataSharingGate,
    ProviderDataSharingAdmin,
    ProviderDataSharingExecutor,
    ProviderDataSharingLedger,
    payload_fingerprint,
)
from .spend import DenyAllProviderSpendGate, SpendGuardedProvider, SpendReservation
from .spend_ledger import (
    ProviderSpendAdmin,
    ProviderSpendExecutor,
    ProviderSpendLedger,
    ProviderBudgetExceeded,
    RateCardUnavailable,
    SpendLimitMissing,
)

__all__ = [
    "DenyAllProviderSpendGate",
    "DataSharePermit",
    "DenyAllProviderDataSharingGate",
    "ProviderDataSharingAdmin",
    "ProviderDataSharingExecutor",
    "ProviderDataSharingLedger",
    "payload_fingerprint",
    "GenerationRequest",
    "GenerationResponse",
    "ModelProvider",
    "OpenAIResponsesProvider",
    "ProviderBudgetExceeded",
    "ProviderSpendAdmin",
    "ProviderSpendExecutor",
    "ProviderSpendLedger",
    "RateCardUnavailable",
    "SpendLimitMissing",
    "ProviderError",
    "SpendGuardedProvider",
    "SpendReservation",
    "TokenUsage",
]
