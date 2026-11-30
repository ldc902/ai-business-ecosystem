from __future__ import annotations

import argparse
import json
from typing import Any

from ai_company.config import get_settings
from ai_company.portfolio_registry import PortfolioRegistry


REPOSITORY = "https://github.com/ldc902/ai-business-ecosystem"

# Snapshots are intentionally explicit. Re-run this script after reviewing PR heads;
# it is idempotent and refuses to overwrite an existing record with changed data.
PRODUCTS: tuple[dict[str, Any], ...] = (
    {
        "product_id": "csv_schema_guard",
        "name": "CSV Schema Guard — recurring export drift setup",
        "description": (
            "Existing local-first CSV schema comparison utility and productized setup offer. "
            "The first-sale package is on main; PR #108 is a separate customer-kit improvement."
        ),
        "repository_url": REPOSITORY,
        "branch": "main",
        "lifecycle_status": "pilot_ready",
        "platforms": ["windows", "macos", "linux"],
        "release_blockers": [
            "The offer remains unpublished and no customer demand has been validated.",
            "The owner must approve the listing, seller account, buyer communication, and any contract.",
            "PR #108 customer delivery-kit changes remain a separate unmerged candidate.",
        ],
        "base_sha": "b89d7702d79a8d066581e72b67483c7e21ea3fb1",
        "head_sha": "b89d7702d79a8d066581e72b67483c7e21ea3fb1",
    },
    {
        "product_id": "csv_quality_starter",
        "name": "CSV Quality Starter",
        "description": (
            "Local CSV profiling, cleanup, configurable validation, and privacy-minimized reports. "
            "PR #100 contains additional hardening that is not merged."
        ),
        "repository_url": REPOSITORY,
        "branch": "main",
        "lifecycle_status": "validation",
        "platforms": ["windows", "macos", "linux"],
        "release_blockers": [
            "PR #100 is draft/unmerged and its current full-source validation has not completed.",
            "The current offer and buyer demand remain unvalidated.",
        ],
        "base_sha": "b89d7702d79a8d066581e72b67483c7e21ea3fb1",
        "head_sha": "b89d7702d79a8d066581e72b67483c7e21ea3fb1",
    },
    {
        "product_id": "finance_ops_auditor",
        "name": "Finance Ops Exception Auditor",
        "description": (
            "Local-first invoice/payment export exception review and reconciliation workbook utility."
        ),
        "repository_url": REPOSITORY,
        "branch": "main",
        "lifecycle_status": "validation",
        "platforms": ["windows", "macos", "linux"],
        "release_blockers": [
            "No buyer validation or completed paid pilot is recorded.",
            "Customer records must remain local and outside GitHub or unapproved cloud providers.",
        ],
        "base_sha": "b89d7702d79a8d066581e72b67483c7e21ea3fb1",
        "head_sha": "b89d7702d79a8d066581e72b67483c7e21ea3fb1",
    },
    {
        "product_id": "creative_pack_workbench",
        "name": "Creative Pack Workbench",
        "description": (
            "Deterministic local creative-planning and still-image motion-graphics workbench; "
            "not a verified generative film/video service."
        ),
        "repository_url": REPOSITORY,
        "branch": "feature/stage-12c-ai-creative-pack-workbench",
        "pull_request_number": 98,
        "lifecycle_status": "development",
        "platforms": ["windows", "macos", "linux"],
        "release_blockers": [
            "PR #98 is not merged; current-head CI and visual quality review are outstanding.",
            "Do not claim AI-generated footage, voice, or music.",
        ],
        "base_sha": "de985523603b54c7a47bea64ee977550558ed422",
        "head_sha": "b2701f4c10de9e4690bc10b116eb047098804cf8",
    },
    {
        "product_id": "multi_agent_development_council",
        "name": "Governed Multi-Agent Development Council",
        "description": (
            "Four-role proposal-oriented software development foundation "
            "with default-deny provider spending."
            "It is not yet an autonomous repository-writing agent."
        ),
        "repository_url": REPOSITORY,
        "branch": "feat/multi-agent-openai-foundation",
        "pull_request_number": 101,
        "lifecycle_status": "development",
        "platforms": ["linux", "windows", "macos"],
        "release_blockers": [
            "PR #101 is draft/unmerged and its full Python test suite has not executed on the current head.",
            "GitHub Actions hosted runners are blocked by the account billing/usage "
            "limit tracked in issue #102.",
            "Provider-neutral production spend enforcement remains a critical blocker tracked in issue #103.",
            "Durable usage receipt/recovery work is tracked in issue #109.",
            "The proposal engine does not yet have an isolated executor, GitHub writer, "
            "or owner-reviewed patch workflow.",
            "Live provider calls remain disabled by default.",
        ],
        "base_sha": "de985523603b54c7a47bea64ee977550558ed422",
        "head_sha": "89fdd64bfb75544240db96cae7c5f002a29cf476",
    },
)

