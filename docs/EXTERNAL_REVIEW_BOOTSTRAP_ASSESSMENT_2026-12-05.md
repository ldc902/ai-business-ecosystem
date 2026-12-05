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


## 9. 6 December 2026 — GitHub-hosted local-model council bootstrap candidate

**Status:** Feasibility candidate only. Not implemented, not exercised, and not accepted as a council bootstrap. The source-change gate remains closed.

### 9.1 Newly verified building blocks

A fresh read of the repository and current platform documentation found a possible no-provider-token route worth evaluating:

- This repository is public. GitHub's current hosted-runner reference says standard runners for public repositories are free and unlimited; the Ubuntu x64 runner has 4 CPUs, 16 GB RAM and 14 GB SSD. See [GitHub-hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners).
- GitHub's OIDC token for a job that uses a reusable workflow contains the job_workflow_ref and job_workflow_sha claims, in addition to repository/event/ref and check-run claims. Three distinct, protected, role-specific reusable workflow files could therefore provide three separately verifiable workflow identities. A verifier would map the exact pinned workflow path/SHA to the server-side architect, reviewer and test_engineer identities; role and agent ID must never come from the vote body. See [GitHub OIDC reference](https://docs.github.com/en/actions/reference/security/oidc) and [OIDC with reusable workflows](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-with-reusable-workflows).
- The repository already has a working pattern to study: .github/workflows/build-attestation.yml runs from workflow_run, builds from an exact source SHA, generates a GitHub artifact attestation using a pinned actions/attest action, verifies the attestation with gh attestation verify, and retains the verified bundle. Exact-main run [47544255817](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47544255817) passed both jobs (2/2). This currently attests a wheel build, **not** a model review or council vote.
- Open-weight local inference appears plausible on the standard Ubuntu runner's resource envelope, but must be benchmarked. The official [Qwen2.5-Coder-7B-Instruct-GGUF repository](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct-GGUF) declares Apache-2.0 and lists a Q4_K_M quantization around 4.68 GB. The [DeepSeek Coder 6.7B Instruct model card](https://huggingface.co/deepseek-ai/deepseek-coder-6.7b-instruct) states that its model license supports commercial use. These are candidates, not selected dependencies: exact quantized artifacts, publisher revisions, checksums and license terms must be pinned and reviewed before any use.

### 9.2 Candidate architecture

1. A trusted default-branch workflow receives completion of the existing PR CI workflow. It validates the triggering run's repository, event, PR number, open state and exact head SHA, then retrieves the PR/base/head/diff and check evidence through read-only GitHub API calls.
2. It does not check out, build, install dependencies from, execute, or consume artifacts from the untrusted PR revision. Avoid pull_request_target: GitHub documents a default policy for public repositories and enforcement beginning 2 December 2026. A workflow_run handler itself is privileged and must be hardened; read only GitHub API metadata/source blobs and never execute untrusted artifacts. See [securely using pull_request_target](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target).
3. It dispatches three independently defined reusable workflows pinned to an exact protected commit. Each role workflow obtains its own short-lived GitHub OIDC token. The server verifies the issuer, audience, repository identity, event/ref, job_workflow_ref, job_workflow_sha, run/check identifiers and exact review-envelope digest, then derives the role from the pinned workflow identity.
4. Each role executes a pinned local inference runtime with a model artifact pinned by publisher revision and SHA-256. The structured receipt binds the exact review-envelope hash, model/revision/weight digest, runtime digest, task-input digest, output digest, exit status, workflow identity and timestamps. The raw prompt, response, credentials and secrets are not stored in public records.
5. The receipt artifact is signed with GitHub artifact attestations and independently verified before it is accepted as evidence. The council ledger then applies the Stage 98 append-only vote and unanimous quorum rules; a signed artifact is evidence, not an approval by itself.

### 9.3 What the evidence does and does not prove

- OIDC can authenticate which GitHub workflow job requested a token and, when pinned and verified, which reusable workflow file/SHA was executing. It does not prove that a model produced a particular answer.
- A GitHub artifact attestation can establish the provenance of the receipt artifact and the workflow identity that produced it. It does not, by itself, prove model quality, truthfulness or that the inference code was correctly implemented. The trusted workflow must be audited, pinned, and designed to emit a receipt only after a real local inference process exits successfully and its output is validated.
- Two different model IDs/weight digests under one local runtime can satisfy the Stage 98 minimum of two distinct provider/model lineage tuples **only when** each reviewer execution has its own authenticated identity, exact model and adapter snapshot, distinct immutable execution receipt and exact task-input digest. This is not proof of two external API providers and must not be described as OpenAI/DeepSeek/Groq provider diversity. The full ecosystem still needs the governed OpenAI, DeepSeek and Groq provider adapters integrated into its business-council and worker path.
- A Q4 7B model's file size fitting within runner storage does not establish acceptable CPU inference latency, code-review quality, or reliable runtime behavior. No inference benchmark has been run.

