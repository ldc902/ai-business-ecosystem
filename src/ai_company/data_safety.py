from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence


_MAX_OBJECTIVE_CHARS = 5_000
_MAX_CONSTRAINTS = 20
_MAX_CONSTRAINT_CHARS = 500

_EMAIL = re.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]{1,64}"
    r"@[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?![A-Za-z0-9.-])"
)
_VIETNAM_PHONE = re.compile(
    r"(?<![A-Za-z0-9])(?:\+?84|0)(?:[ .()\-]?\d){8,10}(?!\d)"
)
_BEARER_SECRET = re.compile(
    r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{12,}"
)
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(?:(?:openai|deepseek|groq|github|aws|database|db|private)[_ -]?)?"
    r"(?:api[_ -]?key|access[_ -]?token|refresh[_ -]?token|"
    r"secret[_ -]?access[_ -]?key|client[_ -]?secret|secret|"
    r"password|passwd|authorization|token|database[_ -]?url|private[_ -]?key)\b"
    r"\s*[:=]\s*[\"']?[^\s,;]{6,}"
)
_KNOWN_SECRET_PREFIX = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|"
    r"gh[pousr]_[A-Za-z0-9_]{20,}|"
    r"github_pat_[A-Za-z0-9_]{20,}|"
    r"AKIA[A-Z0-9]{16})\b"
)
_NATIONAL_ID_CONTEXT = re.compile(
    r"(?i)\b(?:cccd|cmnd|national\s+id|identity\s+number|passport(?:\s+number)?)"
    r"\s*(?:no\.?|number|#|:)?\s*[A-Z0-9]{8,15}\b"
)
_BARE_TWELVE_DIGIT_ID = re.compile(r"(?<!\d)\d{12}(?!\d)")
_BANK_ACCOUNT_CONTEXT = re.compile(
    r"(?i)\b(?:bank\s+account|account\s+(?:number|no\.?)|stk|"
    r"so\s+tai\s+khoan|số\s+tài\s+khoản)\s*[:#-]?\s*\d{8,18}\b"
)
_CARD_CANDIDATE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")


class DataSafetyError(RuntimeError):
    """Base class for fail-closed model data-sharing policy errors."""


class LiveModelDataSharingDisabled(DataSafetyError):
    """The operator has not explicitly enabled external model data sharing."""

    code = "live_model_data_sharing_disabled"

    def __init__(self) -> None:
        super().__init__(self.code)


class SensitiveDataDetected(DataSafetyError):
    """Sensitive identifiers were detected and live provider transmission is blocked."""

    code = "sensitive_input_blocked"

    def __init__(self, categories: Sequence[str]) -> None:
        self.categories = tuple(sorted(set(categories)))
        super().__init__(self.code)


@dataclass(frozen=True)
class SafeTaskInput:
    objective: str
    constraints: tuple[str, ...]
    data_categories: tuple[str, ...]
    redacted_counts: dict[str, int]
    demo_mode: bool


