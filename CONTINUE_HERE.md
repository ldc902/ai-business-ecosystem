# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Mission:** Build a governed multi-provider AI ecosystem for research, opportunity discovery, strategy, products/services, software and non-software production, media/content, marketing/distribution, approved business operations, finance/budget control, revenue experiments and continuous improvement. Software engineering is one enabling capability, not the entire mission.

## Current source of truth

- Live main: 614b7ecaf3a63a17768d11a74437cbf4b18ada26.
- Current detailed checkpoint: docs/PROJECT_STATE.md, latest addendum 38.
- Current active branch: feat/stage-109b-host-qualification-2026-12-05. It descends from the Stage 109A correction branch at exact validated SHA 66f508d00d169f715c7fa28c66b7f1e84c2393b5.
- Stage 109B implementation code commit: 0ab2fc950f03cd81e4c469348f5d1b4ce9b1a9aa. Subsequent commits on this branch update the Stage 109B design document and project checkpoint only; fetch the live branch ref before dispatch.

## Stage 109A — corrective CI passed

Corrective branch fix/stage-109a-reserved-receipt-path-2026-12-05, exact SHA 66f508d00d169f715c7fa28c66b7f1e84c2393b5, passed workflow #2528 (6/6): Ubuntu 3.11/3.12 each 1,574 passed / 1 skipped; macOS Intel 3.11/3.12 each 1,574 / 1; Windows 3.11/3.12 each 1,573 / 2. All six jobs succeeded with two warnings each.

Stage 109A reconstructs and verifies a disposable source checkout and applies the validated patch. It does not execute code or provide an isolation boundary.

## Stage 109B — current implementation

- Design and security acceptance contract: docs/STAGE_109B_HOST_QUALIFICATION_2026-12-05.md.
- Read-only preflight: src/ai_company/sandbox_host_qualification.py.
- Eight unit tests: tests/test_sandbox_host_qualification.py.
- Latest source/test correction commit before this docs refresh: 5eb7030db6b2120fbdb51e73f6bdb92328e7a80f. It fixed the JSON CLI fixture to set all nine security attestations to unknown; do not dispatch against this prior SHA after the handoff update without re-fetching the live branch head.
- CLI entry point in pyproject.toml: ai-ecosystem-sandbox-host-check [--json].
- The probe checks Linux/architecture, non-root identity, /dev/kvm character-device/read-write access, cgroup v2 CPU/memory/I/O/PID controllers, kernel seccomp actions and namespace handles. Reads are bounded to 4 KiB. It does not invoke a subprocess, install, configure, change firewall rules, create namespaces, run Firecracker/Jailer, mount images or execute code.
- Nine security requirements intentionally remain unknown until authenticated host evidence exists: Firecracker/Jailer matching release and hashes; unique non-root UID/GID and resource scope per VM; the active default Firecracker seccomp policy; host/guest kernel and microcode patch baseline; deny-by-default host egress; immutable guest image digests; read-only source input and bounded output-only storage; enforced resource budgets; and independent monitoring/watchdog. The command must remain unqualified and exit non-zero until all mandatory checks are evidenced. The KVM probe uses lstat so a symlink does not pass as the required device node.
- Source and tests were checked for lines over 100 characters; none remain. Exact-head CI for Stage 109B has not run yet.

## One next action

Fetch the live branch head and dispatch exact-head CI:

```powershell
$gh = "C:\Program Files\GitHub CLI\gh.exe"
$repo = "ldc902/ai-business-ecosystem"
$branch = "feat/stage-109b-host-qualification-2026-12-05"

& $gh workflow run ci.yml --repo $repo --ref $branch
```

Verify the new run reports exactly the SHA fetched before dispatch; inspect every job's test summary and final conclusion. This workflow is manually dispatched on feature branches. Do not reuse Stage 109A run #2528 as validation for Stage 109B.

## Host/security decision

Firecracker microVM is the primary candidate, only on a dedicated, qualified Linux/KVM host, with its matching Jailer, default seccomp, per-VM non-root identity, cgroup limits, host-enforced no-egress networking, immutable images, bounded logs/storage, watchdog and external cleanup. gVisor remains a separately qualified alternative; its security model still relies on host cgroups and container-level network policy. No suitable Linux/KVM host is currently verified. No host was provisioned, no paid compute was started, and no guest was run.

Do not start the privileged launcher or enable execution until Stage 109B host qualification and authenticated attestation are complete.

## Integration and approval gates

- Main still has the FastAPI/Starlette dependency regression; isolated repair 0ce1ab510e46fd99cb9ab76c2a84e13cc3f08179 passed its own CI but is not merged.
- Existing PRs remain stacked in dependency order; re-fetch all live heads/checks before integration.
- Cloudflare Pages Preview suppression is not confirmed saved. Do not open a PR that may trigger an unapproved public preview. Main merge may also publish production Pages; keep that separate publication gate.
- Keep demo mode, paid provider dispatch and generated-code execution disabled.
- Never place API keys, private execution evidence or customer data in this public repository. Explicit approval remains necessary for spending, account/KYC/legal commitments, provider calls, purchases, buyer contact, publication, production deployment and money movement.
- No hosted AI worker/API, live provider use, public product launch, customer contact, sale, payout or revenue is verified. Railway remains staged/unapplied.

## Resume procedure

1. Read this file, AGENTS.md, docs/PROJECT_STATE.md, docs/CONTINUITY_PROTOCOL.md and the active stage document.
2. Re-fetch main, exact branch/PR heads, checks and deployment state.
3. Continue the first incomplete dependency in small increments and update docs/PROJECT_STATE.md after each milestone.
4. Never equate a branch, green CI, Pages preview or local queue receipt with a production-operational AI ecosystem.

**Never treat chat history or an old workflow run as proof of current repository state.**
