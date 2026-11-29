# Stage 12F — DeepSeek time-aware pricing policy

**Checked:** 2026-11-29  
**Status:** pricing-period classifier implemented. The spend-ledger integration and its remaining limitations are documented in Stage 12G.

## Official pricing rule

DeepSeek lists model-specific prices per 1 million tokens for cache-hit input, cache-miss input, and output. Its current schedule defines peak periods as 01:00–04:00 and 06:00–10:00 UTC, Monday through Friday, excluding Chinese public holidays. Weekends, Chinese public holidays, and all other times are off-peak. Off-peak rates are half of peak rates for the listed models.

Official reference: [DeepSeek Models & Pricing](https://api-docs.deepseek.com/quick_start/pricing/).

## Implemented in this stage

- `src/ai_company/llm/deepseek_pricing.py` exposes a pure `classify_deepseek_pricing_period()` function.
- Timestamps must be timezone-aware and are converted to UTC before classification.
- The two weekday peak windows have explicit inclusive/exclusive boundaries.
- Weekends and explicitly supplied Chinese public-holiday dates are off-peak for the full day.
- No holiday calendar is guessed or downloaded. An omitted holiday date during a weekday peak window remains classified as peak. This is conservative: it can overstate the cost tier rather than accidentally apply an unverified off-peak discount.
- `tests/test_deepseek_pricing.py` covers window boundaries, weekends, holiday override, conservative fallback, UTC normalization, and invalid inputs.

## Next stage

Stage 12G integrates this classifier into the spend ledger. It adds time-tier fields to model-specific DeepSeek rate cards, snapshots the effective prices on each reservation at dispatch, reserves against peak rates, and adds migration and regression tests. See `docs/STAGE_12G_DEEPSEEK_TIME_AWARE_LEDGER_INTEGRATION.md`.

The ledger still has no maintained Chinese holiday calendar and does not import provider invoices. Keep `DEMO_MODE=true` until the full suite, owner-side spending controls, credentials, and data-sharing review are independently verified.
