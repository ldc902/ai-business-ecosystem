# Stage 97 — Evidence-first source-review response contract

**Date:** 4 December 2026  
**Base:** PR #188 head `abfbca492ce88826dd7945f4ff47cc4b4ddf0f4d`  
**Branch:** `fix/source-review-response-contract-2026-12-04`  
**Status:** Prompt/contract improvement only; owner-machine model quality remains unverified.

## Problem

The authorized Stage 94 source-review run produced a generic overview instead of a criterion-by-criterion, file-specific assessment. It omitted several relevant controls and named a test function that was not present in the supplied files.

The existing Ollama adapter asked the model to address criteria explicitly, use supplied workspace files, avoid claims of test execution, and identify missing evidence. It did not prescribe a concrete report structure or explicitly prohibit invented identifiers and test names.

## Change in this increment

When the adapter receives non-empty, source-bound workspace files, its task packet now adds a specialized response contract:

- state the exact source branch and full commit SHA;
- assess every acceptance criterion separately and in order, repeating its exact wording;
- identify assessment, evidence, reasoning, and gaps for each criterion;
- review each supplied workspace file under its exact path;
- use only identifiers that occur verbatim in the supplied source;
- never invent filenames, line numbers, test names, functions, classes, APIs, behavior, or test results;
- quote only short verbatim source excerpts;
- state when evidence is insufficient and confirm that tests were not executed and files were not modified;
- finish with the smallest next verification step without claiming acceptance or completion.

The system prompt reinforces the no-invention and file-specific-review rules. Generic tasks without workspace files retain the prior response requirements.

Regression coverage checks that source-review requirements are present when source files are supplied and are not added to a generic no-workspace task.

## Boundaries

This is a prompt and task-packet improvement, not a deterministic semantic validator. It cannot guarantee that a small local model will follow every instruction, and passing unit tests proves only that the correct instructions are sent. The artifact must still be checked for completeness, exact quotes, and invented claims by the independent reviewer and owner.

The change does not:
- execute generated code or tests;
- modify source files being reviewed;
- add tools, filesystem, shell, network, or GitHub capabilities to the model;
- change artifact verification, semantic acceptance, verdict, or owner-approval gates;
- invoke Ollama or any other model;
- replay, re-review, or modify the historical Stage 94 run;
- enable paid provider dispatch, deployment, publication, or business actions.

A new owner-machine inference requires separate explicit authorization. Do not replay the acknowledged Stage 94 message.

## Validation plan

- Focused: `pytest tests/test_ollama_adapter.py -q`.
- Full: `ai-ecosystem-validation-evidence --expected-branch fix/source-review-response-contract-2026-12-04 --expected-sha <exact-head-sha> --timeout-seconds 600`.
- Verify the resulting bundle with `ai-ecosystem-validation-verify --run-id <returned-run-id>`.
- Run fresh exact-head CI across Ubuntu, Windows, and macOS with Python 3.11 and 3.12.

Until a separately authorized model run demonstrates otherwise, report source-review output quality as unverified.
