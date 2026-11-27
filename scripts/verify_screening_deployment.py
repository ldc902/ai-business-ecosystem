#!/usr/bin/env python3
"""Check a deployed TikTok Shop screening page before sharing its URL."""

from __future__ import annotations

import argparse
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen


MAX_HTML_BYTES = 250_000
USER_AGENT = "SellerScreeningDeploymentCheck/1.0"
REQUIRED_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "deny",
    "referrer-policy": "no-referrer",
    "x-robots-tag": "noindex, nofollow",
    "cache-control": "no-store",
}
REQUIRED_CSP_DIRECTIVES = (
    "default-src 'none'",
    "connect-src 'none'",
    "form-action 'none'",
    "frame-ancestors 'none'",
)


def _read_https(url: str, timeout: float):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("The deployment URL must be an absolute HTTPS URL.")
    if parsed.username or parsed.password:
        raise ValueError("Credentials must not be embedded in the URL.")

    request = Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain;q=0.9"},
    )
    try:
        response = urlopen(request, timeout=timeout)
    except HTTPError as exc:
        raise RuntimeError(f"HTTP request failed with status {exc.code}.") from exc
    except URLError as exc:
        raise RuntimeError(f"Unable to reach the host: {exc.reason}") from exc

    with response:
        final_url = response.geturl()
        final = urlsplit(final_url)
        if final.scheme != "https":
            raise RuntimeError("The site redirected away from HTTPS.")
        if final.hostname != parsed.hostname:
            raise RuntimeError("The site redirected to a different hostname.")
        status = response.getcode()
        body = response.read(MAX_HTML_BYTES + 1)
        headers = {key.lower(): value.strip() for key, value in response.headers.items()}
    if len(body) > MAX_HTML_BYTES:
        raise RuntimeError("The page is unexpectedly large; refusing to inspect it.")
    return status, body, headers


def verify_deployment(url: str, timeout: float = 15.0) -> list[str]:
    """Return a list of deployment problems; an empty list means checks passed."""
    problems: list[str] = []
    try:
        status, body, headers = _read_https(url, timeout)
    except (ValueError, RuntimeError) as exc:
        return [str(exc)]

    if status != 200:
        problems.append(f"Landing page returned HTTP {status}, expected 200.")

    content_type = headers.get("content-type", "").lower()
    if "text/html" not in content_type:
        problems.append("Landing page Content-Type is not text/html.")

    for name, expected in REQUIRED_HEADERS.items():
        actual = headers.get(name, "")
        if actual.lower() != expected:
            problems.append(f"Missing or incorrect response header: {name}.")

    csp = headers.get("content-security-policy", "").lower()
    for directive in REQUIRED_CSP_DIRECTIVES:
        if directive not in csp:
            problems.append(f"Content-Security-Policy is missing: {directive}.")
    if "access-control-allow-origin" in headers:
        problems.append("Access-Control-Allow-Origin is present; expected it to be removed.")

    html = body.decode("utf-8", errors="replace")
    for marker in ("Trao đổi về quy trình quyết toán TikTok Shop", "connect-src 'none'", "form-action 'none'"):
        if marker not in html:
            problems.append(f"Landing page is missing expected content: {marker}.")

    robots_url = urljoin(url.rstrip("/") + "/", "robots.txt")
    try:
        robots_status, robots_body, robots_headers = _read_https(robots_url, timeout)
        if robots_status != 200:
            problems.append(f"robots.txt returned HTTP {robots_status}, expected 200.")
        if "text/plain" not in robots_headers.get("content-type", "").lower():
            problems.append("robots.txt Content-Type is not text/plain.")
        robots_text = robots_body.decode("utf-8", errors="replace")
        if "User-agent: *" not in robots_text or "Allow: /" not in robots_text:
            problems.append("robots.txt must permit crawling so the noindex response header can be read.")
        if "Disallow: /" in robots_text:
            problems.append("robots.txt blocks crawling and can prevent crawlers from seeing the noindex header.")
    except (ValueError, RuntimeError) as exc:
        problems.append(f"Unable to verify robots.txt: {exc}")

    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="Deployed HTTPS URL, e.g. https://example.pages.dev")
    parser.add_argument("--timeout", type=float, default=15.0, help="Per-request timeout in seconds")
    args = parser.parse_args()

    if not 1.0 <= args.timeout <= 60.0:
        parser.error("--timeout must be between 1 and 60 seconds")

    problems = verify_deployment(args.url, args.timeout)
    if problems:
        print("DEPLOYMENT CHECK FAILED")
        for problem in problems:
            print(f"- {problem}")
        return 1

    print("DEPLOYMENT CHECK PASSED")
    print("- HTTPS and same-host redirect")
    print("- HTML page, response security headers and restrictive CSP")
    print("- No wildcard CORS response header")
    print("- robots.txt is crawlable and X-Robots-Tag instructs crawlers not to index")
    print("This check does not assess hosting-provider access logs or legal compliance.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
