# Stage 18 — Product portfolio registry (staged review)

**Owner direction:** the two verbatim prompts in `docs/OWNER_PROMPT_PRIMARY_2026-11-30.txt` and `docs/OWNER_PROMPT_COMMERCIAL_EXECUTION_2026-11-30.txt` are authoritative. This branch is based on the current PR #101 development foundation.

## Review bundle
- Archive: `artifacts/development-portfolio-registry-review-2026-11-30.tar.gz`
- SHA-256: `2e62a5ff9eff032776a7bdc7e850a979b5a773d5d15ee26de8cab7d130d2626c` (see the release note in this branch before extracting)
- Local focused validation: 24/24 tests passed; `compileall` passed.

The bundle contains a SQLite product registry, product/work-item API router, owner-governed lifecycle state machine, expected-head compare-and-swap, idempotent task creation, dependency gating, and append-only hash-chained audit events. It seeds point-in-time snapshots for PR #101, #108, #100, and #98 and four architecture/audit tasks. Existing records are never overwritten by startup seeding.

## Integration status
This is a **staged review artifact**, not a live deployment or completed handover. The source bundle has not yet been unpacked into the repository's import tree or wired into `src/ai_company/api.py`. Full repository tests, hosted CI, Windows/macOS execution, and an actual worker-to-orchestrator execution cycle remain outstanding.

The API is owner-authenticated. The registry itself does not call providers, execute agent code, push Git branches, publish listings, contact customers, or move money. Provider spending and data sharing remain deny-by-default. The system cannot promise first-week revenue; account eligibility, human KYC, marketplace publication, customer approval, acceptance, and payout are external gates.

## Next engineering gates
1. Integrate the bundle into the API and `development/__init__.py` on a reviewed branch.
2. Run full repository tests and validate the SQLite migration against an existing database.
3. Add a bounded, disposable-worktree executor and test-command allowlist; do not call it a sandbox until OS-level isolation is actually enforced.
4. Connect queued tasks to the development orchestrator with strict provider/model budgets and data-sharing grants.
5. Require deterministic test evidence and owner approval before any GitHub write, merge, publication, external communication, or financial action.
