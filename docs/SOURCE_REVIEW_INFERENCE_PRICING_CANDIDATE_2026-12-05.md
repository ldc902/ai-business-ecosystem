# Source-review inference and pricing candidate — 5 December 2026

**Status: research proposal only. Not owner-confirmed, not configured, not authorized, and not a spend reservation.**

## Candidate OpenAI model lineup

The Stage 98 protocol requires three distinct authenticated reviewer identities/run identities and unanimous role votes. It requires at least two independently evidenced provider/model lineages. The current protocol does not require two different providers unless a stricter policy is adopted.

Candidate role mapping for one exact PR revision:
- `architect`: `gpt-6.1-terra`
- `reviewer`: `gpt-6-luna`
- `test_engineer`: `gpt-6-luna`

This would use three separate agent credentials, run IDs, exact-source review envelopes and immutable execution receipts. Two distinct model IDs create two provider/model/adapter lineages under the present Stage 98 definition, although both remain on OpenAI. It does **not** provide cross-provider diversity. Any policy requiring distinct providers blocks this lineup until a second provider is genuinely connected.

OpenAI's current model documentation lists both model IDs for the Responses API. Their published model guidance positions GPT-6.1 Terra for balanced reasoning/writing and GPT-6 Luna for cost-sensitive repeated tasks:
- https://developers.openai.com/api/docs/models/gpt-6.1-terra
- https://developers.openai.com/api/docs/models/gpt-6-luna
- https://developers.openai.com/api/docs/guides/deployment-checklist

## Standard pricing inputs

Prices below are USD per million tokens, Standard processing, using the official OpenAI pricing page:
https://developers.openai.com/api/docs/pricing

| Model | Input | Cached input | 30-minute cache write | 12-hour cache write | Output |
|---|---:|---:|---:|---:|---:|
| `gpt-6-luna` | $0.10 | $0.01 | $0.125 | $0.25 | $0.50 |
| `gpt-6.1-terra` | $1.00 | $0.05 | $1.25 | $2.50 | $5.00 |

The model-specific docs show that GPT-6 Luna and GPT-6.1 Terra are available through `v1/responses`. Tool calls, Fast processing, regional processing uplift, long-context uplift, or any different service tier are excluded from this bounded no-tools proposal.

## Per-review-round ceiling illustration

Each of the three reviewers receives at most:
- 24,000 input tokens;
- 4,000 output tokens;
- one provider attempt, no automatic retry;
- no tools, web search, files, background mode or external action capabilities;
- only the exact public PR diff and bounded public CI/CodeQL evidence after the secret/PII screen.

For conservative input pricing, assume every input token incurs the highest 12-hour cache-write price, and every output token incurs its published output price:

```text
Luna call = (24,000 × $0.25 + 4,000 × $0.50) / 1,000,000
          = $0.008
Two Luna calls = $0.016

Terra call = (24,000 × $2.50 + 4,000 × $5.00) / 1,000,000
           = $0.080

Three-reviewer ceiling = $0.096 USD
```

For an indicative conversion, VietinBank's published USD transfer selling rate on 5 December 2026 at 05:30 was **26,270 VND/USD**:
https://www.vietinbank.vn/en/ty-gia-khcn?t=rate

```text
$0.096 × 26,270 = 2,521.92 VND
Rounded upward = 2,522 VND per exact-PR review round
```

This is a price estimate only. It is not the owner's confirmed FX source/value, an actual quote from the account, a reservation, a budget, or authorization to spend. The Stage 65 ledger requires explicit owner confirmation of each model price schedule and FX snapshot. The exact schedule/quote must be created and verified through the project runtime before any call; the reserved amount must exactly match the generated ceiling.

## Evidence and remaining prerequisites

- Current main baseline at research time: `0ea66bed607f9f06ec26f32a851afbfcbfabd84b`, CI 6/6 and CodeQL 3/3 passed.
- PR #202 current head `1ac64fda408eb80e0c8fccd5a03be4ec5a1a4d41`: 9 commits ahead / 6 behind current main, merge base `ebbcdab776c0070305493575d02a25117e15a81b`; 5 changed files, approximate diff size 47,951 characters.
- PR #203 current head `8c443db7846958664421785394229a198c12e560`: 12 commits ahead / 6 behind current main, same merge base; 7 changed files, approximate diff size 42,048 characters.
- Both PRs remain Draft with no reviews. Do not run paid review on the stale heads or merge their diverged branch histories. Recover each desired increment onto current main only after the genuine council path exists and source envelopes bind exact new heads.
- The owner's local Windows OpenAI keyring status is confirmed by their CLI output. ChatGPT has not read the key; it is not available to remote sessions by default.
- OpenAI account model access, API credit/billing tier, current project usage balance and actual billing/data-retention settings have not been verified. The model pages list the Free tier as unsupported. A key can be configured while an account still lacks inference access or available credits.
- Provider policy remains default-deny; no model allowlist, public-data-only consent attestation, token caps, billing-limit attestation, VND daily/monthly budgets, owner-confirmed immutable price schedule, USD/VND snapshot, one-shot approval or reservation has been configured for this review round.
- The OpenAI Responses adapter remains disabled by default and is not wired to the supervised runtime. Source-bound council execution receipts and the append-only council decision/evaluator are still missing.

## Stop conditions

Do not create a price schedule with `owner_confirmed=True`, enable OpenAI policy, create an approval, reserve VND, read the keyring, or send inference until the owner explicitly confirms the model/FX assumptions, reviews the account's billing/data controls, and separately approves the exact one-shot action. This proposal does not satisfy source-change council approval.
