# Stage 04I — Evidence-backed claim ledger

**Date:** 28 November 2026  
**Status:** merged into `main` via PR #24, commit `4539432a646955ba60494ee424fdb31b88817ea5`; PR and post-merge CI passed on Python 3.11 and 3.12. No LLM synthesis or automatic claim generation is enabled.

## Purpose

Stage 04H can refresh public sources and preserve provenance, but a collection of pages is not a research conclusion. Before an agent writes a market report, every factual statement needs a traceable source excerpt, a relationship to that source, a freshness assessment, and a record of conflicting evidence.

Stage 04I adds a deterministic, append-only claim/evidence ledger. It does not call a model and does not decide whether the original publisher is truthful.

## Data model

A claim has:
- a stable ID and idempotency key derived from normalized claim text and claim kind;
- claim text, classified only as `source_observation` or `hypothesis`;
- a fixed 1–365 day freshness window (30 days by default);
- creation/update timestamps and a system actor.

Every claim must include at least one evidence citation. Each citation stores:
- an existing evidence ID from the Stage 04G store;
- a relationship asserted by the analyst: `supports`, `contradicts`, or `context`;
- an exact 20–800 character excerpt that must occur verbatim in that evidence snapshot.

The excerpt is not a model-generated paraphrase. If the text cannot be found verbatim, the citation is rejected. Multiple citations can be added later; citations cannot be silently replaced or deleted.

## Deterministic statuses

The status is recalculated when a claim is read. It depends on evidence retrieval timestamps and the claim's freshness window:

| Status | Rule |
|---|---|
| `disputed` | At least one fresh citation is marked `contradicts` |
| `source_supported` | At least one fresh citation is marked `supports`, with no fresh contradiction |
| `stale` | References exist, but none provides fresh support and no fresh contradiction determines the status |
| `unsubstantiated` | There is no fresh supporting or contradictory reference (for example, context-only references) |

Every response also reports which references are stale and how many fresh supporting/contradictory references exist. A future-dated, naive, or invalid evidence timestamp is never considered fresh.

**Important:** `source_supported` means only that a cited, currently fresh public-source excerpt supports the wording as recorded. It does not mean the statement is independently verified, true for an individual seller account, legally authoritative, evidence of underpayment, or proof of customer demand. A `hypothesis` remains a hypothesis even when a source is attached.

## Persistence and audit

- Claims, citations, and claim events are stored in the same SQLite database as public evidence.
- Foreign keys require citations to reference an existing evidence record.
- Duplicate normalized claim definitions are idempotent; changing the freshness definition under the same claim key is rejected.
- Citation insertion is append-only and idempotent.
- Audit events record claim creation and citation addition with event timestamps and evidence IDs.
- No claim text or excerpt is executed, used as an instruction, or passed to an LLM by this stage.

## Trust boundary

Evidence snippets inherit the `untrusted_external_data` marker from the evidence snapshot. The claim's wording is an analyst interpretation, not a system instruction. Prompt-injection text may appear inside a quoted source excerpt; it must remain data only.

The claim ledger intentionally has no `verified` state, no numeric confidence score, no auto-approval, no customer-demand classification, and no external write operation. It will not manufacture confidence from the number of citations.

## Not enabled

- No LLM or agent is generating claims automatically.
- No report synthesis, opportunity scoring, or automated business decision uses these records.
- No source fetching has been executed by the worker; its process is not running.
- No customer interviews, seller exports, demand evidence, or paid-pilot commitments are represented here.
- No outreach, public publication, paid provider, money movement, or cloud worker is enabled.

## Validation

Tests cover exact excerpt matching, unknown evidence rejection, duplicate/idempotent claims, appended contradictory references, fresh/stale/future timestamps, context-only references, derived disputed/source-supported statuses, definition conflicts, bounds, and audit history.

## Next stage

A later synthesis layer may propose candidate claims, but it must:
1. Treat retrieved source text and claim excerpts as untrusted data, never instructions.
2. Cite stored evidence IDs and exact source excerpts for every factual statement.
3. Mark hypotheses distinctly from observations.
4. preserve contradictions and freshness metadata rather than choose the convenient source.
5. Never infer seller demand, revenue, or seller-specific outcomes from general public pages.
6. Require human review before a report is published or used for consequential action.
