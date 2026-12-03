# Stage 10H — Human-readable offline HTML validation report

**Status:** merged via PR #87 in commit 4502df3a80fa41b43fd860cd9503f5541f2879ba. Post-merge CI run 46122079870 passed 569 tests on Python 3.11 and 569 tests on Python 3.12. Standalone distribution run 46122079881 built artifact csv-quality-starter-0.3.0 (artifact ID 15253503483; created 28 November 2026; expires 12 December 2026). The downloaded ZIP passed integrity checks, the wheel installed in a fresh virtual environment, and an independent synthetic CLI rerun generated the expected privacy-minimized HTML and JSON reports.  
**Package:** csv-quality-starter 0.3.0.  
**Ecosystem starter:** 0.3.4.  
**Scope:** local-only rendering of the existing deterministic validation result. No new validation rules, provider calls, uploads, customer files, or external actions.

## Objective

The 0.2.0 package already emitted an aggregate JSON summary and a row-numbered JSON exception report. This stage adds an optional single-file HTML report so a buyer or operator can read the results without opening JSON.

## Usage

    csv-quality input.csv --rules-file rules.json --issues-json validation-issues.json --html-report validation-report.html --json-report quality-summary.json

The HTML report option requires a rules file, just like the JSON issue report. It does not change validation semantics or the established exit codes: 0 means no configured findings, 1 means findings, and 2 means invalid input, rules, or output paths. The file is created exclusively; existing files are never overwritten.

## Report contents

The HTML page presents:
- Pass/findings status.
- Number of logical records checked and blank records skipped.
- The full finding count and finding counts grouped by stable rule code.
- Up to 10,000 row-numbered issue details with affected columns and generic explanations.
- Related first-occurrence record numbers for duplicate-key findings.
- A clear notice when only a subset of detail rows is displayed.

When details are truncated, the total count remains visible and the page explicitly says that the displayed detail table is incomplete. The HTML is generated from the same validation dictionary as the JSON reports; it does not rerun rules or reinterpret source rows.

## Privacy and browser safety

The report never includes source cell values, complete source rows, duplicate-key values, or the allowed-value configuration. It may contain the input basename and header/column names, which can themselves reveal business context; review output files before sharing them.

Every dynamic text field—including filenames, column names, rule codes, and issue messages—is escaped with Python's HTML escaping function. Dynamic content is not inserted into script, style, URL, or attribute contexts. The report uses static inline CSS and a restrictive Content Security Policy. It contains no JavaScript, external assets, network calls, browser storage, or interactive controls.

The report is a local artifact, not a hosted service. Do not upload customer source files or reports to public repositories or unapproved storage. Continue to follow the pilot's restricted-data exclusions, access-control, retention, and deletion requirements.

## Validation and release checks

Automated regression tests cover:
- HTML escaping for hostile header and filename text.
- Absence of synthetic source-cell values in the report.
- Full-count and truncation disclosure.
- CLI requirement for configured rules.
- Output path collision protection.
- Static, offline output without scripts or external assets.
- Invalid renderer input rejection.
- Byte-for-byte equality between the application and standalone modules.

The standalone GitHub Actions workflow builds the 0.3.0 wheel, installs it in a fresh virtual environment, runs the synthetic sample validation, checks JSON and HTML output, and packages a temporary source artifact as a GitHub Actions workflow artifact. Because this repository is public, anyone with read access can download it; it must contain only synthetic/public materials and must never contain customer data or secrets. Root CI remains the authority for the full Python 3.11/3.12 test suite.

Passing tests establish the behavior of this implementation on synthetic fixtures. They do not prove customer demand, legal compliance, or business correctness of buyer-defined validation rules.

## Commercial status

The HTML report improves readability but does not close all competitor gaps. There is still no observed cell value, rejected-row CSV, fuzzy matching, field normalization, XLSX input, multi-file joining, or domain-specific rule library. The US$15 fixed-price pilot is still a hypothesis, not a verified market rate. No seller account, listing, proposal, customer, paid order, revenue, or payout is created by this development stage.
