# Stage 07D — Recurring CSV export schema guard

**Status:** implementation candidate; no customers, subscriptions, marketplace listing, or revenue are claimed.

## Why this is the next product

A generic CSV cleaner competes with mature free products. This iteration targets a narrower recurring operational problem: an upstream export changes shape or quality and silently breaks a downstream spreadsheet, import, or reporting process.

The intended user saves a baseline from one known-good export, then compares later exports against it.

## Capabilities

- Detect added, removed, and reordered columns.
- Detect strong changes in inferred column types while preserving leading-zero identifiers as text.
- Flag material increases in per-column null ratios.
- Flag unusual row-count changes, delimiter changes, and malformed row widths.
- Emit a machine-readable report and use exit code 1 when drift is detected (0 means no material drift; 2 means invalid input or manifest).
- Save a value-free baseline manifest. The manifest includes column names, inferred types, positions, null ratios, row counts, and file name, but never includes row/cell values.

## Safety and limits

- Runs locally; makes no network calls and does not contact model providers.
- UTF-8 or UTF-8-BOM; input capped at 25 MiB, 250,000 rows, and 500 columns.
- Type inference is streamed as records are read. Per-column counters replace retaining all cell strings, keeping auxiliary aggregation state bounded by the number of columns and inferred type categories.
- Baseline JSON capped at 2 MiB and validated before use.
- Baseline and report files are created exclusively; existing files are never overwritten.
- A drift flag is a review signal, not proof of corruption, financial impact, or a required business action.
- Column names and filenames may still contain sensitive business information. Keep manifests local and do not commit real customer exports or manifests.

## Product and distribution status

The repository contains a self-contained Python CLI candidate, sample baseline/current exports, tests, and draft listing copy. The product is not yet published or sold. The original US$12 downloadable-product hypothesis is historical and superseded for the current first-week experiment by the US$39 local setup-service hypothesis documented in [Stage 17](STAGE_17_CSV_SCHEMA_GUARD_COMMERCIAL_READINESS_2026-11-29.md). Neither price is market-validated; buyer demand and support burden remain unverified.

## Acceptance criteria

- Python 3.11 and 3.12 CI pass.
- Baseline generation and drift comparison are deterministic for the same inputs.
- The CLI does not overwrite source, baseline, or report files.
- The included sample produces the documented added-column, null-rate, and reorder alerts.
- No claim of revenue or customer validation is made.
