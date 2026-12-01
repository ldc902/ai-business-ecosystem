# MVP-03D.4A — process-scoped OpenAI credential startup helper

**Date:** 1 December 2026  
**Branch:** \`feat/ecosystem-bootstrap-integration\`  
**Status:** startup helper implemented and committed; owner-run Windows acceptance is pending. This is a local configuration convenience, not proof of provider connectivity or canary readiness. No model was selected by this change, and no credential was supplied to or stored by the repository.

## Purpose

Provide an owner-controlled way to start the local API with an OpenAI model ID and API key without placing the provider key in a PowerShell command, command history, repository file, or \`.env\`.

The helper is \`scripts/start_mvp_03d_4_local_review.ps1\`.

- \`-Model\` is mandatory and accepts only a bounded ASCII model identifier. The helper does not default to \`gpt-6-luna\` or choose a model for the owner.
- The OpenAI API key is collected using \`Read-Host -AsSecureString\`; it is not echoed or passed as a process argument.
- The key is placed in the PowerShell process environment only so the child API process can read \`OPENAI_API_KEY\`. The existing \`load_dotenv()\` behavior remains in effect, while the process environment takes precedence for this variable.
- The key is not written to \`.env\`, a file, a GitHub secret, a database, or a log by this helper. The temporary unmanaged BSTR is freed, the SecureString is disposed, the managed variable reference is cleared, and previous process environment values are restored in \`finally\` after the API exits.
- The API binds only to \`127.0.0.1\`. The helper forces \`DEMO_MODE=true\`, \`EMBEDDED_WORKER_ENABLED=false\`, and \`PROVIDER_CONNECTIVITY_CANARY_ENABLED=false\` for this process.
- No HTTP request is sent by the helper. It does not call OpenAI, create a spend reservation, create or modify a data-sharing grant, change the spend ledger, or enable the canary.

As with any process environment variable, the API key is available to the running API process and may be visible to sufficiently privileged local processes or diagnostic tools while that process is alive. This is process-scoped handling, not an operating-system secret vault. The API process must run only on a trusted local machine and must be stopped when the review is complete. A managed .NET string cannot be guaranteed to be physically erased from memory merely by clearing its variable reference.

## Preconditions

1. The owner has independently selected the exact OpenAI model ID. The helper deliberately requires the model argument and has no default.
2. The owner possesses an API key issued for the intended OpenAI project/account and has reviewed its applicable provider billing limit and data-retention settings. Enter the key only into the hidden local prompt.
3. The repository's existing \`OWNER_ADMIN_API_KEY\` and \`OWNER_APPROVER_ID\` configuration must remain valid in the local environment (for example, the existing local \`.env\`). The helper does not ask for, alter, or disclose either value.
4. The project virtual environment exists at \`.venv\\Scripts\\python.exe\`.

Do not paste a key into ChatGPT, source code, command arguments, terminal commands, or repository files.

## Zero-secret static validation

A separate Windows PowerShell validator is available at \`scripts/validate_mvp_03d_4a_local_launcher.ps1\`. It downloads the launcher from immutable source commit \`e5e0e6171d6d47d6e5e18ad71e428b3da616ac2b\`, parses the PowerShell source with the built-in PowerShell language parser, and checks the required source-level safety invariants before replacing the local launcher. It does not execute the launcher, request a key, start the API, contact OpenAI, or mutate configuration/database state. Existing local launcher content is backed up before replacement.

The validator is committed at \`dcdd8642d49f7115d9536876d15ca91a92d452d7\`. Run it from the project root:

\`\`\`powershell
Invoke-WebRequest \`
  "https://raw.githubusercontent.com/ldc902/ai-business-ecosystem/dcdd8642d49f7115d9536876d15ca91a92d452d7/scripts/validate_mvp_03d_4a_local_launcher.ps1" \`
  -OutFile ".\\scripts\\validate_mvp_03d_4a_local_launcher.ps1"

& .\\scripts\\validate_mvp_03d_4a_local_launcher.ps1
\`\`\`

The owner ran the pinned validator on Windows PowerShell on 1 December 2026. **PowerShell syntax parse passed; all 12 of 12 source-level safety checks passed.** The output confirmed the mandatory model argument, model validation, hidden SecureString key prompt, no key command-line argument, loopback binding, demo mode on, worker off, canary flag off, process-environment restoration, BSTR freeing, SecureString disposal, and absence of common file-export commands. The validator then installed the pinned launcher at the project path. The run requested no key, started no server, and made no provider request.

This is static parser/safety acceptance only. The launcher itself has not yet been exercised through hidden credential entry, server startup, environment restoration, or the subsequent GET-only readiness review. Do not claim runtime acceptance or provider connectivity until those separate steps are completed.

## Local workflow

From the project root in Windows PowerShell, start the local review API in the first terminal:

\`\`\`powershell
& .\\scripts\\start_mvp_03d_4_local_review.ps1 -Model "<OWNER_SELECTED_MODEL_ID>"
\`\`\`

Replace the placeholder only with the exact model ID the owner has chosen. The script prompts for the OpenAI API key using hidden input, then starts Uvicorn on \`http://127.0.0.1:8000\`. Keep this terminal open.

In a second PowerShell terminal, from the same project root, run the existing no-network GET-only readiness review:

\`\`\`powershell
& .\\scripts\\review_mvp_03d_3.ps1
\`\`\`

The reviewer separately prompts for the existing owner-admin key using hidden input. It calls only the seven loopback GET routes documented in the MVP-03D.3 report. Share only the redacted/readiness JSON result, never a key, bearer header, \`.env\`, or secret-bearing diagnostic output.

When the review is complete, stop Uvicorn with Ctrl+C in the first terminal. The helper restores the process environment values it replaced. If a custom port is needed, pass the same port to the launcher and the corresponding loopback \`-BaseUrl\` to the read-only reviewer.

## Acceptance and limits

Owner acceptance is pending. On the first owner run, verify only that:

- The helper downloads or is present at the reviewed repository revision.
- PowerShell prompts for the API key without echoing it.
- The API starts on loopback, with demo mode on, worker off, and the canary feature flag off.
- The GET-only readiness reviewer reports credential presence as a boolean, never the credential value.
- Stopping the API restores the previous process environment and the repository \`.env\` remains unchanged.

This helper does **not** establish that the API key is valid, that the selected model is enabled for the account, that a provider request succeeds, or that a paid canary is authorized. The GET-only preview deliberately performs no network probe. Continue to require a reviewed current rate card, all required application spend scopes, zero unresolved reservations, one active exact-payload grant, both owner attestations, and the separate explicit one-call authorization before any paid execution. Keep the canary flag off and the global business-council live-mode lock closed.

## Source

- Helper: \`scripts/start_mvp_03d_4_local_review.ps1\`
- Helper source commit: \`e5e0e6171d6d47d6e5e18ad71e428b3da616ac2b\`
- Existing no-network review helper: \`scripts/review_mvp_03d_3.ps1\`
- Existing readiness evidence: [MVP-03D.3 report](MVP_03D_3_READ_ONLY_OWNER_READINESS_REVIEW_2026-12-01.md)
- Predecessor: [MVP-03D.2.3 canary reasoning-effort guard](MVP_03D_2_3_CANARY_REASONING_EFFORT_GUARD_2026-12-01.md)

No owner-run PowerShell result is claimed in this report.
