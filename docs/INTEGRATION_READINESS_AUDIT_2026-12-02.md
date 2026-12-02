# Repository integration-readiness audit — 2 December 2026

**Audit type:** read-only GitHub pull-request and commit-graph review  
**Repository:** `ldc902/ai-business-ecosystem`  
**Default branch observed:** `main` at `45e9b61c812cbd1eaa4cb28e6db1a1366b06ac2b`  
**Default branch protection observed:** not enabled  
**Changes made by this audit:** none to branches, PR bases, merge state, branch protection or deployments

This is a dated snapshot. Re-fetch live branch and pull-request state before acting on it.

## Executive finding

The open pull requests are not one flat set of independent changes. They form several commit chains, including two divergent development lines that share an earlier reviewer foundation. Treating every PR as an unrelated feature, or merging the two later lines without reconciliation, risks losing changes, duplicating code, or introducing conflicts.

No PR was merged, closed, rebased, force-pushed or deployed during this audit.

## Verified commit relationships

### Foundation and provider/runtime sequence: PRs #117–#128

GitHub commit comparisons confirmed a single sequential ancestry chain:

`#117 → #118 → #119 → #120 → #121 → #122 → #123 → #124 → #125 → #126 → #127 → #128`

For every adjacent pair, the later PR head was ahead of the prior head with zero commits behind. The observed ahead counts were:

| Pair | Later head commits ahead | Commits behind |
|---|---:|---:|
| #117 → #118 | 4 | 0 |
| #118 → #119 | 9 | 0 |
| #119 → #120 | 13 | 0 |
| #120 → #121 | 9 | 0 |
| #121 → #122 | 14 | 0 |
| #122 → #123 | 16 | 0 |
| #123 → #124 | 43 | 0 |
| #124 → #125 | 26 | 0 |
| #125 → #126 | 33 | 0 |
| #126 → #127 | 5 | 0 |
| #127 → #128 | 19 | 0 |

These PRs target `main` in GitHub's PR metadata, but their commit heads are cumulative. Review them as a dependency sequence rather than as independent patches. The PR base snapshots are dated and several predate the currently observed `main` head; re-check mergeability and CI after each base update.

### First reviewer/evidence branch: PRs #129–#136

PR #129 adds the independent reviewer on top of an earlier revision of PR #128. The current PR #128 head and PR #129 head are **diverged**:

- Common merge base: `5b6bf16a0452b32227c3a106fe3212ab53cc776e`
- Comparing #128 head to #129 head: #129 is 14 commits ahead and 2 commits behind.
- Their changed-file sets overlap in `README.md`, `pyproject.toml`, `src/ai_company/api.py`, and `tests/test_agent_runtime_client.py`.

Therefore #129 is not a clean child of the latest #128 head. Before integrating it, reconcile the two commits added to #128 after the common base; do not assume the PR title/base relationship alone guarantees that the latest #128 changes are included.

After #129, PRs #130–#136 form another sequential ancestry chain; each later head is ahead of its predecessor with zero commits behind:

`#129 → #130 → #131 → #132 → #133 → #134 → #135 → #136`

This line adds allowlisted read-only artifact evidence, per-criterion evidence indexing, owner review records, work-item transitions, owner-attested completion, GitHub Actions provenance verification, and signed build-artifact attestations.

### Local-runtime/evidence branch: PRs #137–#143 and #145

PR #137 shares the earlier reviewer foundation but diverges from the #129–#136 line. Comparing #136 with #137 shows:

- Common merge base: PR #129 head `6f51c302986472d7803d599c360573c51542e7ed`.
- #137 has 32 commits after that common base.
- #136's line has 117 commits after that common base.
- The commit graphs are diverged, not a single parent/child sequence.

The cumulative changed-file comparison between the #129–#136 line and #137 found:

- 13 paths changed on both lines.
- 22 paths unique to the #129–#136 line.
- 55 paths unique to the #137 line.

The 13 overlapping paths are:

