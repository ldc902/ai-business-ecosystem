from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable


# Deliberately conservative, common-pattern screening. This is not a complete PII
# classifier and must never be presented as proof that arbitrary text is non-sensitive.
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "email_address",
        re.compile(
            r"(?<![\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![\w-])",
            re.I,
        ),
    ),
    (
        "vietnamese_phone_number",
        re.compile(r"(?<!\d)(?:(?:\+?84)|0)(?:3|5|7|8|9)\d{8}(?!\d)"),
    ),
    (
        "credential_assignment",
        re.compile(
            r"(?<![A-Za-z0-9])(?:[A-Z][A-Z0-9]{1,24}[_-])?"
            r"(?:api[_ -]?key|secret[_ -]?key|client[_ -]?secret|"
            r"secret[_ -]?access[_ -]?key|private[_ -]?key|database[_ -]?url|"
            r"password|passwd|token|secret|authorization)"
            r"\s*[:=]\s*[\"']?[A-Za-z0-9._~+/=-]{8,}",
            re.I,
        ),
    ),
    (
        "bearer_credential",
        re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]{16,}", re.I),
    ),
    (
        "known_secret_prefix",
        re.compile(
            r"\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|"
            r"AIza[A-Za-z0-9_-]{30,}|AKIA[A-Z0-9]{16})\b"
        ),
    ),
    (
        "identity_document_number",
        re.compile(
            r"\b(?:CCCD|CMND|citizen(?:ship)?\s+ID|passport(?:\s+(?:no|number))?)"
            r"\s*(?:number|no\.?|#|:)?\s*\d{8,12}\b",
            re.I,
        ),
    ),
    (
        "bank_account_number",
        re.compile(
            r"(?i)\b(?:bank\s+)?(?:account|acct)\s*(?:number|no\.?|#|:)?\s*\d{6,20}\b"
            r"|\b(?:stk|số\s+tài\s+khoản|so\s+tai\s+khoan)\s*[:#-]?\s*\d{6,20}\b"
        ),
    ),
    (
        "payment_card_number",
        re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)"),
    ),
)


# Canonical UUIDs are identifiers, not payment-card candidates. The card pattern
# accepts hyphens as separators, so a rare Luhn-valid digit subsequence inside a
# UUID must be excluded explicitly.
_UUID_IDENTIFIER = re.compile(
    r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-"
    r"[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}(?![0-9A-Fa-f])"
)

# Canonical lower-case Git SHA-1 / SHA-256 values are opaque source identifiers.
# Decimal runs inside these digests can coincidentally resemble phone/card numbers.
# Require at least one hexadecimal letter so long plain numeric values are not exempt.
_HEX_DIGEST_IDENTIFIER = re.compile(
    r"(?<![0-9A-Fa-f])(?=[0-9a-f]*[a-f])"
    r"(?:[0-9a-f]{40}|[0-9a-f]{64})(?![0-9A-Fa-f])"
)


@dataclass(frozen=True)
class ProviderDataInspection:
    allowed: bool
    finding_counts: dict[str, int]

    @property
    def categories(self) -> tuple[str, ...]:
        return tuple(sorted(self.finding_counts))


class ProviderDataPolicyError(ValueError):
    """Raised when text must not be persisted or forwarded to a model provider."""

    def __init__(self, categories: Iterable[str]) -> None:
        self.categories = tuple(sorted(set(categories)))
        # Never put the matched value or surrounding text in the exception.
        detail = ", ".join(self.categories) or "unclassified_policy_violation"
        super().__init__(f"Provider data policy blocked content categories: {detail}")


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


def inspect_provider_texts(texts: Iterable[str]) -> ProviderDataInspection:
    """Inspect text for common high-risk patterns without returning matched values."""
    if isinstance(texts, (str, bytes)):
        raise TypeError("texts must be an iterable of separate strings.")
    counts = {name: 0 for name, _pattern in _PATTERNS}
    for text in texts:
        if not isinstance(text, str):
            raise TypeError("Every inspected text value must be a string.")
        if len(text) > 20_000:
            raise ValueError("Inspected text exceeds the 20,000-character policy limit.")
        # Identifiers are allowed to contain digit runs that coincidentally match a
        # phone or card pattern. Exclude matches wholly contained in canonical UUIDs;
        # do not suppress nearby real phone numbers or payment-card candidates.
        uuid_spans = tuple(
            match.span() for match in _UUID_IDENTIFIER.finditer(text)
        )
        digest_spans = tuple(
            match.span() for match in _HEX_DIGEST_IDENTIFIER.finditer(text)
        )
        for name, pattern in _PATTERNS:
            if name == "payment_card_number":
                counts[name] += sum(
                    1
                    for match in pattern.finditer(text)
                    if not any(
                        match.start() < excluded_end and excluded_start < match.end()
                        for excluded_start, excluded_end in (*uuid_spans, *digest_spans)
                    )
                    and _passes_luhn(match.group(0))
                )
            elif name == "vietnamese_phone_number":
                counts[name] += sum(
                    1
                    for match in pattern.finditer(text)
                    if not any(
                        excluded_start <= match.start() and match.end() <= excluded_end
                        for excluded_start, excluded_end in (*uuid_spans, *digest_spans)
                    )
                )
            else:
                counts[name] += sum(1 for _match in pattern.finditer(text))
    found = {name: count for name, count in counts.items() if count}
    return ProviderDataInspection(allowed=not found, finding_counts=found)


def require_provider_safe_texts(texts: Iterable[str]) -> ProviderDataInspection:
    inspection = inspect_provider_texts(texts)
    if not inspection.allowed:
        raise ProviderDataPolicyError(inspection.categories)
    return inspection


def validate_review_data_policy(
    objective: str,
    constraints: Iterable[str],
    *,
    demo_mode: bool,
    data_scope: str,
    provider_sharing_consent: bool,
) -> ProviderDataInspection:
    """Fail closed before task persistence or provider calls.

    Demo mode never transmits to a provider, but common secrets/PII are still rejected
    before the request is persisted locally. Live mode requires both an explicit public
    business-information classification and an explicit provider-sharing consent flag.
    """
    if not isinstance(objective, str):
        raise TypeError("objective must be a string.")
    if isinstance(constraints, (str, bytes)):
        raise TypeError("constraints must be a sequence of strings.")
    if not isinstance(demo_mode, bool):
        raise TypeError("demo_mode must be a boolean.")
    if not isinstance(data_scope, str) or data_scope not in {
        "unclassified",
        "public_business_information",
        "confidential",
        "personal_or_sensitive",
    }:
        raise ValueError("data_scope is not supported.")
    if not isinstance(provider_sharing_consent, bool):
        raise TypeError("provider_sharing_consent must be a boolean.")

    inspection = require_provider_safe_texts([objective, *constraints])
    if not demo_mode:
        if data_scope != "public_business_information":
            raise ProviderDataPolicyError(("public_data_attestation_required",))
        if not provider_sharing_consent:
            raise ProviderDataPolicyError(("provider_sharing_consent_required",))
    return inspection
