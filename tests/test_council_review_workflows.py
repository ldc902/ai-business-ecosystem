from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
PINNED_ROLE_WORKFLOW_SHA = "0013fe04718c78e244319c2d5bff215ef7650922"
ROLES = ("architect", "reviewer", "test_engineer")


def test_role_workflows_are_exactly_the_three_gated_admission_contracts():
    for role in ROLES:
        path = WORKFLOWS / f"council-review-{role}.yml"
        content = path.read_text(encoding="utf-8")
        assert "on:\n  workflow_call:" in content
        assert "pull_request_number:" in content
        assert "type: number" in content
        assert f"REVIEW_ROLE: {role}" in content
        assert "id-token: write" in content
        assert "COUNCIL_REVIEW_WORKFLOWS_ENABLED == 'true'" in content
        assert "COUNCIL_REVIEW_API_URL != ''" in content
        assert "ai-business-ecosystem-council" in content
        assert "/v1/agent/council/reviews/pull-requests/" in content
        assert "model_execution_proven == false" in content
        assert "vote_authorized == false" in content
        assert "submit a vote" in content
        assert "pull_request_target" not in content
        assert "secrets." not in content


def test_dispatcher_uses_only_the_three_immutable_role_workflow_pins():
    path = WORKFLOWS / "council-review-dispatch.yml"
    content = path.read_text(encoding="utf-8")
    assert "on:\n  pull_request:" in content
    assert "pull_request_target" not in content
    assert "actions/checkout" not in content
    assert "secrets." not in content
    for role in ROLES:
        expected = (
            f"uses: ldc902/ai-business-ecosystem/"
            f".github/workflows/council-review-{role}.yml@{PINNED_ROLE_WORKFLOW_SHA}"
        )
        assert expected in content
        assert "pull_request_number: ${{ github.event.pull_request.number }}" in content
    assert content.count("id-token: write") == 3
    assert content.count("COUNCIL_REVIEW_WORKFLOWS_ENABLED == 'true'") == 3


def test_dispatcher_is_explicitly_non_authorizing():
    content = (WORKFLOWS / "council-review-dispatch.yml").read_text(encoding="utf-8")
    assert "no model execution or vote" in content.lower()
