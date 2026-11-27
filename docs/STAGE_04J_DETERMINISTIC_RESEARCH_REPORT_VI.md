# Stage 04J — Deterministic evidence-grounded report renderer

**Date:** 28 November 2026  
**Status:** merged into `main` via PR #25, commit `dcecc5e14903d70b7d684f1cc4a2bf80eda87ee9`; corrected PR CI passed on Python 3.11 and 3.12, and post-merge CI passed. No report is automatically generated, published, or sent.

## Purpose

The claim ledger (Stage 04I) holds analyst wording and its source citations. Stage 04J adds a deterministic renderer that can turn those records into a structured Markdown draft while preserving their status and provenance.

This stage does not use an LLM. It does not fetch sources, create claims, infer missing facts, or publish the result.

## Rendering rules

`render_research_report(ledger, title, now=None, limit=200)`:
- reads claim assessments from the `ClaimLedger`;
- groups them into `source_supported`, `disputed`, `stale`, and `unsubstantiated` sections;
- displays claim kind (`source_observation` or `hypothesis`) and the ledger's fresh support/contradiction counts;
- includes each citation's evidence ID, relationship, source URL/host, retrieval time, raw-content SHA-256, trust label, and freshness flag;
- includes the exact stored excerpt, with Markdown-special characters escaped;
- includes a fixed limitation statement that source support is not independent verification.

The title is normalized into a single safe heading line. Claim text, source URL text and excerpts are escaped before insertion into Markdown so a source cannot inject new headings, links, tables, or executable markup into the report structure.

The output is a `ResearchReport` dataclass containing title, UTC generation time, claim count, reference count, and Markdown text. The caller decides whether to save a draft locally; there is no network output.

## What the status labels mean

- **Source supported:** a fresh excerpt marked `supports` exists and there is no fresh `contradicts` excerpt. It is not proof that the source is correct.
- **Disputed:** at least one fresh excerpt is marked `contradicts`.
- **Stale:** references exist but none provides fresh support and no fresh contradiction decides the status.
- **Unsubstantiated:** there is no fresh supporting or contradictory citation.

A hypothesis remains labeled as a hypothesis even if a public source excerpt supports part of its wording. The renderer does not use numerical confidence or a `verified` state.

## Trust boundary and limitations

- Source excerpts remain marked `untrusted_external_data` and are quoted as data only.
- No model is asked to summarize sources or write claims.
- No unsupported claims are generated or added to the ledger by the renderer.
- The report cannot establish seller demand, account-specific fees, underpayment, legal compliance, or a seller's financial outcomes.
- No report is posted to a website, sent to a person, or used to trigger a business action.
- The worker/scheduler service is still not deployed or running, and no source fetch has yet been performed by that service.

## Validation

Regression tests cover all four claim states, exact source provenance in output, prompt-injection text escaping, safe heading rendering, empty ledgers, and input/timezone bounds.

## Next stage

A future synthesis layer may propose candidate claims only from stored evidence, but those candidates must be inserted into the ledger with verbatim excerpts and explicit hypothesis/observation classification. A human review boundary is required before a report is used externally or affects spending, publishing, customer communication, or product direction.
