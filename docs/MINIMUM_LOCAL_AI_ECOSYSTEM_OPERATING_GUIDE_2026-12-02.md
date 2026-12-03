# Minimum Local AI Ecosystem — Operating Guide

**Status:** local, operator-started runtime; text inference only  
**Data store:** local SQLite at `DATABASE_PATH` (default `./data/ai_company.sqlite3`)  
**Model transport:** Ollama over loopback only  
**Cloud provider dispatch:** disabled  
**Agent tracked-source writes, generated-code execution, cloud dispatch, GitHub writes and publication:** disabled  
**Local result output:** fixed-path, immutable files under the git-ignored `.agent-artifacts/` directory

## What is operational in this minimum slice

The repository now has the pieces for one bounded local agent cycle:

1. A persistent agent registry, portfolio/work-item registry, source-bound run ledger, agent credentials and authenticated message transport.
2. A bootstrap command that registers one local Ollama implementer, a separate deterministic evidence reviewer, one product/work item/run, and two one-time credentials.
3. A real Ollama chat adapter restricted to `localhost` or an IP loopback address. It sends one non-streaming request with tools disabled and returns text plus usage counts.
4. A source-bound workspace reader that loads only regular UTF-8 Git blobs from the exact pinned branch and commit, under the task path allowlist. It ignores uncommitted working-tree edits and rejects symlinks, submodules, binary files and oversized inputs.
5. A bounded agent runner that consumes one assigned task, writes one immutable result Markdown file and deterministic provenance manifest under `.agent-artifacts/<run-id>/`, records a content-addressed task-result reference and hands the result to the independent reviewer.
6. An independent reviewer that retrieves the fixed run-scoped result and manifest, verifies the content-addressed artifact hash, canonical manifest and immutable run/source/contract linkage, and records a `blocked` verdict. When explicitly configured, a second, distinct local Ollama model also classifies candidate evidence against every acceptance criterion.

This is an operator-started local inference loop with read-only access to explicitly allowlisted files at the exact source commit. Its only write capability is the separate `.agent-artifacts/` output area: one fixed `result.md` and one `manifest.json` per run. It does not write into tracked source paths, apply model-generated code, execute code, run tests automatically, open PRs, contact buyers, publish products or earn revenue. The reviewer does not approve completion. Successful byte-integrity checks are evidence that the inspected bytes match their recorded digest and run linkage, not proof that the task is correct. A blocked review is an honest result, not a successful completion claim.

## One-command local run

After installing the project and confirming that Ollama is running with the exact model tag you intend to use, the repository also provides a bounded one-command path:

```powershell
ollama list
ai-ecosystem-local-run --model <exact-model-tag> --path README.md --path src/ai_company/api.py
```

Run it from the repository checkout root. The command checks the model tag first, creates or reuses the local SQLite database, bootstraps one source-bound task, starts a temporary API bound to `127.0.0.1`, performs one Ollama inference, runs the independent reviewer, and stops the temporary API. You can add more `--path` arguments (up to ten), `--criterion` arguments, or an explicit `--objective`.

The result and manifest remain in the ignored `.agent-artifacts/` directory. This is an operator-started, single-task local cycle—not an always-on service. The reviewer records a `blocked` verdict unless the separate owner review path is completed. Provider dispatch, generated-code execution, GitHub writes, external publication and financial actions remain disabled. No cloud API key is needed for this local demonstration.

## Prerequisites

- Python 3.11 or 3.12.
- Ollama installed and running on the same machine.
- One model already downloaded into Ollama. Choose an exact model tag shown by `ollama list`.
- The repository checkout and a writable local data directory.

No OpenAI, Anthropic, Gemini, DeepSeek or Groq API key is required for this local mode. Ollama inference uses the local machine's compute; this application sends requests only to the configured loopback endpoint.

## Windows PowerShell setup

From the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
ollama list
```

When the chosen model is not listed, download it using its exact Ollama tag:

```powershell
ollama pull <model-tag>
```

In Terminal 1, start the local model server if the Ollama installer has not already started it:

```powershell
ollama serve
```

In Terminal 2, from the repository root, create the first local task:

```powershell
ai-ecosystem-local-bootstrap --model <model-tag> --path README.md --path src/ai_company/api.py
```

The bootstrap command reads the current Git branch and full commit SHA automatically. To select a different checkout explicitly, pass `--branch` and `--source-sha`. It prints an implementer credential and a reviewer credential once. They are not saved by the command or written to SQLite. Store them in a password manager; do not paste them into chat or commit them to Git.

Start the API in Terminal 3:

```powershell
uvicorn ai_company.api:app --host 127.0.0.1 --port 8000
```

Run the implementer in Terminal 2 (or another terminal). Paste the implementer credential at the hidden prompt:

```powershell
ai-ecosystem-agent-runtime --agent-id implementer --max-tasks 1
```

Then run the independent reviewer with the reviewer credential:

```powershell
ai-ecosystem-agent-reviewer --max-reviews 1
```

To let the independent reviewer inspect an operator-generated validation evidence bundle as supplementary context, explicitly provide its run UUID:

```powershell
ai-ecosystem-agent-reviewer --max-reviews 1 --validation-run-id <validation-run-uuid>
```

The reviewer verifies only the fixed `.agent-validation/<uuid>/` directory. It requires the verified source branch and full commit SHA to match the reviewed agent run exactly. A mismatched or invalid bundle is reported but not used as test evidence. Omitting `--validation-run-id` preserves the original review path and does not inspect a validation bundle. Even a matching `passed` report is unsigned local-consistency evidence only; the reviewer verdict remains `blocked`.

For an optional per-criterion semantic evidence pass, first ensure a **different** Ollama model tag is installed (the assessor refuses to reuse the implementer's exact model tag):

```powershell
ollama list
ollama pull <different-review-model-tag>
ai-ecosystem-agent-reviewer --max-reviews 1 --semantic-model <different-review-model-tag>
```

The semantic assessor uses the loopback Ollama service at `http://127.0.0.1:11434` by default. Override it only with another loopback URL using `--ollama-url`. This makes an additional local inference call per reviewed run; no cloud API key or cloud dispatch is involved.

