# Stage 74 — GitHub Actions run verification for source-bound completion

Date: 2026-12-02

## Objective

Stage 73 introduced an owner-attested `accepted → done` gate using exact allowlisted build/test evidence files. Stage 74 adds a read-only GitHub Actions API verifier so a completion request must also identify a successful CI run for the exact registered repository, source branch and full commit SHA.

The owner-only completion endpoint now requires `workflow_run_id`. The API derives the GitHub repository from the immutable product record linked to the source-bound agent run; the request cannot choose a host or repository URL.

## Supported CI profile

This first verifier deliberately supports one exact workflow profile:

- Repository: the public HTTPS `github.com/{owner}/{repo}` URL stored on the linked portfolio product.
- Workflow name and path: `CI`, `.github/workflows/ci.yml`.
- Accepted event types: `push` and `pull_request`.
- Run: exact requested run ID, status `completed`, conclusion `success`, exact agent-run `head_branch` and full `head_sha`.
- Repository identity: both GitHub API `repository.full_name` and `head_repository.full_name` must equal the registered repository; fork-originated runs are rejected.
- Matrix: exactly `test (3.11)` and `test (3.12)`, both completed successfully.
- Required successful steps in each job: `Install project and test dependencies`, `Compile source`, and `Run tests`.

The jobs endpoint is requested with `filter=latest`, so a rerun is evaluated using its latest attempt. The verifier refuses incomplete/paginated job sets rather than assuming unreturned jobs passed.

## Security and runtime behavior

- Read-only unauthenticated REST calls are made only to the fixed `https://api.github.com` host for a public repository. GitHub documents these workflow-run and job reads as available for public resources without authentication.
- Repository identity is parsed from a stored HTTPS `github.com` URL. Arbitrary hosts, custom ports, credentials, fragments, query strings, and nested repository paths are rejected.
- Redirect following is disabled; requests use a bounded timeout and no proxy/environment credential discovery.
- No GitHub token, secret, workflow dispatch, rerun, job log download, artifact download, repository write, or workflow modification is involved.
- Transient API or rate-limit failures fail closed with service-unavailable behavior. A run that is found but fails the pinned workflow profile is rejected.

Official API references: [workflow run endpoints](https://docs.github.com/en/rest/actions/workflow-runs) and [workflow job endpoints](https://docs.github.com/en/rest/actions/workflow-jobs).

## Immutable completion receipt

On a successful check, the completion ledger records the workflow run ID and URL, workflow ID/name/path, event, exact branch/SHA, status/conclusion, latest attempt number, created/updated timestamps, the two validated matrix job names, a digest of the normalized job/step summary, a verification digest, and verification timestamp.

The idempotency request hash includes both the workflow run ID and its verification digest. Replaying the same request is stable; switching the run or its latest-attempt metadata under the same idempotency key conflicts.

Stage 73 receipts already present in an existing database are preserved. The startup migration adds nullable metadata columns without rewriting old append-only records. Legacy receipts are surfaced as `legacy_owner_attested`, not relabelled as GitHub Actions verified.

## API changes

Owner-only `POST /v1/owner/agent-runs/{run_id}/complete-work-item` now requires:

- `workflow_run_id` — positive GitHub Actions workflow run ID.
- The existing exact `owner_review_id`.
- The existing build/test evidence references and SHA-256 values.
- The existing owner reason and idempotency key.

The verifier derives the registered repository, branch and source SHA from the stored product/run records. The completion transaction re-checks the source/run/review/work-item relationships before committing the immutable receipt and atomic `done` transition.

Owner-only `GET /v1/owner/agent-runs/{run_id}/completion-receipts` returns the stored GitHub run metadata and reports whether each receipt has verified workflow metadata.

## Trust boundary and limitations

This is **GitHub Actions API metadata verification over HTTPS**, not cryptographic CI provenance. It relies on GitHub's public REST response and does not independently authenticate a signed statement or verify a GitHub OIDC identity. It does not download job logs or artifacts.

The CI workflow currently runs dependency installation, compilation, and pytest on Python 3.11 and 3.12. It does not publish or package the text artifact used by the Stage 73 build evidence manifest. The build manifest and text-output bytes therefore remain owner-attested SHA-256 evidence; this stage does not claim that CI produced those bytes or verify a binary release artifact.

No test or build command is executed by the API. The agent run remains `awaiting_review`. No provider call, code execution, release, production deployment, publication, external contact, purchase, subscription, payment, payout, or other financial action is enabled.

## Test coverage

Unit tests exercise repository URL allowlisting, a successful real-shaped workflow response, exact run-ID/job-ID/commit/branch mismatches, alternate workflow/event, fork-origin rejection, failed/incomplete matrix jobs, missing jobs/steps, duplicate job IDs, and API rate-limit/not-found responses.

The existing completion integration test now includes a fake verifier to test the end-to-end transaction deterministically without making a live network request. It confirms the exact CI run metadata is recorded with the completion receipt and that the agent run still remains `awaiting_review`. A migration regression test creates the previous Stage 73 schema with an existing legacy receipt and confirms Stage 74 adds the new metadata columns without changing that receipt.

## Validation

Final code/test head `d7e9f40d4d3dc8fc21772cc027bc81ea2d6415cb` passed GitHub Actions [run 46880896638](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46880896638):

- Python 3.11: **990 passed, 1 warning**.
- Python 3.12: **990 passed, 1 warning**.
- Both jobs completed dependency installation, `python -m compileall -q src tests`, and the complete `pytest -q` suite.
- The pytest warning is the existing Starlette/httpx TestClient deprecation notice.

An earlier run exposed an idempotent-replay guard issue after the item had already moved to `done`. The route was corrected to let the ledger compare the exact idempotency key and request hash before deciding whether to replay or conflict. A separate verifier test also confirms that returned run and job IDs must match the requested run. The final head above includes these fixes.
