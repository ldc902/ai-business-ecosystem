# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Mission:** Build a governed multi-provider AI ecosystem for research, opportunity discovery, planning, products/services, software and non-software production, media/content, marketing/distribution, approved business operations, finance/budget control, revenue experiments, measurement and continuous improvement. Software engineering is one enabling capability, not the entire mission.

## Live repository and deployment gates

- Live `main`: `614b7ecaf3a63a17768d11a74437cbf4b18ada26`.
- Main CI has a verified FastAPI/Starlette compatibility regression. The isolated repair branch `fix/fastapi-telemetry-compatible-range-2026-12-05` at `0ce1ab510e46fd99cb9ab76c2a84e13cc3f08179` passed six exact-head jobs, but it is not merged.
- Open PRs remain stacked in dependency order, including #194–#198; #184 and #186 are also open. Re-fetch their exact heads and checks before any integration.
- Cloudflare Pages can publish a public Preview from branch/PR events and a production Pages deployment on merge to `main`. The owner showed Preview branch control set to `None`, but saving was not confirmed. Treat this as unverified; do not open PRs or merge changes that may trigger an unapproved public deployment.
- The Stage 109A work branch is 216 commits ahead and 1 behind live `main`; do not create a giant direct-to-main PR. Preserve stage dependency order and plan narrow integration separately.

## Stage 109A — validated baseline plus pending correction

- Stage 108 source `dcbd1c9249bb136c4aeb5885189b40189ce569bc` passed six Ubuntu/macOS Intel/Windows × Python 3.11/3.12 jobs.
- Original Stage 109A commit `4e62e5348b619d5a81ebfe69de84c6a6a60d715c` passed exact-head CI [#2527](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47432484021), 6/6. Counts: Ubuntu and macOS Intel each 1,572 passed / 1 skipped; Windows each 1,571 passed / 2 skipped. Each job had 2 warnings.
- Stage 109A reconstructs the pinned complete Git source tree, verifies archive bytes against Git blob IDs, overlays only the validated Stage 108 patch, and writes a disposable tree with a provenance receipt. It does not execute code, run tests inside the checkout, modify the source repository, or create a sandbox.
- A source review found that a top-level `receipt.json` file/directory could collide with the generated receipt. This has been corrected on branch `fix/stage-109a-reserved-receipt-path-2026-12-05` (code/test correction commit `5b5d2470c18347770ca21a9dff8f963be5075474`). Two regression cases reject both a root file and a root directory namespace collision. Later commits on that branch only refresh documentation. The current branch head must be fetched live before dispatch; the correction has not yet been CI-validated.

## One next action

Run exact-head CI for the corrective branch using the owner's authenticated GitHub CLI:

```powershell
$gh = "C:\Program Files\GitHub CLI\gh.exe"
$repo = "ldc902/ai-business-ecosystem"
$branch = "fix/stage-109a-reserved-receipt-path-2026-12-05"

& $gh workflow run ci.yml --repo $repo --ref $branch
```

Then verify the resulting run directly in GitHub. Its head SHA must exactly match the branch head fetched immediately before dispatch; all six matrix jobs must conclude successfully before the corrected Stage 109A is accepted. This workflow is manually dispatched for feature/fix branches; pushes alone do not run it.

## Stage 109B direction — design only

- Do not add an arbitrary shell or agent-supplied command runner.
- Primary candidate: Firecracker microVMs on a dedicated, qualified Linux/KVM host, using the matching Jailer, default seccomp filters, distinct unprivileged task identities, cgroups/resource limits, host-enforced deny-by-default egress, bounded logs and an external watchdog. No host Docker socket, provider credentials, GitHub credentials or writable host repository mounts.
- gVisor is an alternative only after explicit host/runtime qualification; it still relies on host cgroups and container-level network policy.
- No suitable Linux/KVM execution host has been verified. Host qualification is a prerequisite, not a claim that this sandbox exists.
- Stage 109C should later expose only fixed, reviewed test profiles and source-bound evidence, never arbitrary shell input. Stage 109D must handle cancellation, teardown, crash recovery and TTL cleanup.

## Owner approval and reality boundaries

- Keep demo mode, paid provider dispatch and generated-code execution disabled.
- Never place keys or private execution/customer data in chat, code, PRs, logs or this public repository.
- Explicit approval remains required for paid provider use, spending, account/identity/KYC/legal actions, purchases, buyer/customer contact, public publishing, public production deployment and money movement.
- The 10 million VND ceiling is not spending authorization.
- No hosted AI worker/API, unattended business operation, real paid provider call, public product launch, buyer contact, sale, payout or revenue is verified. Railway remains staged/unapplied.

## Resume procedure

1. Read this file, `AGENTS.md`, `docs/PROJECT_STATE.md`, `docs/CONTINUITY_PROTOCOL.md` and the active stage document.
2. Re-fetch live `main`, PRs, exact-head CI and deployment state.
3. Continue one dependency at a time and update the checkpoint after each milestone.
4. Never describe a module, branch, CI run, preview or local queue receipt as a production-operational ecosystem.

**Never treat chat history or an old workflow run as proof of current repository state.**