The agent runner accepts only loopback API and Ollama URLs, disables HTTP redirects and environment proxy inheritance, and exits after the configured task/idle limits. Use `--help` for bounded runtime options.

## macOS and Linux

Use the platform's Python 3.11/3.12 virtual-environment activation command, then run the same package installation, `ollama list`, bootstrap, API, agent and reviewer commands shown above. The API and model endpoints remain loopback-only.

## Independently inspect validation evidence

After an operator run, copy the run UUID printed by `ai-ecosystem-validation-evidence` and verify its bundle from the repository root:

```powershell
ai-ecosystem-validation-verify --run-id <run-uuid>
```

The read-only verifier checks the manifest's canonical JSON encoding and fixed schema, the run-directory paths, SHA-256 and byte counts for the source diff/log/JUnit files, the exact first-parent Git diff from the pinned commit, the fixed pytest argument sequence, JUnit test counts, process flags and consistency of the recorded `passed`/`failed`/`incomplete` status. It does not execute tests or modify the bundle.

A successful result is labelled `locally_consistent`. This means the local files match one another and the referenced Git commit; it does **not** prove who created them or prove that the pytest process actually ran. The manifest is unsigned and the evidence directory is local mutable storage. Do not treat this command as owner approval, external attestation, or proof that acceptance criteria are met. The reviewer can consume it only through the explicit operator-supplied `--validation-run-id` option described above, and only when its pinned branch and SHA match the reviewed run. It remains supplementary evidence; the reviewer stays blocked. See `docs/STAGE_81_INDEPENDENT_VALIDATION_EVIDENCE_VERIFIER_2026-12-02.md` and `docs/STAGE_82_OPERATOR_SUPPLIED_VALIDATION_EVIDENCE_REVIEW_2026-12-02.md`.

## Owner adjudication of a blocked review

Stage 83 adds a separate owner-only adjudication record. After a reviewer message is recorded as `blocked`, the owner can adjudicate every task-contract criterion through the authenticated owner API:

```text
POST /v1/owner/agent-runs/{run-id}/adjudications
GET  /v1/owner/agent-runs/{run-id}/adjudications
```

The POST body must include the immutable `task_contract_sha256`, the linked blocked `review_message_id`, one decision for every criterion, an overall verdict, rationale and idempotency key. Each criterion uses one of `supports`, `contradicts`, `insufficient_evidence` or `requires_domain_expert`. Supporting or contradicting decisions must cite exact excerpts from the verified `.agent-artifacts/<run-id>/result.md`; the ledger independently recalculates the artifact and excerpt SHA-256 digests. The caller cannot supply its own evidence digests.

The owner API uses the separate `OWNER_ADMIN_API_KEY` bearer credential. The recorded owner identity comes from `OWNER_APPROVER_ID` server configuration and is never accepted from the request body. Do not put either secret directly in a command-line argument or commit it to the repository; keep them in the local secret store/environment.

A `SIMULATED:` task result, or a result whose artifact bytes cannot be verified, cannot be adjudicated as supporting or contradicting execution evidence. It may only be recorded as insufficient evidence or referred to a domain expert. The route writes an append-only adjudication record and returns `run_status_changed=false`, `work_item_status_changed=false` and `completion_enabled=false`. It does not transition a run or work item, generate a completion receipt, deploy, publish, merge or authorize an external action.

The same `idempotency_key` replays the original record only when the complete request is identical. A reviewer message can have only one owner adjudication. See `docs/STAGE_83_OWNER_ADJUDICATION_LEDGER_2026-12-02.md`.

## Expected result and limitations

