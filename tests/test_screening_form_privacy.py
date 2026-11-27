from pathlib import Path
import re


def _screening_html() -> str:
    html_path = Path(__file__).parents[1] / "tools" / "seller_screening_form_vi.html"
    return html_path.read_text(encoding="utf-8")


def test_screening_form_is_self_contained_and_has_no_network_submission():
    html = _screening_html()

    assert "connect-src 'none'" in html
    assert "form-action 'none'" in html
    assert "fetch(" not in html.lower()
    assert "xmlhttprequest" not in html.lower()
    assert "sendbeacon" not in html.lower()
    assert "localstorage" not in html.lower()
    assert "sessionstorage" not in html.lower()
    assert not re.search(r"(?:src|href)=[\"']https?://", html, flags=re.IGNORECASE)
    assert "Không có ô nhập tên" in html
    assert "Không tải file lên biểu mẫu này" in html


def test_screening_form_has_all_required_questions_and_eligibility_rules():
    html = _screening_html()

    for name in ("shop", "active", "role", "finance", "orders", "category", "willing"):
        assert f'name="{name}"' in html
    assert '["OWNER", "DIRECT", "ASSIGNED"]' in html
    assert '["SELF", "TEAM"]' in html
    assert 'a.shop !== "Y"' in html
    assert 'a.active !== "Y"' in html
    assert 'a.willing !== "Y"' in html
    assert 'join("|")' in html
