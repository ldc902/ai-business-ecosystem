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
        "product_id": "ai_shortform_ad_studio",
        "name": "AI-assisted Short-Form Product Ad Service",
        "description": (
            "Fixed-scope 10-20 second vertical product-ad production service for Reels, TikTok, and Shorts. "
            "The listing and proposal are drafts; the current fictional sample is a concept/storyboard, "
            "not a rendered client video."
        ),
        "repository_url": REPOSITORY,
        "branch": "main",
        "lifecycle_status": "validation",
        "platforms": ["tiktok", "instagram_reels", "youtube_shorts"],
        "release_blockers": [
            "The only local rendered sample is a separate fictional vector-motion artifact, not output from the repository renderer or client work; the client-footage editor remains test-unverified.",
            "No listing has been published and buyer demand remains unvalidated.",
            "Current buyer briefs ask for AI generation, music, longer video or editable CapCut/Premiere projects that the current editor does not support.",
            "Every generation tool, asset, music track, template, and output tier needs a commercial-rights check.",
            "No paid subscription, AI credits, paid asset, posting, or advertising is approved.",
            "Buyer-owned assets and final factual/visual approval are required before delivery.",
        ],
        "base_sha": "b89d7702d79a8d066581e72b67483c7e21ea3fb1",
        "head_sha": "b89d7702d79a8d066581e72b67483c7e21ea3fb1",
    },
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
        "product_id": "bank_ledger_reconciliation",
        "name": "Bank & Ledger Reconciliation Workbench",
        "description": (
            "Local-only reconciliation review workbook with unique-reference accepted matches, "
            "control totals, candidate pairs, exceptions, and unmatched records."
        ),
        "repository_url": REPOSITORY,
        "branch": "main",
        "lifecycle_status": "validation",
        "platforms": ["windows", "macos", "linux"],
        "release_blockers": [
            "Version 0.1.1 has synthetic validation only; no real customer export or paid pilot is recorded.",
            "Sensitive financial files require human authorization, sanitation, secure transfer, and local handling.",
            "The current matching rules do not support fuzzy, split/merged, FX, fee, reversal, or accounting sign-off cases.",
            "Further development is paused until a buyer validates a specific paid workflow.",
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
            "with default-deny provider spending. "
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
        "product_id": "ai_shortform_ad_studio",
        "objective": (
            "Maintain the AI-assisted short-form product-ad offer as a secondary experiment; "
            "close the current buyer-capability gaps and validate rights/economics before returning "
            "it to first-revenue priority."
        ),
        "acceptance_criteria": [
            "Run the local creative-pack CLI and verify its storyboard, timecoded shot list, SRT, prompt file, rights manifest, QC checklist, and SHA-256 package manifest.",
            "Render the fixed fictional Sunbeam sample with render_concept_demo.py and retain the FICTIONAL CONCEPT | NOT CLIENT WORK watermark and blocked rights state.",
            "For buyer-supplied footage, use client_footage_editor.py only to create a watermarked silent review cut from local files with buyer-brief approval and per-asset permission evidence.",
            "Keep customer footage, contracts, approval documents, font files, and outputs outside Git; require an isolated unprivileged offline environment for media parsing.",
            "The review cut remains watermarked. A clean final candidate requires a valid owner HMAC receipt binding unchanged project/source/rights evidence, the exact reviewed MP4 and manifest, the same FFmpeg build and all buyer/QC/rights/codec attestations; commercial_delivery_allowed remains false and no upload or publication occurs.",
            "Do not claim AI-generated video: both current renderers are deterministic local FFmpeg/Pillow tools and make no model calls.",
            "Review FFmpeg build flags, libx264 GPL/nonfree obligations, and H.264 patent requirements for target markets before paid client delivery; the manifest is evidence, not legal clearance.",
            "If a separate generative tool is later proposed, verify the exact account, plan, region, commercial terms and unit cost before requesting owner approval.",
            "Use unit_economics.py with measured labor, direct costs, allocated fixed costs and the actual platform fee; do not submit a quote below the target earnings floor without explicit owner approval.",
            "Measure actual labor, local compute costs, revisions, export quality, and contribution margin after platform and payment fees.",
            "Label fictional portfolio material as a concept/sample; never imply client work, real results, or guaranteed views/sales.",
            "Do not publish, post, contact buyers, create accounts, subscribe, purchase credits, or spend on ads without owner approval.",
        ],
        "path_allowlist": ["products/ai-shortform-ad-studio", "docs"],
        "priority": 85,
        "idempotency_key": "bootstrap-ai-shortform-ad-pilot-v1",
    },
    {
        "product_id": "csv_schema_guard",
        "objective": (
            "Run the primary first-week revenue experiment: set up one buyer-approved recurring CSV "
            "export drift check locally on one machine, with one baseline, one scheduled comparison "
            "and a private non-overwriting report directory. The USD 39 pilot price is a hypothesis."
        ),
        "acceptance_criteria": [
            "Verify the exact main-branch package version, artifact digest, clean installation instructions and local dependencies.",
            "Verify the included unchanged sample returns exit code 0, known-drift sample returns 1, and invalid configuration/input returns 2.",
            "State the one-export, one-baseline, one-machine, one-scheduled-check scope and all exclusions accurately.",
            "Supply the buyer-run PowerShell/cron command with the explicit virtual-environment executable path; the buyer creates the approved baseline and runs the schedule locally under their own account.",
            "Keep buyer CSV files local; do not upload customer data to GitHub, third-party services or a model provider.",
            "Prepare a truthful listing, acceptance checklist and buyer-response draft without publishing or contacting anyone.",
            "Measure actual setup/support time and actual platform/payment fees against the USD 39 price hypothesis before accepting additional work.",
            "Record account, KYC, payout, publication, contract, and buyer-contact steps as owner-only actions.",
        ],
        "path_allowlist": ["docs", "products/csv-schema-guard"],
        "priority": 100,
        "idempotency_key": "bootstrap-primary-csv-schema-guard-v2",
    },
    {
        "product_id": "multi_agent_development_council",
        "objective": (
            "Complete the governed product-development handover lifecycle without enabling paid "
            "provider calls or unattended external writes; keep this engineering milestone separate "
            "from the first-sale CSV service."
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
        "priority": 95,
        "idempotency_key": "bootstrap-agent-product-handover-v1",
    },
    {
        "product_id": "creative_pack_workbench",
        "objective": (
            "Maintain the short-form video offer as a secondary experiment and close its actual "
            "buyer-capability gaps before returning it to first-sale priority."
        ),
        "acceptance_criteria": [
            "Verify current PR #98 source and CI state before using the workbench commercially.",
            "Separate deterministic rendering from actual model-generated video/audio capabilities.",
            "Do not apply to listings requiring 30-45 seconds, licensed music or CapCut/Premiere project export until those capabilities are implemented and validated.",
            "Identify a real provider, rate card, rights policy, unit cost, and human quality-control path before claiming AI generation.",
            "Prepare sample packs using synthetic/licensed assets only; label them as concepts, not client work.",
        ],
        "path_allowlist": ["products/ai-shortform-ad-studio", "src/ai_company", "tests", "docs"],
        "priority": 85,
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
