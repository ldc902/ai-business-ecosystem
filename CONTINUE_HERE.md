# Continue the AI Business Ecosystem project

**Checkpoint:** 4 December 2026
**Repository:** https://github.com/ldc902/ai-business-ecosystem
**Verified main:** `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.

## Objective and guardrails

Build the governed local-first ecosystem in small, source-verified increments. Never replay completed runs or silently reuse a failed task contract. Preserve local SQLite, audit events, messages and artifacts. Keep `DEMO_MODE=true`, paid-provider dispatch off, generated-code execution off, and Railway staged/unapplied. No secret exposure, purchases, buyer contact, KYC, publication, payouts, or production deployment without action-specific approval.

## Integrated main-branch work

- PR #182: exact work-item bootstrap correction; merged at `793632a5e2273aa4a5bde4a30c9f15e7bb8b1398`.
- PR #183: compact handoff-reader correction; merged at `153addf21f599d62181faac79fb4ee633bffac46`.
- PR #185: reviewer inbox preserves immutable provider/model snapshots; merged at `9c41fbb2d1ce63f2d9c52c8810fc8a726077b7af`.
- Post-#185 main CI [47180296901](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47180296901) passed 6/6; security [47180293725](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47180293725) passed all three analyzers; wheel/provenance [47181699305](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47181699305) succeeded.

## Open PRs — do not merge yet

**PR #186** — [Qwen3/local-supervisor fixes](https://github.com/ldc902/ai-business-ecosystem/pull/186)
- Latest code head before this checkpoint rewrite: `fd70ac06c19bdff3b20ee9c5612490da326e69ed`.
- Changes: Ollama `think: false`, fail-closed empty responses, reviewer-option forwarding, validation-evidence preflight, root-local data ignore rules, workspace-reader bounds tests, and accurate Stage 94 status.
- The new validation preflight verifies the supplied evidence bundle and exact current branch/SHA **before** database bootstrap, credential issuance, or inference. The reviewer independently re-verifies it afterward.
- The new head's CI/security checks must be re-fetched before any readiness claim. Latest PR state: open, not merged, mergeable.
- PR #186 is 15 commits ahead of main; main is the correct merge base.
- Merge triggers public Cloudflare Pages publication. No separate approval for that publication is recorded.

**PR #184** — [documentation checkpoint](https://github.com/ldc902/ai-business-ecosystem/pull/184)
- Open/draft/unmerged. Use the live PR page for its exact head; latest checkpoint edits and the prior-head check record are in `docs/PROJECT_STATE.md`.
- Exact-head six-platform CI [47202558260](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47202558260), CodeQL, all three analyzers [47202547054](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47202547054), and Pages Preview passed.
- It is a docs-only branch, 32 commits ahead and 3 behind current main (merge base `153addf...`). Recheck mergeability/conflicts before any future merge.
- Merge also triggers public Pages publication; approval is not recorded. Keep both PRs open/unmerged.

A successful Pages Preview is not an AI API/worker production deployment.

## Stage 94 run — historical and blocked; do not replay

The owner ran exactly one local Ollama cycle against source `aa50fe072d027cc6ed6336a19ac3c172d40ff037`, model `qwen3:1.7b`, branch `local-validation/pr186-qwen3-20261204`.

- Run: `b687c8f7-f610-4c44-9a4a-b877297f81d7`; task-result `9a246a67-7d9a-4e60-89d9-484bc4fca540`; review `eaf4f96a-233c-4f24-b3d5-966d5839fa3c`.
- Verdict: **blocked**; 11 findings; 0 criteria assessed; semantic model not configured; validation evidence not supplied; owner acceptance not granted. Exit code 0 means only that the bounded CLI completed.
- Result artifact: 1,836 bytes, SHA-256 `6790c804c7878c4442866375b3c4b8656269b5eb7323f4a1dac3a93fb33d4287`. Manifest: 555 bytes, SHA-256 `4e7ed4b33de58061e7e5fb72e950dbbea98f5511d161d25666e6c0774548c196`. Provenance and bytes match; this does not prove semantic correctness.
- The task declared only `CONTINUE_HERE.md` as source input, so the model did not receive implementation files. Its result repeated stale instructions and falsely claimed the source was merged into main. It is not a valid readiness assessment.
- Preserve the run, work item, goal, SQLite records, messages, audit events and artifacts. Never replay, re-review, edit, or delete them.

## Next safe work

1. Re-fetch PR #186's exact-head CI, CodeQL, all three analyzers and Pages Preview after the validation-preflight commits. Inspect failures against the exact head; do not infer checks from an earlier SHA.
2. Review the preflight regression tests and verify the evidence bundle's exact branch/SHA behavior. Local evidence is unsigned and cannot prove who ran pytest.
3. Any future Stage 94 task needs a **new** goal/task contract, an exact source SHA, explicit implementation-file inputs, and separate owner authorization. The prior one-run authorization is exhausted.
4. The bounded workspace reader allows at most 12 tracked files, 8,192 bytes each and 24,576 bytes total. At PR #186 code head `79a4520...`, `src/ai_company/workspace_reader.py` was 7,104 bytes and `tests/test_workspace_reader.py` was 5,663 bytes; recheck sizes at the chosen future SHA. Require findings tied to named source/test functions.
5. Before local validation, inspect `git status --short --untracked-files=all`; never clean/reset/delete owner data. Confirm a distinct installed local semantic-review model if it will be used. Semantic assessment is advisory only.
6. Do not merge either open PR unless separate approval for the public Pages publication side effect is obtained.

## Local execution boundary

GitHub source edits and GitHub Actions checks run through the repository. SQLite, `.agent-artifacts/`, `.agent-validation/`, and Ollama on the owner's Windows machine are local-only; the owner must run any task that requires those files or local services. Never ask for API keys in chat. No production AI worker/API, product launch, sales or revenue is currently verified.
