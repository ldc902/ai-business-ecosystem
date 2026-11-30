# Stage 45 — durable proposal artifacts and isolated validation design

**Date:** 30 November 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** design and acceptance contract only; no proposal writer, filesystem applier, sandbox, or test executor is implemented by this stage.

## 1. Why this stage is required

The development foundation currently has three distinct levels:

1. `DevelopmentOrchestrator.preview()` builds the exact prompt and privacy decision without contacting a provider.
2. `DevelopmentOrchestrator.run()` calls the configured spend-guarded provider route and parses strict JSON into structured `ProposedChange` values. Each proposed change carries a repository-relative path, create/modify operation, full UTF-8 content and SHA-256 hash.
3. The integrated portfolio preflight currently stops at level 1. It does not call `.run()`, persist model content, apply a patch, or execute tests.

A `ProposedFileChange` manifest containing only path/hash/size is not enough to reconstruct the patch. The full `ProposedChange.content` must be persisted as a separately governed, immutable proposal artifact before it can be validated.

## 2. Required persistent proposal record

Implement an append-only proposal artifact store in the same SQLite database used by the portfolio registry and work queue. Each artifact must bind to:

- canonical proposal ID and portfolio work-item ID;
- product ID, repository URL, branch and exact 40-character source commit SHA, equal to the branch/SHA snapshot captured by the queue job; reject the run if the product record changes after enqueue;
- exact plan/task ID, role, provider/model identity and adapter version;
- objective/acceptance-criteria fingerprint and exact prompt SHA-256/byte count;
- immutable per-file manifest (path, create/modify, content SHA-256, UTF-8 byte count);
- encrypted-at-rest or access-controlled full proposal content (first version should remain local-only; never expose it in queue results or telemetry);
- authorizing owner identity and approval reference for any live provider request;
- status, timestamps, validation report ID and stable failure codes.

Enforce database uniqueness on proposal ID, idempotency key and the combination of work item + source SHA + task/prompt fingerprint. Re-submitting the same result must return the existing artifact; a key reused for different content must fail closed.

The proposal store must never accept an actor/approver identity supplied by a model or ordinary caller. The server supplies the configured owner identity after authenticating the owner action. Model-generated text is data, not authority.

## 3. Patch materialization gate

Before writing any proposed file into a disposable workspace:

1. Re-validate the `DevelopmentTask` and `validate_patch_manifest()` contracts on the server side. Never trust that a prior API call already validated it.
2. Bind the workspace to the exact product source SHA. Abort if the checkout is not exactly that commit.
3. Accept only UTF-8 regular text files and create/modify operations. No delete, rename, symlink, submodule, binary, executable-bit, hard-link or path traversal operation.
4. Reject path components that are symlinks, reserved directories, secrets, dependency manifests, control-plane modules or protected tests. Reject case-folded collisions and path-prefix collisions (a file cannot also be a parent directory).
5. Verify each content hash and byte count again immediately before writing. Keep the existing 1 MB per file, 50-file and 5 MB total limits.
6. Materialize under a newly created private temporary directory owned by the application process; never write into the live checkout or the repository's working tree.
7. Copy only an explicit source allowlist into the validation workspace. Do not copy `.git`, `.env`, provider keys, credentials, local databases, caches, virtual environments or host build artifacts.

A validation workspace is disposable input. It is never automatically copied back into the source repository.

## 4. OS-enforced validator boundary

Use a prebuilt, owner-maintained sandbox image with a pinned immutable image digest. Do not download dependencies or execute arbitrary package setup during a proposal run.

The validator must use a fixed command profile maintained in repository code. Model output may never choose a command, shell, executable, argument, environment variable, work directory, network destination or container option.

Required container constraints:

- `--network=none`;
- read-only container root filesystem;
- workspace bind-mounted read-only at a fixed location;
- bounded writable tmpfs only for temporary/cache output, mounted `noexec,nosuid,nodev` where supported;
- non-root fixed UID/GID;
- all Linux capabilities dropped;
- `no-new-privileges`;
- default seccomp profile (or stricter reviewed profile);
- bounded memory, CPU, process count, open files, output bytes and wall-clock time;
- no host PID/network namespaces, privileged mode, device mounts, Docker socket, host home directory, provider secret, SSH agent, Git credential helper or cloud metadata endpoint.

