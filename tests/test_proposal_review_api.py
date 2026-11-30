from dataclasses import replace
import hashlib
from pathlib import Path
import subprocess

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.development.contracts import DevelopmentTask
from ai_company.development.orchestrator import ProposedChange
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.proposal_artifacts import ProposalArtifactStore


OWNER_KEY = "proposal-review-owner-key-" + "x" * 40
APP_KEY = "ordinary-application-key"
SOURCE_SHA = "b" * 40
OBJECTIVE = "Prepare a bounded owner-only proposal preview."
CRITERIA = ("Proposal metadata is visible to the owner.",)
PATHS = ("src/app/*.py",)


def setup_review_api(
    monkeypatch,
    tmp_path,
    *,
    content="PRIVATE_PROPOSAL_CONTENT\n",
    source_sha=SOURCE_SHA,
    repository_checkouts=None,
):
    database = str(tmp_path / "proposal-review.sqlite3")
    registry = PortfolioRegistry(database)
    product = registry.register_product(
        product_id="review_product",
        name="Review Product",
        description="Synthetic product for owner proposal review tests.",
        repository_url="https://github.com/example/review-product",
        branch="main",
        lifecycle_status="development",
        base_sha="a" * 40,
        head_sha=source_sha,
        actor="test_operator",
    )
    work = registry.create_work_item(
        product_id=product["product_id"],
        objective=OBJECTIVE,
        acceptance_criteria=list(CRITERIA),
        path_allowlist=list(PATHS),
        idempotency_key="proposal-review:work-item",
        actor="test_operator",
    )
    work = registry.transition_work_item(
        work["work_item_id"],
        new_status="queued",
        actor="test_operator",
        reason="Queue owner proposal review fixture.",
    )
    work = registry.transition_work_item(
        work["work_item_id"],
        new_status="planning",
        actor="test_operator",
        reason="Begin owner proposal review fixture.",
    )
    store = ProposalArtifactStore(database)
    task = DevelopmentTask(
        task_id="review_impl",
        role="implementer",
        objective=OBJECTIVE,
        acceptance_criteria=CRITERIA,
        allowed_paths=PATHS,
    )
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    proposal = store.store_proposal(
        work_item_id=work["work_item_id"],
        source_branch="main",
        source_sha=source_sha,
        plan_id="review_plan",
        task=task,
        provider="local",
        model="synthetic",
        adapter_version="synthetic-no-provider-v1",
        prompt_sha256=hashlib.sha256(b"synthetic review prompt").hexdigest(),
        prompt_bytes=len(b"synthetic review prompt"),
        summary="A synthetic proposal for owner review.",
        changes=(ProposedChange(
            path="src/app/proposed.py",
            operation="create",
            content=content,
            content_sha256=digest,
        ),),
        actor="configured-owner",
        idempotency_key="proposal-review:artifact",
    )
    monkeypatch.setattr(api, "portfolio_registry", registry)
    monkeypatch.setattr(api, "proposal_artifact_store", store)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key=APP_KEY,
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id="configured-owner",
            demo_mode=True,
            embedded_worker_enabled=False,
            database_path=database,
            proposal_repository_checkouts=repository_checkouts or {},
        ),
    )
    return proposal, store


def owner_headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def test_proposal_review_routes_require_the_separate_owner_key(monkeypatch, tmp_path):
    setup_review_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        missing = client.get("/v1/owner/proposals")
        ordinary = client.get(
            "/v1/owner/proposals",
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )
        accepted = client.get("/v1/owner/proposals", headers=owner_headers())
        diff_missing_auth = client.get(
            "/v1/owner/proposals/00000000-0000-4000-8000-000000000001/diff"
        )
        diff_ordinary_auth = client.get(
            "/v1/owner/proposals/00000000-0000-4000-8000-000000000001/diff",
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )

    assert missing.status_code == 401
    assert ordinary.status_code == 401
    assert diff_missing_auth.status_code == diff_ordinary_auth.status_code == 401
    assert accepted.status_code == 200
    assert accepted.json()["count"] == 1


