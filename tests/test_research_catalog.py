import pytest

from ai_company.research_catalog import (
    ALLOWED_RESEARCH_HOSTS,
    ALLOWED_RESEARCH_URLS,
    SOURCE_BY_ID,
    SOURCE_CATALOG,
)
from ai_company.source_evidence import SourcePolicy


def test_research_catalog_contains_only_fixed_public_https_sources():
    assert len(SOURCE_CATALOG) == 6
    assert len(SOURCE_BY_ID) == len(SOURCE_CATALOG)
    assert len(ALLOWED_RESEARCH_URLS) == len(SOURCE_CATALOG)

    for source in SOURCE_CATALOG:
        assert source.source_id in SOURCE_BY_ID
        assert source.url.startswith("https://")
        assert source.source_host in ALLOWED_RESEARCH_HOSTS
        assert source.source_class in {
            "official_platform_documentation",
            "government_publication",
            "competitor_vendor_page",
        }
        assert source.refresh_interval_seconds >= 24 * 60 * 60
        assert source.initial_delay_seconds <= source.refresh_interval_seconds


def test_catalog_urls_construct_a_strict_source_policy():
    policy = SourcePolicy(
        allowed_hosts=ALLOWED_RESEARCH_HOSTS,
        allowed_urls=ALLOWED_RESEARCH_URLS,
    )
    assert policy.allowed_hosts == tuple(sorted(ALLOWED_RESEARCH_HOSTS))
    assert policy.allowed_urls == tuple(sorted(ALLOWED_RESEARCH_URLS))


def test_catalog_source_mapping_is_immutable():
    with pytest.raises(TypeError):
        SOURCE_BY_ID["unreviewed_source"] = SOURCE_CATALOG[0]


def test_tiktok_sources_are_staggered_to_avoid_a_startup_burst():
    tiktok = [
        source
        for source in SOURCE_CATALOG
        if source.source_host == "seller-vn.tiktok.com"
    ]
    offsets = sorted(source.initial_delay_seconds for source in tiktok)

    assert len(tiktok) == 4
    assert offsets == [3600, 7 * 3600, 13 * 3600, 19 * 3600]
