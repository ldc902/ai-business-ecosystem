# Minimum Local AI Ecosystem — Operating Guide

**Status:** local, operator-started runtime; text inference only  
**Data store:** local SQLite at `DATABASE_PATH` (default `./data/ai_company.sqlite3`)  
**Model transport:** Ollama over loopback only  
**Cloud provider dispatch:** disabled  
**Code execution, filesystem writes, GitHub writes and publication:** disabled

## What is operational in this minimum slice

The repository now has the pieces for one bounded local agent cycle:

1. A persistent agent registry, portfolio/work-item registry, source-bound run ledger, agent credentials and authenticated message transport.
2. A bootstrap command that registers one local Ollama implementer, a separate deterministic evidence reviewer, one product/work item/run, and two one-time credentials.
3. A real Ollama chat adapter restricted to `localhost` or an IP loopback address. It sends one non-streaming request with tools disabled and returns text plus usage counts.
4. A source-bound workspace reader that loads only regular UTF-8 Git blobs from the exact pinned branch and commit, under the task path allowlist. It ignores uncommitted working-tree edits and rejects symlinks, submodules, binary files and oversized inputs.
5. A bounded agent runner that consumes one assigned task, records a source-linked task-result message and hands the result to the independent reviewer.
6. An independent reviewer that checks run/message/contract linkage. It deliberately records `blocked` when it cannot inspect source-bound artifact bytes.

This is an operating local inference loop with read-only access to explicitly allowlisted files at the exact source commit. It does not create artifacts, edit code, run tests, open PRs, contact buyers, publish products or earn revenue. The reviewer does not approve completion. A blocked review is an honest result, not a successful completion claim.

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

Then run the deterministic reviewer with the reviewer credential:

```powershell
ai-ecosystem-agent-reviewer --max-reviews 1
```

The agent runner accepts only loopback API and Ollama URLs, disables HTTP redirects and environment proxy inheritance, and exits after the configured task/idle limits. Use `--help` for bounded runtime options.

## macOS and Linux

Use the platform's Python 3.11/3.12 virtual-environment activation command, then run the same package installation, `ollama list`, bootstrap, API, agent and reviewer commands shown above. The API and model endpoints remain loopback-only.

## Expected result and limitations

- The implementer performs one real local Ollama inference only when its run is pinned to `ollama_local/ollama-http-v1`. A `mock-v1` run remains explicitly simulated.
- For real Ollama runs, only files declared with repeated `--path` options are included as source context. The reader verifies the checkout branch and HEAD SHA, reads Git objects at that commit (not modified working-tree files), and includes path, byte size and SHA-256 metadata.
- The result is stored as an authenticated `task_result` message linked to the exact source-bound run.
- The independent reviewer validates the run identity, task-contract SHA-256, sender/recipient identities and correlation. Since this minimum slice does not yet inspect artifact bytes, its verdict is `blocked`.
- The run remains `awaiting_review`; the reviewer does not mark work complete or alter portfolio state.
- A local Ollama request does not enable the paid-provider dispatcher. It cannot call cloud models through this adapter.
- Generated text is not automatically applied to files. No generated code is executed.

## Security and recovery

- Keep `DEMO_MODE=true` and `EMBEDDED_WORKER_ENABLED=false` for this local path.
- Do not expose ports 8000 or 11434 to the public internet. The runner rejects non-loopback endpoints and does not follow redirects or inherit proxy environment settings.
- Agent tokens are one-time plaintext values returned by bootstrap. The database stores digests only. Rotate/revoke a token through the owner credential API if it is lost or exposed.
- Back up `data/ai_company.sqlite3` before experimenting with persistent state. Do not commit the database.
- If a model request fails after an agent run has entered `running`, inspect the run before retrying. The runner does not automatically create a duplicate run or retry the model call.

## Next required engineering step

To move from a local inference loop to a productive autonomous development workflow, the next increment must add a read-only workspace evidence reader and a deterministic artifact writer scoped to each work item's allowlist, then verify produced artifacts and test reports before any owner completion transition. A separate, owner-authorized GitHub integration is still required before generated changes can become pull requests. Public deployment, paid provider dispatch, external communications, sales, purchases and payout actions remain separate capabilities.