def test_owner_metadata_and_events_never_return_full_proposal_content(monkeypatch, tmp_path):
    proposal, _store = setup_review_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        listed = client.get("/v1/owner/proposals", headers=owner_headers())
        metadata = client.get(
            f"/v1/owner/proposals/{proposal['proposal_id']}",
            headers=owner_headers(),
        )
        events = client.get(
            f"/v1/owner/proposals/{proposal['proposal_id']}/events",
            headers=owner_headers(),
        )

    assert listed.status_code == metadata.status_code == events.status_code == 200
    body = metadata.json()
    assert body["artifact_sha256"] == proposal["artifact_sha256"]
    assert body["source_sha"] == SOURCE_SHA
    assert body["manifest"][0]["path"] == "src/app/proposed.py"
    assert "content" not in body and "content_json" not in body
    assert "PRIVATE_PROPOSAL_CONTENT" not in metadata.text
    assert events.json()["count"] == 1
    assert events.json()["events"][0]["event_type"] == "proposal_stored"


def test_owner_preview_is_read_only_and_strictly_bounded(monkeypatch, tmp_path):
    content = "A" * 4096
    proposal, _store = setup_review_api(monkeypatch, tmp_path, content=content)
    with TestClient(api.app) as client:
        preview = client.get(
            f"/v1/owner/proposals/{proposal['proposal_id']}/preview?max_bytes=128",
            headers=owner_headers(),
        )
        too_large = client.get(
            f"/v1/owner/proposals/{proposal['proposal_id']}/preview?max_bytes=65537",
            headers=owner_headers(),
        )
        metadata_after = client.get(
            f"/v1/owner/proposals/{proposal['proposal_id']}",
            headers=owner_headers(),
        )

    assert preview.status_code == 200
    assert preview.json()["returned_bytes"] == 128
    assert preview.json()["max_bytes"] == 128
    assert preview.json()["truncated"] is True
    assert preview.json()["files"][0]["preview"] == "A" * 128
    assert too_large.status_code == 422
    assert metadata_after.json()["artifact_sha256"] == proposal["artifact_sha256"]


def test_owner_review_returns_sanitized_not_found_and_validation_errors(monkeypatch, tmp_path):
    setup_review_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        missing = client.get(
            "/v1/owner/proposals/00000000-0000-4000-8000-000000000000",
            headers=owner_headers(),
        )
        invalid = client.get(
            "/v1/owner/proposals/not-a-proposal-id",
            headers=owner_headers(),
        )

    assert missing.status_code == 404
    assert missing.json() == {"detail": "Proposal was not found."}
    assert invalid.status_code == 422
    assert invalid.json() == {"detail": "Proposal identifier is invalid."}


def make_source_checkout(tmp_path: Path) -> tuple[Path, str]:
    checkout = tmp_path / "source-checkout"
    checkout.mkdir()
    subprocess.run(["git", "init", "-q", str(checkout)], check=True)
    subprocess.run(["git", "-C", str(checkout), "config", "user.name", "Test Owner"], check=True)
    subprocess.run(
        ["git", "-C", str(checkout), "config", "user.email", "owner@example.test"],
        check=True,
    )
    source_file = checkout / "src" / "app" / "existing.py"
    source_file.parent.mkdir(parents=True)
    source_file.write_text("EXISTING = True\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(checkout), "add", "src/app/existing.py"], check=True)
    subprocess.run(
        ["git", "-C", str(checkout), "commit", "-q", "-m", "source snapshot"],
        check=True,
    )
    sha = subprocess.run(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return checkout, sha


def test_owner_diff_route_returns_bounded_source_relative_diff_without_path_leakage(
    monkeypatch, tmp_path
):
    checkout, source_sha = make_source_checkout(tmp_path)
    proposal, _store = setup_review_api(
        monkeypatch,
        tmp_path,
        source_sha=source_sha,
        repository_checkouts={"https://github.com/example/review-product": str(checkout)},
    )

    with TestClient(api.app) as client:
        response = client.get(
            f"/v1/owner/proposals/{proposal['proposal_id']}/diff?max_bytes=128",
            headers=owner_headers(),
        )

    assert response.status_code == 200
    body = response.json()
    assert body["source_sha"] == source_sha
    assert body["artifact_sha256"] == proposal["artifact_sha256"]
    assert body["read_only"] is True
    assert body["returned_bytes"] <= 128
    assert "+PRIVATE_PROPOSAL_CONTENT" in body["files"][0]["patch"]
    assert str(checkout) not in response.text


def test_owner_diff_route_fails_closed_without_server_configured_checkout(monkeypatch, tmp_path):
    proposal, _store = setup_review_api(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        response = client.get(
            f"/v1/owner/proposals/{proposal['proposal_id']}/diff",
            headers=owner_headers(),
        )

    assert response.status_code == 503
    assert "Trusted source checkout is unavailable" in response.json()["detail"]
