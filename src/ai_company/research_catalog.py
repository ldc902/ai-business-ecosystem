from __future__ import annotations

import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping
from urllib.parse import urlsplit


_SOURCE_ID = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
_MIN_REFRESH_SECONDS = 24 * 60 * 60
_MAX_REFRESH_SECONDS = 31 * 24 * 60 * 60


@dataclass(frozen=True)
class ResearchSource:
    """Reviewed public source definition; task payloads refer to source_id only."""

    source_id: str
    display_name: str
    url: str
    source_host: str
    source_class: str
    research_purpose: str
    refresh_interval_seconds: int
    initial_delay_seconds: int

    def __post_init__(self) -> None:
        if not isinstance(self.source_id, str) or not _SOURCE_ID.fullmatch(self.source_id):
            raise ValueError("source_id must be a lowercase identifier.")
        if not isinstance(self.display_name, str) or not 1 <= len(self.display_name) <= 160:
            raise ValueError("display_name must contain 1-160 characters.")
        if not isinstance(self.url, str) or len(self.url) > 2048:
            raise ValueError("url is invalid.")
        parsed = urlsplit(self.url)
        host = (parsed.hostname or "").lower().rstrip(".")
        if (
            parsed.scheme != "https"
            or not host
            or parsed.username is not None
            or parsed.password is not None
            or parsed.fragment
            or parsed.port not in (None, 443)
            or parsed.query == ""
            and not parsed.path.startswith("/")
            or host != self.source_host
        ):
            raise ValueError("source URL must be HTTPS and match the exact source_host.")
        if self.source_class not in {
            "official_platform_documentation",
            "government_publication",
            "competitor_vendor_page",
        }:
            raise ValueError("source_class is not an approved research source class.")
        if not isinstance(self.research_purpose, str) or not 1 <= len(self.research_purpose) <= 500:
            raise ValueError("research_purpose must contain 1-500 characters.")
        if (
            isinstance(self.refresh_interval_seconds, bool)
            or not isinstance(self.refresh_interval_seconds, int)
            or not _MIN_REFRESH_SECONDS <= self.refresh_interval_seconds <= _MAX_REFRESH_SECONDS
        ):
            raise ValueError("refresh_interval_seconds must be between 1 and 31 days.")
        if (
            isinstance(self.initial_delay_seconds, bool)
            or not isinstance(self.initial_delay_seconds, int)
            or not 0 <= self.initial_delay_seconds <= self.refresh_interval_seconds
        ):
            raise ValueError("initial_delay_seconds must be between zero and the refresh interval.")


# Sources were already reviewed for the Stage 01 Vietnam marketplace opportunity memo.
# URLs are fixed in code; queue payloads can never supply a URL or hostname.
SOURCE_CATALOG: tuple[ResearchSource, ...] = (
    ResearchSource(
        source_id="tiktok_settled_transactions",
        display_name="TikTok Shop Vietnam — settled transaction exports",
        url="https://seller-vn.tiktok.com/university/essay?knowledge_id=2824323762210561&lang=en",
        source_host="seller-vn.tiktok.com",
        source_class="official_platform_documentation",
        research_purpose="Understand Seller Center settled transaction exports and Fees Explanation.",
        refresh_interval_seconds=7 * 24 * 60 * 60,
        initial_delay_seconds=60 * 60,
    ),
    ResearchSource(
        source_id="tiktok_transaction_fee_policy",
        display_name="TikTok Shop Vietnam — transaction fee guide",
        url="https://seller-vn.tiktok.com/university/essay?knowledge_id=753295858337537&lang=en",
        source_host="seller-vn.tiktok.com",
        source_class="official_platform_documentation",
        research_purpose="Track the official Vietnam transaction-fee policy and eligibility conditions.",
        refresh_interval_seconds=7 * 24 * 60 * 60,
        initial_delay_seconds=7 * 60 * 60,
    ),
    ResearchSource(
        source_id="tiktok_platform_commission",
        display_name="TikTok Shop — platform commission fee guide",
        url="https://seller-vn.tiktok.com/university/essay?knowledge_id=10020195&lang=en",
        source_host="seller-vn.tiktok.com",
        source_class="official_platform_documentation",
        research_purpose="Track official category-dependent platform commission rules.",
        refresh_interval_seconds=7 * 24 * 60 * 60,
        initial_delay_seconds=13 * 60 * 60,
    ),
    ResearchSource(
        source_id="tiktok_seller_fees_overview",
        display_name="TikTok Shop — seller fees overview",
        url="https://seller-vn.tiktok.com/university/essay?knowledge_id=8858869405370113&lang=en",
        source_host="seller-vn.tiktok.com",
        source_class="official_platform_documentation",
        research_purpose="Track official fee families and fee explanations relevant to sellers.",
        refresh_interval_seconds=7 * 24 * 60 * 60,
        initial_delay_seconds=19 * 60 * 60,
    ),
    ResearchSource(
        source_id="vietnam_competition_commission_seller_fees",
        display_name="Vietnam Competition Commission — marketplace seller fee concerns",
        url=(
            "https://en.vcc.gov.vn/default.aspx"
            "?category_id=3e729e1f-c11c-41a1-abd6-783934675014"
            "&do=detail"
            "&id=2727f054-0e3b-45d8-817f-c50ff22ad596"
            "&page=news"
        ),
        source_host="en.vcc.gov.vn",
        source_class="government_publication",
        research_purpose="Track government-published context on seller concerns about marketplace fees.",
        refresh_interval_seconds=14 * 24 * 60 * 60,
        initial_delay_seconds=24 * 60 * 60,
    ),
    ResearchSource(
        source_id="fiona_public_product_page",
        display_name="Fiona AI — public product and pricing page",
        url="https://fiona.id.vn/",
        source_host="fiona.id.vn",
        source_class="competitor_vendor_page",
        research_purpose="Track the vendor's public claims about product scope and pricing; not independent validation.",
        refresh_interval_seconds=7 * 24 * 60 * 60,
        initial_delay_seconds=48 * 60 * 60,
    ),
)

if len({source.source_id for source in SOURCE_CATALOG}) != len(SOURCE_CATALOG):
    raise RuntimeError("Research source catalog contains duplicate source IDs.")
if len({source.url for source in SOURCE_CATALOG}) != len(SOURCE_CATALOG):
    raise RuntimeError("Research source catalog contains duplicate URLs.")

SOURCE_BY_ID: Mapping[str, ResearchSource] = MappingProxyType(
    {source.source_id: source for source in SOURCE_CATALOG}
)
ALLOWED_RESEARCH_HOSTS: tuple[str, ...] = tuple(
    sorted({source.source_host for source in SOURCE_CATALOG})
)
ALLOWED_RESEARCH_URLS: tuple[str, ...] = tuple(
    sorted(source.url for source in SOURCE_CATALOG)
)
