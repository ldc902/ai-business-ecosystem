# Owner API billing constraint and no-card continuation plan

**Captured:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Owner statement:** "I do not have an international payment card to make token purchases at present, but I may get one soon."

## Decision

Treat the lack of an international payment card as a **current temporary constraint with an uncertain end date**. The owner may obtain a card soon, but no date or guarantee has been provided. Do not assume that the card has arrived, ask the owner to buy tokens before they confirm readiness, route a purchase through another person's card/account, or bypass provider payment, region, identity, or account controls. Revisit the paid path immediately when the owner reports that a legitimate payment method is available.

The owner previously selected `gpt-6-luna` for the single fixed OpenAI connectivity canary. Preserve that selection as the target for the first OpenAI canary. This is a temporary pause, not a decision to replace OpenAI or abandon the canary; do not silently substitute a different provider/model and do not interpret model selection as spend authorization.

Until the owner independently reports that legitimate API funding and model access are available:

- Keep `DEMO_MODE=true` for the current local owner-review server.
- Keep `PROVIDER_CONNECTIVITY_CANARY_ENABLED=false`.
- Do not call OpenAI, DeepSeek, Groq, Gemini, or another hosted API on a paid route.
- Do not create fictitious zero-price provider cards or reservations to bypass the positive-cost ledger.
- Do not set billing or retention attestations from assumption.
- Continue with no-network tests, deterministic provider fakes, local-runtime work, documentation, and security hardening.
- Clearly distinguish locally executed inference, free-tier hosted inference, paid provider access, and mocked tests in all readiness reports.

## Current billing facts checked 1 December 2026

### OpenAI API

OpenAI's current prepaid API billing guide says new API accounts use prepaid billing and the minimum initial credit purchase is **US$5**. The guide instructs the organization owner to add payment details before confirming a purchase. OpenAI's payment troubleshooting guide states that API credits cannot be purchased with prepaid cards; only standard credit or debit cards are supported.

The Vietnam MoMo payment option documented by OpenAI is for ChatGPT Go/Plus/Pro subscriptions on chatgpt.com, not API billing. ChatGPT subscriptions and API billing are separate. It does not solve this API-token funding constraint.

Official sources:
- https://help.openai.com/en/articles/8264644-setting-up-and-managing-prepaid-api-billing
- https://help.openai.com/en/articles/7232916-why-was-my-credit-card-declined
- https://help.openai.com/en/articles/10421635-multicurrency-billing
- https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform

## Domestic-card clarification

An "international payment card" is not necessarily required as a separate product. OpenAI's current payment guidance says API credit purchases require a standard credit or debit card issued by a bank in a supported region; it does not say that the card must be marketed as an "international card." OpenAI also notes that some banks block online or international transactions by default and recommends asking the issuer to enable/approve international e-commerce and complete any 3D Secure verification.

Therefore, the owner's existing domestic card is **unverified, not automatically disqualified**. Its suitability depends on:
- whether it is a standard debit/credit card rather than a prepaid card;
- whether it uses a supported international card network and is issued by a bank in a supported region;
- whether the issuer permits USD online/international e-commerce and the required 3D Secure authentication;
- whether the bank's transaction, online, and foreign-currency limits allow the charge.

Do not expose the card number, CVV, expiry date, OTP, or banking credentials in ChatGPT. The owner may ask the bank these questions without attempting a payment. If the owner later chooses to test the card, the API billing page currently specifies a **US$5 minimum initial credit purchase**. Disable automatic recharge before confirming any purchase. No payment form should be submitted by the assistant or through automation.

