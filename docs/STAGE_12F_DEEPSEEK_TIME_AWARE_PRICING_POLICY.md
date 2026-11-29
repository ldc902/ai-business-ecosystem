# Stage 12F — DeepSeek time-aware pricing policy

**Checked:** 2026-11-29  
**Status:** UTC pricing-period classifier and focused tests added; spend-ledger integration is a separate, not-yet-completed gate.

## Official pricing rule

DeepSeek publishes model-specific prices per 1M tokens and distinguishes cache-hit input, cache-miss input, and output. Its current schedule defines peak periods as 01:00–04:00 and 06:00–10:00 UTC, Monday through Friday, excluding Chinese public holidays. Weekends, Chinese public holidays, and all other times are off-peak. The published off-peak rates are half of peak rates for the listed models.

References:
- [DeepSeek Models & Pricing](https://api-docs.deepseek.com/quick_start/pricing/)
- [DeepSeek Chat Completions usage schema](https://api-docs.deepseek.com/api/create-chat-completion/)
- [DeepSeek Context Caching](https://api-docs.deepseek.com/guides/kv_cache/)

Pricing is subject to change. Do not assume a rate applies to every model or beyond its review period.

## Implemented in this stage

- \`src/ai_company/llm/deepseek_pricing.py\` exposes a pure \`classify_deepseek_pricing_period()\` function.
- All timestamps must be timezone-aware and are converted to UTC before classification.
- The two weekday peak windows are implemented with exact inclusive/exclusive boundaries.
- Weekends and explicitly supplied Chinese public holiday dates are off-peak for the full day.
- No holiday calendar is guessed or downloaded. An omitted holiday date during a weekday peak window remains classified as peak. This is conservative: it may overstate cost but does not accidentally apply the off-peak discount.
- \`tests/test_deepseek_pricing.py\` covers both window boundaries, weekend handling, holiday override, missing holiday fallback, UTC normalization, and invalid inputs.

## Important integration boundary

This stage **does not yet connect the classifier to \`ProviderSpendLedger\`**. The ledger still has one static rate set per model and does not persist a selected pricing period with a reservation. Do not treat the classifier alone as production pricing, actual cost settlement, or invoice reconciliation.

The next integration stage must:
1. Add explicit peak and off-peak cache-hit, cache-miss, and output rates to a reviewed DeepSeek model rate card; do not hard-code a shared rate across models.
2. Resolve the period at reservation time and persist that period/rate snapshot on the immutable reservation so settlement cannot be changed by crossing a peak boundary.
3. Use peak rates when holiday information is incomplete or unavailable for the relevant date. Only apply the off-peak tier on a confirmed holiday, weekend, or documented off-peak time.
4. Keep the reservation ceiling conservative and fail closed when any positive usage category has no reviewed rate.
5. Add database migration and regression tests preserving existing rate cards, reservations, and foreign keys.
6. Keep provider account-side hard spending limits separate from this local estimate.

Until that integration and full test execution are complete, no live DeepSeek spending is permitted. \`DEMO_MODE=true\` and the live-mode lock remain unchanged.