- The implementer performs one real local Ollama inference only when its run is pinned to `ollama_local/ollama-http-v1`. A `mock-v1` run remains explicitly simulated.
- For real Ollama runs, only files declared with repeated `--path` options are included as source context. The reader verifies the checkout branch and HEAD SHA, reads Git objects at that commit (not modified working-tree files), and includes path, byte size and SHA-256 metadata.
- The model response is stored under `.agent-artifacts/<run-id>/result.md`; `manifest.json` records the run/agent/provider/model identity, exact source branch and commit, task-contract SHA-256, artifact path, byte count and artifact SHA-256. The manifest uses canonical JSON and excludes a timestamp so identical inputs produce identical manifest bytes.
- The authenticated `task_result` message carries a bounded `local-artifact:<run-id>:<sha256>` reference linked to the exact source-bound run.
- The writer allows only the fixed run-scoped result and manifest names, rejects symlink destinations and oversized/non-text output, creates files exclusively, and only reuses an existing pair when both bytes exactly match. It cannot overwrite or select arbitrary paths.
- The independent reviewer reads only `.agent-artifacts/<run-id>/result.md` and `manifest.json`. It checks the artifact SHA-256 against the authenticated task-result reference and manifest, verifies canonical manifest encoding, exact run/agent/provider/model/source/contract fields, allowed result filename, regular-file status, file-size limits and exact parity between artifact text and task-result summary.
- A successful byte check is reported explicitly as `artifact_bytes_verified=true`.
- Without `--semantic-model`, every criterion is recorded as `not_assessed` because no distinct semantic model was configured.
- With `--semantic-model`, a second, distinct local Ollama model assesses each criterion as `candidate_evidence`, `claim_only`, `not_addressed`, or `external_verification_required`. The response must contain every criterion exactly once, with no extra fields. Any quoted excerpt must occur verbatim in the verified artifact; malformed or incomplete model output is rejected.
- These semantic labels are advisory classifications, not proof. `candidate_evidence` means the model identified a relevant passage in the artifact; it does not prove the passage is true, that tests ran, or that external actions occurred. The verdict always remains `blocked`; semantic model output cannot approve work or change run state.
- The manifest is not digitally signed. The content-addressed artifact digest is carried in the authenticated task-result message; the manifest's provenance fields are checked against the immutable run record. This is integrity/provenance consistency, not a hardware-backed or third-party attestation.
- The semantic model receives the verified artifact text and acceptance criteria as untrusted review data. It has no tools, filesystem, shell, network, browser or GitHub access. Its quote checks prevent fabricated excerpts but do not prevent incorrect reasoning.
- The run remains `awaiting_review`; the reviewer does not mark work complete or alter portfolio state.
- A local Ollama request does not enable the paid-provider dispatcher. It cannot call cloud models through this adapter.
- Generated text is not automatically applied to source files. Only the isolated result Markdown and provenance manifest are persisted; generated code is never executed.

## Security and recovery

- Keep `DEMO_MODE=true` and `EMBEDDED_WORKER_ENABLED=false` for this local path.
- Do not expose ports 8000 or 11434 to the public internet. The runner rejects non-loopback endpoints and does not follow redirects or inherit proxy environment settings.
- Agent tokens are one-time plaintext values returned by bootstrap. The database stores digests only. Rotate/revoke a token through the owner credential API if it is lost or exposed.
- Back up `data/ai_company.sqlite3` before experimenting with persistent state. Do not commit the database.
- `.agent-artifacts/` is local run output and is git-ignored. The reviewer validates bytes and metadata but does not evaluate whether the model's claims are true. Do not place credentials, personal data or secrets in model output.
- If a model request fails after an agent run has entered `running`, inspect the run before retrying. The runner does not automatically create a duplicate run or retry the model call.

## Owner adjudication and work-item outcomes (Stages 83–84)

After the independent reviewer records its blocked result, the owner can use the separate owner-admin API to record a criterion-level adjudication. That record is bound to the exact agent run, immutable task-contract digest, linked reviewer message and verified artifact excerpts. The owner identity is read from `OWNER_APPROVER_ID`, not accepted from the request.

A second owner-only endpoint can consume the exact latest adjudication and transition only its linked portfolio work item:

- `supports_all_criteria` → `accepted`
- `changes_requested` or `rejected` → `rejected`
- `insufficient_evidence` or `requires_domain_expert` → `blocked`

The transition is atomic with its portfolio audit event and append-only receipt. Identical retries are idempotent; a previous adjudication cannot be reused after a newer one has been recorded. The agent run remains `awaiting_review`. `accepted` is not `done`, and no completion, release, deployment, publication, GitHub write, external contact or financial action is enabled.

The feature is covered by Python 3.11/3.12 CI tests. The owner must still configure the local credentials/database and inspect the exact task evidence; a passing CI suite is not proof that an owner-operated runtime has been exercised. Keep `DEMO_MODE=true` and `EMBEDDED_WORKER_ENABLED=false` for the current local path.

## Next required engineering step

A later stage may add a separate owner-attested `accepted → done` completion gate. It must consume the exact Stage 84 adjudication-transition receipt and independently verified, source-bound build/test evidence. The gate must not enable release or publication by implication. The agent must not launch pytest or invoke the operator verifier, and no automatic execution or source writes are introduced. Semantic model classifications remain advisory; external facts and actions require independent observation. Public deployment, paid provider dispatch, external communications, sales, purchases and payout actions remain separately gated.
