from email.message import Message
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


VERIFIER_PATH = Path(__file__).parents[1] / "scripts" / "verify_screening_deployment.py"
SPEC = spec_from_file_location("verify_screening_deployment", VERIFIER_PATH)
assert SPEC is not None and SPEC.loader is not None
VERIFIER = module_from_spec(SPEC)
SPEC.loader.exec_module(VERIFIER)
verify_deployment = VERIFIER.verify_deployment


class FakeResponse:
    def __init__(self, url: str, status: int, body: bytes, headers: dict[str, str]):
        self._url = url
        self._status = status
        self._body = body
        self.headers = Message()
        for key, value in headers.items():
            self.headers[key] = value

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def geturl(self):
        return self._url

    def getcode(self):
        return self._status

    def read(self, _size=-1):
        return self._body


def _headers(content_type="text/html; charset=utf-8"):
    return {
        "Content-Type": content_type,
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "X-Robots-Tag": "noindex, nofollow",
        "Cache-Control": "no-store",
        "Content-Security-Policy": (
            "default-src 'none'; base-uri 'none'; form-action 'none'; "
            "frame-ancestors 'none'; connect-src 'none'"
        ),
    }


def test_live_verifier_accepts_secure_static_site(monkeypatch):
    landing = "Trao đổi về quy trình quyết toán TikTok Shop connect-src 'none' form-action 'none'".encode("utf-8")
    robots = b"User-agent: *\\nAllow: /\\n"
    calls = []

    def fake_urlopen(request, timeout):
        calls.append((request.full_url, timeout))
        if request.full_url.endswith("/robots.txt"):
            return FakeResponse(request.full_url, 200, robots, _headers("text/plain"))
        return FakeResponse(request.full_url, 200, landing, _headers())

    monkeypatch.setattr(VERIFIER, "urlopen", fake_urlopen)
    assert verify_deployment("https://screening.example.pages.dev") == []
    assert len(calls) == 2


def test_live_verifier_rejects_missing_headers_and_wildcard_cors(monkeypatch):
    landing = "Trao đổi về quy trình quyết toán TikTok Shop connect-src 'none' form-action 'none'".encode("utf-8")
    headers = _headers()
    headers["Access-Control-Allow-Origin"] = "*"
    headers["X-Frame-Options"] = "SAMEORIGIN"

    def fake_urlopen(request, timeout):
        if request.full_url.endswith("/robots.txt"):
            return FakeResponse(request.full_url, 200, b"User-agent: *\\nAllow: /", _headers("text/plain"))
        return FakeResponse(request.full_url, 200, landing, headers)

    monkeypatch.setattr(VERIFIER, "urlopen", fake_urlopen)
    problems = verify_deployment("https://screening.example.pages.dev")
    assert any("x-frame-options" in item for item in problems)
    assert any("Access-Control-Allow-Origin" in item for item in problems)


def test_live_verifier_rejects_non_https_before_network(monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("Network must not be called for a non-HTTPS URL.")

    monkeypatch.setattr(VERIFIER, "urlopen", forbidden)
    problems = verify_deployment("http://screening.example.pages.dev")
    assert problems == ["The deployment URL must be an absolute HTTPS URL."]
