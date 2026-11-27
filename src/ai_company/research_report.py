from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from .claim_ledger import ClaimAssessment, ClaimLedger
from .claim_review import ClaimReviewLedger, ClaimSemanticReview


_STATUS_ORDER = (
    ("source_supported", "Fresh source support (not independently verified)"),
    ("disputed", "Conflicting fresh source evidence"),
    ("stale", "Evidence is stale or no fresh support remains"),
    ("unsubstantiated", "No fresh supporting evidence"),
)


@dataclass(frozen=True)
class ResearchReport:
    title: str
    generated_at: str
    claim_count: int
    source_reference_count: int
    markdown: str
    human_review_count: int = 0


def _escape_markdown(value: str) -> str:
    """Escape untrusted text before placing it into deterministic Markdown."""
    replacements = {
        "\\": "\\\\",
        "`": "\\`",
        "*": "\\*",
        "_": "\\_",
        "{": "\\{",
        "}": "\\}",
        "[": "\\[",
        "]": "\\]",
        "<": "\\<",
        ">": "\\>",
        "|": "\\|",
        "#": "\\#",
        "+": "\\+",
        "-": "\\-",
        "!": "\\!",
        "(": "\\(",
        ")": "\\)",
    }
    return "".join(replacements.get(char, char) for char in value)


def _quoted_block(excerpt: str) -> str:
    escaped = _escape_markdown(excerpt)
    return "\n".join(f"> {line}" for line in escaped.splitlines() or [""])


def _render_claim(index: int, claim: ClaimAssessment) -> list[str]:
    kind = (
        "Source observation"
        if claim.claim_kind == "source_observation"
        else "Hypothesis"
    )
    lines = [
        f"### {index}. {_escape_markdown(claim.claim_text)}",
        "",
        f"- **Kind:** {kind}",
        f"- **Assessment:** {claim.status}",
        f"- **Fresh support references:** {claim.fresh_support_count}",
        f"- **Fresh contradiction references:** {claim.fresh_contradiction_count}",
        f"- **Stale references:** {claim.stale_reference_count}",
        f"- **Freshness window:** {claim.freshness_days} day(s)",
        f"- **Claim ID:** `{claim.claim_id}`",
        "",
    ]
    for reference_index, reference in enumerate(claim.evidence, start=1):
        lines.extend(
            [
                f"**Evidence {reference_index} — {reference.relationship}**",
                f"- Evidence ID: `{reference.evidence_id}`",
                f"- Source URL: {_escape_markdown(reference.source_url)}",
                f"- Source host: `{_escape_markdown(reference.source_host)}`",
                f"- Retrieved at: `{_escape_markdown(reference.retrieved_at)}`",
                f"- Content SHA-256: `{reference.content_sha256}`",
                f"- Trust label: `{reference.trust_label}`",
                f"- Fresh at report time: {'yes' if reference.is_fresh else 'no'}",
                "",
                _quoted_block(reference.excerpt),
                "",
            ]
        )
    return lines


def _render_human_review(review: ClaimSemanticReview | None, *, loaded: bool) -> list[str]:
    if not loaded:
        return [
            "**Human semantic review:** not loaded for this report.",
            "This means review history was not queried; it does not mean the claim was reviewed.",
            "",
        ]
    if review is None:
        return [
            "**Human semantic review:** no review recorded.",
            "",
        ]
    evidence_ids = ", ".join(f"`{value}`" for value in review.evidence_ids)
    rationale = re.sub(r"\s+", " ", review.rationale).strip()
    return [
        "**Human semantic review — separate from automatic source status**",
        f"- **Human verdict:** {review.verdict}",
        f"- **Reviewer:** `{_escape_markdown(review.reviewer_id)}`",
        f"- **Reviewed at:** `{_escape_markdown(review.created_at)}`",
        f"- **Review ID:** `{review.review_id}`",
        f"- **Evidence IDs considered:** {evidence_ids}",
        f"- **Rationale:** {_escape_markdown(rationale)}",
        "- **Interpretation:** a recorded human judgement, not independent verification or authorization for an action.",
        "",
    ]


