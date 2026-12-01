# MVP-03D.4A — process-scoped OpenAI credential startup helper

**Date:** 1 December 2026  
**Branch:** \`feat/ecosystem-bootstrap-integration\`  
**Status:** startup helper implemented and committed; owner-run Windows static validation passed (PowerShell syntax parse and 12/12 static safety checks), then the owner selected `gpt-6-luna`, started the local API through the hidden-key launcher, and completed the seven-route GET-only readiness review (7/7 HTTP 200). Shutdown and process-environment restoration have not yet been evidenced. This is not proof that OpenAI accepted a request, that the account can use the model, or that a paid canary is ready. No credential was supplied to or stored by the repository.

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

## Owner-run runtime and read-only review — 1 December 2026

The owner selected the exact model ID `gpt-6-luna` and ran:

```powershell
& .\scripts\start_mvp_03d_4_local_review.ps1 -Model "gpt-6-luna"
```

The launcher displayed the hidden API-key prompt, then started Uvicorn successfully at `http://127.0.0.1:8000`. Its startup output confirmed `DEMO_MODE=true`, `EMBEDDED_WORKER_ENABLED=false`, and `PROVIDER_CONNECTIVITY_CANARY_ENABLED=false`. The key itself was not included in the supplied evidence.

In the second terminal, the owner ran `scripts/review_mvp_03d_3.ps1 -BaseUrl "http://127.0.0.1:8000"`. The reviewer completed all seven GET requests with HTTP 200:

- OpenAI canary preview
- provider readiness inventory
- rate-card inventory
- application spend-limit inventory
- spend summary
- unresolved reservations
- exact-payload data-sharing grants

The returned preview reported model `gpt-6-luna`, credential presence `true` (presence only; not a successful authentication test), and exact official endpoint match. It reported `provider_calls_enabled=false`, `network_probe_performed=false`, `execution_available=false`, and `ready_for_owner_review=false`. The broad readiness inventory showed the OpenAI route configured by local settings; DeepSeek and Groq still lacked credentials/model routes, while Anthropic and Google Gemini were not registered.

The current canary blockers are:

1. No exact current rate card for `openai|gpt-6-luna`.
2. None of the 11 required application spend-limit scopes is configured.
3. No active exact task/provider/model/payload data-sharing grant.
4. Provider billing-limit owner attestation is false.
5. Data-sharing/retention owner attestation is false.
6. The dedicated canary feature flag remains disabled.

The reviewer also reported zero unresolved reservations. Its audit fields explicitly state that it used only GET, sent no provider request, created no reservation, changed no data-sharing grant, and modified neither environment nor database. Therefore the result establishes local process startup, credential/model presence and successful read-only route operation—not provider connectivity, model entitlement, account billing protection, or paid-call authorization.

**Shutdown remains an owner action:** the first PowerShell terminal must be stopped with Ctrl+C. Only after that exit can the launcher’s `finally` cleanup and restoration of prior process environment values be observed. Do not claim that cleanup has been verified until the terminal confirms the process has stopped.

The selected model's official documentation currently lists Standard text-token rates of $0.10/1M input, $0.01/1M cached input, $0.125/1M cache writes, and $0.50/1M output. Confirm the exact applicable cache-write duration/tier against the live pricing page when creating the reviewed rate card. Official references: [GPT-6 Luna model page](https://developers.openai.com/api/docs/models/gpt-6-luna) and [API pricing](https://developers.openai.com/api/docs/pricing).

No live provider request, spend reservation, grant mutation, feature-flag enablement, or one-call authorization occurred during this owner run.
