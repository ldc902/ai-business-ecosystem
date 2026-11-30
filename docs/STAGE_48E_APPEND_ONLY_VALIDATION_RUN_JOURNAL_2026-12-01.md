# Stage 48E — append-only proposal validation run journal

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Primary implementation commit:** `8cac3d24e70d4fff471c0b797d0532b3613f83c6`  
**Latest integration commit:** recorded in the implementation stage index; this report is maintained alongside the implementation  
**Status:** **Journal implementation integrated; regression tests authored but not executed. Real-host OCI acceptance remains blocked/unverified.**

## 1. Scope

Stage 48E adds durable evidence for each owner-initiated proposal validation attempt. It builds on Stage 48D's trusted snapshot materializer, fixed OCI validator, and owner-admin validation endpoint. It does not enable sandbox execution or change the false-by-default execution/attestation configuration.

## 2. Implementation

### Immutable run identity

Each attempt receives a UUID run ID and an immutable record containing:

- proposal ID;
- full artifact SHA-256;
- pinned source Git SHA;
- manifest SHA-256;
- exact validator image reference and extracted immutable image digest;
- validator version;
- SHA-256 fingerprint of the repository-owned fixed command profile;
- UTC start timestamp.

The service obtains the artifact/source/manifest identity before allocating a workspace. It inserts the run identity and initial event atomically before checking sandbox gates or creating a snapshot. A disabled or unattested request is therefore recorded as a blocked attempt without materializing a snapshot.

### Append-only event stream

The journal stores ordered events for attempt start, gate block, snapshot materialization, validator completion, failure, snapshot cleanup, and terminal status.

SQLite triggers reject UPDATE/DELETE against run identity and event rows. Each event is inserted under `BEGIN IMMEDIATE` and a per-run sequence number. A run cannot receive additional events after its terminal event. The terminal payload is validated before it is recorded.

Step records contain command IDs, timestamps, exit codes, timeout/truncation flags, per-step container cleanup status, failure codes, and SHA-256 digests/byte counts of output. Raw output, prompt content, workspace path, and secrets are not stored in the journal.

### Provenance and cleanup checks

Before returning a result, the service verifies that:

- the materialized snapshot's artifact/source/manifest identity matches the metadata captured at attempt start;
- the validator result's source SHA and manifest SHA match the snapshot;
- the validator result's image reference and version match the configured pinned image/version;
- the returned step sequence matches a prefix of the fixed command profile, and a successful result includes every expected step with successful outcomes;
- every OCI container cleanup is verified; an inconsistent success claim or unverified container cleanup is rejected;
- the disposable snapshot is removed successfully;
- the terminal journal event can be committed.

A mismatch or cleanup failure is recorded and fails closed. A journal write failure also prevents a successful validation response. Attempts that fail during snapshot materialization are recorded with cleanup status as unverified because no returned snapshot handle exists for independent verification.

## 3. Owner-readable API

The existing owner-admin POST route now returns the validation `run_id`. Two owner-admin read routes were added:

- `GET /v1/owner/proposals/{proposal_id}/validation-runs` — bounded recent attempts for one proposal;
- `GET /v1/owner/validation-runs/{run_id}` — one attempt and its ordered events.

These routes use the separate owner-admin authentication. The proposal list verifies that the proposal exists. Responses expose hashes, validator metadata, step evidence, and event status only; they do not expose snapshot workspace paths or stored proposal contents.

## 4. Tests authored

The existing validation tests were updated to inject the journal and assert:
- attempts are recorded before snapshot materialization;
- disabled/unattested attempts are persisted as blocked;
- successful validation records provenance, per-step output digest, and cleanup;
- runner exceptions and provenance mismatches produce failed attempts;
- snapshot cleanup failure produces a terminal `cleanup_failed` record;
- image/version mismatch is rejected;
- a nominally successful result with unverified OCI container cleanup is rejected and journaled as `cleanup_failed`.

A dedicated ledger test module covers persistence across reopening the database, run/event identity binding, digest validation, update/delete triggers, bounded event payloads, started/incomplete attempts, and rejection of events after finalization. The API test suite covers owner-only history access and persisted event retrieval.

**Execution status:** these tests have been written and read back from GitHub, but they have **not** been executed in this session. No passing test count is claimed. No GitHub Actions run was triggered.

## 5. Security and operational limits

- `PROPOSAL_SANDBOX_ENABLED=false` and `PROPOSAL_SANDBOX_SECURITY_ATTESTED=false` remain the defaults.
- This session's recovered host previously lacked Docker/Podman/OCI runtime capability and denied network namespace creation. That is not a real-host acceptance environment.
- No OCI container was launched, no generated code was executed, and no host-shell fallback was used.
- Database triggers provide application/database-level immutability for ordinary UPDATE/DELETE operations; this is not a separately signed or externally anchored tamper-proof audit service.
- A database administrator able to alter the schema or remove triggers is outside this local SQLite trust boundary. Protect the database file and backups accordingly.

## 6. Cost and external effects

- GitHub source/documentation writes only.
- No GitHub Actions run, provider request, paid token, hosted resource, deployment, marketplace listing, customer message, advertisement, purchase, contract, payout, or account upgrade.
- No provider key, bank detail, phone number, or other secret was requested or committed.

## 7. Remaining acceptance work

1. Run focused Stage 48E tests and the broader proposal/security regression selection in a trusted Python 3.11/3.12 environment; record exact commands, exit codes, and commit SHA.
2. On a real target host with an OCI-compatible runtime, perform Stage 48B negative and positive isolation checks using the exact pinned image; verify network isolation, read-only source mount, non-root execution, limits, timeout behavior, container deletion, and host/snapshot cleanup.
3. Review the evidence independently before enabling any execution setting. Until then, keep both sandbox flags false.

The durable journal and owner history API are implemented. The real-host sandbox security acceptance and test execution remain open; Stage 48E must not be marked fully accepted or used to enable code execution yet.
