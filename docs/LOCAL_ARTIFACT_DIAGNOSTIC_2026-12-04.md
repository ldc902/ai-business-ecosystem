# Read-only diagnostic for Stage 94 local run — 4 December 2026

**Run:** `7b94efb8-d5dc-4641-98c9-f8e830f0ea26`  
**Source:** `main@153addf21f599d62181faac79fb4ee633bffac46`

## Purpose

Retrieve the exact blocked-review finding and inspect whether the local result and manifest exist and match their content-addressed reference. This is a read-only diagnostic. It does not start an API, run Ollama, rerun the reviewer, write to SQLite, or modify artifacts.

The reviewer recorded one finding, and the task-result message was acknowledged. On the current code, one finding with a non-empty artifact reference means a single concrete artifact verifier error; the CLI output only showed the count. The exact error text is in the persisted `review_result` message payload.

## Run from PowerShell

Use the existing checkout root and activated `.venv`. The script resolves the configured database path through the project settings, opens SQLite with `mode=ro`, and never prints the model's result text. It prints only its byte count and hash.

```powershell
@'
import hashlib, json, sqlite3
from pathlib import Path
from ai_company.config import get_settings

run_id = "7b94efb8-d5dc-4641-98c9-f8e830f0ea26"
ids = (
    "e85cfe03-1e6b-40ae-821d-ed25bb403927",
    "9f4dfc06-5664-484a-bb94-c156528ef7b3",
)
db = Path(get_settings().database_path).expanduser()
if not db.is_absolute():
    db = Path.cwd() / db
print("Database:", db, "exists:", db.is_file())

payloads = {}
run = None
if db.is_file():
    uri = db.resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute(
            "SELECT message_id,message_type,sender_agent_id,recipient_agent_id,status,payload_json "
            "FROM agent_messages WHERE message_id IN (?,?)", ids
        ).fetchall()
        run = con.execute(
            "SELECT run_id,agent_id,provider_snapshot,model_snapshot,source_branch,source_sha,"
            "task_contract_sha256,status FROM agent_runs WHERE run_id=?", (run_id,)
        ).fetchone()
    print("Run record:", dict(run) if run else "NOT FOUND")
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
            print("Summary bytes:", len(summary.encode("utf-8")))
            print("Summary SHA256:", hashlib.sha256(summary.encode("utf-8")).hexdigest())
            print("Artifact refs:", payload.get("artifact_refs"))
else:
    print("Configured DB is missing. Stop; do not create or replace it.")

root = Path(".agent-artifacts")
directory = root / run_id
artifact_data = {}
manifest = None
if root.is_symlink() or directory.is_symlink():
    print("Artifact root/run directory is a symlink; stop and do not follow it.")
else:
    print("Artifact directory exists:", directory.is_dir())
    for name, cap in (("result.md", 65536), ("manifest.json", 8192)):
        path = directory / name
        if path.is_symlink():
            print(name, "is a symlink; not read.")
        elif not path.is_file():
            print(name, "is missing.")
        elif path.stat().st_size > cap:
            print(name, "exceeds size cap; not read.")
        else:
            data = path.read_bytes()
            artifact_data[name] = data
            print(name, "bytes:", len(data), "SHA256:", hashlib.sha256(data).hexdigest())

if "manifest.json" in artifact_data:
    try:
        raw = artifact_data["manifest.json"]
        manifest = json.loads(raw.decode("utf-8"))
        canonical = (json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                                separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
        print("Manifest canonical:", raw == canonical)
        print("Manifest identity:", {k: manifest.get(k) for k in (
            "manifest_version", "run_id", "agent_id", "provider_name", "model_name",
            "source_branch", "source_sha", "task_contract_sha256"
        )})
        print("Manifest artifacts:", manifest.get("artifacts"))
        if run:
            checks = {
                "run_id": run["run_id"], "agent_id": run["agent_id"],
                "provider_name": run["provider_snapshot"], "model_name": run["model_snapshot"],
                "source_branch": run["source_branch"], "source_sha": run["source_sha"],
                "task_contract_sha256": run["task_contract_sha256"],
            }
            print("Manifest matches run:", all(manifest.get(k) == v for k, v in checks.items()))
    except (ValueError, UnicodeDecodeError):
        print("Manifest is not valid UTF-8 JSON.")

task = payloads.get("task_result", {})
summary = task.get("summary", "")
refs = task.get("artifact_refs", [])
expected_sha = next((r.rsplit(":", 1)[-1] for r in refs
                     if r.startswith("local-artifact:" + run_id + ":")), None)
if "result.md" in artifact_data:
    result = artifact_data["result.md"]
    actual_sha = hashlib.sha256(result).hexdigest()
    print("Artifact matches task summary:", result == summary.encode("utf-8"))
    print("Artifact matches task-result reference:", actual_sha == expected_sha)
    entries = manifest.get("artifacts", []) if isinstance(manifest, dict) else []
    declared_sha = entries[0].get("sha256") if (
        len(entries) == 1 and isinstance(entries[0], dict)
    ) else None
    print("Artifact matches manifest digest:", actual_sha == declared_sha)
'@ | python -
```

## Handling the output

Share the exact reviewer finding and diagnostic output. Do not include credentials or the complete generated result.

Do not:
- rerun `ai-ecosystem-local-run` or `ai-ecosystem-agent-reviewer`;
- manually recreate, edit, move, rename or delete result/manifest files;
- update/delete SQLite rows or reset/migrate the database;
- use the optional semantic model before artifact bytes verify;
- delete the untracked `data/` or `src/ai_business_ecosystem.egg-info/` directories observed before the fast-forward.

If the configured database is missing, the run/message rows are not found, or a path is a symlink, stop and report the condition. After the precise verifier error is known, choose only the smallest evidence-backed repair. If the original artifact cannot be recovered and verified, preserve this failed run and correct the cause before creating a new run.

## Evidence interpretation

The successful Ollama response and `awaiting_review` transition prove local inference and handoff. `artifact_bytes_verified=False` means the result is not yet accepted as a verified artifact. `semantic_assessment=not_run` and `validation_evidence=not_supplied` are separate, optional evidence stages; neither explains the artifact verification failure. The deterministic reviewer remains blocked by design and cannot grant owner approval.


## Result of this diagnostic — 4 December 2026

The owner executed the read-only diagnostic and supplied these findings:

- Run `7b94efb8-d5dc-4641-98c9-f8e830f0ea26`; source `main@153addf21f599d62181faac79fb4ee633bffac46`.
- Result file: 151 bytes; SHA-256 `a3df07cf432b0f0db0a6f4d773e7e8980fa08934c90d5c7d1b141e487992236c`.
- Manifest: 521 bytes; SHA-256 `11b8d5fe890c53b90516f1c1b5d7179058d399999f44519a54b7d36dfd930c34`; canonical encoding true.
- Manifest identity matches the persisted run.
- Artifact matches task summary, task-result reference, and manifest digest: all true.
- Exact blocked-review finding: `Artifact integrity verification failed: The run provider_name metadata is invalid.`

The root cause is not in these files. The API reviewer-inbox serializer omits immutable `provider_snapshot` and `model_snapshot` from the run object. The verifier requires these properties. See fix PR [#185](https://github.com/ldc902/ai-business-ecosystem/pull/185).

The original task-result is acknowledged and its blocked review is a historical audit record. No rerun/replay or database/artifact mutation is needed to diagnose the issue. Keep both unchanged.
