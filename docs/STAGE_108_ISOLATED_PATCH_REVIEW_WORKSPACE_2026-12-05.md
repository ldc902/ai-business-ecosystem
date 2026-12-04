# Stage 108 — isolated sparse patch-review workspace

**Date:** 5 December 2026  
**Base:** Stage 107 encrypted patch-bundle transport at `fb2e7edd6352b0a9fd56c0735f47a5cb0b3b0b71`  
**Scope:** materialize a validated source-bound patch into an isolated before/after review snapshot; no source-repository write or code execution

## Position in the ecosystem

The AI ecosystem's objective is broader than software engineering. It must ultimately research opportunities, coordinate specialist agents, create products and content, manage approved business workflows, measure outcomes, and improve its own operating plan. Governed software development is one enabling capability in that wider organization, not the entire mission.

Stage 108 advances only the engineering capability: it gives an independent reviewer a reproducible, local before/after representation of proposed file changes. It does not make the ecosystem's research, content, marketing, sales, financial, or business-operation capabilities operational by itself.

## Stage 107 validation evidence

Stage 107 code is pinned at `fb2e7edd6352b0a9fd56c0735f47a5cb0b3b0b71`.

- Workflow run [47416966540](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47416966540) validated that exact SHA. Ubuntu 3.11/3.12 and Windows 3.11/3.12 passed; each reported 1,549 passed, 1 skipped and 2 warnings.
- The two `macos-latest` jobs in that run remained queued without assigned runners.
- To validate macOS without TinyFish, a separate branch was created from the Stage 107 SHA and changed only the CI matrix label to `macos-15-intel`; the Python versions remained 3.11 and 3.12.
- Supplemental workflow run [47420024950](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47420024950) passed both macOS Intel jobs. Each reported 1,549 passed, 1 skipped and 2 warnings.
- The supplemental run is macOS Intel evidence. It is not evidence that the original `macos-latest` jobs (Apple Silicon) eventually ran.

No Stage 107 source file changed in the supplemental CI branch.

## Implemented

Add `LocalPatchBundleMaterializer` in `src/ai_company/agent_patch_workspace.py`.

- Requires a structurally valid Stage 107 bundle, a matching `awaiting_review` run, and an exact same-run manifest. It fails closed if owner approval, execution, or live patch-application flags are not in the required non-authorizing state.
- Reconstructs the immutable development task and rechecks the Stage 103 write allowlist using `DevelopmentTask`, `ProposedFileChange`, and `validate_patch_manifest`.
- Rechecks each candidate file's exact path, operation, UTF-8 byte count, and SHA-256 digest against the manifest even after the Stage 107 validator has returned a valid report.
- Reads source bytes from the exact Git commit object, not from the mutable working tree. It uses the existing bounded Git runner and its isolated environment; it does not invoke a shell.
- Permits `modify` only for an existing regular tracked blob. Permits `create` only when that path and its descendants do not exist. It rejects source path case aliases, non-file parent collisions, symlink blobs, submodules, non-UTF-8 source files, and oversized source files.
- Requires the dedicated workspace root to exist and be disjoint from the source repository. It writes only to a run-and-bundle-specific directory under that root.
- Produces a sparse review snapshot with `before/` copies for modified files, `after/` candidate files, and a metadata-only `receipt.json` containing source provenance, hashes, sizes, and non-authorizing flags. It does not copy the complete repository.
- Requires the workspace root to be user-private on POSIX systems, requests mode 0700 for created directories and 0600 for files, creates files exclusively, refuses overwrites, rejects symbolic links and Windows reparse points, flushes file writes, and verifies exact bytes on idempotent replay. On Windows, standard-library mode bits do not enforce NTFS ACLs; the configured workspace root must inherit an owner-controlled ACL.
- A replay returns the same workspace only if the complete expected file set, receipt, and all file bytes still match. A modified or partial prior workspace fails closed.

## Resource limits

- Up to 50 files per bundle.
- Maximum 1,000,000 UTF-8 bytes per candidate file and 5,000,000 aggregate candidate bytes.
- Maximum 1,000,000 bytes per original source file and 5,000,000 aggregate original source bytes.
- Maximum 20,000 tracked source entries and 16 MiB for the Git tree listing.
- Maximum 30 seconds total materialization time; each bounded Git command is capped at 5 seconds.
- The receipt is limited to 64 KiB.

## Explicit non-goals and current boundary

- The workspace is a sparse before/after review snapshot, not a full runnable repository checkout.
- No file is written into the source repository or a tracked working tree.
- No source code, build script, test, shell command, plugin, or model provider is executed.
- No API route, worker dispatch, CLI entry point, automatic cleanup service, approval grant, patch-application capability, GitHub PR, merge, public deployment, or paid call is introduced.
- Owner approval remains required for consequential external actions. The report does not authorize execution or live patch application.

Stage 109 should separately design a complete disposable project checkout and an execution sandbox with explicit isolation, process/network/resource limits, provenance, independent test results, cleanup and recovery. It must not treat this sparse Stage 108 workspace as a runnable project.

## CI matrix for this branch

The branch keeps the six-job Ubuntu/Windows/macOS × Python 3.11/3.12 matrix and uses the verified `macos-15-intel` label in place of the previously queued `macos-latest` label. This avoids repeating the unresolved Apple Silicon runner queue while retaining a macOS test on both supported Python versions. The matrix change is limited to `.github/workflows/ci.yml`; application source and tests are unchanged by it.

## Tests added

`tests/test_agent_patch_workspace.py` adds 15 focused tests for sparse before/after creation, source immutability, pinned-Git reads despite dirty working files, idempotent replay, tamper detection, symlink rejection, POSIX workspace permissions, invalid validation flags, write-scope mismatch, create/modify source conflicts, non-UTF-8 source files, digest rechecking, and source-binding mismatch.

The first exact-head CI attempt exposed fixture defects: the test fixture used `app/**`, which Stage 103 correctly rejects as an over-broad recursive scope; the overlap test also had not created its workspace root. These are test-fixture issues, not reasons to weaken Stage 103. Both fixtures have been corrected to use the narrower `app/source/*` scope and an existing workspace directory. A POSIX private-root check and its regression test were also added. The corrected tests still require a new exact-SHA CI run.

## Delivery status

- Stage 107 source and supplemental macOS Intel CI: validated as described above.
- Stage 108 implementation and focused tests: committed on `feat/stage-108-isolated-patch-workspace-2026-12-05`; exact-head CI pending.
- No PR was opened, avoiding a new public Cloudflare Pages preview.
- No merge, deployment, production operation, customer contact, spending, sale, or revenue is claimed.
