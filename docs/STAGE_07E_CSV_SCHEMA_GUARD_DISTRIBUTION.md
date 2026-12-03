# Stage 07E — Product build artifacts

**Status:** packaging workflow candidate; no public release, marketplace publication, customer contact, or revenue is claimed.

## Objective

Turn the Stage 07D product folder into repeatable, self-contained artifacts without requiring access to the source repository after download.

## Build outputs

- A Python wheel built from `products/csv-schema-guard/pyproject.toml`.
- A source ZIP containing the standalone script, project metadata, setup guide, sample CSVs, baseline manifest, sample drift report, and listing draft.
- An isolated virtual-environment smoke test that installs the wheel, runs `csv-schema-guard --help`, and checks the sample comparison's expected exit code and golden JSON output.
- A GitHub Actions workflow artifact with 14-day retention. Because the repository is public, anyone with read access can download it; include synthetic/public examples only.

## Safety and boundaries

- Workflow permissions are read-only for repository contents.
- No secrets, customer files, external API credentials, payment integrations, marketplace credentials, or personal information are used.
- This workflow builds artifacts; it does not publish a public release, create a marketplace listing, or sign a contract.
- Expiring CI artifacts are temporary build outputs, not a permanent product download service.

## Acceptance criteria

- Main-branch push touching the product starts the artifact workflow.
- Wheel installs in an isolated virtual environment.
- CLI help runs and sample compare returns exit code 1 for the known sample drift.
- Generated sample JSON exactly matches the checked-in golden report.
- Source ZIP and wheel are uploaded with a 14-day retention period.

## Commercial status

The package is technically distributable but does not yet have validated demand, a public channel, or a customer. Any future public listing requires a permitted seller identity, accurate product claims, accepted platform terms, and a payout destination controlled by the account owner.
