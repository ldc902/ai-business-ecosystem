# Stage 04P — Human semantic review gate for research claims

**Date:** 28 November 2026  
**Status:** implementation and regression tests on branch `stage-04p-human-claim-review-gate`; PR CI is the acceptance gate. The owner review API remains unavailable until an operator configures the separate owner-admin secret and approver identity.

## Purpose

Stage 04O verifies that a model cites an explicitly selected claim ID, evidence ID, recorded relationship, and exact stored excerpt. That proves quotation/provenance matching only. It does not tell whether the excerpt semantically supports the claim.

Stage 04P adds a separate human semantic-review record. It does not alter or overwrite the original source-reference claim ledger.

## Human verdicts

An owner reviewer may record one of four verdicts against a claim and one or more evidence IDs already attached to that claim:

- `supports_claim`
- `contradicts_claim`
- `insufficient_evidence`
- `requires_domain_expert`

Each review includes a bounded rationale, a server-configured reviewer identity, the selected evidence IDs, and a UTC timestamp.

The owner cannot attach an unrelated evidence ID to a claim. The API rejects unknown claims, duplicate or malformed evidence IDs, unrecognized verdicts, invalid rationale, and rationale containing a detected common sensitive-data pattern.

## Append-only history and separation of status

Reviews are stored in `research_claim_semantic_reviews`. Each subsequent review appends a new record; no previous judgement is updated or deleted. The latest review can be displayed alongside the full review history.

Crucially:
- The original claim text and citations are unchanged.
- The deterministic claim status (`source_supported`, `disputed`, `stale`, `unsubstantiated`) is unchanged.
- A human `supports_claim` verdict is a recorded interpretation, not proof of publisher truth, legal correctness, account-specific outcome, or customer demand.
- A human review does not create, promote, or rewrite an evidence-ledger claim, and does not authorize any action.

The two states must be shown separately in downstream reports. A future renderer must not silently equate `supports_claim` with independent verification.

## Owner-authenticated API

The following endpoints require the separate owner-admin bearer credential, not the ordinary application API key:

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/owner/research/claims/{claim_id}/reviews` | Append a human semantic verdict |
| GET | `/v1/owner/research/claims/{claim_id}/reviews` | Read append-only review history |

The reviewer identity is taken only from server configuration `OWNER_APPROVER_ID`; clients cannot supply or impersonate it. The owner-admin API remains fail-closed when `OWNER_ADMIN_API_KEY` is unset. No key is generated or configured by this stage.

The owner can inspect the claim and its bounded source excerpts through the existing authenticated `GET /v1/research/claims` route, then submit a verdict with the owner-admin credential. The review endpoint never fetches a source or calls an LLM.

## Data handling

- Human rationale is length-bounded and screened by the existing common-pattern privacy scanner before persistence.
- Validation errors and audit-facing codes do not include matched values or raw sensitive text.
- Review records store evidence IDs, not duplicated source excerpts or complete source documents.
- The reviewer must manually inspect the source excerpt and its context. The short quotation alone may omit important qualifications.

This privacy screening is best-effort, not full DLP. The operator must not include personal data, bank details, credentials, or confidential seller material in review rationale.

## Not enabled

- No semantic review is automatically performed by a model.
- No claim is marked verified; no source status is changed by a review.
- No LLM, live provider, source fetch, public publishing, spending, purchase, or financial action is triggered.
- The worker/scheduler is not deployed or running.
- Owner-admin credentials remain unset unless the operator configures them in the API process secret store.

## Validation

Tests cover allowed verdicts, evidence-to-claim binding, append-only history, server-supplied reviewer identity, unknown claim/evidence rejection, common-sensitive-pattern blocking, timezone-aware timestamps, separate owner authentication, and the guarantee that human semantic review cannot mutate the source-reference claim status.

## Next gate

A future report renderer may display the latest human review beside the deterministic source-reference status. It must preserve both states, display the reviewer and rationale, and keep unsupported, disputed, stale, and expert-review-required items distinct. The system must still require human approval before public publishing or consequential action.
