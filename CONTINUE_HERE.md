# Continue the AI Business Ecosystem project

**Checkpoint date:** 4 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem  
**Verified main:** `153addf21f599d62181faac79fb4ee633bffac46` (PR #183 merge).

## Current objective

Diagnose the artifact-integrity failure from the first real local Ollama run. Do not rerun the task, restart the reviewer, delete data, or onboard unfinished product repositories until the existing run's artifact and review finding are inspected.

## Completed repository work

- PR #182 merged the exact-work-item bootstrap correction at `793632a5e2273aa4a5bde4a30c9f15e7bb8b1398`.
- PR #183 merged the compact handoff/size correction at `153addf21f599d62181faac79fb4ee633bffac46`.
- PR #183 exact-head validation passed CI 6/6, CodeQL and all three analyzers, and its Cloudflare Pages Preview check.
- The merged `CONTINUE_HERE.md` measured 4,181 UTF-8 bytes, below the 8,192-byte workspace reader limit.
- Fresh main CI run [47168567292](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47168567292) passed Ubuntu 3.11/3.12 and Windows 3.11/3.12. Two macOS jobs remained queued without runners. The merged main tree is byte-for-byte the same Git tree as the PR head that passed 6/6; main CodeQL analyzers and the Pages Preview passed.

## First owner-machine local inference — verified output

The owner fast-forwarded the existing checkout to main and ran one bounded local cycle against exact source `main@153addf21f599d62181faac79fb4ee633bffac46`.

- Run ID: **`7b94efb8-d5dc-4641-98c9-f8e830f0ea26`**
- Ollama model: `qwen3:1.7b`
- Agent: `implementer`
- Local runtime mode: `ollama-http-v1`; `Simulated only: False`
- Durable queue handoff: `succeeded (agent_run_no_provider)`
- One task was handed to review; run status: `awaiting_review`
- Provider dispatch: disabled; generated-code execution: disabled
- Temporary API: loopback-only and automatically shut down
- Reviewer recorded one review, but returned `blocked`; owner completion approval was not granted.
- Reviewer summary: `artifact_bytes_verified=False`, `semantic_assessment=not_run`, `criteria_assessed=0`, `validation_evidence=not_supplied`, `validation_tests=None`, `findings=1`.
- Task-result message ID: `e85cfe03-1e6b-40ae-821d-ed25bb403927`
- Review-result message ID: `9f4dfc06-5664-484a-bb94-c156528ef7b3`

This proves real local model inference and the queue-to-review handoff. It does **not** yet prove a verified durable artifact, semantic acceptance, owner acceptance, completed work, product readiness, deployment, sales, or revenue.

## Interpret the reviewer result correctly

The reviewer is a deterministic evidence gate, not an LLM approval authority. Its verdict remains blocked by design. `semantic_assessment=not_run` means no optional distinct `--semantic-model` was configured. `validation_evidence=not_supplied` means no separate operator validation evidence run was supplied. Neither explains `artifact_bytes_verified=False`.

On this exact code, a single finding with a non-empty artifact reference means the artifact verifier returned one specific integrity/provenance error. The CLI prints only the finding count, not the finding text. The exact explanation is stored in the `review_result` message payload. Do not rerun or re-deliver the same task result: it has already been reviewed and acknowledged.

## One next action — read-only diagnostics

Inspect only:
- `.agent-artifacts/7b94efb8-d5dc-4641-98c9-f8e830f0ea26/result.md`
- `.agent-artifacts/7b94efb8-d5dc-4641-98c9-f8e830f0ea26/manifest.json`
- the `task_result` and `review_result` rows in the existing SQLite database, using a read-only connection.

Report the exact reviewer finding, artifact existence/byte counts/SHA-256, whether result bytes match the task-result summary and manifest, and the recorded artifact reference. Do not print or share credentials. Do not edit either artifact, the SQLite database, or audit records. Preserve the untracked `data/` and `src/ai_business_ecosystem.egg-info/` directories observed before the successful fast-forward; do not delete or clean them.

After the precise verifier error is known, make only the smallest evidence-backed fix. A new local inference is not authorized merely to get a green status. If the original artifact is genuinely missing or irrecoverably mismatched, preserve this run and create a new run only after correcting and testing the root cause.


### Read-only PowerShell diagnostic

Run from the repository root with the existing `.venv` activated. This reads the existing database using SQLite `mode=ro`; it does not rerun an agent, create/update database rows, or modify artifacts. It prints only result hashes/metadata and the reviewer finding, not the generated result text.

```powershell
@'
import hashlib, json, sqlite3
from pathlib import Path
from ai_company.config import get_settings

run_id = "7b94efb8-d5dc-4641-98c9-f8e830f0ea26"
message_ids = (
    "e85cfe03-1e6b-40ae-821d-ed25bb403927",
    "9f4dfc06-5664-484a-bb94-c156528ef7b3",
)
db = Path(get_settings().database_path).expanduser()
if not db.is_absolute():
    db = Path.cwd() / db
print("Database:", db, "exists:", db.is_file())
payloads = {}
if db.is_file():
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute(
            "SELECT message_id,message_type,sender_agent_id,recipient_agent_id,status,payload_json "
            "FROM agent_messages WHERE message_id IN (?,?)", message_ids
        ).fetchall()
    for row in rows:
        payload = json.loads(row["payload_json"])
        payloads[row["message_type"]] = payload
        print("Message:", row["message_id"], row["message_type"],
              row["sender_agent_id"], "->", row["recipient_agent_id"], row["status"])
        if row["message_type"] == "review_result":
            print("Reviewer verdict:", payload.get("verdict"))
            for finding in payload.get("findings", []):
                print("Reviewer finding:", finding)
        elif row["message_type"] == "task_result":
            summary = payload.get("summary", "")
            print("Task-result summary bytes:", len(summary.encode("utf-8")))
            print("Task-result summary SHA256:", hashlib.sha256(summary.encode("utf-8")).hexdigest())
            print("Task-result artifact refs:", payload.get("artifact_refs"))
else:
    print("Database file not found at configured path; do not create a replacement.")

artifact_dir = Path(".agent-artifacts") / run_id
print("Artifact directory:", artifact_dir, "exists:", artifact_dir.is_dir())
files = {}
for name in ("result.md", "manifest.json"):
    path = artifact_dir / name
    if path.is_symlink():
        print(name, "is a symbolic link; do not follow or modify it.")
    elif not path.is_file():
        print(name, "is missing.")
    else:
        size = path.stat().st_size
        print(name, "bytes:", size)
        if size <= (65536 if name == "result.md" else 8192):
            data = path.read_bytes()
            files[name] = data
            print(name, "SHA256:", hashlib.sha256(data).hexdigest())
        else:
            print(name, "exceeds the expected size cap; not read.")
manifest = None
if "manifest.json" in files:
    try:
        manifest = json.loads(files["manifest.json"].decode("utf-8"))
        print("Manifest identity:", {k: manifest.get(k) for k in (
            "manifest_version", "run_id", "agent_id", "provider_name",
            "model_name", "source_branch", "source_sha", "task_contract_sha256"
        )})
        print("Manifest artifacts:", manifest.get("artifacts"))
    except (ValueError, UnicodeDecodeError):
        print("Manifest is not valid UTF-8 JSON.")
task = payloads.get("task_result", {})
summary = task.get("summary", "")
refs = task.get("artifact_refs", [])
reference_sha = next((r.rsplit(":", 1)[-1] for r in refs
                      if r.startswith("local-artifact:" + run_id + ":")), None)
if "result.md" in files:
    result = files["result.md"]
    print("Artifact matches task summary:", result == summary.encode("utf-8"))
    print("Artifact matches task reference:", hashlib.sha256(result).hexdigest() == reference_sha)
    entries = manifest.get("artifacts", []) if isinstance(manifest, dict) else []
    declared = entries[0].get("sha256") if len(entries) == 1 and isinstance(entries[0], dict) else None
    print("Artifact matches manifest digest:", hashlib.sha256(result).hexdigest() == declared)
'@ | python -
```

Share the output. Keep the SQLite database, both artifact files and all audit history unchanged. If the configured database path is missing, stop; do not initialize or replace it.

## Safety boundaries

Preserve the current local SQLite database and all audit records. Keep `DEMO_MODE=true`, paid provider dispatch disabled, generated-code execution disabled, and Railway staged/unapplied. Do not expose the loopback API, retrieve or paste credentials, spend money, publish products, contact buyers, perform KYC, move funds, or deploy to production.

## Resume procedure

1. Re-fetch live main and open PRs.
2. Read this file, `docs/PROJECT_STATE.md`, `docs/CONTINUITY_PROTOCOL.md` and `AGENTS.md`.
3. Continue from the read-only artifact/review diagnostic, not by repeating the local run.
4. Update the checkpoint after meaningful progress.

**A successful Ollama response is a verified inference milestone, not proof that the agent's proposed work is correct or complete.**
