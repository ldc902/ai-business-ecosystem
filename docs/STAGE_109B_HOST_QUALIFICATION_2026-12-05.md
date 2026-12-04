# Stage 109B — Firecracker host qualification and isolation design

**Date:** 5 December 2026  
**Prerequisite:** Stage 109A corrected checkout branch fix/stage-109a-reserved-receipt-path-2026-12-05, exact SHA 66f508d00d169f715c7fa28c66b7f1e84c2393b5, CI run [#2528](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47436255629), 6/6 jobs successful.  
**Implementation branch:** feat/stage-109b-host-qualification-2026-12-05  
**Current implementation head:** recorded in the branch and project checkpoint; re-fetch before dispatching CI.  
**Scope of this increment:** security decision record plus a read-only host-capability preflight. It does not install, configure, start or execute a sandbox.

## 1. Decision

Use **Firecracker microVMs as the first execution-isolation target**, subject to actual host qualification. Do not treat Docker alone, a subprocess, a temporary directory, or the current Windows/macOS GitHub CI runners as an execution sandbox for adversarial project code.

Firecracker depends on Linux KVM and hardware virtualization. Its production guidance requires defense in depth: the matching Jailer, seccomp, cgroups/resource limits, dedicated non-privileged identities, trusted path ownership, host patching and host-side network filtering. Firecracker does not itself filter guest egress traffic.

Official engineering references:

- [Firecracker production host setup](https://github.com/firecracker-microvm/firecracker/blob/main/docs/prod-host-setup.md)
- [Firecracker Jailer](https://github.com/firecracker-microvm/firecracker/blob/main/docs/jailer.md)
- [Firecracker seccomp](https://github.com/firecracker-microvm/firecracker/blob/main/docs/seccomp.md)
- [Firecracker design and security boundaries](https://github.com/firecracker-microvm/firecracker/blob/main/docs/design.md)

gVisor remains a separately evaluated alternative, not an automatic fallback. Its security model explicitly relies on host cgroups for resource exhaustion controls and container-level network policy for egress enforcement: [gVisor security model](https://gvisor.dev/docs/architecture_guide/security/). A gVisor decision would therefore require its own host, runtime, kernel-attack-surface and adversarial-test qualification.

## 2. Proposed execution boundary

The control plane and an execution guest must be separate trust domains.

1. The existing coordinator/worker receives a source-bound development task and an independently reviewed patch.
2. Stage 108 creates the sparse before/after patch workspace; Stage 109A reconstructs the exact pinned repository tree and overlays only validated patch bytes.
3. A narrow host-side broker accepts a typed job envelope. It must not accept an agent-supplied shell command, arbitrary host path, runtime flag, device mapping, environment variable, network destination or privilege setting.
4. The broker creates one ephemeral Firecracker microVM per job using a pinned Firecracker/Jailer release, immutable kernel/rootfs digests and per-run resource budgets.
5. The guest receives the pinned candidate source as read-only input. Only a separate bounded output channel is writable. The original checkout, Git metadata, host credentials, provider keys, owner secrets, database files and production sockets are never mounted into the guest.
6. Network access is denied by default at the host boundary. The first execution profile should have no egress. Any later allowlist requires explicit destination policy and adversarial verification; guest-side policy alone is insufficient.
7. The broker captures source SHA, patch receipt digest, guest image digests, fixed profile ID, start/end times, exit status, resource/timeout outcome and bounded output digests. It returns a candidate artifact for the existing independent reviewer; execution never authorizes merge or deployment.

The API/control plane must not run as the host root user. If Jailer setup requires elevated host operations, those operations belong to a very small, separately controlled launcher/broker surface; agents and guest processes never receive host-root authority. Use a unique non-privileged UID/GID and isolated resource scope per VM. Do not claim the entire launch path is rootless until that is proven on the selected host.

## 3. Mandatory host requirements

A host is not qualified merely because Firecracker binaries are installed.

| Area | Required evidence before enabling a guest |
|---|---|
| Platform | Dedicated Linux host; supported x86_64 or aarch64 hardware; virtualization extensions and KVM available |
| Kernel maintenance | Host and guest kernels patched to the approved baseline; host microcode patch status evidenced |
| KVM | /dev/kvm is a character device and the constrained launcher can access it |
| Jailer | Firecracker and Jailer are from the same supported release; expected static Firecracker binary; binary hashes and trusted, non-unprivileged-writable parent paths recorded |
| Identity | Dedicated non-root runtime identity; unique per-VM UID/GID and resource scope; no agent or guest host-root access |
| Kernel isolation | Default restrictive Firecracker seccomp filters remain enabled; no --no-seccomp or weakened debug/experimental build |
| Cgroups | cgroup v2 hierarchy with CPU, memory, I/O and PID controllers available and actually applied to every guest |
| Network | Host-enforced deny-by-default egress, no host/metadata/private-network access, no TAP bypass, and adversarial reachability tests |
| Storage | Immutable, digest-pinned guest images; source mounted read-only; output-only bounded volume; no host filesystem escape |
| Resource caps | Enforced CPU, memory, PID, disk, file-size, file-descriptor, network and log ceilings plus a hard wall-clock timeout |
| Device/logging | No unnecessary devices; serial output disabled or strictly rate-limited and backed by bounded storage |
| Lifecycle | Out-of-band kill/watchdog, cancellation, crash detection, cleanup and orphan recovery tested |
| Observability | Host-level audit/metrics and a per-run provenance receipt; guest output cannot forge host observations |

Do not copy resource numbers from a demo or assume safe universal defaults. Limits must be selected against the real host capacity, expected workload and cost budget, then tested under contention and hostile workloads.

## 4. Read-only preflight delivered in this increment

New command: **ai-ecosystem-sandbox-host-check [--json]**.

Implementation: src/ai_company/sandbox_host_qualification.py  
Tests: tests/test_sandbox_host_qualification.py  
Console entry point: ai-ecosystem-sandbox-host-check

The probe reads only standard host facts:

- Linux platform and supported CPU architecture;
- effective UID must be non-root;
- /dev/kvm must be a character device and readable/writable by the invoking identity;
- cgroup v2 cpu, memory, io and pids controllers must be visible;
- required kernel seccomp actions must be exposed;
- expected mount, network, PID and user namespace handles must exist.

The probe bounds reads from procfs to 4 KiB. It does not invoke a shell or subprocess, install packages, run Firecracker/Jailer, create namespaces, change permissions, alter firewall rules, write files, mount images, allocate resources, contact a provider or start a guest.

**Important:** namespace handles and KVM access are capability signals, not proof that a secure Jailer launch or an effective isolation policy exists. The command deliberately leaves the following mandatory controls as unknown: matching Firecracker/Jailer release and hashes; unique non-privileged UID/GID and resource scope per VM; the active default Firecracker seccomp policy; kernel/microcode patch baseline; active deny-by-default egress policy; immutable guest-image digests; the read-only source and bounded output-only storage boundary; enforced resource limits; and independent monitoring/kill watchdog. Consequently the current command must report **Qualified: NO** until a separate authenticated host-attestation contract is designed and those controls are independently evidenced. A positive hardware preflight alone must never enable execution.

Exit code is 0 only when every required check is positively verified; otherwise it is non-zero. JSON output contains check keys/statuses and sanitized detail only, not host paths or secret values.

## 5. Acceptance criteria for Stage 109B

Stage 109B is not complete until all criteria below have evidence tied to one exact host image/configuration:

- [ ] A dedicated Linux/KVM host is identified without assuming nested virtualization or an unapproved paid resource.
- [ ] Host kernel, guest kernel and microcode patch baseline is recorded.
- [ ] Firecracker and Jailer release pairing, supported build type, hashes, trusted ownership and parent-directory permissions are verified.
- [ ] A constrained broker can provision and tear down one VM with a dedicated non-root UID/GID; agents cannot invoke Jailer or configure VM devices directly.
- [ ] Default seccomp filters are active and tested; no debug/experimental binary is used.
- [ ] cgroup v2 CPU, memory, I/O and PID limits are attached to each VM and shown to cap adversarial workloads.
- [ ] Host firewall tests prove that the guest cannot reach the public Internet, host services, loopback, private networks or metadata endpoints by default.
- [ ] A guest cannot modify the pinned source snapshot or read host files, credentials, control-plane state, provider secrets or another run's data.
- [ ] Disk, output, file descriptors, serial/log output, wall time and process count are bounded; the watchdog kills an over-limit guest from outside the guest.
- [ ] Crash, cancellation, partial boot, timeout, orphan and repeated-cleanup scenarios are idempotent and auditable.
- [ ] Host attestation is authenticated and bound to host identity/config digest; an agent cannot self-assert a security check.
- [ ] Independent adversarial tests pass on the exact broker/runtime commit and immutable image digests.

Until every mandatory criterion passes, execution_enabled remains false and no agent-generated code is executed.

## 6. Current evidence and blockers

- Stage 109A corrected checkout passed 6/6 CI jobs on exact SHA 66f508d00d169f715c7fa28c66b7f1e84c2393b5; see [run #2528](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47436255629).
- Stage 109B's read-only host probe, eight focused unit tests and security design passed exact-head workflow [#2529](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47440241499) on SHA `0ac4f3245313b6e8f7c327e6a87d209392e91da7`; all six Ubuntu/macOS Intel/Windows × Python 3.11/3.12 jobs succeeded. Per-job totals: Ubuntu and macOS each 1,582 passed / 1 skipped; Windows each 1,581 passed / 2 skipped; every job reported two warnings. This is code/CI validation only, not host qualification.
- No dedicated Linux/KVM host, host attestation, Firecracker/Jailer installation, sandbox deployment, execution, or adversarial host test is evidenced.
- No infrastructure spending, credential access, provider call, publication, buyer contact or production deployment is part of this stage.
- The repository's Cloudflare Pages Preview branch suppression setting is not confirmed saved. Do not open a PR until a PR preview cannot cause an unapproved public publication.

## 7. Next stage boundaries

- **109B.2 — authenticated host attestation:** design recorded in [STAGE_109B2_AUTHENTICATED_HOST_ATTESTATION_2026-12-05.md](STAGE_109B2_AUTHENTICATED_HOST_ATTESTATION_2026-12-05.md). It defines a verifier-centred RATS/TPM quote, nonce freshness, event-log appraisal, runtime evidence, signed result and fail-closed admission contract. No executable verifier or TPM integration has been implemented; the design is not proof of host trust.
- **109B.3 — constrained launcher:** only after a host and attestation are accepted, build the minimal broker/Jailer integration with fixed policy; never add an arbitrary shell API.
- **109C — fixed test profiles and evidence:** map reviewed project types to fixed command templates and collect bounded source/image/profile/exit/resource provenance.
- **109D — cleanup and recovery:** prove teardown, cancellation, crash recovery, TTL cleanup, orphan detection and non-destructive audit receipts.

Do not start 109B.3 or enable arbitrary execution before a real host passes the complete 109B acceptance contract.
