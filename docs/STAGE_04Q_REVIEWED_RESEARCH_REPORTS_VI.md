# Stage 04Q — Human-reviewed research report rendering

**Date:** 28 November 2026  
**Status:** merged via PR #41, commit `b9a34d080d98a47d125bb40470dcaba3960101d5`; pre-merge Python 3.11/3.12 CI passed. Post-merge CI is recorded in run `46069712747`. Report generation remains a local library operation; no report API, publishing job, or external delivery is enabled.

## Purpose

Stage 04P stores append-only human semantic reviews separately from automatic source-reference claim status. Stage 04Q makes the latest human review visible in the deterministic research report so a reader can see both assessments together without confusing them.

## Report behavior

`render_research_report(..., review_ledger=ClaimReviewLedger(...))` now accepts an optional review ledger.

When supplied:
- it retrieves the newest review for each included claim in one batched SQLite query;
- displays the latest verdict, reviewer ID, review timestamp, review ID, evidence IDs considered, and rationale;
- reports the human judgement under a clearly separate heading;
- retains the automatic claim assessment in its original field;
- does not display earlier verdicts as the current one (the full append-only history remains available through Stage 04P's owner-only API).

When no review ledger is supplied, the report explicitly states that review history was **not loaded**. When the ledger is supplied but no record exists for a claim, it states **no review recorded**. These are intentionally different states.

## Data integrity and trust

- The claim ledger and review ledger must use the same SQLite database path.
- Reviews are retrieved by claim ID; the batched lookup returns at most the newest record per claim.
- Human review does not change claim text, evidence relationships, freshness, or automatic status.
- A human `supports_claim` verdict is not source verification, legal approval, proof of demand, or authorization for an action.
- Reviewer identity, timestamps, rationale, and evidence IDs are shown for auditability.
- Rationale is normalized to one line and Markdown-escaped so it cannot inject headings or report sections.
- The original quote and evidence provenance remain intact.

The report renderer remains deterministic and performs no network or model call.

## Validation

Tests cover:
- latest verdict selection when multiple reviews exist;
- reviewer, timestamp, rationale and evidence-ID display;
- unchanged automatic claim status after rendering;
- distinction between review history not loaded and no review recorded;
- rejection of review ledgers backed by a different database;
- Markdown escaping and multiline-rationale section-injection resistance;
- batched latest-review retrieval for multiple claims.

## Not enabled

- No report API or scheduled report generation is added.
- No report is published, emailed, uploaded, or sent externally.
- No human verdict automatically triggers a product, spending, publishing, or financial action.
- Owner-admin credentials remain unset unless configured by the operator.
- Worker/scheduler deployment and live model-provider calls remain disabled.

## Next gate

A later stage can add a protected local report-preview endpoint using the existing owner-admin authentication. It must preserve the same separation of automatic status and latest human verdict, and it must remain read-only until an independent publishing approval workflow is designed.
