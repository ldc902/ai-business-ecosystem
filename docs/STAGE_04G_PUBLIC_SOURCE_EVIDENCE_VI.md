# Stage 04G — Public-source ingestion and evidence provenance

**Date:** 28 November 2026  
**Status:** library and regression tests implemented on branch `stage-04g-source-evidence-ingestion`; PR CI is the acceptance gate. No source-fetching worker is registered or running in this stage.

## Purpose

An autonomous researcher must be able to show where a claim came from, when the source was retrieved, and what exact content was used. Search snippets and model-generated recollections are not evidence. Public web pages are untrusted data: they may contain prompt injection, manipulative instructions, or malicious links.

Stage 04G adds a bounded read-only public-source fetcher and a durable SQLite evidence store. It is a foundation, not yet an autonomous market-research agent.

## Network boundary

`PublicSourceFetcher` requires an explicit `SourcePolicy` with exact hostnames. It enforces:

- HTTPS only; port 443 only; no username/password, fragment, query string, IP-literal URL, or wildcard hostname.
- Exact-host allowlisting (not suffix matching).
- DNS resolution before each request; every returned address must be globally routable. A mixed public/private answer is denied.
- A TCP connection pinned to a validated IP while TLS still verifies the original hostname/SNI. Environment proxies are not used.
- Same-host redirects only, HTTPS maintained, maximum two redirects by default.
- GET only, fixed user-agent/Accept headers, no cookies, bearer credentials, authorization headers or request body.
- Strict response byte ceiling (256 KB by default), no compressed response, and an allowlist of textual content types only.
- Bounded connect/read timeout and safe machine-readable error codes; provider/server exception text and response bodies are not written to logs.

The allowlist is supplied by trusted application code/configuration, never by the URL task itself. Do not put credentials, tokens, customer data, or private URLs in source requests. This connector is not a general-purpose browser and does not read private dashboards.

## Extraction and trust

- HTML is reduced to visible text; script, style, template, SVG, canvas, iframe, and form subtrees are excluded.
- Non-HTML textual types (plain text, JSON, XML, RSS and Atom) are decoded as text.
- Binary, unsupported, compressed, empty, oversized, or malformed responses are rejected.
- The extracted body remains marked `untrusted_external_data`. The connector does not follow instructions in it, invoke tools, or execute code.
- Prompt preparation must place evidence into a data-only message, never into a system/developer instruction slot. `serialize_untrusted_evidence()` retains that trust label and provenance.

HTML extraction is intentionally conservative, but not a full browser renderer. Dynamic JavaScript content is not executed; pages whose key content exists only after scripts run may be incomplete. Source evidence must not be treated as complete when extraction is partial.

## Evidence record

`EvidenceStore` saves:

- requested URL and final URL,
- exact source hostname,
- UTC retrieval timestamp,
- HTTP status and content type,
- title and extracted text,
- SHA-256 digest of the raw response bytes,
- mandatory `untrusted_external_data` trust label.

SQLite enforces idempotency for identical final-URL/content-hash snapshots. A changed page creates a separate evidence snapshot. The hash verifies content identity; it does not establish that the publisher is truthful.

## What is not enabled yet

- The fetcher is a library only. The worker registry, scheduler, API and recurring jobs do not call it.
- No domain allowlist is preconfigured; no URL has been fetched by this module as part of project operations.
- No LLM prompt receives source content, and no market claim or interview evidence is produced.
- No external source crawl, broad search, authenticated/private account read, social scraping, outreach, or external write is enabled.
- This does not bypass the seller-validation gate for the settlement product.

## Validation

Regression tests cover exact-host and HTTPS checks, userinfo/query/fragment/port/IP rejection, private/mixed DNS responses, pinned-IP GET behavior, same-host-only redirects, redirect limits, unsupported content types, response size and encoding limits, safe HTML extraction, evidence hashing and idempotent snapshots, and prompt-injection text remaining explicitly marked as data.

## Next integration step

A later stage may add an opt-in `fetch_public_source` queue handler and owner-reviewed exact-host catalog. The scheduler must only enqueue catalogued sources at a bounded cadence, with per-host rate limits, deduplication and source freshness rules. Research claims must cite evidence IDs and retrieval timestamps; absence of evidence must be stated rather than invented.
