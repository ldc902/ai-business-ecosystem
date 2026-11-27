# Stage 04K — Multi-provider AI council and cross-model deliberation

**Date:** 28 November 2026  
**Status:** merged into `main` via PR #27, commit `c3458e2d1f8cae6a6c627a21a5a9909995a5fdbf`; PR and post-merge CI passed on Python 3.11 and 3.12. The default remains `DEMO_MODE=true`; no live provider call or new API spend is made by this stage.

## Purpose

The earlier orchestrator already supported OpenAI, DeepSeek and Groq routing by specialist role. Stage 04K makes cross-provider collaboration explicit: two researchers analyze an opportunity independently, a strategy role proposes a focused test, a critic cross-examines the different analyses, and an executive produces a bounded decision while preserving disagreements.

This is API-based orchestration, not AI systems spontaneously messaging one another. The orchestrator sends a task to configured provider APIs and passes their outputs to later roles. It does not connect to ChatGPT browser sessions, private chat histories, or consumer accounts.

## Council protocol

A review may use up to five model calls:

| Order | Role | Default provider | Purpose |
|---|---|---|---|
| 1 | Primary research | DeepSeek | Independently assess pain, alternatives, demand signals and evidence gaps |
| 2 | Secondary research | Groq | Produce a second provider's analysis without seeing the primary answer |
| 3 | Strategy | DeepSeek | Design a narrow offer and low-cost validation experiment |
| 4 | Red-team critic | Groq | Compare both research views, preserve disagreements, identify failure modes and kill criteria |
| 5 | Executive | OpenAI | Synthesize a bounded decision, assumptions, evidence gaps, next actions and metrics |

Primary research, secondary research (when eligible), and strategy start concurrently. The critic receives their results afterward. The executive receives all completed specialist results and the critic's analysis.

The secondary researcher is optional:
- `SECONDARY_RESEARCH_PROVIDER` defaults to `groq`.
- Set it to an empty value to disable the second researcher.
- If it equals the primary research provider, the second call is skipped rather than pretending it is independent.
- In live mode, missing credentials/model ID skip the optional researcher and are reflected in the task result.
- A failed optional provider is recorded by safe error class and does not discard the primary analysis.
- Required role failures fail the review; the orchestrator does not silently fall back to another provider.

## Deliberation and disagreement rules

Each model result retains provider, configured model ID, token usage and demo/live status. The final task records:
- each specialist's complete response;
- which provider routes actually returned results;
- the secondary research status;
- distinct provider IDs and whether the research model IDs differ;
- an explicit flag that provider/model lineage has not been independently verified.

A provider count is not a measure of truth. Two providers may expose the same underlying model family or use related training data. The critic must preserve material disagreement rather than settle it by vote. The executive must state agreements, disagreements, hypotheses, evidence gaps and kill criteria. Neither consensus nor majority opinion enters the evidence ledger as a source.

## Configuration and limits

`.env.example` documents:
- `OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, `GROQ_API_KEY`;
- exact operator-selected model IDs for each provider;
- primary role routing and `SECONDARY_RESEARCH_PROVIDER`;
- `MAX_AGENT_CALLS_PER_REVIEW=5`, `MAX_OUTPUT_TOKENS_PER_AGENT=1200`, and the existing bounded timeout/concurrency settings.

The call ceiling is 5; setting it to 4 disables the secondary researcher. Output token budget is capped per role at 4096. This controls application call volume, not the provider's billing account or actual input/output pricing.

`GET /v1/providers` returns configured base URLs, model IDs, credential-presence booleans, role routes, and whether demo mode is active. It does not return secrets and does not send a network request. `GET /v1/agents` lists the five council roles and their route status.

## Demo and billing safety

- `DEMO_MODE=true` remains the default and a hard no-network switch, even if credentials are present.
- Demo responses simulate the council and must not be interpreted as real AI analysis, market research, or evidence.
- Live provider use requires the operator to set `DEMO_MODE=false` and supply each provider's API key/model ID through a secret store.
- The code does not create provider accounts, buy subscriptions, set provider-side budgets, or verify billing limits.
- A configured API key may generate billable usage after live mode is enabled. Provider-side spend limits must be configured separately before that switch.
- The OpenAI adapter uses the OpenAI API, not a ChatGPT subscription or ChatGPT web session. OpenAI documents separate billing for ChatGPT and the API platform; a ChatGPT subscription alone is not an API key or API usage budget. See [OpenAI Help Center — Managing billing for ChatGPT and the API platform](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform).
- No fallback provider is called automatically after a failure; this avoids unplanned provider usage and cost.

## Data-sharing warning

In live mode, the objective, constraints, earlier role outputs and critique are transmitted to whichever provider is configured for the receiving role. Do not submit passwords, OTPs, bank details, seller buyer records, raw settlement exports, private customer information, or other confidential data to the council. The local settlement analyzer remains offline-only. A later stage must add explicit data classification, minimization/redaction and consent controls before any personal or customer data is routed to multiple providers.

## What is not enabled

- No provider key or model ID is configured by this PR; no live API call was made.
- No autonomous account creation, subscription purchase, email, outreach, publishing, purchase, payment, transfer, or bank access is enabled.
- No model is allowed to approve its own spending, create owner grants, alter budgets, or change tool permissions.
- Model outputs are opinions/hypotheses, not public-source evidence or verified customer demand.
- The worker/scheduler is still not deployed or running; there is no continuous autonomous process.

## Validation

Tests cover cross-provider call routing, primary/secondary parallel roles, critic/executive access to both results, optional-provider failure isolation, same-provider and unconfigured-provider skips, four-call cap behavior, demo-mode no-network behavior, provider-status redaction, and invalid routing/call-budget configuration.
