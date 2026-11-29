# Stage 12G — DeepSeek time-aware spend-ledger integration

**Reviewed:** 2026-11-29  
**Status:** implementation and focused regression tests added to draft PR #101. Repository-wide tests and GitHub Actions remain unverified because Actions has not allocated a runner.

## Current official DeepSeek model prices

DeepSeek's official pricing page lists these model IDs and model-specific rates per 1 million tokens:

| Model | Input cache miss, peak | Input cache miss, off-peak | Input cache hit, peak | Input cache hit, off-peak | Output, peak | Output, off-peak |
|---|---:|---:|---:|---:|---:|---:|
| deepseek-flash | $0.30 | $0.15 | $0.006 | $0.003 | $1.20 | $0.60 |
| deepseek-v4-pro | $1.32 | $0.66 | $0.044 | $0.022 | $3.96 | $1.98 |

Peak windows are 01:00–04:00 and 06:00–10:00 UTC on weekdays, excluding Chinese public holidays. All other hours, weekends, and Chinese public holidays are off-peak. The published off-peak rates are half of peak rates. DeepSeek says to use `deepseek-flash`; retired legacy Flash aliases may be accepted but are served by the current Flash model.

Source: [DeepSeek official Models & Pricing](https://api-docs.deepseek.com/quick_start/pricing/), reviewed 2026-11-29. Prices can change; review the official page before activating or renewing a rate card.

## Ledger changes

- DeepSeek rate cards now require all three explicit off-peak prices (cache-miss input, cache-hit input, output) alongside peak prices. Off-peak values cannot exceed corresponding peak values. Other providers reject these DeepSeek-only fields.
- New reservations persist a price snapshot, including the period, rate values, and dispatch timestamp.
- New DeepSeek reservations start with a `pending` pricing period; reservation time is not mistaken for provider dispatch time. The initial hold uses peak prices even when the eventual dispatch is off-peak, keeping the spend ceiling conservative.
- The guarded provider wrapper calls the spend executor's dispatch-price hook immediately before invoking the provider adapter. DeepSeek calls fail closed when a custom spend gate lacks the hook or does not explicitly confirm that a new snapshot was written.
- Settlement uses the immutable reservation snapshot rather than recalculating prices from the later settlement time. Crossing a peak boundary during the consent checks therefore cannot rewrite the price tier.
- Settlement refuses a new DeepSeek reservation that was never marked dispatched. Unknown/ambiguous provider failures after dispatch remain unresolved for reconciliation.
- The additive SQLite migration serializes schema changes with `BEGIN IMMEDIATE`, creates off-peak rate fields and reservation snapshot fields, and backfills existing reservations with their original static rate-card prices. Legacy rows remain marked static; reservation IDs/statuses and foreign-key relationships are preserved. A second startup must not overwrite a pending DeepSeek snapshot.
- The dispatch hook rechecks that the referenced DeepSeek rate card has not been revoked and is still inside its validity window. An expired or revoked card cannot authorize a provider request.

- The protected owner rate-card API now accepts OpenAI, DeepSeek, and Groq; zero cache-write prices are allowed where that dimension is not billed. DeepSeek requests must include all three reviewed off-peak rates. The API returns the saved time-tier fields and does not create a rate card unless the authenticated owner submits it.

## Holiday-calendar limitation

The period classifier accepts explicitly supplied Chinese public-holiday dates. The ledger currently supplies no maintained holiday calendar, so during weekday peak clock windows it conservatively selects peak pricing unless a calendar is explicitly supplied by a later integration. This can overestimate a holiday request but avoids silently applying an unverified off-peak discount. It is not guaranteed to match the provider's invoice to the cent.

## Focused regression coverage added

- Model-specific peak and off-peak settlement arithmetic.
- Weekend/off-peak classification and timezone normalization (Stage 12F tests).
- A reservation created before a peak boundary but dispatched after it uses the dispatch-time peak rate.
- Repeated dispatch marking does not mutate an already-frozen snapshot.
- A rate card revoked after reservation cannot authorize dispatch.
- A rate card that expires after reservation but before dispatch cannot authorize dispatch.
- A second ledger startup preserves a pending DeepSeek dispatch snapshot.
- Settlement without a dispatch-time snapshot fails closed.
- Missing off-peak rates cannot authorize a new DeepSeek request.
- Off-peak rates greater than peak rates are rejected.
- Legacy spend rows retain fixed price snapshots through the schema migration.
- The guarded provider refuses a DeepSeek call when its spend gate lacks dispatch-time pricing support or returns no confirmation.
- The owner-only rate-card API accepts complete DeepSeek time-tier pricing and rejects missing off-peak fields.
- The owner-only rate-card API also accepts Groq cards with zero-priced, non-applicable cache-write dimensions.

These tests have been added to the repository but have not been run as part of the full project test suite. No Actions pass is claimed.

## Explicit exclusions

- No live API credentials or provider requests.
- No automatic price scraping or rate-card seeding.
- No Chinese holiday feed, invoice import, or provider billing-console reconciliation.
- No provider-side spending cap configuration.
- No permission to enable live mode. Keep `DEMO_MODE=true` and the existing live-mode lock.

The ledger is an application-side estimate and reservation control, not a hard billing cap imposed by DeepSeek. Provider-side spending controls must be configured separately and verified by the owner before any live use.
