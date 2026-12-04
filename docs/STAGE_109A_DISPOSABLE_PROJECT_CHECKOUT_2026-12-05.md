# Stage 109A — complete disposable project checkout

**Date:** 5 December 2026  
**Base:** validated Stage 108 source commit `dcbd1c9249bb136c4aeb5885189b40189ce569bc`  
**Branch:** `feat/stage-109a-disposable-project-checkout-2026-12-05`  
**Scope:** reconstruct the exact pinned Git source tree into a private disposable directory, overlay the verified Stage 108 patch, and produce independently checkable provenance. Execution remains disabled.

## Position in the ecosystem

The owner directive describes a multi-provider AI ecosystem that researches opportunities, plans and coordinates specialist agents, builds products and services, creates media and content, manages approved business workflows, and aims to generate sustainable revenue. Autonomous software engineering is one enabling capability, not the complete mission. Stage 109A advances only the safe development pipeline; it does not make research, marketing, sales, finance, publication, or production operations operational.

## Implemented

Add `DisposableProjectCheckoutBuilder` in `src/ai_company/disposable_checkout.py`.

The builder accepts a `PatchWorkspaceReference` from Stage 108 and:

1. Requires three existing, pairwise-disjoint roots: the pinned Git source repository, the Stage 108 sparse patch workspace root, and a dedicated disposable-checkout root.
2. Re-verifies the Stage 108 receipt SHA-256, canonical JSON representation, UUID bindings, non-authorizing flags, exact before/after file inventory, byte counts and per-file SHA-256 digests. It rejects extra files/directories, missing files, links, reparse points, and a patch workspace outside its designated root.
3. Resolves the exact 40-character source commit, reads the recursive Git tree, and rejects symlinks, submodules, unsupported modes, invalid UTF-8 paths, case aliases, path traversal, reserved Git/credential paths, and file/directory collisions.
4. Uses bounded `git archive` against the pinned commit. It does not call `tarfile.extract` or follow archive links. Each archive regular file is read as data and checked against the Git blob object ID; the complete archive inventory must match the Git tree exactly. Export filters or substitutions that alter/miss files fail closed.
5. Rechecks every Stage 108 `before/` file against the pinned source bytes, then overlays only the corresponding `after/` candidates. Create operations cannot overwrite source paths; modify operations require exact original bytes.
6. Writes the complete effective project tree plus a canonical metadata-only `receipt.json` to the separate private checkout root. It does not create `.git`, alter the source repository, invoke a shell, run a build, run tests, or execute generated code.
7. Records the pinned source SHA, Stage 108 receipt digest, per-file Git blob IDs, file modes, SHA-256 digests, source/effective byte totals and patch provenance. Replay verifies the full path inventory, contents, receipt and executable-mode bits before returning an existing checkout.
8. Removes a partially-created checkout on an ordinary materialization error. It never deletes or overwrites a pre-existing checkout.

## Resource limits

- 20,000 tracked source files and 16 MiB recursive Git-tree listing.
- 192 MiB maximum Git archive output.
- 32 MiB per source file and 128 MiB aggregate source/effective checkout bytes.
- 8 MiB maximum checkout receipt.
- 180 seconds total operation time, with each Git command bounded to at most 10 seconds.
- All source paths must be portable and unambiguous across case-insensitive filesystems.

These are v1 ceilings, not guarantees that every repository under those limits will finish within the time budget. The operation must fail closed if a limit is reached.

## Isolation and trust boundary

- POSIX roots and created directories are private to the current user; files are created owner-only, with executable bits preserved for Git mode `100755`. On Windows, standard-library mode bits do not enforce NTFS ACLs; configured roots must inherit an owner-controlled ACL.
- The full checkout is an untrusted candidate workspace. The root-level `receipt.json` namespace is reserved for checkout provenance; source files or directories rooted there are rejected to prevent metadata collisions. The receipt is self-consistency/provenance metadata, not a digital signature and not independent proof of who ran a test.
- A successful materialization does not authorize code execution, patch application to the source repository, owner acceptance, PR creation, merging, deployment, provider calls, or external actions.
- No network access is needed for reconstruction after the exact source commit is present in the local Git object database. The builder uses the bounded Git runner and an isolated Git environment.

## Acceptance tests added

`tests/test_disposable_checkout.py` covers complete source reconstruction, patch overlay, preservation of unmodified text and binary files, executable mode preservation, absence of a `.git` directory, source-repository immutability, idempotent replay, full-checkout tamper detection, Stage 108 before-snapshot tamper rejection, source symlink rejection, root-overlap rejection, and patch-workspace path binding.

Exact-head CI is the authority for whether these tests pass. No local test result is claimed by this document.

## Explicit non-goals

- No execution sandbox, container, microVM, gVisor runtime, shell-command interface, generated test runner, or arbitrary command execution is introduced.
- No OS process isolation, network policy, CPU/memory/process/disk quota enforcement, watchdog, or hostile-code containment is claimed.
- No API endpoint or worker dispatch is connected.
- No credential, provider key, owner secret, or paid service is accessed.
- No public PR/preview is opened from this branch while the Cloudflare Pages branch-preview setting remains unconfirmed as saved.

## Next stages

- **109B — execution isolation design and host qualification:** select the actual dedicated Linux execution host/runtime, establish kernel isolation, rootless/non-root policy, deny-by-default network, immutable runtime image, syscall policy, cgroups/resource quotas, process kill/timeout, storage boundaries, and host/guest observability. Do not enable arbitrary code execution until these controls are implemented and tested against adversarial cases.
- **109C — fixed test profiles and evidence:** map only approved project test profiles to fixed command templates; no agent-supplied shell. Capture source SHA, patch receipt SHA, runtime image digest, profile ID, exit code, bounded output digests and resource/timeout outcome. Keep raw logs bounded and redact secrets.
- **109D — cleanup and recovery:** idempotent lifecycle state, cancellation, guest termination, crash recovery, TTL cleanup, orphan detection and audit receipts; cleanup must never delete the source checkout or unrelated user data.

## Current boundary

Stage 108 passed six exact-commit CI jobs on Ubuntu, Windows and macOS Intel, Python 3.11/3.12, on source SHA `dcbd1c9249bb136c4aeb5885189b40189ce569bc`.

The original Stage 109A implementation commit `4e62e5348b619d5a81ebfe69de84c6a6a60d715c` passed exact-head CI run [#2527](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47432484021), 6/6 jobs. Ubuntu and macOS Intel each reported 1,572 passed and 1 skipped per Python version; Windows reported 1,571 passed and 2 skipped per Python version. Each job reported 2 warnings.

A post-CI source review identified a provenance-file collision edge case: a source path rooted at `receipt.json` could collide with the checkout's own root receipt. The corrective branch `fix/stage-109a-reserved-receipt-path-2026-12-05` rejects that top-level namespace (including a directory of that name) and adds two parametrized regression cases. The code/test correction commit is `5b5d2470c18347770ca21a9dff8f963be5075474`; subsequent commits on the same branch update only the handoff and project checkpoint. Fetch the branch head immediately before dispatch and require the workflow run's head SHA to match it exactly. The successful #2527 run does not validate this correction.

No Stage 109 code is merged into `main`, and no production worker, execution sandbox, sale, payout or revenue is established.
