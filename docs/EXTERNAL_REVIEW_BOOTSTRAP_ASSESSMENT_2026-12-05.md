# External AI-review bootstrap assessment

**Date:** 5 December 2026 (Asia/Ho_Chi_Minh)  
**Status:** Research and protocol assessment only. No external review app is installed; no review was requested; this document is not a council vote or source-change authorization.  
**Tracking issue:** [#204 — Design and implement source-bound AI-council approval](https://github.com/ldc902/ai-business-ecosystem/issues/204)  
**Protocol authority:** [Stage 98 — Source-bound AI-council review and decision protocol](STAGE_98_SOURCE_BOUND_AI_COUNCIL_REVIEW_PROTOCOL_2026-12-05.md)

## 1. Decision

A hosted GitHub review app can provide useful independent *advisory* findings, but the evidence currently documented for Sourcery or CodeRabbit does not satisfy Stage 98's source-council requirements.

In particular, a vendor's GitHub App identity is not three separately authenticated internal agent identities. A vendor's statement that it uses multiple model providers is not a per-review provider/model execution receipt. A GitHub check or bot comment is not an append-only, role-bound council vote.

**Disposition: keep the source-code gate closed.** Do not install an external reviewer as a substitute for the source-bound council, do not count its status as an approval, and do not use this research to promote PRs #202 or #203.

## 2. Sourcery — current official documentation

Sourcery is the clearest no-subscription advisory candidate for this public repository:

- Its current plan table lists **Open Source — Free — Public repositories**, including pull-request code review. The page also documents a per-developer allowance of 10,000 reviewed lines per month, a 150,000-diff-character per-PR cap, and a 250,000-character rolling seven-day budget per developer. A limit can cause a review to be skipped; the check is not a merge-control mechanism. See [Sourcery plans and pricing](https://docs.sourcery.ai/admin/plans/).
- Its GitHub installation guide permits access to selected repositories, but requests read access to metadata, organization members and email addresses, plus write access to **Actions, checks, code, commit statuses, issues, pull requests and workflows**. The guide says write access is used to post reviews, set status checks and apply suggested fixes. See [Sourcery GitHub quickstart](https://docs.sourcery.ai/start/quickstart-github/).
- Sourcery's model/data-handling page says it sends relevant diff sections and surrounding code context to **both OpenAI and Anthropic**. It says Anthropic retains nothing under a zero-day agreement and OpenAI retains data for no more than 30 days; it also says code is not used to train those models. See [LLM providers and data handling](https://docs.sourcery.ai/trust/llm-providers/) and [FAQ](https://docs.sourcery.ai/reference/faq/).
- The public documentation reviewed does not expose, for each individual PR review, an immutable model ID/version, provider adapter version, execution/receipt ID, signed model-input digest, or a vendor-signed attestation binding those values to the exact GitHub diff. It also does not expose three independently authenticated reviewer identities corresponding to the ecosystem's `architect`, `reviewer` and `test_engineer` roles.

The public free plan is a useful cost property, not a reason to accept the installation permissions. Limiting installation to this repository would reduce repository scope, but it would not remove the listed write permissions. No app has been installed or authorized.

## 3. CodeRabbit — secondary advisory candidate

CodeRabbit's current Trust Center lists OpenAI and Anthropic as AI subprocessors. Its FAQ says it sends code diffs and contextual data to model providers over TLS, does not use proprietary code to train those models, and describes queries as ephemeral and not logged or retained. See [CodeRabbit Trust Center](https://trust.coderabbit.ai/).

This is useful vendor security information, but it still does not establish per-review model identities, model versions, provider execution receipts, exact input digests or a signed vendor attestation for a specific PR review. The material reviewed here is not sufficient to conclude that CodeRabbit can furnish Stage 98's required execution lineage. Its installation permissions and current no-cost eligibility for this exact use were not re-established in this pass; do not infer either.

## 4. What GitHub can authenticate — and what it cannot

GitHub's Checks API associates check suites and check runs with a specific commit SHA and the GitHub App that created them. GitHub documents that a check suite groups check runs created by one GitHub App for a specific commit. A retrieved check can therefore establish facts such as the app identity, check-run ID, commit SHA, status, conclusion and timestamps. See [GitHub — Using the REST API to interact with checks](https://docs.github.com/en/rest/guides/using-the-rest-api-to-interact-with-checks).

A GitHub webhook's `X-Hub-Signature-256` can be verified with the configured webhook secret. That proves the webhook payload was delivered by GitHub and was not modified in transit; it does **not** prove which hidden model produced a vendor's review or attest to the provider/model lineage behind it. See [GitHub — Validating webhook deliveries](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries).

Therefore, a vendor's single GitHub App actor/check is transport and source-revision evidence only. It cannot be multiplied into three agent identities, and it cannot establish two independently evidenced model/provider lineages without vendor-supplied execution evidence.

## 5. Required external-review evidence envelope

If an external service is ever used for advisory review, preserve a canonical, immutable envelope with the following groups. Missing fields remain explicitly missing; do not infer them from the provider list or from free-form review text.

### 5.1 GitHub source binding

- Canonical repository node ID and full name.
- PR number and state.
- Base/head refs and exact SHAs; merge-base SHA.
- A deterministic SHA-256 over the canonical changed-file manifest, binding paths, operations, modes, base/head blob identities and content hashes. Do not hash an unpinned/truncated patch as the only source identity.
- Retrieved-at timestamp and GitHub API resource identifiers.

### 5.2 GitHub App event provenance

- Vendor/App slug and immutable GitHub App ID.
- Installation ID and repository ID granted to that installation.
- Authenticated check-run/check-suite IDs, review ID (if any), actor identity, exact head SHA, status/conclusion, timestamps and canonical resource URLs.
- Webhook delivery ID and a boolean indicating whether the GitHub HMAC was verified. Store a payload digest and required metadata, not the webhook secret.
- Full check/run inventory at the exact SHA, including skipped, cancelled, failed and superseded runs.

### 5.3 Vendor-signed model execution attestation

For a review to be considered as a possible source-council vote, the vendor must supply a verifiable attestation that binds, per reviewer execution:

- independently stable reviewer identity and assigned mandatory role;
- provider, exact model ID/version and adapter/runtime version;
- vendor execution/run ID and immutable usage/receipt ID;
- canonical request-input digest and the exact source/diff-manifest digest reviewed;
- a structured verdict (`approve`, `changes_requested` or `blocked`) and bounded findings digest;
- creation time, protocol version, signing-key identity and a verifiable signature/certificate chain.

The current public Sourcery/CodeRabbit documentation reviewed above does not establish that they provide this complete per-review attestation. Their GitHub App identity is not a substitute.

### 5.4 Collector signature and trust root

A future collector may hash and sign the canonical evidence envelope, but that signature would prove only what the collector captured. It must not be represented as a vendor model-execution signature.

The repository's merged Stage 109B.4B verifier verifies a signature against a caller-supplied pinned key. It does not itself establish an authenticated owner trust root, enrollment authority or anti-rollback policy. Until a separately governed root-key enrollment and rotation path exists, a collector signature must remain **untrusted for authorization**. GitHub webhook HMAC verification is not a replacement for that trust root.

## 6. Why this still does not meet Stage 98

Stage 98 requires all of the following for a source-code decision:

1. Three different enabled internal agent identities, authenticated from their own credentials and registry snapshots.
2. Separate immutable review assignments/runs for `architect`, `reviewer` and `test_engineer`; the implementer cannot vote.
3. Unanimous `approve` votes with no blocking finding.
4. At least two independently evidenced provider/model lineages across the three reviewers, proven by execution receipts—not by vendor marketing or registry labels.
5. A source-bound envelope and digest that cover exact repository, base/head, merge base, diff manifest, CI, CodeQL and complete check/deployment evidence.
6. An append-only vote/decision record, deterministic quorum evaluation and staleness invalidation.

A Sourcery review may internally call both OpenAI and Anthropic, but the documented product emits one review/check from its app integration. The public documentation does not connect those internal calls to three internal agent identities, three role-bound assignments or source-bound execution receipts. It is therefore **advisory only**.

The same restriction applies to CodeRabbit or any other external bot unless the required cryptographic and identity evidence is actually supplied and independently verified.

## 7. Current repository evidence and non-actions

At this research checkpoint:

- PR #202 and PR #203 have no GitHub review submissions and remain Draft.
- No Sourcery or CodeRabbit check/review has been recorded on those exact PR heads.
- No third-party reviewer app was installed or authorized.
- No source, diff or private project content was sent to a review vendor by this assessment.
- No provider inference, paid or free, was run; no keyring or credential was read; no approval or VND reservation was created.
- No source, workflow, provider switch, deployment configuration or runtime code was changed.
- No PR was promoted, merged or deployed.

This assessment is documentation/research evidence, not a council decision, provider approval, or permission to send repository content to an external service.

## 8. One next action

Continue only the no-source bootstrap investigation: require a candidate provider/vendor to demonstrate a verifiable per-review attestation and the independent identity/role bindings above. If no candidate can prove them, preserve the blocked state; do not weaken Stage 98, fabricate votes, enable inference or implement source code outside the council gate.

## Primary sources checked on 5 December 2026

- Sourcery [GitHub quickstart and permissions](https://docs.sourcery.ai/start/quickstart-github/)
- Sourcery [plans and pricing](https://docs.sourcery.ai/admin/plans/)
- Sourcery [LLM providers and data handling](https://docs.sourcery.ai/trust/llm-providers/)
- Sourcery [FAQ and retention statements](https://docs.sourcery.ai/reference/faq/)
- CodeRabbit [Trust Center](https://trust.coderabbit.ai/)
- GitHub [Checks API overview](https://docs.github.com/en/rest/guides/using-the-rest-api-to-interact-with-checks)
- GitHub [webhook delivery validation](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries)