def _passes_luhn(value: str) -> bool:
    digits = [int(char) for char in value if char.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    parity = len(digits) % 2
    for index, digit in enumerate(digits):
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def _redact(text: str) -> tuple[str, dict[str, int]]:
    counts: dict[str, int] = {}

    def replace_pattern(
        value: str,
        pattern: re.Pattern[str],
        category: str,
        replacement: str,
    ) -> str:
        def substitute(_match: re.Match[str]) -> str:
            counts[category] = counts.get(category, 0) + 1
            return replacement

        return pattern.sub(substitute, value)

    value = text
    value = replace_pattern(
        value,
        _BEARER_SECRET,
        "credentials",
        "[REDACTED_CREDENTIAL]",
    )
    value = replace_pattern(
        value,
        _SECRET_ASSIGNMENT,
        "credentials",
        "[REDACTED_CREDENTIAL]",
    )
    value = replace_pattern(
        value,
        _KNOWN_SECRET_PREFIX,
        "credentials",
        "[REDACTED_CREDENTIAL]",
    )
    value = replace_pattern(
        value,
        _EMAIL,
        "personal_data",
        "[REDACTED_EMAIL]",
    )
    value = replace_pattern(
        value,
        _BANK_ACCOUNT_CONTEXT,
        "financial_identifiers",
        "[REDACTED_BANK_ACCOUNT]",
    )
    value = replace_pattern(
        value,
        _VIETNAM_PHONE,
        "personal_data",
        "[REDACTED_PHONE]",
    )
    value = replace_pattern(
        value,
        _NATIONAL_ID_CONTEXT,
        "personal_data",
        "[REDACTED_IDENTITY_NUMBER]",
    )
    value = replace_pattern(
        value,
        _BARE_TWELVE_DIGIT_ID,
        "personal_data",
        "[REDACTED_IDENTITY_NUMBER]",
    )

    def replace_card(match: re.Match[str]) -> str:
        candidate = match.group(0)
        if _passes_luhn(candidate):
            counts["financial_identifiers"] = (
                counts.get("financial_identifiers", 0) + 1
            )
            return "[REDACTED_CARD_NUMBER]"
        return candidate

    value = _CARD_CANDIDATE.sub(replace_card, value)
    return value, counts


def prepare_task_input(
    objective: str,
    constraints: Sequence[str],
    *,
    demo_mode: bool,
    allow_live_model_data_sharing: bool,
) -> SafeTaskInput:
    """Classify and redact task text before it is persisted or sent to a provider.

    Live mode requires an explicit global operator opt-in. Detected personal,
    credential, and financial identifiers remain blocked even after that opt-in.
    Demo mode stores only redacted text and never makes an external provider call.
    """
    if not isinstance(demo_mode, bool) or not isinstance(allow_live_model_data_sharing, bool):
        raise ValueError("data-sharing mode flags must be booleans.")
    if not isinstance(objective, str):
        raise ValueError("objective must be a string.")
    if not objective.strip() or len(objective) > _MAX_OBJECTIVE_CHARS:
        raise ValueError("objective must contain 1-5000 characters.")
    if isinstance(constraints, (str, bytes)) or not isinstance(constraints, Sequence):
        raise ValueError("constraints must be a sequence of strings.")
    if len(constraints) > _MAX_CONSTRAINTS:
        raise ValueError(f"constraints cannot contain more than {_MAX_CONSTRAINTS} items.")
    if any(
        not isinstance(item, str) or not item.strip() or len(item) > _MAX_CONSTRAINT_CHARS
        for item in constraints
    ):
        raise ValueError("each constraint must contain 1-500 characters.")

    if not demo_mode and not allow_live_model_data_sharing:
        raise LiveModelDataSharingDisabled()

    safe_objective, objective_counts = _redact(objective)
    safe_constraints: list[str] = []
    combined_counts = dict(objective_counts)
    for constraint in constraints:
        safe_constraint, constraint_counts = _redact(constraint)
        safe_constraints.append(safe_constraint)
        for category, count in constraint_counts.items():
            combined_counts[category] = combined_counts.get(category, 0) + count

    categories = tuple(sorted(combined_counts))
    if not demo_mode and categories:
        raise SensitiveDataDetected(categories)

    if not categories:
        categories = ("general_business_context",)

    return SafeTaskInput(
        objective=safe_objective,
        constraints=tuple(safe_constraints),
        data_categories=categories,
        redacted_counts=combined_counts,
        demo_mode=demo_mode,
    )



def assert_safe_provider_egress(text: str) -> None:
    """Block a prompt or model response containing detectable sensitive identifiers.

    The content itself is never included in the raised exception. This check is a
    best-effort pattern scan, not a complete DLP classifier.
    """
    if not isinstance(text, str):
        raise ValueError("provider text must be a string.")
    _sanitized, counts = _redact(text)
    if counts:
        raise SensitiveDataDetected(tuple(counts))