WORK_ITEMS: tuple[dict[str, Any], ...] = (
    {
        "product_id": "csv_schema_guard",
        "objective": (
            "Prepare the first bounded CSV Schema Guard paid pilot with a verified deliverable "
            "and owner-ready listing/proposal package."
        ),
        "acceptance_criteria": [
            "Verify the exact main-branch package version, artifact digest, "
            "and clean installation instructions.",
            "State the one-export, one-baseline, one-scheduled-check scope and all exclusions accurately.",
            "Keep buyer CSV files local; do not upload customer data to GitHub or a model provider.",
            "Prepare a truthful listing and buyer-response draft without publishing or contacting anyone.",
            "Record account, KYC, payout, publication, contract, and buyer-contact "
            "steps as owner-only actions.",
        ],
        "path_allowlist": ["docs", "products/csv-schema-guard"],
        "priority": 100,
        "idempotency_key": "bootstrap-first-sale-csv-schema-guard-v1",
    },
    {
        "product_id": "multi_agent_development_council",
        "objective": (
            "Complete the governed product-development handover lifecycle without enabling paid "
            "provider calls or unattended external writes."
        ),
        "acceptance_criteria": [
            "Resolve or explicitly document CI, provider spend, and durable usage-receipt blockers.",
            "Add a disposable offline validation executor with bounded resources "
            "and no provider credentials.",
            "Reject path traversal, symlinks, binary edits, protected files, "
            "and model-supplied shell commands.",
            "Produce an auditable patch proposal with source SHA, allowlisted paths, "
            "hashes, and test evidence.",
            "Require owner review before any GitHub push, merge, deployment, publication, or payment.",
        ],
        "path_allowlist": ["src/ai_company/development", "tests", "docs"],
        "priority": 100,
        "idempotency_key": "bootstrap-agent-product-handover-v1",
    },
    {
        "product_id": "creative_pack_workbench",
        "objective": (
            "Assess the shortest truthful path from the existing deterministic creative tools "
            "to a real paid generative-media pilot."
        ),
        "acceptance_criteria": [
            "Verify current PR #98 source and CI state before using the workbench commercially.",
            "Separate deterministic rendering from actual model-generated video/audio capabilities.",
            "Identify a real provider, rate card, rights policy, unit cost, and human quality-control path.",
            "Prepare a sample pack using synthetic/licensed assets only; do not publish "
            "it without owner approval.",
        ],
        "path_allowlist": ["products/ai-shortform-ad-studio", "src/ai_company", "tests", "docs"],
        "priority": 70,
        "idempotency_key": "bootstrap-generative-media-pilot-review-v1",
    },
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the initial AI ecosystem product/work-item portfolio.")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write the idempotent seed records to the configured local SQLite database.",
    )
    args = parser.parse_args()

    preview = {
        "database": get_settings().database_path,
        "product_count": len(PRODUCTS),
        "work_item_count": len(WORK_ITEMS),
        "products": [item["product_id"] for item in PRODUCTS],
        "work_items": [item["idempotency_key"] for item in WORK_ITEMS],
        "mode": "apply" if args.apply else "preview",
    }
    if not args.apply:
        print(json.dumps(preview, indent=2))
        print("No database records were written. Re-run with --apply to seed the local registry.")
        return

    registry = PortfolioRegistry(get_settings().database_path)
    for product in PRODUCTS:
        registry.register_product(**product, actor="bootstrap_seed")
    for item in WORK_ITEMS:
        registry.create_work_item(**item, actor="bootstrap_seed")

    print(json.dumps({
        **preview,
        "result": "seeded",
        "registered_products": len(registry.list_products(limit=100)),
        "registered_work_items": len(registry.list_work_items(limit=100)),
    }, indent=2))


if __name__ == "__main__":
    main()
