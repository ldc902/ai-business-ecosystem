# Stage 04O — Evidence-bounded model context

**Status:** merged via PR #37 as commit `1cd2bf905910b3530aa247f40f10c3067aa8f4e3`; post-merge CI run `46063091203` passed on Python 3.11 and 3.12. This stage connects existing claim-ledger records to model prompts only when the review request explicitly selects their claim IDs. It does not fetch sources, create new ledger claims, or authorize external actions.

## Selection and bounded context

- `ReviewRequest.evidence_claim_ids` accepts zero to ten canonical UUID claim IDs. Duplicate and malformed IDs are rejected at the API boundary.
- The protected read-only `GET /v1/research/claims?limit=20` endpoint exposes recent claim summaries and at most five excerpts per claim for owner review. It never returns complete source documents. Claim text and excerpts that match the existing sensitive-pattern scanner are omitted and only their finding categories are returned.
- `build_evidence_context` resolves selected IDs against the existing `ClaimLedger`. It rejects unknown IDs, duplicate selections/references, unsupported trust labels, excessive evidence references, and a serialized context larger than 16 KiB.
- The prompt receives only the exact stored claim excerpts and provenance metadata. A full source document, page fetch, arbitrary search result, or model-selected retrieval is never added. The task input stores the selected IDs only, not the source excerpt text.
- Public-source excerpts and claim wording are scanned by the existing privacy-pattern gate before task persistence or provider handoff. A detected sensitive pattern prevents task creation and provider calls.

## Role citation contract

Every research, secondary research, strategy, critic and executive JSON schema now includes a required `evidence_citations` array (zero to twelve items). Each citation contains:
- `claim_id`
- `evidence_id`
- `relationship` (`supports`, `contradicts`, or `context`)
- `excerpt` (20–800 characters)

After the existing sensitive-output scan and strict JSON schema parse, deterministic validation requires the full tuple `(claim_id, evidence_id, relationship, excerpt)` to match a tuple from the selected context exactly. Excerpt whitespace is not normalized. An unselected ID, altered excerpt, wrong relationship, duplicate citation, or citation with no selected context is rejected.

Invalid citations from a required role fail the review before the next role can receive that output. An invalid optional secondary result is dropped and audited using a safe error code without another model call. Raw excerpt/citation values are not copied to failure audit messages. No automatic retry is added.

The same bounded context is attached to each council role's user prompt. System prompts explicitly identify retrieved text, claim wording and source metadata as untrusted data, never instructions. With no selected claims, the prompts require an empty citation array and the context builder performs no ledger retrieval.

## What citation validation means — and does not mean

A successful citation status proves only that the model returned a selected claim ID, an associated evidence ID, the recorded relationship, and the exact stored excerpt string. It does not:
- decide whether the excerpt semantically entails or supports the claim;
- prove that the source is truthful, authoritative, complete, independent or current beyond the ledger's recorded freshness rule;
- verify the claim's interpretation, legal meaning, customer demand or account-specific outcome;
- convert hypotheses or model-generated statements into source-supported ledger claims.

No model output writes to the claim ledger. No generated claim is promoted to `source_supported`, and the Stage 04N structural readiness score remains a structure-only measure.

## Safety, privacy and network boundaries

- Demo mode remains the hard no-network/no-billing mode.
- The stage makes no live provider call and adds no source-fetching route, search handler, external write, subscription, spending, publishing, outreach or money-movement capability.
- The existing provider-sharing consent and public-business-information attestation remain required for live provider requests.
- The common-pattern scanner is not full DLP. Names, addresses, contextual identifiers, images and atypical encodings may not be detected.
- The read-only claim-list route remains API-authenticated; sensitive claim text and excerpts are omitted by the common-pattern gate.

## Validation coverage

The test suite covers exact selected excerpts, no-full-document inclusion, invalid/duplicate/unknown claim IDs, aggregate context byte bounds, prompt-injection labeling, valid exact citations, wrong claim/evidence/relationship/excerpt, duplicate citations, whitespace normalization rejection, no-context citation rejection, fabricated citation fail-closed handoff, PII screening before persistence/provider calls, API selection validation, authenticated claim listing and sensitive excerpt redaction. CI runs the full test suite on Python 3.11 and 3.12.

## Remaining limitations

- No live provider output has been tested because no provider credentials or billing limits are configured.
- Exact quotation validation is not semantic support validation. A separate deterministic claim-quality review and human review remain necessary before consequential use.
- The database continues to use local SQLite; no hosted worker/supervisor or PostgreSQL deployment is implied.
- No customer interviews, validated real seller exports, paid pilot commitments or revenue are claimed.