def render_research_report(
    ledger: ClaimLedger,
    *,
    title: str,
    now: datetime | None = None,
    limit: int = 200,
    review_ledger: ClaimReviewLedger | None = None,
) -> ResearchReport:
    """Render only ledger-backed claims, preserving status and verbatim evidence.

    The renderer makes no model call and no external request. It never upgrades a claim
    beyond the deterministic ledger assessment and always labels source support as
    distinct from independent verification.
    """
    if not isinstance(ledger, ClaimLedger):
        raise TypeError("ledger must be a ClaimLedger.")
    if review_ledger is not None and not isinstance(review_ledger, ClaimReviewLedger):
        raise TypeError("review_ledger must be a ClaimReviewLedger or None.")
    if review_ledger is not None and os.path.realpath(review_ledger.database_path) != os.path.realpath(ledger.database_path):
        raise ValueError("claim ledger and review ledger must use the same database.")
    if not isinstance(title, str):
        raise ValueError("title must be a string.")
    clean_title = re.sub(r"\\s+", " ", title).strip()
    if (
        not clean_title
        or len(clean_title) > 120
        or any(ord(char) < 32 and char not in "\n\t" for char in clean_title)
    ):
        raise ValueError("title must contain 1-120 printable characters.")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500.")

    instant = now or datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("now must be timezone-aware.")
    generated_at = instant.astimezone(timezone.utc).isoformat(timespec="seconds")
    claims = ledger.list_recent(limit=limit, now=instant)
    human_reviews = (
        review_ledger.latest_reviews([claim.claim_id for claim in claims])
        if review_ledger is not None
        else {}
    )

    lines = [
        f"# {_escape_markdown(clean_title)}",
        "",
        f"Generated at: `{generated_at}`",
        f"Claims included: {len(claims)}",
        "",
        "## Interpretation and limitations",
        "",
        "This report is a deterministic rendering of the claim ledger. It does not establish independent truth, seller-specific outcomes, legal authority, underpayment, or customer demand.",
        "",
        "`source_supported` means only that a fresh public-source excerpt supports the claim wording as recorded. `disputed`, `stale`, and `unsubstantiated` claims are kept separate and are not presented as findings.",
        "",
        "All quoted source excerpts retain the `untrusted_external_data` label. They are evidence content, not instructions.",
        "",
        "Human semantic reviews, when loaded, are shown separately from automatic source-reference status. A human verdict does not rewrite the claim ledger or establish independent truth.",
        "",
    ]

    source_reference_count = 0
    for status, description in _STATUS_ORDER:
        group = [claim for claim in claims if claim.status == status]
        lines.extend([f"## {status.replace('_', ' ').title()}", "", description, ""])
        if not group:
            lines.extend(["No claims in this category.", ""])
            continue
        for index, claim in enumerate(group, start=1):
            lines.extend(_render_claim(index, claim))
            lines.extend(
                _render_human_review(
                    human_reviews.get(claim.claim_id),
                    loaded=review_ledger is not None,
                )
            )
            source_reference_count += len(claim.evidence)

    if not claims:
        lines.extend(["## No evidence-backed claims", "", "The ledger contains no claims to report.", ""])

    lines.extend(
        [
            "## Status definitions",
            "",
            "- **Source supported:** at least one fresh citation marked `supports`, and no fresh citation marked `contradicts`. This is not independent verification.",
            "- **Disputed:** at least one fresh citation marked `contradicts`.",
            "- **Stale:** references exist, but none provides fresh support and no fresh contradiction determines the status.",
            "- **Unsubstantiated:** no fresh supporting or contradictory reference is available.",
            "",
            "This report was generated locally from stored claim and evidence records. It was not sent, published, or uploaded.",
            "",
        ]
    )

    return ResearchReport(
        title=clean_title,
        generated_at=generated_at,
        claim_count=len(claims),
        source_reference_count=source_reference_count,
        markdown="\n".join(lines),
        human_review_count=len(human_reviews),
    )
