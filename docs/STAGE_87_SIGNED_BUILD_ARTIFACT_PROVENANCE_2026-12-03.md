# Stage 87 — Signed build artifact provenance

**Date:** 3 December 2026  
**Dependency:** Stage 86 GitHub Actions completion-metadata verification (PR #150)  
**Status:** implementation and focused regression tests committed to a draft PR; live main-branch attestation remains unavailable until merge and a successful main CI run.

## Objective

Stage 86 verifies GitHub Actions REST metadata for the exact source-bound CI run. That metadata is not a cryptographic statement about a built artifact. Stage 87 adds a separate signed build pipeline and a local verifier using GitHub Artifact Attestations, SLSA provenance v1, Sigstore certificates and verified transparency-log proof.

## Signing workflow

`.github/workflows/build-attestation.yml` listens for completion of the existing `CI` workflow on `main`. It proceeds only when the triggering run completed successfully, was a push event on `main`, originated in this exact repository, and matches the pinned CI workflow ID `432768155` and path `.github/workflows/ci.yml`.

The signing job compares the triggering source SHA with the signing workflow's `GITHUB_SHA` and fails closed if `main` advanced before signing started. It checks out the exact triggering SHA with credential persistence disabled and builds exactly one root wheel.

## Cryptographic attestation and least privilege

The workflow separates build execution from signing. The `build-wheel` job runs project build code with only `contents: read`, then hands off the wheel as a one-day artifact. The separate `attest-wheel` job downloads that artifact and performs only the attestation, cryptographic verification and final upload steps. Project build-backend code never runs in the job that has OIDC or attestation-write permissions.

The signing job requests only the permissions needed for signing:

- `contents: read` for source checkout.
- `id-token: write` to obtain a short-lived Sigstore signing identity through GitHub OIDC.
- `attestations: write` to store the signed attestation.
- `artifact-metadata: write` to store the artifact subject metadata.

The repository-wide `GITHUB_TOKEN` default remains read-only. The elevated scopes are isolated to this one main-only signing job, not the test/build matrix or other workflows. The verification step passes the same job token to GitHub CLI only for that step. No long-lived signing secret or provider key is created.

All JavaScript actions are pinned to full commit SHAs and run on Node.js 24:

| Action | Release | Commit |
|---|---|---|
| `actions/checkout` | `v7.0.1` | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| `actions/setup-python` | `v7.1.0` | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` |
| `actions/attest` | `v4.2.2` | `1e69f48acb82d1966a394da916b4c1698aa569d6` |
| `actions/upload-artifact` | `v7.0.2` | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |

Each upstream commit was confirmed as GitHub signature-verified, and each action manifest declares `node24`. The last observed GitHub-hosted runner was version `2.338.2`; Node 24 actions require runner `2.327.1` or later.

The unsigned build handoff is retained for one day only; the final verified wheel and provenance bundle are retained for 30 days.

## In-workflow verification

Before upload, the job invokes `gh attestation verify` against the exact wheel and local bundle. It constrains the repository, signer workflow, `refs/heads/main`, source commit SHA, SLSA provenance v1 predicate and hosted-runner policy.

The wheel, Sigstore bundle and JSON verification output are uploaded as a 30-day Actions artifact named `signed-build-<source-sha>`. This is a temporary CI artifact, not a public release or permanent package registry.

## Local verifier

The `ai-ecosystem-verify-attestation` CLI uses the existing GitHub repository URL validator and GitHub CLI verification command. It copies the wheel and bundle into a private temporary directory, rejects symlinks and non-regular files, enforces size limits, hashes the exact copied bytes, and checks that the signed in-toto subject SHA-256 equals the copied wheel digest. It invokes GitHub CLI without a shell, with stdin disabled, a bounded timeout and minimal environment. GitHub CLI receives a private empty configuration directory; existing `GH_TOKEN`, `GITHUB_TOKEN` and user CLI credentials are never forwarded.

The verifier requires an in-toto Statement v1, the pinned SLSA provenance v1 predicate, a signing certificate and a GitHub CLI-verified timestamp entry whose type is `Tlog` and whose HTTPS URI is exactly the public Rekor host `rekor.sigstore.dev`. GitHub CLI exposes verified timestamp entries as `type`, `uri` and `timestamp`; entries appear in `verifiedTimestamps` only after cryptographic verification. The local verifier further restricts this public repository's policy to the public Rekor service. GitHub CLI remains responsible for certificate, signature, bundle and transparency-log trust verification.

## Trust boundary

This stage proves provenance for the signed **root wheel** built from a specific `main` commit by the named GitHub Actions workflow. It is not an independent source-code audit or a reproducible-build proof. The signing workflow is not yet a separately governed reusable trusted builder; its definition remains inside this repository's own main-branch trust boundary.

It does **not** attest the separate owner/agent text output accepted by the Stage 85/86 completion gate. Stage 86 completion receipts continue to mean GitHub Actions metadata verified plus exact local file hashes; they are not upgraded to cryptographic artifact attestations by this stage. A future integration must attest the actual completion-artifact subject or explicitly package completion evidence with the wheel before making that claim.

The signing workflow is main-only and will not execute from this draft PR. No live attestation or signed artifact is produced by this code change; the first end-to-end run must happen after integration into `main` and a successful push-originated CI run.

## Validation

Focused tests use a fake GitHub CLI process to verify exact command construction, isolated credential-free environment, repository/workflow/source identity, subject digest matching, certificate and Rekor proof requirements, malformed outputs, CLI failure/timeout handling and safe temporary copies. These tests do not create a real Sigstore signature.

The CI workflow inherited from Stage86 already runs on `feat/**` pushes and all pull requests, including this stacked PR's base branch. The Stage87 branch also pins its CI checkout/setup-python actions to the same verified Node.js 24 releases and disables persisted checkout credentials. No native run has yet appeared for the Stage87 head; the latest commit is intended to cause the CI matrix to execute. This change must not be treated as runner-validated until GitHub reports passing jobs. The live signing workflow's first run is only possible after the signing workflow is present on `main`.

## Upstream references

- https://github.com/actions/attest
- https://github.com/actions/checkout/releases/tag/v7.0.1
- https://github.com/actions/setup-python/releases/tag/v7.1.0
- https://github.com/actions/upload-artifact/releases/tag/v7.0.2
- https://github.com/actions/runner/releases/tag/v2.327.1
- https://github.com/sigstore/sigstore-go/blob/main/pkg/verify/signed_entity.go
- https://cli.github.com/manual/gh_attestation_verify
- https://github.com/sigstore/gh-attestation
- https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations
