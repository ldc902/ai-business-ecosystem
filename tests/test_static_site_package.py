from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_static_site_copy_matches_canonical_screening_form():
    canonical = ROOT / "tools" / "seller_screening_form_vi.html"
    deployed = ROOT / "site" / "index.html"
    assert canonical.is_file()
    assert deployed.is_file()
    assert deployed.read_bytes() == canonical.read_bytes()


def test_static_site_has_restrictive_host_headers_and_noindex():
    headers = (ROOT / "site" / "_headers").read_text(encoding="utf-8")
    robots = (ROOT / "site" / "robots.txt").read_text(encoding="utf-8")

    required = (
        "Access-Control-Allow-Origin",
        "X-Content-Type-Options: nosniff",
        "Referrer-Policy: no-referrer",
        "X-Frame-Options: DENY",
        "frame-ancestors 'none'",
        "connect-src 'none'",
        "form-action 'none'",
        "X-Robots-Tag: noindex, nofollow",
        "Cache-Control: no-store",
    )
    assert "! Access-Control-Allow-Origin" in headers
    for item in required[1:]:
        assert item in headers
    assert "Access-Control-Allow-Origin: *" not in headers
    assert "Disallow: /" in robots


def test_static_packaging_scripts_are_standard_library_only():
    build = (ROOT / "scripts" / "build_screening_site.py").read_text(encoding="utf-8")
    package = (ROOT / "scripts" / "package_screening_site.py").read_text(encoding="utf-8")
    assert "subprocess" not in build
    assert "requests" not in package
    assert "zipfile" in package
