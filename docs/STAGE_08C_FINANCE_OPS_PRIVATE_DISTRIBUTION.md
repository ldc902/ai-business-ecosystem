# Stage 08C — Finance Ops standalone product distribution

**Status:** workflow candidate; no public release, marketplace listing, account creation, customer contact, or revenue is claimed.

## Objective

Package the Stage 08B local invoice/payment exception auditor into an installable wheel and a source ZIP independent of the source repository.

## Build and verification

- Build a wheel from `products/finance-ops-exception-auditor/pyproject.toml`.
- Install it in a clean virtual environment with no repository package on the import path.
- Run `finance-ops-audit --help`.
- Execute the included synthetic invoice/payment example and require exit code 1 (review exceptions detected).
- Assert the exact expected exception counts, matched/excluded payment-row counts, and that raw identifiers remain absent from the report.
- Create a source ZIP containing the standalone script, project config, setup guide, sample files, and draft listing.
- Upload wheel/source ZIP/report as a 14-day GitHub Actions workflow artifact on main or manual workflow dispatch. The repository is public, so the artifact is downloadable by anyone with read access; include synthetic/public examples only. Pull-request runs only build and smoke-test; they do not publish or upload artifacts.

## Safety

- Workflow has read-only repository permissions.
- Only synthetic examples are used.
- No bank, payment, accounting, customer, or external communication integrations.
- No public GitHub release or marketplace publication.
- The artifact is an expiring workflow build output, not confidential storage or an externally accessible product storefront.

## Commercial boundary

Distribution readiness does not establish demand. The product remains a research hypothesis until a real buyer's workflow is validated and a legitimate seller/payment route is authorized. All flagged records require human review.
