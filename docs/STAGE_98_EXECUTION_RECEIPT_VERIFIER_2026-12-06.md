# Stage 98 — server-attested provider execution receipt verifier

**Date:** 6 December 2026  
**Status:** First implementation increment on the owner-authorized Stage 98 enablement branch. Draft-only; not merged, deployed, or exercised against a live provider.  
**Dependency:** Stacked on frozen bootstrap PR #208 head `54cc5e0fc6bd330f4cfe11ff2b98487b35665865`.  
**Owner authorization:** Issue #204 comment [7455452085](https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7455452085).

## Implemented increment

`src/ai_company/council_review_execution.py` adds an Ed25519-signed server attestation contract for provider execution metadata:

- The signer accepts only the existing `ProviderExecutionReceipt` returned after the shared provider executor has recorded the provider response and settled the linked VND reservation. This is a signature from the trusted ecosystem runtime, **not a provider-native signature**; its evidentiary value depends on protecting the injected signing key and restricting signer access to the trusted execution path.
- Signing validates the stored assignment and round, exact head SHA, role/agent/run/correlation/registry/provider/model/adapter bindings, task-contract and task-packet digests, exact response ID and token usage, settled cost and current owner-confirmed price binding.
- The signed canonical payload binds the reservation ID, response ID, usage breakdown, actual VND settlement, task-input digest, provider model-input digest, output digest and source envelope. It never includes raw model output, prompts, credentials or secrets.
- Verification uses a trusted Ed25519 public-key map, re-reads the assignment, round and settled provider reservation, and fails closed on missing or changed evidence.
- A separate SQLite signature store records the signed envelope append-only. If interrupted between signature persistence and Council ledger persistence, the signed record is inert and the deterministic receipt identity allows safe recovery.
- The verifier uses the existing Council ledger receipt/verification hooks only after checking the signature and settlement bindings. The hooks remain persistence operations, not cryptographic verifiers; they must not be exposed directly as caller-controlled API routes.
- Local Ollama receipts are explicitly excluded from this provider path and require a separate runtime-attestation verifier.

Adversarial tests cover real Ed25519 signing/verification, signature tampering, wrong keys, assignment drift, settlement drift, unsettled execution, missing price binding, replay/idempotency and output redaction from persisted signed metadata.

## Role-specific GitHub Actions admission workflows

The enablement branch now contains the three required role-specific reusable workflow files:

- `.github/workflows/council-review-architect.yml`
- `.github/workflows/council-review-reviewer.yml`
- `.github/workflows/council-review-test_engineer.yml`

All three are pinned by the dispatcher to immutable workflow commit `0013fe04718c78e244319c2d5bff215ef7650922`. The dispatcher is `.github/workflows/council-review-dispatch.yml` and is restricted to the unprivileged `pull_request` event. Each reusable workflow has only `id-token: write` permission, accepts only the PR number from the caller, obtains a short-lived GitHub OIDC token for audience `ai-business-ecosystem-council`, and calls the PR-scoped admission endpoint. The server derives the role and assignment from the pinned reusable-workflow identity; the request cannot supply an agent ID, role, provider or model.

The workflows are deliberately **disabled by default**. They run only when the owner-managed repository variable `COUNCIL_REVIEW_WORKFLOWS_ENABLED` is exactly `true` and `COUNCIL_REVIEW_API_URL` contains a public HTTPS origin. The endpoint is validated before an OIDC token is requested. No endpoint variable or enablement flag has been configured by this change.

This is only a workflow identity-admission increment. An admitted job does **not** execute a model, create a vote, establish quorum, approve a merge or authorize deployment. The trusted production receiver, OIDC JWKS/binding configuration, fresh evidence loader, provider execution service integration, signing-key custody and vote service still require trusted host wiring. No PR workflow has been run against a live Council endpoint.

## Exact-head CodeQL workflow

The enablement branch includes `.github/workflows/stage-98-codeql.yml`, a push-triggered exact-revision scan limited to `feat/stage-98-council-enable-2026-12-06`. It analyzes Python, JavaScript/TypeScript and GitHub Actions. `actions/checkout` is pinned to verified commit `3d3c42e5aac5ba805825da76410c181273ba90b1`; CodeQL init/analyze are pinned to verified commit `915412ff23e8b7659517e607487dbeae018f2934` (CodeQL Action v4.39.5); SARIF artifact upload is pinned to verified commit `bbbca2ddaa5d8feaa63e36b76fdaad77386f024f` (upload-artifact v7.0.0).

