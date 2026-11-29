# Stage 12G — Local validation runbook

**Purpose:** run the new time-aware DeepSeek spend-ledger tests locally when GitHub-hosted runner allocation is unavailable.

This procedure uses the repository's test doubles and temporary SQLite databases. It does not need provider API keys, paid credits, GitHub billing changes, or live provider calls.

## 1. Prepare an isolated environment

Use Python 3.11 or 3.12 from the repository root.

### Windows PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

If the machine already uses Python 3.12, replace `py -3.11` with `py -3.12`.

### macOS / Linux

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Do not put API keys in the environment for these tests. Keep `DEMO_MODE=true` in any local application configuration.

## 2. Run the focused Stage 12G tests

```bash
python -m compileall -q src/ai_company/llm src/ai_company/providers.py src/ai_company/api.py tests
pytest -q tests/test_deepseek_pricing.py tests/test_provider_spend_ledger.py tests/test_provider_spend_admin_api.py tests/test_provider_spend_guard.py tests/test_llm_gateway_spend_guard.py tests/test_development_factory.py tests/test_config_security.py
```

These files exercise:
- DeepSeek UTC peak/off-peak window boundaries and holiday fallback.
- Model-specific peak/off-peak rate calculations and immutable dispatch snapshots.
- Reservations crossing a peak boundary between reserve and dispatch.
- Unresolved settlement when dispatch-time pricing is absent.
- Migration idempotence and preservation of legacy static-price reservations.
- Server-bound project identity propagation, per-call/daily/monthly project caps, cross-project isolation, missing-cap fail-closed behavior, and legacy reservation/project-budget migrations.
- Project scope validation through the owner API and development-agent factory route.
- Rejection of revoked or expired rate cards at dispatch.
- Owner API acceptance/rejection for DeepSeek time-tier and Groq static rate cards.
- DeepSeek calls blocked when the spend gate lacks a confirmed dispatch-snapshot capability.

## 3. Run the entire repository test suite

```bash
pytest -q
```

The focused tests passing is not a substitute for the complete suite. Record the Python version, exact command, exit code, passed/failed/skipped counts, and any failure traceback. Do not mark the phase complete if tests fail or are skipped unexpectedly.

## 4. Safety boundaries

- Tests must use fake SDK clients and temporary local databases only.
- Do not add API keys, create live rate cards, or configure real spend limits just to make tests pass.
- Do not change `DEMO_MODE` to false.
- Do not merge PR #101 or deploy based solely on a local focused-test pass.
- A full CI run must still execute on the latest branch head; the current queued runs have not yet exposed jobs or test results.

## Results record template

| Field | Value |
|---|---|
| Branch / commit SHA | |
| Python version | |
| Compile command exit code | |
| Focused pytest exit code | |
| Full pytest exit code | |
| Passed / failed / skipped | |
| Failure summary or log reference | |
| Operator and timestamp | |

No test result should be prefilled or inferred from the existence of these instructions.
