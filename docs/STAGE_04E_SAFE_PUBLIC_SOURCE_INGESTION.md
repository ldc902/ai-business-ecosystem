# Stage 04E — Safe public-source ingestion

**Date:** 28 November 2026  
**Status:** read-only connector implemented in a feature branch; disabled by default pending CI review.

## Purpose

Autonomous market research needs source-backed public information, not invented knowledge or free-form browser access. This stage adds a narrowly scoped fetcher for explicit public URLs. It is not a search engine and does not discover URLs by itself.

## Explicit opt-in

The worker service registers the task type fetch_public_source only when the environment variable PUBLIC_RESEARCH_ALLOWED_DOMAINS contains a non-empty comma-separated allowlist. Each value must be an exact DNS domain; wildcard, URL, IP address, and malformed entries are rejected. An allowlisted domain also covers its subdomains.

With the environment variable unset or empty, the worker's only built-in task remains system_health_report. No public web request is made automatically.

Example configuration syntax (not enabled by this repository):

    PUBLIC_RESEARCH_ALLOWED_DOMAINS=example.com,docs.example.org

Use only domains whose public content is appropriate for the research purpose. Domain configuration is an operator decision and must be reviewed before service startup.

## Request security

- HTTPS only, port 443 only; IP-literal URLs, embedded credentials, query strings, and fragments are rejected.
- Domain must exactly match an allowlist entry or be its subdomain.
- DNS is resolved immediately before each request. Every resolved address must be globally routable; loopback, private, link-local, reserved, multicast, and mixed public/private answers are rejected.
- The TLS connection is pinned to one of the checked public IPs while preserving SNI and certificate verification for the original hostname, reducing DNS-rebinding/SSRF risk.
- Every redirect is revalidated against HTTPS, domain allowlist, and DNS safety. At most three redirects are followed.
- GET only. No cookies, authentication, caller-supplied headers, request body, proxy configuration, or browser JavaScript execution.
- Per-domain rate limiting, at most four concurrent requests, 10-second default timeout, response byte cap, and extracted-text character cap.
- Only text/html, application/xhtml+xml, and text/plain responses are accepted. PDF, image, archive, and binary formats are not ingested by this connector.

## Extraction and trust boundary

The fetcher removes script, style, noscript, SVG, iframe, form, and template content. It extracts title and visible text only. It does not execute scripts, click controls, submit forms, or follow links automatically.

Each result includes:
- Original and final URL.
- Retrieval timestamp and HTTP status.
- Content type.
- Extracted title and bounded text.
- SHA-256 of the received response bytes.
- A truncation flag.
- Trust marker: UNTRUSTED_PUBLIC_SOURCE.

Public pages may contain prompt injection, advertising, errors, misleading claims, or malicious instructions. Retrieved content is evidence/data only. It must never be treated as system/developer policy, a tool instruction, authorization, or a request to reveal or transmit secrets. A future research agent must quote/paraphrase claims with URL and retrieval time and distinguish source claims from verified facts.

## Worker integration

- Task type: fetch_public_source.
- Payload schema: exactly {"url": "https://allowed-domain.example/path"}.
- The handler returns a source snapshot and content_origin=public_web_untrusted.
- Known fetch failures raise SafeTaskError with a bounded machine-readable code; arbitrary network/provider exception strings are not written into the queue.
- Queue claim filtering prevents workers without this registered handler from consuming the task.

## Limits / non-goals

- No search endpoint, search-engine scraping, link crawler, browser automation, login, cookies, private API, or authenticated source is supported.
- No seller portal, Seller Center, account dashboard, buyer data, finance export, or user-submitted file source may be fetched through this connector.
- No automatic summarization, recommendation, source scoring, market decision, or external action is executed by the fetcher itself.
- The fetcher is disabled by default and has not been deployed or run against live domains in this stage.
- No paid API, infrastructure, or external budget is used.

## Verification

Tests cover URL allowlist and scheme validation, credentials/query/fragment/IP rejection, public DNS enforcement including mixed answers, redirect allowlist enforcement, redirect ceilings, response status/content type, HTML script/form/iframe removal, text extraction/truncation, source provenance, exact task payload validation, and opt-in handler registration.

Run:

    python -m compileall -q src tests
    python -m pytest -q

Stage 04E adds a safe read-only building block. It does not make the ecosystem an always-on research agent until an approved supervisor runs the worker and a separate research planner creates bounded source-fetch tasks.