The repository's GitHub default CodeQL setup is enabled. An initial advanced-workflow SARIF upload was rejected because advanced configurations cannot upload SARIF when default setup is enabled. The workflow therefore does **not** change default setup or attempt a Code Scanning upload: it uses `upload: never`, `upload-database: false`, no `security-events: write` permission, summarizes local query-result counts and retains each language's SARIF as a seven-day Actions artifact. The summary step fails the job if even one query result is present. The repository remains on default CodeQL configuration; this is an exact-head, artifact-backed CodeQL scan, not a claim that SARIF was uploaded to GitHub Code Scanning.

The source-review evidence verifier accepts this custom workflow only through its explicit workflow-ID/path/event/ref allowlist. It also verifies the exact three run-scoped SARIF artifact records (repository, PR head SHA, run ID, name, digest, expiry and GitHub API download URL) and binds those records into the canonical check-inventory digest. The default dynamic CodeQL profile remains separately supported. The scan does not replace the six-platform CI matrix or independent human review.

## One-repository GitHub App read-token broker

`src/ai_company/github_app_installation_token.py` adds an injectable, one-shot GitHub App installation-token broker for the trusted source/check/ruleset/deployment evidence services. It signs a short-lived RS256 App JWT using a lazy private-key supplier, then requests an installation token restricted to the one configured repository ID and only `actions:read`, `checks:read`, `contents:read`, `deployments:read` and `pull_requests:read`. The returned token's repository identity, selected-repository mode, permissions and expiry are independently validated. Token values are omitted from repr output; transport errors and response bodies are never copied into exception messages.

The broker does not cache, persist, retry, log or automatically call GitHub. Constructing it does not read a key or make a network call; `issue()` makes exactly one bounded HTTPS request. The private key must be supplied by an explicitly configured trusted host callback. No GitHub App, installation, private key, or installation token has been created, retrieved or configured for this project. The broker is infrastructure code only and does not make reviewer admission operational or enable/mount the Council HTTP router.


The ledger no longer hard-codes every unanimous review to `blocked`. A final `approved_for_merge_consideration` record is now possible **only** after its existing readiness rules (three unanimous approve votes, no high/critical findings, three verified receipts and at least two provider/model/adapter lineages) pass **and** the final transaction confirms:

- Three immutable, one-time GitHub OIDC admissions, one for each mandatory role, matching the exact repository, PR, base/head SHAs, dispatcher/reusable-workflow refs, CI and CodeQL run IDs/attempts, current ruleset, complete deployment inventory, and the same fresh evidence digests.
- Three append-only Ed25519 execution-signature records, each bound to the exact vote receipt, assignment, round, source SHA, role and provider/model/adapter snapshot. The vote service cryptographically verifies each signature and settled reservation before the corresponding vote can be written; the decision gate cross-checks those stored verification/signature records.
- Evidence remains within the five-minute final-decision freshness window and the repository policy inventory contains no in-progress production deployment.

Missing or mismatched admissions/signatures produce a deterministic `blocked` decision with explicit reasons. Stale or expired evidence still produces `stale`. `approved_for_merge_consideration` remains advisory: it does not merge, deploy, or authorize any owner-gated side effect. The final voter submission now asks the ledger to persist the deterministic round decision once the vote set becomes terminal; it never fabricates a missing vote or receipt.

## Trusted GitHub evidence loader

`GitHubCouncilReviewEvidenceLoader` is the single-call composition point used as the admission service's `EvidenceLoader` callback. For each review admission it requests exactly one short-lived token from the injected App broker, validates that token's exact repository identity, expiry and read-only permission set, and passes it only to the source, check/CodeQL and repository-policy read verifiers. The source and check verifiers accept the token as a per-call argument rather than storing it; the policy verifier already consumes and clears its token after one attempt. The loader clears its local token reference in a `finally` path and does not cache or retry it.

The CodeQL profile used by the loader is the allowlisted Stage 98 workflow ID/path, push event and exact branch. Its three successful jobs must include the SARIF-summary step that fails on any query result, and the run must retain exactly three unexpired, digest-bearing SARIF artifacts bound to the same repository, run, branch and head. The artifacts and job/run records are included in the canonical check-inventory digest. The native GitHub dynamic CodeQL profile remains separately supported for PRs where it is the configured exact workflow.

This loader is testable with injected mock transports/token brokers. No real App key, installation token or external GitHub request is needed to construct or test it; production admission remains unavailable until a trusted host supplies the App configuration and key callback.

## Deliberate limitations

