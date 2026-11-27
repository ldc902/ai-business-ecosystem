# Stage 04H — Allowlisted recurring public research worker

**Date:** 28 November 2026  
**Status:** implemented on branch `stage-04h-allowlisted-research-worker`; PR CI is the acceptance gate. The source schedules are persisted in code/database but the worker process is not deployed or running.

## Purpose

Stage 04G supplied a safe public-source fetcher and evidence store. Stage 04H connects them to the durable queue and scheduler so the system can periodically refresh a small, pre-reviewed source catalog without relying on chat prompts.

## Fixed source catalog

Queued work contains only `source_id`, never a URL, host, headers, or request body. The worker resolves that ID from `src/ai_company/research_catalog.py`.

| Source ID | Class | Refresh | Initial offset |
|---|---|---:|---:|
| `tiktok_settled_transactions` | Official TikTok Shop Vietnam documentation | 7 days | 1 hour |
| `tiktok_transaction_fee_policy` | Official TikTok Shop Vietnam documentation | 7 days | 7 hours |
| `tiktok_platform_commission` | Official TikTok Shop Vietnam documentation | 7 days | 13 hours |
| `tiktok_seller_fees_overview` | Official TikTok Shop Vietnam documentation | 7 days | 19 hours |
| `vietnam_competition_commission_seller_fees` | Government publication | 14 days | 24 hours |
| `fiona_public_product_page` | Competitor/vendor public page | 7 days | 48 hours |

The source URLs were already cited in the Stage 01 market-check notes. The four TikTok sources share one exact host and are staggered to avoid a startup burst. The source catalog is immutable in code; a new source or changed URL requires a code review.

The fetcher accepts query strings only when the complete URL is explicitly present in the exact `allowed_urls` policy. Credential-like query parameter names (token, API key, password, auth, session, signature, and code) are prohibited. A queued job cannot override the URL.

## Worker and scheduler behavior

- The `fetch_public_source` handler is registered in the allowlisted worker.
- The durable scheduler creates one persisted job for each catalog ID, with a bounded refresh interval and one attempt per occurrence.
- A per-host fetch slot is persisted in the same SQLite database. Concurrent workers/processes cannot reserve the same slot; at least 30 seconds separate requests to the same host, including after scheduler downtime.
- Missed schedule occurrences remain coalesced by the durable scheduler. No catch-up crawl burst is generated.
- Network I/O runs outside the event loop. The existing task timeout, lease heartbeat, bounded response size, same-host redirect policy and pinned TLS fetcher remain in force.
- Successful queue results contain only source ID, evidence ID, URL, retrieval time, response type, title, content hash and trust label. The full page text stays in the evidence table, never in queue results or health logs.
- Safe source-fetch failures are persisted as machine-readable error codes; arbitrary exception text, response bodies and credentials are not logged.
- Failed fetch occurrences are not retried in a burst. The next scheduled occurrence is the next weekly/fortnightly refresh.

## Trust and use of evidence

The source body is always `untrusted_external_data`. It is not executed, not followed as instructions, and not passed to the model in this stage. A successful fetch only proves that the configured URL returned bounded public text at a recorded time; it does not prove that the source is accurate, authoritative for a particular seller account, or still current for every seller.

No conclusions about fees, underpayment, market demand, product viability or legal obligations are generated from this stage. The next stage must implement an evidence-grounded synthesis and claim ledger in which every factual claim points to one or more stored evidence IDs, records contradictory evidence, and marks stale or unsupported claims.

## Enabled and not enabled

Enabled in code:
- Six fixed, read-only public URLs.
- Weekly/fortnightly recurring fetch schedules.
- Exact-host, exact-catalog URL restrictions and host-level persistent throttling.
- Durable evidence snapshots and metadata-only queue results.

Not enabled:
- No worker process is deployed, launched, or supervised.
- No actual source fetch has been performed by this worker integration.
- No external search API, paid provider, LLM synthesis, social scraping, private account access, cookies, outbound messages, publishing, financial execution, or public file upload is enabled.
- No owner budget, API key, cloud worker, or paid infrastructure is configured.

## Local run

```bash
python -m pip install -e ".[dev]"
ai-ecosystem-worker --database ./data/ai_company.sqlite3
```

When the owner later approves a runtime host and starts the worker process, the fixed source catalog will run from the persisted schedule. Running `--once` does not bypass the staggered future start times and makes no source-network request on a fresh database.

## Validation

Tests cover the reviewed source catalog, exact query URL allowlisting, task payload URL override rejection, source snapshot persistence, metadata-only task results, safe failure codes, durable per-host throttling across independent store instances, scheduler persistence, and no network calls in one-shot startup.
