"""Provider-independent model integration contracts and adapters."""

from .contracts import (
    GenerationRequest,
    GenerationResponse,
    ModelProvider,
    ProviderError,
    TokenUsage,
)
from .openai_responses import OpenAIResponsesProvider
from .provider_observations import (
    OpenAIAPISource,
    ProviderObservationComparability,
    ProviderObservationComparisonReason,
    assess_provider_observation_comparability,
)
from .deepseek_balance import (
    DeepSeekAccountBalanceJournal,
    DeepSeekAccountBalanceObservation,
    DeepSeekBalanceConflict,
    DeepSeekBalanceCurrency,
    DeepSeekBalanceError,
    DeepSeekBalanceInfo,
    parse_deepseek_balance_response,
)
from .groq_metrics import (
    GroqMetricKind,
    GroqMetricName,
    GroqMetricSample,
    GroqMetricSeriesObservation,
    GroqMetricsError,
    GroqMetricsQueryRange,
    parse_groq_query_range_response,
)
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
    "OpenAIAPISource",
    "ProviderObservationComparability",
    "ProviderObservationComparisonReason",
    "assess_provider_observation_comparability",
    "DeepSeekAccountBalanceJournal",
    "DeepSeekAccountBalanceObservation",
    "DeepSeekBalanceConflict",
    "DeepSeekBalanceCurrency",
    "DeepSeekBalanceError",
    "DeepSeekBalanceInfo",
    "parse_deepseek_balance_response",
    "GroqMetricKind",
    "GroqMetricName",
    "GroqMetricSample",
    "GroqMetricSeriesObservation",
    "GroqMetricsError",
    "GroqMetricsQueryRange",
    "parse_groq_query_range_response",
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