- `.env.example`
- `README.md`
- `docs/STAGE_68_INDEPENDENT_EVIDENCE_GATE_REVIEWER_2026-12-02.md`
- `pyproject.toml`
- `src/ai_company/agent_review_cli.py`
- `src/ai_company/agent_review_client.py`
- `src/ai_company/agent_review_worker.py`
- `src/ai_company/api.py`
- `src/ai_company/config.py`
- `tests/test_agent_review_cli.py`
- `tests/test_agent_review_client.py`
- `tests/test_agent_review_worker.py`
- `tests/test_agent_runtime_client.py`

PR #137 then forms its own verified sequential chain:

`#137 → #138 → #139 → #140 → #141 → #142 → #143`

PR #145 is based directly on PR #143 and adds Stage 82's operator-supplied validation-evidence integration.

PR #144 is a separate documentation branch also based directly on PR #143. PRs #144 and #145 are siblings; neither is the parent of the other.

## Recommended integration direction

### Preferred active line for the minimum local ecosystem

Continue treating **#117–#128, followed by a reconciled reviewer foundation and then #137–#143/#145**, as the candidate path for the minimum local ecosystem because the #137 line contains the local Ollama runtime, source-bound workspace reader, immutable artifact writer/verifier, semantic review, operator validation runner, and validation-evidence integration.

This is a development recommendation, not a merge approval and not a claim that the local Ollama runtime has been exercised on the owner's machine. The code still requires owner-side local setup and real runtime verification.

### Preserve unique controls from #130–#136

Do not discard the #130–#136 work. It contains distinct capabilities not present in the #137 cumulative file set, including:

- Read-only allowlisted artifact evidence and criterion evidence records.
- Owner adjudication and owner-attested completion workflow.
- GitHub Actions run provenance verification.
- Signed build artifact attestation.

These features should be reviewed and selectively ported or reimplemented on the active line after their trust model, API changes, and test interactions are reconciled. Do not merge both divergent histories by assumption.

### Required sequence before any merge

1. Re-fetch `main`, all PR heads/bases, required checks and mergeability.
2. Review and integrate the #117–#128 chain in topological order, one PR at a time, only after explicit owner approval.
3. Reconcile PR #129 with the latest #128 head; verify that no two newer #128 commits are lost.
4. Decide how much of #130–#136 to port into the local-runtime line. Resolve the 13 overlapping files deliberately and preserve the unique owner-completion/provenance capabilities where compatible.
5. Keep #137–#143/#145 in their existing sequential order. Keep #144 as a separate documentation-only sibling to #143.
6. For every integration, run the full CI matrix on the exact final head and verify that the PR diff contains only the intended incremental change.
7. Only after all stages are reviewed, consider deployment readiness. Do not equate green CI with a live Ollama runtime, paid provider access, production deployment, customer activity or revenue.

## Repository governance finding

At the time of this audit, GitHub reported that `main` was not protected. This means the repository's branch settings do not currently enforce a protection rule through the branch-protection flag.

Recommended owner-controlled repository settings:

- Require pull requests for changes to `main`.
- Require the Python 3.11 and 3.12 CI checks.
- Require at least one human owner approval for production-impacting changes.
- Prevent force pushes and branch deletion on `main`.
- Keep credentials and deployment secrets in GitHub/host secret stores, never in repository files.

No repository settings were changed by this audit.

## Current operational boundary

A successful CI run proves only that the tests passed in the GitHub Actions environment for the tested commit. It does not prove that:

- Ollama is installed or running on the owner's device.
- A local model has completed a real inference through the application.
- A cloud provider is connected or has made a live paid request.
- A persistent worker is deployed or operating unattended.
- A product has been published, sold, or generated cleared revenue.

These require separate, reproducible evidence.

## Audit conclusion

Stage 83 ports owner adjudication into the #137–#145 local-runtime line as an append-only record. Stage 84 now consumes the exact adjudication to move an `owner_review` work item to `accepted`, `rejected` or `blocked` in one transaction with an append-only receipt; it does not change the agent-run status, and `accepted → done` remains disabled pending completion evidence. The next integration priority remains controlled reconciliation of the unique #130–#136 owner-completion and signed-attestation capabilities; do not merge the divergent histories blindly. Then verify the local minimum runtime on the operator's device before a revenue experiment.

All relationships above are based on GitHub API commit comparisons and PR file lists observed on 2 December 2026. Re-check live state before using this report as an execution instruction.
