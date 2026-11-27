from __future__ import annotations

from enum import StrEnum


class ActionClass(StrEnum):
    INTERNAL_ANALYSIS = "internal_analysis"
    INTERNAL_ARTIFACT = "internal_artifact"
    EXTERNAL_READ = "external_read"
    EXTERNAL_WRITE = "external_write"
    FINANCIAL = "financial"
    IDENTITY_OR_LEGAL = "identity_or_legal"
    SECURITY_SENSITIVE = "security_sensitive"


class ApprovalRequired(PermissionError):
    """Raised when an operation needs a human approval gate."""


# The initial runtime only supports internal analysis and artifacts.
# External actions are deliberately not wired to tools in this starter.
_AUTONOMOUSLY_ALLOWED = {
    ActionClass.INTERNAL_ANALYSIS,
    ActionClass.INTERNAL_ARTIFACT,
}


def authorize_action(action: ActionClass) -> None:
    """Allow only safe internal work; booleans are never valid approval evidence."""
    if action in _AUTONOMOUSLY_ALLOWED:
        return
    raise ApprovalRequired(
        f"Action '{action.value}' requires an exact, unexpired, single-purpose approval "
        "and budget reservation. A boolean flag or prompt statement is not authorization."
    )


def classify_action(action_name: str) -> ActionClass:
    """Map common action labels to conservative governance classes."""
    normalized = action_name.strip().lower().replace("-", "_")
    if normalized in {"research", "analyze", "summarize", "reason"}:
        return ActionClass.INTERNAL_ANALYSIS
    if normalized in {"write_report", "generate_code", "create_draft", "create_local_file"}:
        return ActionClass.INTERNAL_ARTIFACT
    if normalized in {
        "search_web", "read_repository", "read_public_data", "fetch_public_url",
        "fetch_public_source",
    }:
        return ActionClass.EXTERNAL_READ
    if normalized in {
        "publish", "publish_post", "send_email", "send_message", "send_dm",
        "create_account", "push_code", "modify_repository", "deploy",
    }:
        return ActionClass.EXTERNAL_WRITE
    if normalized in {
        "purchase", "purchase_service", "purchase_subscription", "buy_ads",
        "buy_api_credits", "pay", "pay_invoice", "refund", "transfer", "withdraw",
    }:
        return ActionClass.FINANCIAL
    if normalized in {"accept_terms", "sign_contract", "identity_verification", "register_company"}:
        return ActionClass.IDENTITY_OR_LEGAL
    return ActionClass.SECURITY_SENSITIVE
