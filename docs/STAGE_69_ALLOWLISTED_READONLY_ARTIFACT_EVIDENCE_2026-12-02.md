# Stage 69 — Allowlisted read-only artifact evidence (2026-12-02)

## Objective

Allow the independent reviewer to inspect a small number of task-declared artifact files without granting filesystem-wide access, file modification or code execution.

## Implemented

- Added \`src/ai_company/artifact_evidence.py\` with \`ReadOnlyArtifactEvidenceReader\`.
- The reader requires an explicit configured workspace root through \`AGENT_ARTIFACT_ROOT\`. An empty setting disables artifact reads; it does not default to the process working directory or home directory.
- A requested artifact must:
  - be an exact relative POSIX path;
  - be present in the immutable source-bound run \`path_allowlist\`;
  - be present in the assigned agent's linked \`task_result.artifact_refs\`;
  - contain no absolute prefix, empty/dot/dot-dot path component, backslash, NUL or control character;
  - resolve within the configured workspace and contain no symlink components;
  - resolve to a regular file, not a directory or special file;
  - be no larger than the default 16 KiB per file;
  - decode as strict UTF-8 text.
- The reader computes SHA-256 from the exact bytes read and returns the digest, byte length and decoded text. It never writes, executes, imports or modifies artifact files.
- Added reviewer-only \`POST /v1/agent/reviews/{run_id}/artifacts\`.
  - The caller must authenticate as the dedicated reviewer identity.
  - The run must still be in \`awaiting_review\` and have a linked task result from its assigned agent.
  - Requested paths must be a subset of the task result's artifact references and exact run path allowlist.
  - Limits a request to 10 references and 65,536 combined bytes.
  - Common secret/PII/card patterns are screened before text is returned.
  - Responses are no-store and explicitly report \`code_execution_enabled=false\`.
- Updated \`AgentReviewClient\` to retrieve declared artifact text, re-compute each SHA-256 locally, compare byte lengths, and fail closed on mismatches or incomplete responses.
- The reviewer still records a \`blocked\` verdict. A matching file digest proves byte integrity for the inspected file, not semantic correctness against acceptance criteria.
- Added \`AGENT_ARTIFACT_ROOT=\` to \`.env.example\` as an optional configuration. Leave it blank to disable artifact reads.
- Added tests for allowlisted reads, SHA-256, traversal, symlinks, missing paths, directories, oversized files, binary/non-UTF-8 files, non-reviewer access, undeclared artifact paths and end-to-end reviewer inspection.

## Local configuration

For an explicitly local review workspace, configure \`AGENT_ARTIFACT_ROOT\` to the repository worktree directory itself, not to a broad parent directory such as a user home or drive root. Example:

\`\`\`text
AGENT_ARTIFACT_ROOT=D:/Projects/ai-business-ecosystem
\`\`\`

The root must exist when the API starts. Restart the API after changing the setting. Keep API and agent credentials out of the workspace's artifacts and ensure that only intended task-scoped files are included in path allowlists.

## Review behavior

When a task result declares one or more file paths, the reviewer requests only those exact paths. It verifies the returned digest and byte length itself. If the workspace is not configured, a path is not allowlisted, the file is missing, the file is too large, or content screening finds sensitive patterns, the request fails closed and the original result message remains unacknowledged for owner inspection.

Even after a file passes byte-level verification, the reviewer does not approve it. A future semantic reviewer must compare the inspected content to each acceptance criterion and produce a separate evidence-backed finding. The current deterministic reviewer is not an LLM and cannot establish semantic support.

## Deliberate non-capabilities

- No write, delete, rename, chmod, shell, subprocess, code execution, import, or Git operation is performed on artifacts.
- No workspace-wide listing or recursive search endpoint is exposed.
- Arbitrary paths, URLs, absolute paths, symlinks, non-UTF-8 files, oversized files and undeclared references are rejected.
- This is local workspace inspection only; no remote or cloud artifact transport is enabled.
- No live model/provider inference, API spend, public deployment, external communication or financial action occurs.
- Artifact SHA-256 is byte-integrity evidence, not proof of authorship or semantic correctness.
- Every reviewer verdict remains \`blocked\`; no run-success or product acceptance transition is introduced.

## Validation

GitHub Actions [run 46864767442](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46864767442) completed successfully for source/test commit `e042ecc8a379d117c39851151877ad74a90f9f11`:

- Python 3.11: **946 passed, 1 non-failing warning**.
- Python 3.12: **946 passed, 1 non-failing warning**.
- Both jobs completed dependency installation, `python -m compileall -q src tests`, and the full `pytest -q` suite.
- The warning is the existing Starlette/httpx TestClient deprecation notice; it does not fail validation.
- An earlier attempt incorrectly rejected ordinary newline characters; the corrected reader explicitly permits tab, line feed and carriage return while rejecting NUL and other control characters.
- The report-only follow-up does not change source or tests.

## Next stage

Add an evidence-to-acceptance-criteria semantic review contract. It must quote exact excerpts, map each finding to the immutable task contract and verified artifact digest, record unsupported criteria as unresolved, and require a separate authorized reviewer/owner decision before any run or product can be accepted. A model response alone must not create an approval transition.