### 9.4 Bootstrap circularity and disposition

This is a promising no-API-token route, but it does not yet solve the first-trust problem: adding the role workflows and verifier is itself a workflow/source-code change, while Stage 98 requires a real independent council before source changes. The existing build attestation authenticates the current wheel-build workflow; it does not automatically authorize a new reviewer workflow or act as three reviewer votes.

Therefore:
- Do not implement or enable these workflows as a way around Stage 98.
- Do not count GitHub OIDC identities or artifact provenance as model votes without actual, pinned local inference receipts and the source-bound vote ledger.
- Do not trigger Railway cloud-agent tasks, paid APIs, credential access, deployments or automations under a generic continuation instruction.
- First resolve a non-self-authorizing trust method for the bootstrap workflow and test the proposed identity/receipt chain on a synthetic, non-sensitive review before using it to approve source changes.

### 9.5 Actions taken in this assessment

No model was downloaded or executed. No GitHub workflow was changed or dispatched. No external review app was installed. No provider credential or keyring was accessed. No API request, VND reservation, paid inference, Railway task, deployment, publication or buyer contact occurred.

### Additional primary sources checked on 6 December 2026

- [GitHub-hosted runners reference](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)
- [GitHub OpenID Connect reference](https://docs.github.com/en/actions/reference/security/oidc)
- [Using OIDC with reusable workflows](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-with-reusable-workflows)
- [GitHub artifact attestations](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations)
- [Securely using pull_request_target](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target)
- [Qwen2.5-Coder-7B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct-GGUF)
- [DeepSeek Coder 6.7B Instruct](https://huggingface.co/deepseek-ai/deepseek-coder-6.7b-instruct)


## 10. 6 December 2026 — Tinfoil verifiable-reviewer due diligence

**Disposition: reject for Stage 98 approval use in its current published state.** Keep as a technology-watch item only. Do not install, deploy, fork, copy or send repository source to it as part of the council bootstrap.

### 10.1 What is promising

The public [tinfoilsh/verifiable-reviewer](https://github.com/tinfoilsh/verifiable-reviewer) project has a meaningful cryptographic design:
- It fetches a GitHub compare diff inside a Tinfoil container and computes a SHA-256 subject digest.
- Its Tinfoil provider path uses the Tinfoil SDK, which verifies the remote inference enclave before sending the request.
- It signs an in-toto/DSSE review statement and publishes it to Sigstore Rekor.
- The statement records repository and tag range, diff digest/byte count, provider, endpoint, model, review outcome, truncation/omitted-file flags, time and a certificate fingerprint.
- Its provider configuration pins the endpoint/model into the built image rather than accepting arbitrary caller-supplied endpoint/model values.

This is stronger than an ordinary unverified bot comment and merits future monitoring. Tinfoil's own [security FAQ](https://tinfoil.sh/security-and-privacy-faq) describes hardware-backed enclave and model-weight verification by its SDK.

### 10.2 Why it fails the current acceptance gate

The repository README itself warns: **“Work in progress. Reviews are not currently end to end verifiable.”** Its documented verification step for checking the reviewer's hardware measurements is incomplete: the full attestation report is not in the certificate; only a hash is present, with a TODO to add the report. Therefore a Rekor DSSE signature alone does not yet prove that the signed review was produced by the measured reviewer image.

Additional mismatches found by read-only source inspection of main:

1. **Not a PR council:** the API accepts \`repo\`, \`prev_tag\`, \`current_tag\` and one provider selector. It reviews a GitHub compare/release diff, not a canonical PR envelope binding PR number, exact base/head commit SHAs, merge base, six CI jobs, CodeQL 3/3 and full check/deployment inventory.
2. **Only one review identity:** the service creates one result and one attestation per request. It has no architect/reviewer/test-engineer role assignments, independent agent credentials, append-only council ledger, unanimous vote evaluation or stale-round invalidation.
3. **Provider coverage is insufficient:** main configures only Tinfoil and OpenAI. The Tinfoil path has enclave verification; the OpenAI path uses ordinary HTTPS and explicitly relies on OpenAI serving the model it names. No DeepSeek or Groq backend exists in the published config.
4. **Truncated reviews are possible:** the model input packer can omit files to fit provider-specific context budgets. It records \`truncated\` and \`omitted_files\`, but any such result must be disqualified from full-source approval.
5. **Automatic retry behavior:** the current \`llm.go\` has \`llmRetries = 2\`. This conflicts with the project's no-automatic-paid-retry control and could make more than one paid inference attempt for a single review request.
6. **Missing request-input commitment:** the published in-toto predicate records diff digest, model/provider and outcome, but does not include a separate canonical digest of the exact full model input/task contract and role assignment required by Stage 98.
7. **Unresolved supply-chain/legal status:** GitHub reports no detected repository license and there is no root LICENSE file. Do not copy or incorporate code until licensing is clarified. The root \`tinfoil-config.yml\` currently declares open outbound egress (commented as temporary), runs the container as root to read the TLS key, and requires Tinfoil/Reviewer secrets. These require a dedicated least-privilege and cost review before any deployment.
8. **Maturity/update risk:** the README marks the project WIP; its main commit list is old and an open draft PR #12 proposes an upgrade to a Tinfoil SDK release candidate. The PR author says local build/test/vet passed, but explicitly says no container image was built and no inference request was made. The external reviewer service is therefore not a currently verified operational dependency.

### 10.3 Decision

- Do not accept it as one of three Stage 98 votes.
- Do not count the OpenAI mode as a hardware-attested provider lineage.
- Do not use the Tinfoil mode as a vote until the full enclave report-to-image measurement verification is independently completed and the request-input digest, exact PR envelope, reviewer role identity and no-retry constraints are added.
- Any future evaluation must first verify license/permission, current release/image digest, the complete Tinfoil measurement/attestation chain, the inference pricing and data-handling terms, and the exact source/check envelope.
- Do not install the app, deploy a Tinfoil container, create Tinfoil secrets, submit a PR diff, call inference or reserve/spend funds under a generic continuation instruction.

**Conclusion:** this is a credible research lead, not a solution to the current source-council bootstrap. The GitHub-hosted local-model candidate remains the lower-cost design candidate, but its first trusted workflow still needs a non-self-authorizing trust anchor. No source/workflow change is authorized by this research.

### 10.4 Actions taken

Read-only inspection only: public README, repository metadata, main source files, provider configuration, container config, and the open SDK-upgrade PR. No code was downloaded into the project, installed, executed or copied. No provider key, model inference, API request, Rekor publication, paid spend, Tinfoil deployment or GitHub write to the external repository occurred.

### Primary sources checked on 6 December 2026

- [Tinfoil verifiable-reviewer README and source](https://github.com/tinfoilsh/verifiable-reviewer)
- [Tinfoil security and privacy FAQ](https://tinfoil.sh/security-and-privacy-faq)
- [Open Tinfoil SDK upgrade PR #12](https://github.com/tinfoilsh/verifiable-reviewer/pull/12)
- [Tinfoil verifier Go module](https://pkg.go.dev/github.com/tinfoilsh/verifier)

## 11. 6 December 2026 — Stamp 2.x server-attested review due diligence

**Disposition: promising reference architecture, but not an acceptable drop-in Stage 98 council bootstrap.** No Stamp component was installed, deployed, copied or executed.

### 11.1 What is technically useful

The public [OpenThinkAI/stamp-cli](https://github.com/OpenThinkAi/stamp-cli) repository is MIT-licensed, and its current 2.x design includes several relevant controls:

- The server-attested review path moves prompt selection and the LLM call to a server. The server fetches canonical reviewer prompts itself, hashes the exact prompt bytes, hashes the diff it actually receives, and signs a per-reviewer verdict using its own Ed25519 review key.
- Its v4 approval binds reviewer name, verdict, prompt SHA-256, diff SHA-256, base SHA, head SHA, issue time, server key identity and optionally canonical repository identity. The outer attestation binds the complete merge diff and carries the server signatures.
- The verification path resolves the server public key through a committed trust manifest and checks its server capability. .stamp/** trust-anchor changes are separately protected by admin-capability signatures, with configurable multi-signature requirements.
- The GitHub-primary “Attested PRs” trust model uses a SHA-pinned stamp/verify-attestation action and a required PR check; GitHub can remain the primary source host instead of switching to the stamp-server remote.
- The peer-agentic review design has distinct operator Ed25519 keys, checks reviewer membership/revocation against the protected manifest at base and tip, excludes the author, and binds a GitHub review to an exact PR head SHA.

These are useful design references for server-held signing keys, canonical prompt binding, role-specific verdicts, diff binding, trust-anchor separation, revocation and a verifier that runs as a required GitHub check.

### 11.2 Why the current Stamp design does not meet Stage 98

1. **Three personas are not three independently authenticated AI identities.** The server-attested flow creates named prompt personas such as security, standards and product, but all their approvals are signed by the same stamp-server review-signing key. The reviewer label is not a separate agent credential, runtime identity or independently controlled signing identity.
2. **Server-side provider diversity is missing in the inspected path.** The server review pipeline imports the Anthropic client, requires ANTHROPIC_API_KEY, and resolves one STAMP_REVIEWER_MODEL value for the whole server. That does not produce three reviewer-specific provider/model execution lineages or the required minimum of two independently evidenced provider lineages. The CLI can configure OpenAI-compatible backends (including local endpoints) per reviewer in local mode, but Stamp explicitly classifies local-only mode as advisory with no attestation trust.
3. **Peer-agentic reviews are not a substitute.** The peer review plan explicitly says peer reviews are ordinary GitHub PR reviews, do not sign Stamp attestations and do not gate merges. The listener is a foreground command on each teammate's machine, not an always-on autonomous council. Its independent operator keys authenticate human/operator seats, not a server-attested model-execution receipt for a Stage 98 internal agent vote.
4. **The trust root is separate and operationally substantial.** A Stamp deployment requires a server-side signing key, an independently trusted server public key, admin-capability keys for .stamp/** trust-anchor changes, a committed manifest and key rotation/revocation procedures. The server threat model acknowledges that compromise of the server signing key permits forged approvals until revocation.
5. **Check evidence is not identical to Stage 98's envelope.** Stamp's local required_checks model records check exit codes/output hashes in an operator-signed attestation; its design says the server does not re-run those checks. That does not independently verify this repository's six CI matrix jobs, three CodeQL analyzers, full GitHub check inventory and unexpected deployment evidence against exact workflow-run IDs.
6. **It is not a zero-setup dependency.** The GitHub-primary path still needs a Stamp review server and its synchronized copy of the repository, plus its pinned verification action. Server-gated mode changes the primary remote to a Stamp server and makes GitHub a downstream mirror, which is a larger architectural change than our existing GitHub-primary design. Server-side inference requires a provider credential and potentially paid Anthropic usage; no such credential or spend authority is configured for this project.
7. **Peer-review cost and consent gates remain relevant.** The peer listener can send PR titles, changed paths and full diffs to Anthropic under each listener operator's account. Its own plan requires repository-declared endpoint consent and per-user spend caps. This cannot be treated as a free local-only review path.

### 11.3 What can be reused as design inspiration

Without importing Stamp or changing source code, its documented patterns may inform a future Stage 98 design:
- Separate server-signed reviewer verdicts from the final aggregate decision.
- Bind each verdict to an immutable prompt hash and exact full diff digest.
- Put the trust-server key in a separate capability class from ordinary agent keys.
- Require multi-signature administration for reviewer prompts, manifests and trust-anchor changes.
- Verify the final attestation in a pinned GitHub PR check.
- Make key revocation and prompt-version changes invalidate prior evidence.

These concepts must be adapted to the existing AgentRunLedger, AgentCredentialLedger, ProviderDispatchCoordinator, VND reservation/receipt path, GitHubActionsRunVerifier and append-only audit model. Do not deploy Stamp as a parallel source of truth or introduce a second competing agent/financial ledger.

### 11.4 Decision and next action

Stamp 2.x is the strongest external design reference reviewed in this pass, but **the published server-attested path still has one signing identity and one Anthropic model configuration**, while the peer-agent path is explicitly non-authorizing. It therefore does not solve the three-identity / two-provider Stage 98 quorum. Treat it as a design reference, not an approved council provider.

Continue the no-source bootstrap investigation. The immediate question is whether a genuinely independent, cryptographically verifiable reviewer can be bootstrapped without a prior source-code change that only the not-yet-existing council can authorize. The GitHub-hosted local model and Stamp's server-attested patterns are research inputs; neither is currently authorized to vote. Keep the source-code gate closed until that circular trust problem is solved without self-approval, invented identities, paid calls or weakened quorum.

### 11.5 Actions taken

Read-only inspection of the public MIT-licensed Stamp repository's README, server-attested review plan, peer-agentic review plan, server review pipeline, v4 attestation types, server README, and pinned PR verification action. No package was installed, no server provisioned, no credentials accessed, no code copied, no inference/API request made, no paid spend, no GitHub write to the external repository, and no deployment.

### Primary sources checked on 6 December 2026

- [OpenThinkAI Stamp CLI](https://github.com/OpenThinkAi/stamp-cli)
- [Stamp server-attested reviews design](https://github.com/OpenThinkAi/stamp-cli/blob/main/docs/plans/server-attested-reviews.md)
- [Stamp peer-agentic reviews design](https://github.com/OpenThinkAi/stamp-cli/blob/main/docs/plans/peer-agentic-reviews.md)
- [Stamp v4 approval and attestation types](https://github.com/OpenThinkAi/stamp-cli/blob/main/src/lib/attestationV4.ts)
- [Stamp server review pipeline](https://github.com/OpenThinkAi/stamp-cli/blob/main/src/server/reviewPipeline.ts)
- [Stamp pinned PR verification action](https://github.com/OpenThinkAi/stamp-cli/blob/main/.github/actions/verify-attestation/action.yml)


## 12. 6 December 2026 — GitHub Models inference retirement

A further no-cost route was checked because the connected GitHub integration's permission metadata includes `models: read`, and older GitHub documentation described model inference from GitHub Actions.

### Finding

GitHub's current official documentation states that **GitHub Models was fully retired on 30 July 2026**. The playground, catalog, inference API and bring-your-own-key service are no longer available to any customer. The documentation explicitly distinguishes the retired GitHub Models service from GitHub Copilot. Therefore, the `models: read` permission shown in a GitHub App permission manifest is not evidence that the retired inference endpoint is callable. Older articles describing `GITHUB_TOKEN` plus `models: read` are historical instructions and must not be used as the basis for a new integration.

This finding rejects the GitHub Models hosted inference API as a council-bootstrap option. It does **not** reject the separate design candidate of downloading pinned open-weight models and running them locally on public GitHub-hosted Actions runners; that candidate remains unbenchmarked and cannot be enabled until the source-change bootstrap gate is legitimately resolved.

GitHub Copilot is a separate product. No connected provider-native inference action or signed, per-execution reviewer receipt was verified for Copilot in this assessment, so it is not substituted for the Stage 98 provider/model lineage requirement.

### Current integration discovery

A fresh plugin-directory search in this session for Anthropic/Claude, Gemini, DeepSeek, Groq and multi-provider LLM inference did not expose a callable model-inference connector. The installed OpenAI Developers integration provides documentation/developer guidance, not external model inference. This is scoped to the connected app directory available in this session, not a statement that those vendors lack APIs.

### Disposition and non-actions

- Do not add `models: read` to a workflow expecting the retired GitHub Models API to function.
- Do not infer inference access from the Actions app's permission metadata or from pre-retirement blog posts.
- Keep the local open-weight runner only as a research candidate; no workflow, model runtime or downloaded model was added or executed.
- No model request, provider API call, credential/keyring read, VND reservation, spend, plugin installation, workflow change, source change or deployment occurred.
- The source-code gate remains closed until a genuine non-self-authorizing bootstrap route satisfies the three authenticated identities, at least two evidenced provider/model lineages, exact source/CI/CodeQL/deployment envelope and unanimous append-only decision.

### Primary source

- [GitHub Docs — GitHub Models (retired 30 July 2026)](https://docs.github.com/en/github-models)


## 13. 6 December 2026 — CPU-only local council runner feasibility

After ruling out the retired hosted GitHub Models API and finding no direct provider-inference connector in the connected app directory, the remaining no-inference-spend candidate is to run pinned open-weight models locally on standard GitHub-hosted public-repository runners. This section evaluates only hardware fit; it does not authorize or implement a workflow.

### 13.1 Verified runner envelope

GitHub's current runner reference lists standard public-repository Linux runners (`ubuntu-latest`, `ubuntu-24.04`, `ubuntu-26.04`) as fresh x64 VMs with **4 CPUs, 16 GB RAM and 14 GB SSD**. Standard hosted runners are stated to be free and unlimited for public repositories. The reference does not list a GPU for this standard runner class. The repository is public, so this is a plausible $0 compute candidate, subject to GitHub service terms, availability and workflow runtime limits.

### 13.2 Small quantized model candidates

Current model-card / GGUF metadata surfaced these candidate weight files:

| Upstream model family | Candidate quantization | Approximate weight file | License evidence | Potential role |
|---|---|---:|---|---|
| Qwen / Alibaba | Qwen3-8B Q4_K_M | 5.03 GB | Original model card lists Apache-2.0 | Architecture/design review |
| Microsoft | Phi-4-mini-instruct Q4_K_M | 2.49 GB | Quantized model card identifies the Microsoft base model and MIT license | Test strategy / test review |
| Mistral AI | Mistral-7B-Instruct-v0.3 Q4_K_M | 4.37 GB | Model/quantized repository metadata lists Apache-2.0 | Independent security/correctness review |

The file sizes are model weights only, not full resident memory. Runtime, tokenizer, context/KV cache, Python/process overhead and test checkout consume additional RAM/disk. They are therefore **plausible candidates**, not proof that the models fit or perform acceptably under the actual review workload. The three families offer different model origins, but when executed through one local runtime they do not automatically establish three external provider identities or two distinct provider services. Stage 98 must retain its provider/model/adapter/receipt definition and explicitly resolve whether such model diversity is enough for the required lineage policy; do not silently count upstream brand names as live provider execution.

### 13.3 Safeguards and measurement plan — not yet run

A future approved experiment would need to:
1. Use three separate, role-specific reusable workflow identities pinned to a trusted protected commit; derive the role from verified GitHub OIDC claims including `job_workflow_ref`, `job_workflow_sha`, repository, event, source ref and check/run ID—not caller input.
2. Fetch read-only exact PR/base/head/diff evidence. Never execute, install from or consume artifacts from the untrusted PR revision; never use `pull_request_target` to run PR code.
3. Pin the runtime commit, model repository revision, exact artifact SHA-256, tokenizer/chat template and license/usage terms. Reject unpinned branches, missing hashes, model swaps, malformed files and context truncation.
4. Run each role in an isolated fresh VM with bounded context and output, read-only checkout, no shell/patch/push/merge/deploy capability, no secrets and no outbound destinations except explicitly allowlisted artifact/model retrieval.
5. Produce a canonical receipt that binds role workflow identity, runner/run/check IDs, source-envelope hash, model artifact digest, runtime digest, exact input digest, output/finding digest, exit status and timestamps. Sign/attest the receipt with a separately trusted key; GitHub OIDC/artifact attestation proves workflow/receipt provenance, not the correctness of the model's review.
6. Measure cold-start/download time, peak RSS, inference time, tokens/second, context truncation, structured-output validity, reproducibility and review quality on a fixed public benchmark set. Include adversarial tests and compare reviewer findings against known injected defects and false-positive controls.
7. Preserve the three distinct authenticated internal agent identities, author exclusion, unanimous quorum, append-only ledger, exact six-job CI + CodeQL evidence, full deployment inventory and staleness invalidation. Local model outputs are never votes until identity, execution and receipt verification is operational.

### 13.4 Circularity remains the hard stop

The three trusted reusable workflows, model digests, verifier and receipt collector would themselves be new source/workflow changes. The existing Stage 98 council cannot approve them because it does not yet exist. OIDC tokens and artifact attestations do not authorize the first trust root by themselves. Thus this model-fit review does **not** authorize a workflow change, a source branch, a model download/run, or a vote. A legitimate externally or independently governed genesis trust path is still required before any implementation or inference experiment.

### 13.5 Non-actions and primary sources

No model was downloaded or run; no workflow or application source was changed; no GitHub Actions workflow was dispatched for inference; no credentials were read; no provider request, spend or VND reservation occurred; no deployment or publication occurred.

Primary references checked on 6 December 2026:
- [GitHub-hosted runner hardware and public-repository pricing](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)
- [GitHub OIDC token claims, including reusable-workflow identity](https://docs.github.com/en/actions/reference/security/oidc)
- [Qwen3-8B model card and Apache-2.0 license](https://huggingface.co/Qwen/Qwen3-8B)
- [Qwen3-8B Q4_K_M GGUF file-size metadata](https://huggingface.co/tensorblock/Qwen_Qwen3-8B-GGUF)
- [Phi-4-mini-instruct Q4_K_M artifact digest, conversion provenance and MIT license](https://huggingface.co/GainPublications/Phi-4-mini-instruct-GGUF)
- [Mistral-7B-Instruct-v0.3 Q4_K_M GGUF file-size and Apache-2.0 metadata](https://huggingface.co/DuoNeural/Mistral-7B-Instruct-v0.3-GGUF)


### 13.6 Stage 98 lineage-policy clarification

The current Stage 98 specification's exact wording is important: a lineage is the tuple **(provider, model, adapter version, immutable execution receipt)**. It requires at least two independently evidenced tuples across the three reviewers. It says different provider IDs are required only **if policy requires distinct providers**. The current specification does not itself impose a different-provider-ID condition.

Consequently, a first source-review council could potentially use three independently executed local models under a shared `local` provider, provided that each vote is tied to a distinct pinned model identity/digest, a distinct adapter/runtime version where appropriate, a separate execution receipt and a distinct authenticated reviewer/run/workflow identity. Two different model IDs with no execution receipt, or three persona prompts to one model call, do not count as independent lineages. Shared runtime infrastructure must not be mistaken for separate model execution evidence.

This is a narrower requirement for the initial source-review council, not a claim that the wider ecosystem has achieved the owner's multi-provider architecture. OpenAI, Anthropic, Google, DeepSeek, Groq, Meta and other intended provider integrations remain separate capability work; each requires actual adapters, credentials/consent, price/budget controls and verifiable per-call receipts.

The three local model candidates in §13 are therefore **not rejected merely because they share a local provider ID**. They remain untested and unauthorised. Their eligibility depends on exact artifact pins, distinct model identities, separate source-bound executions, separate authenticated reviewer identities, trusted OIDC workflow bindings, signed receipts, and measured ability to inspect the complete diff without truncation. The bootstrap circularity remains unresolved because the trusted workflows and verifier would themselves be source/workflow changes. No model download, inference or implementation is authorized by this clarification.



### 13.7 Source-level audit of the proposed OIDC-to-agent identity bridge

**Audit baseline:** public source files fetched from main at 4e8c85ccfc6ffbac602fe9ecf6c7e5591e28d9c5 on 6 December 2026. This is a read-only contract review; no source or workflow file was edited.

The earlier OIDC candidate is incomplete as an integration design. GitHub reusable-workflow claims can identify which trusted workflow ran, but the current application does not convert those claims into the three Stage 98 agent identities:

1. **The existing agent API does not accept hosted workflow requests.** src/ai_company/api.py (blob 79c33bd4d802be158625e9b8fd0a9448b2ec4ed9, require_agent_identity) checks that the HTTP peer is loopback and then calls AgentCredentialLedger.authenticate(..., require_enabled_agent=True). A GitHub-hosted job calling a separately hosted API is not a loopback peer and is rejected before identity resolution. A GitHub OIDC token is not accepted by this dependency.
2. **The current credential ledger has no OIDC exchange.** src/ai_company/agent_credentials.py (blob 917948c94c9391c307dc956f0e7feac88ea55fc0) issues a random bearer token, stores only its SHA-256 digest and authenticates a supplied bearer token against that digest. Issuance is an explicit ledger operation with an actor; no code maps job_workflow_ref / job_workflow_sha / repository / run claims to an agent ID, role, enabled registry snapshot or credential. Adding an agent token as a GitHub Actions secret would create a different credential-distribution design and is not an approved substitute for the existing loopback-only boundary.
3. **The run ledger cannot be reused as a PR-review assignment unchanged.** src/ai_company/agent_run_ledger.py (blob 79edb7a0a41c6edf31169a5a4233f8e5be580e6e, AgentRunLedger.create_run) requires a queued/planning portfolio work item, an eligible product and exact equality to that product's registered branch/SHA; its immutable task contract is product-work-specific. This confirms Stage 98's instruction not to weaken that invariant. The council needs a distinct typed PR-review assignment/run path that still snapshots the authenticated agent identity, registry version, role, model/adapter, contract and exact source envelope.
4. **The current CI evidence adapter is not Stage 98-ready.** src/ai_company/github_actions_provenance.py (blob 287ff8807d3d369bd89166d2cc0777311748742e) is explicitly a two-version verifier and validates exactly test (3.11) and test (3.12); Stage 98 requires six OS × Python jobs plus PR/base/diff, CodeQL and full check/deployment inventory. Its current acceptance of either push or pull_request also does not by itself enforce the PR-event policy for a council decision.
5. **Existing artifact attestations do not fill the model-receipt gap.** src/ai_company/github_artifact_attestations.py (blob 30bf0a01e0a6a2e79892631137495c1305be5fc9) verifies GitHub's attestation for an exact artifact digest, constrained to the repository's main build-attestation workflow and refs/heads/main. It can establish build-artifact provenance under its trust policy, but it does not attest that a particular registered reviewer executed a model on a particular Stage 98 envelope, nor does it prove that the review output is correct.

**Disposition:** Do not proceed from the runner-capacity candidate directly to model downloads, workflow creation or source implementation. First a non-self-authorizing genesis authority must establish and protect the mapping between trusted workflow identities, registered agent IDs/roles and the review protocol; the mapping must be verifiable independently of the workflow being reviewed and include revocation/anti-rollback behavior. The initial bridge must preserve the current agent-authentication boundary or explicitly replace it through a separately authorized and independently reviewed trust-root change. No such authority or mapping is configured or evidenced in the current repository. GitHub OIDC claims plus GitHub artifact attestations alone do not create it.

**Next action:** resolve the genesis authority question. Until then, the three-local-model concept remains feasibility research only. Do not create a self-authorizing workflow, encode agent IDs or roles in untrusted vote bodies, store reusable agent bearer tokens in workflow secrets, loosen loopback restrictions, reuse product runs for PR review, or claim that a successful GitHub attestation is a council vote.


## 14. 6 December 2026 — additional trust-technology assessment

This read-only research does not change the owner directive or authorize source/workflow changes, inference, spend or deployment.

### OpenGradient

Its production LLM route is a TEE proxy to upstream providers. Its private-inference protocol binds request hash, output hash and timestamp to an enclave signing key, and the client checks the request/output hashes, TEE registry identity and RSA-PSS signature. This provides useful enclave and prompt/response integrity evidence, but the enclave forwards plaintext prompts to an upstream model API; it does not independently attest the upstream provider's actual model weights or exact execution revision.

OpenGradient separately documents local GPU inference nodes using Model Hub models with TEE/ZKML options. But its ML inference SDK page warns that on-chain ML execution is alpha-testnet-only and uses ONNX model inference with a blockchain private key. The current docs do not demonstrate a supported production LLM-chat path through those local nodes that also furnishes independent Stage 98 reviewer identities and receipts.

Settlement choices have important disclosure trade-offs: PRIVATE posts no hashes, INDIVIDUAL_FULL places complete inputs/outputs and metadata on-chain, and BATCH_HASHED uses batched Merkle hashes/signatures whose inclusion/retrieval semantics would need verification. Do not submit repository diffs or prompts on-chain without data-disclosure review.

Sources:
- https://docs.opengradient.ai/learn/onchain_inference/verifiable_execution
- https://docs.opengradient.ai/learn/onchain_inference/private_inference.html
- https://docs.opengradient.ai/learn/architecture/inference_nodes
- https://docs.opengradient.ai/developers/sdk/ml_inference.html
- https://docs.opengradient.ai/developers/sdk/llm

Disposition: research candidate only; no SDK install, wallet, OPG purchase/approval or inference request.

### Sigstore + GitHub OIDC

Sigstore keyless signing uses OIDC-bound short-lived certificates, Rekor transparency logging and TUF-distributed trust-root metadata. GitHub OIDC exposes repository/workflow/run claims, including reusable-workflow reference and SHA, which could bind future receipts to pinned trusted workflows.

This can be a post-bootstrap receipt-signing layer. It authenticates which workflow signed bytes; it does not prove model execution correctness, provider/model internals, reviewer identity registration or role assignment. The trusted mapping from workflow identity to agent ID/role still needs an independent root. Adding review workflows/verifier logic remains a source/workflow change subject to the existing gate.

Sources:
- https://docs.sigstore.dev/cosign/signing/overview/
- https://docs.sigstore.dev/about/security/
- https://docs.github.com/en/actions/reference/security/oidc
- https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-with-reusable-workflows

Disposition: promising receipt infrastructure after genesis trust; not a genesis authority.

### NVIDIA confidential computing

NVIDIA's self-hosted reference design combines model-provider-signed guest images, encrypted model artifacts, fresh CPU/GPU/guest attestation with a verifier nonce, policy appraisal and KBS model-key release. This can bind model access to a measured workload. It requires confidential CPU/GPU hardware, measured images, an attestation verifier, KMS/KBS and ongoing key lifecycle operations. It is not a ready multi-agent council and supplies no Stage 98 identity registry, PR evidence envelope or unanimous decision ledger.

Sources:
- https://docs.nvidia.com/reference-architectures/deploying-proprietary-models-confidential-compute-self-hosted-vms/attestation-and-key-release-flow
- https://docs.nvidia.com/reference-architectures/deploying-proprietary-models-confidential-compute-self-hosted-vms/required-capabilities
- https://docs.nvidia.com/attestation/

Disposition: future infrastructure reference, not a current low-friction bootstrap.

### Decision

None of these options establishes the initial trusted mapping of workflow identity → registered agent identity/role → permitted model/adapter. A possible post-bootstrap stack is GitHub OIDC-pinned workflows + Sigstore-signed/transparent receipts + an attested inference runtime binding model artifact/runtime/input/output digests + the Stage 98 immutable source envelope and quorum ledger. The workflow cannot authorize or rewrite the trust policy that grants its own authority. A legitimate genesis authority remains required.

No source/workflow edit, credential/wallet/keyring access, model inference, provider request, token purchase/approval, paid spend, VND reservation, deployment or publication occurred. Full issue analysis: https://github.com/ldc902/ai-business-ecosystem/issues/204#issuecomment-7443944363.
