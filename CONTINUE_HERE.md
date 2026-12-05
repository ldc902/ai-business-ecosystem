# Continue the AI Business Ecosystem project

**Checkpoint:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Controlling directives:** `docs/OWNER_PROJECT_INSTRUCTIONS_VERBATIM_2026-12-02.md`, `docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md`, and `docs/PROJECT_CHARTER.md`.

## Mission and operating boundaries

Build the governed multi-agent ecosystem, not a simulated company. Agents should own routine research, planning, implementation, tests, internal review, GitHub operations, product work and durable records through the actual orchestration and audit mechanisms. Do not transfer routine engineering decisions or review to the owner.

Never claim continuous/background operation, real provider calls, production deployment, publication, buyer contact, sales, payouts or revenue without direct evidence. Keep secrets out of chat and this public repository. Paid provider calls, production deployment, external publication, identity/legal actions, purchases, buyer contact and financial actions retain their specific owner-authorization gates. Generated code remains non-executable by default.

## Verified integration baseline

- `main`: `ebbcdab776c0070305493575d02a25117e15a81b`, Stage 95 / PR #201 merge.
- Stage 95 exact-head CI [47509725987](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47509725987): six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed, each 1,523 passed / 1 skipped / 3 warnings.
- Stage 95 exact-head CodeQL [47509721834](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47509721834): Python, Actions and JavaScript/TypeScript passed (3/3).
- Post-merge main CI [47510343568](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47510343568): six jobs passed on the merge SHA. Post-merge CodeQL [47510343443](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47510343443): 3/3 passed.
- Stage 95 adds the 64,000-byte UTF-8 Ollama output boundary and atomic assigned-run failure/work-item cancellation with audit rollback.

## Active engineering — Stage 96 / PR #202

- PR: https://github.com/ldc902/ai-business-ecosystem/pull/202
- Branch: `feat/stage-96-semantic-review-diagnostics-recovery-2026-12-05`
- Base: `ebbcdab776c0070305493575d02a25117e15a81b`
- Code/test checkpoint before this documentation-only synchronization: `6935777e5ffa146925d0f34f1fd7a66ea50bbe3c`. Re-fetch the live PR head after this commit; this documentation commit changes it.
- Stage 96 preserves a bounded, single-line, code-authored `SemanticAcceptanceError` diagnostic in a reviewer finding; the diagnostic is normalized and limited to 240 characters. Raw model responses, prompts and review packets are not copied into the finding.
- Static review found the original helper filtered ASCII controls but did not explicitly filter all Unicode `Cc` controls. It now filters with `unicodedata.category(char) != "Cc"`. The regression test uses actual U+0081 and U+009F characters and asserts that they are removed alongside newline normalization and the 240-character bound.
- The semantic review remains blocked on failure and credits zero acceptance criteria. No reviewer approval, task replay, local inference, provider call, generated-code execution or external action is added.
- Earlier code/test head `0b5b706971eeb93e67194fc18e20a729b557386a` had six CI jobs and three CodeQL analyzers pass, but that evidence is historical for the earlier head.
- On code/test head `6935777e5ffa146925d0f34f1fd7a66ea50bbe3c`, CodeQL [47512570309](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47512570309) passed all three analyzers. CI [47512572807](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47512572807) remained `pending` with zero jobs returned by the Actions jobs endpoint at the last inspection. This is not a test pass or failure; fresh exact-head six-job CI must complete before readiness/merge.
- No Cloudflare Pages check or preview appeared in the observed PR-head checks. Confirm the complete check inventory again before merge.
- PR #202 remains Draft. No independent PR review record was present at the last inspection. Internal static review is not represented as an independent multi-agent council vote.

## Actual operational blockers

- The README and deployment notes state that the legacy five-role council still uses a demo-only `LLMGateway`; non-demo startup fails closed with `governed_provider_dispatch_runtime_not_integrated`.
- A separate authenticated OpenAI execution path exists but is default-off. DeepSeek/Groq configuration does not prove complete live dispatch. No paid request or provider credential use is verified.
- The local one-command Ollama runner is operator-started, not a persistent hosted worker. The prior owner-machine Stage 96 run's one-run authorization is consumed and its reviewer outcome was blocked.
- No continuously running cloud worker or production API is verified. Railway service/volume were staged, not deployed. SQLite is single-instance; shared multi-replica runtime is not verified.
- Owner-authenticated production trust root, independent anti-rollback, trusted time, TPM appraisal and host admission remain incomplete.
- No production deployment, public publication, buyer contact, purchase, sale, payout or revenue is verified.

## Dependency order and next action

After exact-head CI completes for the final PR head, inspect the final diff and all checks. Keep PR #202 Draft until six CI jobs pass, CodeQL remains green, and no unexpected deployment check appears. Then complete the internal review and use the repository's standing in-scope merge authorization only if all gates are satisfied. Verify post-merge main CI/CodeQL.

The next dependency is Stage 97 from old PR #189 (`fix/source-review-response-contract-2026-12-04`, head `98a4060332103297ec2db6a8a8f73a8cd402a709`, based on obsolete PR #188 head `abfbca492ce88826dd7945f4ff47cc4b4ddf0f4d`). Recover only its three-file prompt/contract increment onto the new main; do not merge the stale stacked ancestry wholesale. Its tests prove the packet requirements are sent, not that a local model follows them; actual model quality remains unverified.

## Resume procedure

1. Read `AGENTS.md`, this file, `docs/PROJECT_STATE.md`, `docs/CONTINUITY_PROTOCOL.md`, the controlling owner directives and the active stage note.
2. Re-fetch live main, PR heads, CI/CodeQL, deployment checks and runtime state.
3. Continue the first incomplete dependency in small increments, preserving history and keeping one active recovery PR.
4. Update `docs/PROJECT_STATE.md` after meaningful changes and refresh this handoff.

**Never treat an old chat response, stale branch or predecessor workflow run as evidence for the current main or PR head.**
