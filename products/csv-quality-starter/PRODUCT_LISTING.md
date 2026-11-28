# Listing copy — CSV Quality Starter

**Working title:** CSV Quality Starter — Local CSV Validation & Review Reports

**One-line promise:** Check one CSV export against explicit rules and receive a privacy-minimized, row-numbered issue report before import.

**Buyer:** Freelancers, analysts, solo operators, and small teams who repeatedly receive CSV exports.

**Included:** Python CLI, aggregate quality summary, configurable required-header/required-value/single-or-composite-duplicate-key/Decimal-range/allowed-value rules, row-width checks, row-numbered JSON exceptions, standalone escaped HTML validation report, synthetic example and setup guide.

**Suggested software price experiment:** US$9 one-time for the standalone CLI, if a permitted digital-download channel is later approved. This is an unvalidated hypothesis. The service-pilot price hypothesis is US$15, but the current service scope has direct competitors with richer row-level validation; do not publish until feature gaps are addressed. See `docs/STAGE_10E_CSV_QUALITY_FIRST_OFFER.md`.

**Required disclosure:** Python 3.11+ required. Runs locally; no upload or network calls. Supports UTF-8/UTF-8-BOM CSV up to 25 MiB. Aggregate working-set limits are 500,000 distinct profile values and 100,000 unique duplicate keys; exceeding a limit stops the run rather than producing partial counts. Validation rules must be configured explicitly; issue reports include record numbers and column names but not source cell values and are capped at 10,000 details. The HTML report is static and offline, with no scripts or external assets. No rejected-row export, fuzzy matching, field normalization, Excel workbook input, accounting checks, or regulatory-compliance guarantee.

**Do not claim:** perfect cleaning, zero errors, complete data protection, or compatibility with every spreadsheet/import system.