Official source: [OpenAI — Why was my credit card declined?](https://help.openai.com/en/articles/7232916-why-was-my-credit-card-declined). OpenAI states that some banks block online/international transactions by default, that 3D Secure may be required, that prepaid cards cannot buy API credits, and that the issuing bank must be in a supported region.

## No-card paths evaluated

| Path | Token purchase needed? | Practical constraint | Project decision |
|---|---:|---|---|
| Local model through Ollama | No hosted API-token purchase | Consumes the owner's local RAM/VRAM, disk and electricity; viable model size depends on hardware. Local Ollama API is served on loopback. | Preferred route to evaluate first for confidential project work. Do not install or download a model until hardware and disk capacity are checked. |
| Google Gemini API Free tier | Official pricing page lists free input/output tokens for limited models | Unpaid-service terms say prompts and responses may be used to improve Google products; human reviewers may process them; sensitive, confidential and personal information must not be submitted. Account/model availability and quotas may vary. | Candidate only for synthetic/public test prompts after the owner accepts the terms. Never send private repository code, secrets, owner data or customer material on this tier. |
| Groq Free plan | No paid token purchase while within the published Free plan, subject to account eligibility and limits | Groq documents a Free plan and separate free-plan rate limits. Upgrading to Developer tier requires a valid payment method (credit card, US bank account or SEPA debit). The docs do not guarantee that a particular account can activate or retain free access without additional checks. | Optional candidate after an owner-side account check. Keep test payloads synthetic/public and verify current plan/quota before any call. |
| DeepSeek API | Hosted model use is billed by token usage and debited from a topped-up or granted balance | Current model-pricing docs list paid per-token rates; no available evidence establishes a no-card free quota for this owner. | Not a no-card assumption; leave unconfigured. |
| OpenAI GPT-6 Luna API | Prepaid credit or other approved API billing arrangement | Owner reports no international payment card for the token purchase. | Selected future canary only; paused and not dispatched. |

Official provider sources:
- Ollama Windows: https://docs.ollama.com/windows
- Gemini pricing: https://ai.google.dev/gemini-api/docs/pricing
- Gemini unpaid-service data terms: https://ai.google.dev/gemini-api/docs/terms
- Gemini OpenAI compatibility: https://ai.google.dev/gemini-api/docs/openai
- Groq billing FAQs: https://console.groq.com/docs/billing-faqs
- Groq rate limits: https://console.groq.com/docs/rate-limits
- DeepSeek pricing and balance deduction: https://api-docs.deepseek.com/quick_start/pricing/

## Implementation sequence while the payment method is unavailable

1. **Close the current local API cleanly.** The owner must stop the running Uvicorn process with Ctrl+C. The launcher process-environment restoration is not yet evidenced; do not mark it complete until the terminal confirms shutdown.
2. **Run a read-only hardware feasibility inventory.** From the project root, run `& .\\scripts\\inspect_local_model_host.ps1`. The script reports OS, CPU, installed RAM, GPU names/driver versions, WMI-reported GPU memory (diagnostic only), fixed-disk free space, and whether the Ollama CLI is already on PATH. It does not read `.env` or other environment files, collect serial numbers or usernames, access the network, install software, download models, or write files. Determine whether a small local model can run acceptably.
3. **Evaluate local inference as a parallel fallback, not a replacement for OpenAI.** If hardware permits, implement a distinct loopback-only local provider adapter (for example, Ollama) with its own resource/time limits and audit identity. Do not disguise it as OpenAI, Gemini, or a second independent cloud provider. It must never accept non-loopback endpoints or forward data to a cloud. This lets ecosystem engineering continue during the temporary card gap.
4. **Keep synthetic/fake test providers for deterministic test suites.** These prove orchestration, schemas, idempotency, budgets and failure behavior, but are not real AI collaboration and must not be reported as such.
5. **Optionally qualify a free hosted route.** Consider Gemini Free only for non-sensitive synthetic/public prompts with the unpaid data terms explicitly acknowledged. Consider Groq Free only after the account's actual Free-plan status and quota are confirmed. Do not assume free-tier availability from public documentation alone.
6. **Resume the GPT-6 Luna canary as soon as the owner confirms legitimate API funding/access is available.** Re-run fresh no-network preview; require the exact reviewed rate card, all 11 spend scopes, provider account billing review, data-retention review, exact one-use prompt grant, and separate explicit one-call owner authorization.

## Hardware inventory helper

The read-only helper is committed at `scripts/inspect_local_model_host.ps1`. It has not yet been run or PowerShell-parser-validated on the owner's Windows host. It is intentionally informational: WMI's reported `AdapterRAM` may be capped or inaccurate for some GPUs, and the report must not be treated as an authoritative VRAM measurement. If the GPU memory value is unclear, inspect the GPU model's vendor specifications separately. The helper performs no installation or model download.

Run from the project root after the current API process has stopped:

```powershell
& .\\scripts\\inspect_local_model_host.ps1
```

Share only the resulting hardware JSON. It does not include serial numbers, host name, account identifiers, credentials, or file paths.

## Current state

The owner clarified on 1 December 2026 that the card limitation is current but may be resolved soon. The date is uncertain. Keep the no-paid-call guardrails active until explicit confirmation, but keep the OpenAI canary path prepared so it can resume without architecture redesign.

- Local startup using the explicit `gpt-6-luna` model ID succeeded on 1 December 2026.
- All seven loopback GET readiness endpoints returned HTTP 200.
- Credential presence and official endpoint configuration were observed; provider authentication and model entitlement were not tested.
- The readiness preview reported zero rate cards, zero of 11 spend scopes, no exact data-sharing grant, both owner attestations false, and canary flag disabled.
- No provider request, network probe, reservation, grant mutation, payment or paid usage occurred.
- This change authorizes no new provider call or external data sharing.

## Acceptance boundary

The first no-card activation milestone may be called a **local inference pilot** only after a genuine locally hosted model returns output through the ecosystem's provider contract and its local audit/resource controls are validated. It is not a provider-connected multi-vendor ecosystem. Cross-provider collaboration remains unproven until two distinct external provider vendors have each completed approved, successful calls and a cross-provider task trace has been recorded.
