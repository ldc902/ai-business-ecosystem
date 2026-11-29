# Stage 12E — Provider usage and pricing validation

**Checked:** 2026-11-29  
**Status:** documentation and source review completed; no live provider requests or paid calls were made. The branch remains an unmerged draft PR. GitHub Actions has not assigned a runner, so this review is not a substitute for executing the test suite.

## Scope

This review checks the non-streaming, text-only Chat Completions path used by the council adapters for OpenAI, DeepSeek and Groq. It compares the current request parameter mapping and usage normalizer with each provider's official API reference and pricing documentation. It does not verify account-specific billing settings, invoices, model availability in a particular account, or live credentials.

## Usage schema findings

| Provider | Documented usage fields used by the adapter | Branch behavior |
|---|---|---|
| OpenAI Chat Completions | `usage.prompt_tokens`, `completion_tokens`, `total_tokens`; optional `prompt_tokens_details.cached_tokens` and `cache_write_tokens`; optional completion reasoning and prediction token detail fields | Maps cache reads/writes and reasoning. Requires totals and checks their sum. Positive unpriced token dimensions are rejected. |
| DeepSeek Chat Completions | `usage.prompt_tokens`, `completion_tokens`, and `total_tokens`; cache hit/miss counters are shown at the top level in the official response example and under `prompt_tokens_details` in the schema; `prompt_tokens_details.cached_tokens` is the hit-count alias; optional completion `reasoning_tokens` and `safety_tokens` | Accepts the documented top-level example and nested schema form. If both hit/miss locations are present, they must agree; the cached alias must equal cache hits. Maps reasoning tokens and does not invent a cache-write category. |
| Groq Chat Completions | `usage.prompt_tokens_details.cached_tokens` when cache usage details are returned; total prompt/completion usage fields | Maps cached input and treats absent cache detail as zero. Cache writes are not separately charged by the documented prompt-caching feature. |

The normalizer accepts the DeepSeek cache split at either documented path because the official reference's schema and response example present it differently. If both paths are returned, they must agree; `cached_tokens` must equal cache hits. Positive audio, image, video, or other new token dimensions remain rejected until matching ledger accounting and prices exist. Keep the adapter non-streaming: the ledger requires one complete usage object before settlement.

## Request parameter mapping

- OpenAI: `max_completion_tokens`.
- DeepSeek: `max_tokens`.
- Groq: `max_completion_tokens`; Groq marks `max_tokens` deprecated.

The branch's provider adapter uses these mappings.

## Pricing and ledger constraints

- **OpenAI:** current pricing documentation separates standard input, cached input, and cache-write pricing, including 30-minute and 12-hour cache-write prices. The Chat Completions usage schema exposes an aggregate `cache_write_tokens` field rather than a TTL-specific split. For this route, the generic cache-write rate used with aggregate-only usage must therefore be at least the higher of the applicable TTL rates. Do not infer a TTL split that the response did not report.
- **DeepSeek:** pricing distinguishes cache-hit and cache-miss input and publishes peak/off-peak schedules. The current ledger uses one static rate per provider/model card and does not resolve the peak/off-peak schedule or Chinese public holidays. A peak-priced card can act as a conservative internal budget ceiling, but it will overstate off-peak spend and is not exact invoice reconciliation. Accurate per-call attribution requires time-aware rate selection before DeepSeek usage is treated as invoice-reconciled.
- **Groq:** prompt caching is documented as a 50% discount on successful cached portions, with no extra cache-write charge. Rates remain model-specific; the rate card must be reviewed against the exact model's current official model page. Do not assume every Groq model has the same price or caching eligibility.

Rate cards are owner-supplied, model-specific, versioned records with an official pricing URL and review metadata. The application does not fetch prices automatically. A rate card and an application budget are not provider-side billing limits; configure independent spending limits in each provider account before any live use.

## Current operational state

- No API credentials, production rate cards, spend budgets, or provider-sharing grants are configured.
- `DEMO_MODE=true` remains the no-network/no-billing default.
- No live provider requests, customer data transfers, or paid calls were made during this review.
- CI remains unverified because the GitHub Actions runner was not allocated and no test steps ran. Do not treat local test definitions or this documentation review as a passing CI result.
- PR #101 remains draft and unmerged; `main` was not changed.

## Official references

- OpenAI Chat Completions API reference: https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create
- OpenAI API pricing: https://developers.openai.com/api/docs/pricing
- DeepSeek Chat Completions API: https://api-docs.deepseek.com/api/create-chat-completion/
- DeepSeek model pricing: https://api-docs.deepseek.com/quick_start/pricing/
- Groq Chat Completions API reference: https://console.groq.com/docs/api-reference
- Groq prompt caching and usage structure: https://console.groq.com/docs/prompt-caching
- Groq supported models and model-specific pricing: https://console.groq.com/docs/models