This increment does **not** make Stage 98 operational by itself:

- No provider key was retrieved; no live inference or paid token usage occurred.
- The private signing key is injected into the signer by trusted runtime configuration; no private key is embedded or generated persistently by this code. No key enrollment, hardware-backed signing, key rotation, or deployment trust-root configuration is implemented in this increment.
- The authenticated vote-submission service and bounded HTTP POST adapter are implemented. The adapter exposes the vote route only when a trusted vote service is injected; the router remains unmounted, and no live authenticated vote has been submitted.
- `CouncilReviewProviderDispatchCoordinator` and `CouncilReviewExecutionService` now prepare Council assignments through the existing one-shot approval, VND reservation, owner-confirmed pricing, credential broker, one-attempt execution and settlement path. They do not create a dummy product work item or weaken `AgentRunLedger.create_run()`. Provider execution remains default-off and has not been exercised against a live provider.
- Three role-specific reusable GitHub workflows and a pull-request dispatcher are now present. The dispatcher pins the role files to immutable commit `0013fe04718c78e244319c2d5bff215ef7650922`. These workflows perform OIDC identity admission only, are disabled by default, and were observed skipped because the owner-managed enablement/API variables are unset. No model execution or vote is implied by workflow admission.
- The ledger keeps `ready_for_evaluation` separate from an approving/final decision and applies mandatory-role, finding, receipt, lineage and evidence checks. No live Council round, three-role vote set, or final decision has been demonstrated.
- The repository-scoped evidence loader, candidate builder, round-registration service and service-graph factory are implemented in PR #212. A router-construction helper also injects these services into the existing HTTP adapter, but the router remains unmounted. Production OIDC/JWKS host configuration, GitHub App installation/private-key supplier, owner-auth/rate-limit/HTTPS dependencies, signing-key custody/trust-root enrollment and a trusted runtime host remain incomplete.
- No source merge, production deployment, external contact, publication or financial action is authorized by this increment.

The PR must remain Draft until the complete enablement scope is implemented, exact-head CI/CodeQL passes, an independent human security reviewer approves the exact final diff, and all required policy checks are freshly revalidated.


## Trusted service graph factory

`build_council_reviewer_services` now assembles the Stage 98 identity/admission/vote path for the one registered repository. It verifies fixed repository IDs, owner ID, the live dispatcher workflow ID and the three pinned reusable-workflow commit SHAs. The ledger, agent registry, provider-dispatch policy ledger and receipt-signature store share one normalized file-backed SQLite database. The same source-bound GitHub evidence loader is supplied to admission and vote submission, and the vote service shares the trusted Ed25519 receipt verifier.

The factory requires a preconfigured repository-scoped read-only App token broker and a non-empty Ed25519 receipt public-key map from the trusted host. It does not retrieve private keys, mint tokens, call GitHub, run inference, enable provider routing, mount an HTTP router or deploy a service during construction. FastAPI router mounting still requires separate trusted owner-authentication, rate-limit and transport-security dependencies; the reviewer workflow feature flag remains disabled unless explicitly configured by the owner.


## Exact-head validation of integrated evidence and router assembly

On the validated implementation snapshot `68bafa4fd5d56c6ed5776f977a699de6691ee355`:

- Push-event CI [47655394903](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47655394903) passed the six-platform/Python matrix (6/6).
- Pull-request CI [47655401641](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47655401641) passed the same matrix (6/6).
- Exact-head CodeQL [47655394955](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47655394955) passed Python, JavaScript/TypeScript and GitHub Actions (3/3). Each language retained one SARIF artifact and the local summary reported zero query results. SARIF was not uploaded to GitHub Code Scanning; this workflow avoids changing the repository's enabled default setup.

The router factory returns an APIRouter and requires host-injected owner-authentication, rate-limit and transport-security dependencies. It does not mount the router into the application or invoke the supplied dependencies during construction. The service graph includes the durable HTTP idempotency store on the same SQLite database as the council ledger, agent registry, provider policy ledger and receipt-signature store.


## Independent human security review handoff

A dated review packet is available at `docs/STAGE_98_INDEPENDENT_SECURITY_REVIEW_HANDOFF_2026-12-06.md`. It states the frozen comparison base, latest validated implementation snapshot and exact validation run IDs, lists key adversarial review areas, records non-operational boundaries and defines the minimum human-authored review evidence. It is a preparation artifact only: no reviewer request was sent and no human review has been received. The reviewer must use the live PR #212 head, not the historical SHA in the packet.
