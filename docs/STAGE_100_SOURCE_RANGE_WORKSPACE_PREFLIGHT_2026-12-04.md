# Stage 100 — Source-Range Workspace Context and Preflight

Date: 2026-12-04

## Problem

The Stage 99 local run created an assignment but failed before calling Ollama. The source-bound workspace reader rejected the first selected file because its complete Git blob exceeded the existing 8 KiB per-file limit. The selected six-file scope was substantially larger than both the per-file and aggregate model-context limits.

This was a deterministic source-scope failure, not a model timeout. The old path created a durable run before the runtime discovered that its source scope could not be loaded. That produced a failed run and cancelled work item for a task that was not inferable under the configured limits.

## Changes

### Explicit bounded line selectors

A path allowlist entry may now be either a normal relative repository path or an exact line-range selector:

`src/module.py#L20-L85`

- The selector suffix is parsed as metadata and is never passed into Git pathspec matching.
- A line-range selector must resolve to one exact tracked file, not a directory.
- Only the selected lines enter the model context.
- The selected excerpt is limited to 8 KiB, 500 lines, and the existing 24 KiB aggregate context limit remains unchanged.
- Full-file selectors retain the existing 8 KiB per-file limit.
- Ranged reads may inspect a complete tracked blob up to 256 KiB, solely to verify it and extract the requested lines.
- The complete blob must still be a regular tracked blob, UTF-8, and NUL-free; symlinks and submodules remain rejected.
- Output metadata distinguishes the excerpt SHA-256 from the complete source-blob SHA-256 and records its exact line range.

The source branch and full commit SHA are still verified before reading. Git pathspecs remain literal, and uncommitted working-tree changes are never read.

### Pre-run source-scope preflight

`ai-ecosystem-local-run` now reads and validates the exact source scope before:

- checking installed Ollama model identities;
- creating the database directory;
- bootstrapping credentials;
- creating portfolio work items, goals, assignments or agent runs;
- enqueuing durable work.

A scope that exceeds any reader limit or fails provenance/type/encoding checks is rejected without creating a durable run. The same reader is still used by the runtime when the implementer processes its assigned task; the preflight is a guard, not a replacement for runtime verification.

### Model packet guidance

The source-review prompt explicitly treats ranged file entries as excerpts, requires line references to remain inside the supplied range, and distinguishes excerpt hashes from full blob hashes. It tells the model not to infer behavior from omitted lines.

## Limits retained

- 12 selected files maximum.
- 8 KiB per complete file or selected excerpt.
- 256 KiB maximum source blob inspected for a ranged read.
- 24 KiB aggregate selected excerpt bytes.
- 30-second shared workspace-read deadline.
- 5-second maximum per Git command, further bounded by remaining shared time.
- Existing 52,000-byte serialized Ollama task-packet cap.

These limits are intentionally finite. This change does not increase the model context window or the total bytes sent to Ollama.

## Validation

Regression coverage includes:
- exact line excerpt selection from the pinned commit when the working tree has changed;
- full source-blob and excerpt hash provenance;
- rejection of range selectors for directories, invalid/out-of-file ranges, overlong excerpts and overlarge source blobs;
- aggregate budget accounting over selected excerpts;
- line-selector validation and duplicate underlying path rejection;
- proof that a failed source preflight prevents model identity checks, database creation and bootstrap;
- packet preservation of source-range metadata and excerpt-specific prompt guidance.

The historical Stage 99 failure is preserved. This change does not replay it or run model inference.

## Safety and limitations

Range selectors do not establish semantic completeness. The model sees only selected lines and must identify evidence gaps. Exact branch/SHA pinning, literal pathspecs, regular-blob enforcement, UTF-8/NUL checks, output caps, shared deadlines and fail-closed behavior remain in force.

The source preflight deliberately reads the selected blobs again later during runtime. This duplicates bounded local Git reads but avoids storing source contents in a durable queue or trusting mutable preflight output as runtime evidence.

No provider dispatch, generated-code execution, publication, merge, deployment or owner acceptance is enabled by this stage.