The trusted host-side launcher must itself use an argument array (never a shell string), a minimal environment, a strict timeout, a kill-the-whole-container cleanup path and bounded stdout/stderr capture. Docker absence, daemon unavailability, image mismatch, timeout or incomplete cleanup must produce a stable failed/blocked result; never fall back to host execution.

The sandbox image must already contain the pinned runtime and all dependencies needed for the approved tests. Building that image is a separate trusted release operation, not part of model-generated work. Verify image provenance and digest before use.

## 5. Fixed v1 validation profile

The first profile should be read-only and repository-owned:

1. Python compile check: `python -m compileall -q src tests scripts`.
2. Lint check: `python -m ruff check src tests scripts`.
3. Format check: `python -m ruff format --check src tests scripts`.
4. Test suite: `python -m pytest -q`.

These commands are constants in the validator implementation. There is no user- or model-configurable shell hook in v1. Each command runs in a fresh constrained container against the exact same immutable snapshot. Stop subsequent commands after a failure unless the fixed profile explicitly marks a step as safe to continue. Capture exit code, start/end time, timeout flag, bounded output, image digest, source SHA, proposal manifest hash and validator version.

No network access means test fixtures that require live endpoints must be mocked or explicitly skipped by the established test policy. The validator must not silently enable network or contact a provider.

## 6. State machine and recovery

Required work-item path:

`backlog → queued → planning → proposal_ready → validation_running → validation_passed → owner_review → accepted → done`

Failure edges must be explicit:

- invalid proposal or contract → `blocked`;
- sandbox timeout/command failure → `validation_failed`;
- interrupted validation → reclaim only after the prior lease expires; a new attempt uses the same proposal/source/validator fingerprint;
- stale result with changed source SHA → reject as stale; require a fresh plan.

A proposal may enter `owner_review` only after the validation report is complete, signed by the host-side validator and durably committed. A reviewer role may inspect the proposal/report but cannot approve the proposal it authored. No automated self-approval.

## 7. Human review and repository write boundary

The review page/API must show the source SHA, full bounded diff, changed paths, manifest hashes, acceptance criteria, validation commands/exit codes, failure output and reviewer findings.

Human acceptance authorizes only the exact reviewed artifact hash. A later code change, rebase or altered proposal invalidates that approval.

No automatic GitHub push, PR creation, merge, release, production deployment, customer message or financial action is included in this stage. Those remain distinct owner-authorized capabilities with separate audit and approvals.

## 8. Security and resilience test matrix

Before enabling this stage, test at least:

- traversal, absolute paths, Windows separators, symlinks, hard links and case collisions;
- forbidden secrets, provider config, dependency manifests, CI, deployment and control-plane paths;
- malformed UTF-8, binary content, oversized files and oversized aggregate patches;
- SHA/byte-count mismatch, duplicate paths, file-to-directory collision and operation mismatch;
- malicious test code attempting DNS/network, host filesystem, environment/secret access, process escape or fork bomb;
- container daemon/image missing, image digest mismatch, CPU/memory/pids/output/time limit, process killed during run and cleanup failure;
- duplicate queue deliveries, lease expiry, application restart, duplicate proposal submission and stale source SHA;
- unauthorized review/approval and attempt to approve a different proposal hash;
- audit verification that no model content appears in ordinary queue status, logs, telemetry or API error detail.

Any missing OS isolation feature, unsupported platform, image verification failure or uncertain cleanup must fail closed. A temporary directory alone is not a sandbox.

## 9. Enablement policy

- This design does not authorize live provider requests. The existing spend and data-sharing ledgers remain deny-by-default, with no new secrets, rate cards, spend limits or grants provisioned.
- Develop and test the artifact ledger and validator first using synthetic fixtures and a fake provider adapter.
- Validate the sandbox on Linux first; Windows/macOS cross-platform claims require separately tested container/runtime support.
- Only after local tests and the owner-confirmed GitHub Actions allowance reset may the integrated CI matrix be run.
- Do not provision Railway or another hosted runtime until the local demo loop and sandbox have passed, and a separate infrastructure/cost approval is recorded.

## 10. Completion definition

Stage 45 is complete only when one integrated commit demonstrates: immutable proposal artifact storage; exact source-SHA binding; strict server-side revalidation; OS-enforced networkless validation; resource and wall-clock limits; crash/retry recovery; durable signed validation evidence; and owner-only review bound to the exact proposal hash.

Until those are demonstrated, the ecosystem is a governed orchestration prototype with a working demo-only preflight, not an autonomous software-development company.
