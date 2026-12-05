# Owner setup guide — API key and main-branch protection

**Date:** 5 December 2026  
**Repository:** https://github.com/ldc902/ai-business-ecosystem

This guide covers the two account-only setup actions that the connected tools cannot complete on the owner's behalf. You do not need to understand the project's source code.

## A. Create and store the OpenAI key safely

The ChatGPT panel titled **Create an encrypted OpenAI API key** should be visible in this conversation.

1. Open that panel. Select your existing OpenAI organization and an existing API project that you control. Keep the suggested key name `AI Business Ecosystem council runtime`.
2. Click the panel's create/confirm action. The key is shown in that secure panel; copy it there. Do **not** paste it into ChatGPT messages, GitHub, an issue, a source file, or a `.env` file. Do not send a screenshot containing it.
3. On the Windows computer where the project will run, open PowerShell in your local repository folder. Activate the project's virtual environment (if it exists):
   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```
   If the environment does not exist yet, create it first:
   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
4. Install the local project into that environment:
   ```powershell
   python -m pip install -e .
   ```
5. Start the repository's secure credential command:
   ```powershell
   ai-ecosystem-provider-credential set openai
   ```
   It asks for the key twice. Paste the key at each prompt. **The terminal input is hidden**; the key should not appear on screen. This command saves it to the Windows operating-system credential store, not to a project file.
6. Confirm only the non-secret status:
   ```powershell
   ai-ecosystem-provider-credential status
   ```
   It should report the OpenAI credential as configured and identify the operating-system keyring backend. It must not print the key.

If the command reports that no approved operating-system keyring is available, stop and send me only the error text with any path or personal information removed. Do not switch to plaintext files or environment variables.

**Important:** Creating and storing the key does not execute a model call, authorize spending, or make the ecosystem operational. The keyring is local to this Windows user account; it is not automatically available to Railway or another machine. A separate exact, one-time approval and budget reservation is still required before any paid inference.

## B. Protect the `main` branch on GitHub

Open this direct repository settings page while signed in to the GitHub account that administers the repository:

https://github.com/ldc902/ai-business-ecosystem/settings/branches

1. Open **Settings → Branches**, then choose **Add branch protection rule** (or the equivalent ruleset option shown by GitHub).
2. Set the branch name pattern to exactly `main`.
3. Enable **Require a pull request before merging**.
4. Enable **Require status checks to pass before merging** and select the nine checks below. Search for each exact name in GitHub's check picker:
   - `test (ubuntu-latest, 3.11)`
   - `test (ubuntu-latest, 3.12)`
   - `test (windows-latest, 3.11)`
   - `test (windows-latest, 3.12)`
   - `test (macos-latest, 3.11)`
   - `test (macos-latest, 3.12)`
   - `Analyze (python)`
   - `Analyze (javascript-typescript)`
   - `Analyze (actions)`
5. Also enable **Require branches to be up to date before merging**.
6. Enable the options that prevent force-pushing and deleting the protected branch. Where available, prevent administrators from bypassing the rule.
7. Do not require a human approval count just to satisfy this initial baseline; the intended source-change approval is the independent AI council. Do not merge source PRs merely because these nine technical checks pass: the source-bound AI-council gate is not yet implemented.
8. Save the rule.

If the Settings tab or save action is unavailable, the signed-in account may not have repository Administrator access. Stop there; do not change permissions or create another account.

**Validation after saving:** send only a message saying the rule was saved. I will re-read GitHub's branch/ruleset endpoint and confirm whether `main` now reports as protected. Do not send access tokens or screenshots showing private settings.

## What I will keep doing

I will continue ordinary repository engineering, exact-head test verification, documentation, and council-runtime integration work that can be performed safely. I will not fabricate AI-council votes, bypass the source-approval gate, read your key in chat, or trigger paid inference without the separate action-specific approval.


## C. Setup result recorded

The owner reported the local status command completed successfully with backend `keyring.backends.Windows.WinVaultKeyring` and `openai: configured`. **No further credential setup is needed right now.** Do not copy the key into chat, GitHub or `.env`. This confirms only local storage; it does not enable inference or authorize spending.
