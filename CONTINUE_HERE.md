# Continue the AI Business Ecosystem project

**Checkpoint date:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified application/documentation baseline immediately before this handoff refresh:** `e30f71a7813bb0ec6d19412a3fbff8a2f47d424f`  
**Important:** this refresh is a documentation-only child of that baseline. Re-fetch live `main` and its exact-head checks before any subsequent write.

## Mission and controlling rules

Follow `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`, `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`, and `docs/PROJECT_CHARTER.md`.

AIs own routine engineering, research, implementation planning, testing, internal review and GitHub record keeping. Do not ask the owner to review ordinary technical diffs or repeat completed setup. Do not claim live provider execution, background operation, deployment, sales or revenue without evidence.

Never expose or retrieve secrets through chat/GitHub. A generic “continue” does not authorize paid inference, keyring access, purchases, buyer contact, publishing, deployment or financial actions. Source-code changes remain subject to genuine source-bound AI-council approval; CI and this assistant's review are not substitutes.

## Latest verified baseline and checks

- Live `main` at the audit: `e30f71a7813bb0ec6d19412a3fbff8a2f47d424f`, commit message `docs: record bounded council inference cost candidate`, parent `0ea66bed607f9f06ec26f32a851afbfcbfabd84b`.
- That commit changed only `CONTINUE_HERE.md`, `docs/PROJECT_STATE.md`, and `docs/SOURCE_REVIEW_INFERENCE_PRICING_CANDIDATE_2026-12-05.md`.
- CI [47527844153](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47527844153): all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed.
- CodeQL [47527843413](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47527843413): Python, JavaScript/TypeScript and GitHub Actions passed 3/3.
- Signed Build Attestation [47528390023](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47528390023): `build-wheel` and `attest-wheel` both passed.
- The exact-head check inventory contained those six test jobs, three CodeQL analyzers and the two signed-build jobs. No Cloudflare Pages check appeared. No production deployment is verified; the owner previously reported disabling the Pages preview branch and automatic production deployment.

## Owner-confirmed local credential status

The owner ran `ai-ecosystem-provider-credential status` in the local Windows environment and supplied this non-secret result:

- Backend: `keyring.backends.Windows.WinVaultKeyring`
- OpenAI: `configured`
- Anthropic, DeepSeek, Google Gemini, Groq and Meta: `not configured`

The local Windows keyring setup is complete; do not ask the owner to repeat it unless a later status check reports missing credentials. The secret was not provided to ChatGPT, was not read, and is not available to cloud workers/Railway by default. The exact OpenAI project/key association has not been independently inspected. A configured key does not authorize or execute inference.

## Research-only source-review model and pricing candidate

See [`docs/SOURCE_REVIEW_INFERENCE_PRICING_CANDIDATE_2026-12-05.md`](docs/SOURCE_REVIEW_INFERENCE_PRICING_CANDIDATE_2026-12-05.md).

- Candidate roles: architect on `gpt-6.1-terra`; reviewer and test_engineer on `gpt-6-luna`; three separate authenticated agent identities, runs and immutable execution receipts.
- Official OpenAI model documentation confirms both model IDs, their Responses API support and Standard input/output pricing. Both model pages list the Free API tier as unsupported: [Terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra), [Luna](https://developers.openai.com/api/docs/models/gpt-6-luna), [pricing](https://developers.openai.com/api/docs/pricing).
- The illustrative ceiling is `$0.096 USD` / `2,522 VND` for the assumed 24,000 input + 4,000 output tokens per reviewer and a 5 December VietinBank USD transfer selling rate of 26,270 VND/USD. This arithmetic is a research estimate only, not a verified account quote, owner-confirmed rate card/FX snapshot, budget, reservation or spend approval.
- The three reviewer roles would use two OpenAI model IDs, not two providers. Any stricter cross-provider diversity requirement remains unmet.
- OpenAI account model eligibility, API billing tier/credits, billing/data-sharing settings and actual project spending limits remain unverified.

## Source-review council status and open PRs

- [Issue #204](https://github.com/ldc902/ai-business-ecosystem/issues/204) is the canonical source-bound council bootstrap blocker and design/implementation record.
- The existing five-role business-opportunity council is not the source-code PR approval council. The legacy council handler still routes through the demo-only gateway, not the governed provider executor.
- Stage 98 is a merged documentation-only source-bound council protocol. It is not an implementation and is not a council vote.
- [PR #202](https://github.com/ldc902/ai-business-ecosystem/pull/202) remains Draft at `1ac64fda408eb80e0c8fccd5a03be4ec5a1a4d41`: 9 commits ahead / 8 behind `main`, merge base `ebbcdab776c0070305493575d02a25117e15a81b`, 5 changed files. Its live review listing is empty.
- [PR #203](https://github.com/ldc902/ai-business-ecosystem/pull/203) remains Draft at `8c443db7846958664421785394229a198c12e560`: 12 commits ahead / 8 behind `main`, same merge base, 7 changed files. Its live review listing is empty.
- Their recorded CI/CodeQL results apply only to their old heads. Preserve both branches; selectively recover only desired commits on top of current main after a genuine council path exists. Do not merge either stale stack wholesale.
- No authentic source-bound council vote exists for either PR. Keep the source-change gate closed.

## Repository governance and operational truth

- GitHub reports `main.protected=false`; the repository rulesets endpoint returned `[]`. The connected GitHub integration exposes read-only settings access and no branch-protection/ruleset write action. The existing owner setup guide documents the GitHub UI path.
- No always-on cloud worker/API, provider inference, production deployment, public publication, customer sale, payout or revenue is verified.
- The Windows keyring status does not make that credential available to this ChatGPT/GitHub session or any cloud worker.
- No paid API call, local Ollama call, keyring read by ChatGPT, VND reservation or one-shot spend approval occurred in this audit.

## One next action

Continue no-cost council bootstrap design and exact-source evidence work. Do not make source-code changes until an authentic, independently authenticated, source-bound council can issue the required decision. Do not run paid inference until account eligibility, billing/data policy, exact immutable pricing/FX, VND budgets and a one-shot approval/reservation are all in place.

## Resume procedure

1. Read `AGENTS.md`, this handoff, all of `docs/PROJECT_STATE.md`, `docs/CONTINUITY_PROTOCOL.md`, the controlling owner directives and the relevant stage-specific design.
2. Re-fetch the current main SHA, PR heads/bases/reviews, exact-head CI/CodeQL, check/deployment inventory and repository governance.
3. Resume the first incomplete dependency; do not repeat local keyring setup or rely on stale PR ancestry.
4. Update this handoff and `docs/PROJECT_STATE.md` together at meaningful milestones, preserving exact SHAs, check IDs and blockers.
5. Keep all provider spend, credentials, deployments, publishing, buyer contact, KYC/legal and financial gates intact.
